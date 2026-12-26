"""Create two completed examples. Run with the API stopped."""

import os
import sqlite3
from pathlib import Path

from .domain import Plan
from .orders import cart, operate, orders
from .storage import ROOT, conversation, migrate, uid
from .tools import apply_turn


def seed(db: sqlite3.Connection) -> None:
    migrate(db)
    if db.execute("SELECT 1 FROM message").fetchone():
        raise SystemExit("La base ya contiene mensajes. Se preservan todos los datos.")
    with db:
        for client, product, delivery in [(2, "polly", False), (3, "hawaiana", True)]:
            cid = conversation(db, f"+5100000000{client}")
            proposed = Plan(
                intent="checkout",
                products=[],
                changes=[{"product": product, "quantity": 1, "operation": "add"}],
                mode="delivery" if delivery else "recojo",
                branch=None if delivery else "olimpo",
                zone="Ate" if delivery else None,
                address="Calle Demo 101" if delivery else None,
                payment="efectivo",
            )
            apply_turn(db, cid, uid(), "Pedido histórico de prueba", None, proposed)
            apply_turn(db, cid, uid(), "Confirmo", cart(db, cid)["revision"], None)
            oid = orders(db)[0]["id"]
            for status in [
                "PREPARING",
                "READY",
                *(["OUT_FOR_DELIVERY"] if delivery else []),
                "DELIVERED",
            ]:
                operate(db, oid, status)


if __name__ == "__main__":
    from dotenv import load_dotenv
    from sqlalchemy.engine import make_url

    load_dotenv(ROOT.parent / ".env")
    url = make_url(os.getenv("DATABASE_URL", "sqlite:///./data/don_pizza.db"))
    if os.getenv("DEMO_MODE", "true") != "true" or url.drivername != "sqlite" or not url.database:
        raise SystemExit("Solo se permite SQLite en modo demo.")
    Path(url.database).parent.mkdir(exist_ok=True, parents=True)
    with sqlite3.connect(url.database) as db:
        db.row_factory = sqlite3.Row
        seed(db)
