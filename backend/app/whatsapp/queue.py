"""One local worker. Reserve before POST and never retry an ambiguous send."""

import asyncio
import hashlib
import logging
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

import httpx

from .cloud import Rejected, Settings, TextMessage, send_text
from .responder import Reply, echo

log = logging.getLogger("uvicorn.error")
WINDOW = 24 * 60 * 60


class Inbox:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS inbox (
                    mid TEXT PRIMARY KEY, sender TEXT, body TEXT, received INTEGER NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending', outbound TEXT UNIQUE,
                    attempts INTEGER NOT NULL DEFAULT 0, due INTEGER NOT NULL DEFAULT 0,
                    error_code INTEGER
                );
                CREATE INDEX IF NOT EXISTS ready ON inbox(state, due);
                CREATE TABLE IF NOT EXISTS summaries (
                    peer BLOB PRIMARY KEY, revision INTEGER NOT NULL, sent INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS replies (
                    mid TEXT PRIMARY KEY, body TEXT NOT NULL, revision INTEGER
                );
                CREATE TABLE IF NOT EXISTS receipts (
                    outbound TEXT, status TEXT, error_code INTEGER, created INTEGER,
                    PRIMARY KEY(outbound, status)
                );
            """)
            # After a crash the server may already have accepted a request.
            db.execute("DELETE FROM replies WHERE mid IN (SELECT mid FROM inbox WHERE state='sending')")
            db.execute("UPDATE inbox SET state='unknown', sender=NULL, body=NULL WHERE state='sending'")

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA secure_delete=ON")
            yield db

    def ingest(self, messages: list[TextMessage], receipts: list[tuple]) -> int:
        now = int(time.time())
        with self.db() as db:
            db.execute("DELETE FROM summaries WHERE sent < ?", (now - WINDOW,))
            db.execute(
                "DELETE FROM replies WHERE mid IN (SELECT mid FROM inbox WHERE received < ?)",
                (now - WINDOW,),
            )
            db.execute("DELETE FROM receipts WHERE created < ?", (now - 30 * WINDOW,))
            db.execute("DELETE FROM inbox WHERE received < ?", (now - 30 * WINDOW,))
            db.executemany(
                "INSERT OR IGNORE INTO receipts VALUES (?,?,?,?)",
                [(mid, status, code, now) for mid, status, code in receipts],
            )
            result = db.executemany(
                "INSERT OR IGNORE INTO inbox(mid,sender,body,received) VALUES(?,?,?,?)",
                [
                    (m.id, m.sender, m.body, m.timestamp)
                    for m in messages
                    if now - WINDOW < m.timestamp <= now + 60
                ],
            )
            return result.rowcount

    def claim(self):
        with self.db() as db:
            return db.execute(
                """
                UPDATE inbox SET state='sending', attempts=attempts+1 WHERE rowid=(
                    SELECT i.rowid FROM inbox i WHERE i.state='pending' AND i.due<=?
                    AND NOT EXISTS (SELECT 1 FROM inbox older WHERE older.state='pending'
                                    AND older.sender=i.sender AND older.rowid<i.rowid)
                    ORDER BY i.rowid LIMIT 1
                ) RETURNING *
            """,
                (int(time.time()),),
            ).fetchone()

    def prepare(self, mid, peer, received):
        with self.db() as db:
            saved = db.execute("SELECT body,revision FROM replies WHERE mid=?", (mid,)).fetchone()
            if saved:
                return Reply(*saved), None
            previous = db.execute(
                "DELETE FROM summaries WHERE peer=? RETURNING revision,sent", (peer,)
            ).fetchone()
            # A confirmation queued before the summary was sent cannot approve it.
            revision = previous["revision"] if previous and received > previous["sent"] else None
            return None, revision

    def finish(self, mid, state, outbound=None, code=None, delay=0, peer=None, reply=None):
        with self.db() as db:
            if delay and reply:
                db.execute(
                    "INSERT OR REPLACE INTO replies VALUES(?,?,?)",
                    (mid, reply.body, reply.summary_revision),
                )
            else:
                db.execute("DELETE FROM replies WHERE mid=?", (mid,))
            if state == "accepted" and reply and reply.summary_revision is not None:
                db.execute(
                    "INSERT OR REPLACE INTO summaries VALUES(?,?,?)",
                    (peer, reply.summary_revision, int(time.time())),
                )
            db.execute(
                """UPDATE inbox SET state=?,outbound=?,error_code=?,due=?,
                sender=CASE WHEN ? THEN sender END,body=CASE WHEN ? THEN body END
                WHERE mid=?""",
                (state, outbound, code, int(time.time()) + delay, delay, delay, mid),
            )


async def process_one(inbox: Inbox, client: httpx.AsyncClient, config: Settings, respond=None) -> bool:
    row = inbox.claim()
    if row is None:
        return False
    if time.time() >= row["received"] + WINDOW:
        inbox.finish(row["mid"], "expired")
        return True
    peer = hashlib.sha256((config.phone_id + ":" + row["sender"]).encode()).digest()
    reply, revision = inbox.prepare(row["mid"], peer, row["received"])
    if not reply:
        msg = TextMessage(row["mid"], row["sender"], row["received"], row["body"])
        try:
            if respond is None:
                if config.mode != "echo":
                    raise RuntimeError("Missing agent")
                reply = echo(msg, revision)
            else:
                reply = await asyncio.to_thread(respond, msg, revision)
        except Exception as exc:
            log.error("WhatsApp turn failed: %s", type(exc).__name__)
            reply = Reply(
                "No pude completar tu solicitud. Revisa tu carrito antes de volver a intentar."
            )
    if reply is None:
        inbox.finish(row["mid"], "paused")
        return True
    if time.time() >= row["received"] + WINDOW:
        inbox.finish(row["mid"], "expired")
        return True
    try:
        outbound = await send_text(client, config, row["sender"], reply.body)
    except Rejected as exc:
        delay = 5 * row["attempts"] if exc.status == 429 and row["attempts"] < 3 else 0
        state = "pending" if delay else ("unknown" if exc.status >= 500 else "failed")
        inbox.finish(row["mid"], state, code=exc.code, delay=delay, reply=reply)
        log.warning("WhatsApp HTTP %d code=%s state=%s", exc.status, exc.code, state)
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        inbox.finish(row["mid"], "unknown")
        log.warning("WhatsApp unknown result: %s", type(exc).__name__)
    else:
        inbox.finish(row["mid"], "accepted", outbound, peer=peer, reply=reply)
        log.info("WhatsApp %s response accepted by Graph API", config.mode)
    return True
