"""Convert a signed WhatsApp turn to a channel-independent graph invocation."""

import hashlib
import logging
import os
from contextlib import contextmanager
from dataclasses import dataclass

from dotenv import dotenv_values

from .cloud import TextMessage

log = logging.getLogger("uvicorn.error")


@dataclass(frozen=True)
class Reply:
    body: str
    summary_revision: int | None = None


def echo(msg: TextMessage, revision: int | None) -> Reply:
    return Reply("🍕 Don Pizza · Prueba de WhatsApp\nEco: " + msg.body[:2000])


@contextmanager
def responder(mode: str, database_url=None, provider=None, phone_id=None):
    if mode == "echo":
        yield echo
        return
    if mode != "agent":
        raise ValueError("WHATSAPP_MODE inválido")

    from ..azure import configured, infer
    from ..runtime import agent_runtime
    from ..storage import ROOT

    # WhatsApp credentials are refreshed by Settings.load(), not the process environment.
    for key, value in dotenv_values(ROOT.parent / ".env").items():
        if not key.startswith("WHATSAPP_") and value is not None:
            os.environ.setdefault(key, value)
    if provider is None and not configured():
        raise RuntimeError("Configura Azure OpenAI antes de activar WHATSAPP_MODE=agent.")
    with agent_runtime(database_url, provider or infer) as (engine, graph):
        yield AgentResponder(engine, graph, phone_id)


class AgentResponder:
    def __init__(self, engine, graph, phone_id):
        self.phone_id = phone_id
        self.engine = engine
        self.graph = graph

    def __call__(self, msg: TextMessage, revision: int | None) -> Reply | None:
        from ..agent import invoke
        from ..azure import Unavailable
        from ..domain import RuleError, validate_customer_text
        from ..orders import cart
        from ..storage import connection, conversation, message, one
        from ..tools import is_confirmation

        if len(msg.body) > 800:
            return Reply("Para atenderte mejor, escríbeme en mensajes de hasta 800 caracteres.")
        try:
            validate_customer_text(msg.body)
        except RuleError as exc:
            return Reply(str(exc))

        event = hashlib.sha256(msg.id.encode()).hexdigest()
        with connection(self.engine) as db:
            cid = conversation(db, "+" + msg.sender, "whatsapp")
            db.execute(
                """INSERT INTO whatsapp_contact VALUES(?,?,?)
                          ON CONFLICT(conversation_id) DO UPDATE SET last_inbound=excluded.last_inbound,
                          phone_id=excluded.phone_id WHERE excluded.last_inbound>=last_inbound""",
                (cid, self.phone_id, msg.timestamp),
            )
            first = not one(db, "SELECT 1 FROM message WHERE conversation_id=? LIMIT 1", cid)
            if one(db, "SELECT paused FROM conversation WHERE id=?", cid)["paused"]:
                if not one(
                    db, "SELECT 1 FROM message WHERE conversation_id=? AND external_id=?", cid, event
                ):
                    message(db, cid, "customer", msg.body, event)
                return None

        try:
            invoke(self.graph, cid, event, msg.body, revision)
        except Unavailable:
            log.warning("Azure unavailable for WhatsApp conversation %s", cid)
            return Reply(
                "No pude consultar la carta en este momento. ¿Puedes volver a intentar en un minuto?"
            )

        with connection(self.engine) as db:
            # Correlate the reply with its input, even if an operator posted in between.
            answer = one(
                db,
                """SELECT body FROM message WHERE conversation_id=?
                          AND external_id=? AND role='assistant'""",
                cid,
                "reply:" + event,
            )
            data = cart(db, cid)
        if not answer:
            raise RuntimeError("El turno no produjo una respuesta.")
        summary = None
        if data["status"] == "PENDING_CONFIRMATION" and not is_confirmation(msg.body):
            summary = data["revision"]
        prefix = "Don Pizza · Demo con precios referenciales\n" if first else ""
        return Reply(prefix + answer["body"], summary)
