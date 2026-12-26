import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def now() -> str:
    return datetime.now(UTC).isoformat()


def uid() -> str:
    return uuid4().hex


def migrate(db: sqlite3.Connection) -> None:
    db.execute("PRAGMA foreign_keys=ON")
    for path in sorted((ROOT / "migrations").glob("*.sql")):
        version = int(path.name.split("_")[0])
        if db.execute("PRAGMA user_version").fetchone()[0] < version:
            with db:
                db.executescript(f"BEGIN;\n{path.read_text()}\nPRAGMA user_version={version};")
    if db.execute("SELECT 1 FROM business").fetchone():
        return
    data = json.loads((ROOT / "seeds/catalog.json").read_text())
    with db:
        db.execute("INSERT INTO business VALUES('don','Don Pizza')")
        db.executemany("INSERT INTO branch VALUES(?,'don',?,?,?)", data["branches"])
        db.executemany("INSERT INTO delivery_zone VALUES(?,?,?)", data["demo_zones"])
        for pid, category, name, detail, price in data["reference_products"]:
            db.execute("INSERT OR IGNORE INTO category VALUES(?)", (category,))
            db.execute(
                "INSERT INTO product VALUES(?,'don',?,?,?,?,?,?)",
                (pid, category, name, detail, data["source"], data["observed"], price),
            )
            for branch, *_ in data["branches"]:
                db.execute("INSERT INTO branch_product VALUES(?,?,?,1)", (branch, pid, price))
        for suffix, name in enumerate(("Lucía", "Diego", "Valeria"), 1):
            db.execute("INSERT INTO customer VALUES(?,'don',?,?)", (uid(), f"+5100000000{suffix}", name))


@contextmanager
def connection(engine):
    proxy = engine.raw_connection()
    try:
        db = proxy.driver_connection
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db
    finally:
        proxy.close()


def rows(db: sqlite3.Connection, sql: str, *values) -> list[dict]:
    return [dict(row) for row in db.execute(sql, values)]


def one(db: sqlite3.Connection, sql: str, *values) -> dict:
    result = db.execute(sql, values).fetchone()
    return dict(result) if result else {}


def conversation(db: sqlite3.Connection, phone: str, channel: str = "simulator") -> str:
    if channel not in {"simulator", "whatsapp"}:
        raise ValueError("Canal desconocido.")
    customer = one(db, "SELECT id FROM customer WHERE phone=? AND business_id='don'", phone)
    if not customer and channel == "whatsapp":
        db.execute(
            "INSERT OR IGNORE INTO customer VALUES(?,'don',?,?)",
            (uid(), phone, "WhatsApp · " + phone[-4:]),
        )
        customer = one(db, "SELECT id FROM customer WHERE phone=? AND business_id='don'", phone)
    if not customer:
        raise ValueError("Selecciona un cliente de prueba.")
    lookup = "SELECT id FROM conversation WHERE customer_id=? AND channel=?"
    cid = one(db, lookup, customer["id"], channel)
    if cid:
        return cid["id"]
    db.execute("INSERT OR IGNORE INTO conversation VALUES(?,?,?,0)", (uid(), customer["id"], channel))
    key = one(db, lookup, customer["id"], channel)["id"]
    db.execute("INSERT OR IGNORE INTO cart(id) VALUES(?)", (key,))
    return key


def history(db, cid: str) -> list[dict]:
    return rows(
        db, "SELECT seq,role,body,created FROM message WHERE conversation_id=? ORDER BY seq", cid
    )


def message(db, cid: str, role: str, body: str, external_id: str | None = None):
    return db.execute(
        "INSERT INTO message(conversation_id,external_id,role,body,created) VALUES(?,?,?,?,?)",
        (cid, external_id, role, body, now()),
    ).lastrowid
