"""Dispatch only explicitly operated demo orders from signed WhatsApp contacts."""

import logging
import time

import httpx

from ..storage import connection, one
from .cloud import Rejected, Settings, send_text

log = logging.getLogger("uvicorn.error")


async def send_notice(engine, client: httpx.AsyncClient, config: Settings) -> bool:
    now = int(time.time())
    with connection(engine) as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "UPDATE order_notice SET state='expired' WHERE expires<=? AND state='pending'", (now,)
        )
        row = one(
            db,
            """SELECT n.seq,n.order_id,n.attempts,c.phone,m.body FROM order_notice n
            JOIN message m ON m.seq=n.seq JOIN conversation v ON m.conversation_id=v.id
            JOIN customer c ON c.id=v.customer_id JOIN whatsapp_contact w ON w.conversation_id=v.id
            WHERE v.channel='whatsapp' AND n.state='pending' AND n.due<=?
            AND n.phone_id=? AND w.phone_id=n.phone_id AND n.expires>?
            AND NOT EXISTS(SELECT 1 FROM order_notice earlier WHERE earlier.order_id=n.order_id
                           AND earlier.seq<n.seq AND earlier.state='pending')
            ORDER BY n.seq LIMIT 1""",
            now,
            config.phone_id,
            now,
        )
        if not row:
            return False
        # A crash after this point must not re-send an already accepted notification.
        db.execute(
            "UPDATE order_notice SET state='unknown',attempts=attempts+1 WHERE seq=?", (row["seq"],)
        )
    outbound, due = None, 0
    try:
        body = f"Don Pizza · Pedido de prueba #{row['order_id'][:6].upper()}\n{row['body']}"
        outbound = await send_text(client, config, row["phone"].lstrip("+"), body)
        state = "accepted"
    except Rejected as error:
        state = "failed" if error.status < 500 else "unknown"
        if error.status == 429 and row["attempts"] < 2:
            state, due = "pending", int(time.time()) + 5 * (row["attempts"] + 1)
        log.warning("WhatsApp order status HTTP %s code=%s", error.status, error.code)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
        state = "unknown"
    with connection(engine) as db:
        db.execute(
            "UPDATE order_notice SET state=?,outbound=?,due=? WHERE seq=?",
            (state, outbound, due, row["seq"]),
        )
    return True
