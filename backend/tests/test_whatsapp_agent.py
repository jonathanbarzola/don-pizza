"""Signed webhook -> LangGraph -> captured Graph API request. No WhatsApp sends."""

import asyncio
import hmac
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from queue import Queue

import httpx
import pytest
from fastapi.testclient import TestClient

from app.domain import Plan
from app.main import create_app as simulator
from app.whatsapp.cloud import Settings, TextMessage
from app.whatsapp.queue import Inbox, process_one
from app.whatsapp.responder import Reply
from app.whatsapp.webhook import PATH, create_app

CONFIG = Settings("v25.0", "123", "456", "fake-token", "fake-verify", "fake-secret", "agent")
QUESTION = "Hola, somos cuatro personas y queremos comer pizza. ¿Qué opciones me recomiendas?"


def inbound(mid, text, sender="51000000001", timestamp=None):
    data = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "456",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {"phone_number_id": "123"},
                            "messages": [
                                {
                                    "id": mid,
                                    "from": sender,
                                    "timestamp": str(timestamp or int(time.time())),
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }
    raw = json.dumps(data, ensure_ascii=False).encode()
    signature = hmac.digest(CONFIG.secret.encode(), raw, "sha256").hex()
    return dict(content=raw, headers={"X-Hub-Signature-256": "sha256=" + signature})


def fake(ctx):
    order = ctx["message"].startswith("Quiero")
    plan = Plan(
        intent="checkout" if order else "recommend",
        guests=4,
        products=["hawaiana", "vienesa"],
        changes=[{"product": "vienesa", "operation": "add", "quantity": 1}] if order else [],
        mode="recojo" if order else None,
        branch="olimpo" if order else None,
        zone=None,
        address=None,
        payment="efectivo" if order else None,
    )
    return plan, 10, 5


@contextmanager
def channel(tmp_path, provider=fake):
    replies = Queue()
    url = "sqlite:///" + str(tmp_path / "demo.db")

    def capture(request):
        data = json.loads(request.content)
        replies.put((data["to"], data["text"]["body"]))
        return httpx.Response(200, json={"messages": [{"id": f"out-{time.time_ns()}"}]})

    api = create_app(lambda: CONFIG, tmp_path / "inbox.db", httpx.MockTransport(capture), url, provider)
    with TestClient(api) as client:

        def send(mid, text, **kw):
            response = client.post(PATH, **inbound(mid, text, **kw))
            assert response.status_code == 200
            to, answer = replies.get(timeout=35)
            assert to == kw.get("sender", "51000000001")
            assert "Eco:" not in answer
            return answer

        yield client, send, url


def test_whatsapp_agent_orders_are_separate_from_simulator(tmp_path):
    contexts = []

    def observe(ctx):
        contexts.append(ctx)
        return fake(ctx)

    with channel(tmp_path, observe) as (client, send, url):
        answer = send("q1", QUESTION)
        assert "8 tajadas" in answer and "S/ 57.80" in answer
        assert client.post(PATH, **inbound("q1", QUESTION)).status_code == 200
        assert "Confirmo" in send("q2", "Quiero una Vienesa en Los Quechuas para recojo. Efectivo.")
        assert len(contexts) == 2
        assert contexts[1]["history"][0]["body"] == QUESTION
        assert "51000000001" not in str(contexts)
    with channel(tmp_path, observe) as (_, send, url):
        with TestClient(simulator(url, fake)) as admin:
            assert "resumen vigente" in send("q3", "Confirmo", sender="51000000002")
            assert not admin.get("/api/v1/orders").json()
            assert "recibido" in send("q4", "Confirmo", timestamp=int(time.time()) + 2)
            state = admin.get("/api/v1/simulator/1").json()
            assert state["messages"] == []
            (order,) = state["orders"]
            assert (order["channel"], order["total"], order["status"]) == (
                "whatsapp",
                "28.90",
                "CONFIRMED",
            )
            assert order["phone"].endswith("0001") and "51000000001" not in order["phone"]
            assert "resumen vigente" in send("q5", "Confirmo")
            assert len(admin.get("/api/v1/orders").json()) == 1


def test_early_confirmation_and_sensitive_input(tmp_path):
    with channel(tmp_path) as (_, send, url):
        assert "tarjetas" in send("c1", "CVV 000")
        assert "Confirmo" in send("c2", "Quiero una Vienesa")
        assert "resumen vigente" in send("c3", "Confirmo", timestamp=int(time.time()) - 10)
        with TestClient(simulator(url, fake)) as admin:
            assert not admin.get("/api/v1/orders").json()
    with sqlite3.connect(tmp_path / "demo.db") as db:
        assert db.execute("SELECT count(*) FROM agent_run").fetchone()[0] == 1


def test_retry_reuses_response(tmp_path):
    inbox = Inbox(tmp_path / "queue.db")
    inbox.ingest([TextMessage("id", "51000000001", int(time.time()), "Hola")], [])
    calls = []
    sent = []

    def respond(msg, revision):
        calls.append(msg.id)
        return Reply("Prueba")

    def transport(request):
        sent.append(request.content)
        if len(sent) == 1:
            return httpx.Response(429, json={"error": {"code": 4}})
        return httpx.Response(200, json={"messages": [{"id": "out1"}]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(transport)) as client:
            assert await process_one(inbox, client, CONFIG, respond)
            with inbox.db() as db:
                db.execute("UPDATE inbox SET due=0")
            assert await process_one(inbox, client, CONFIG, respond)

    asyncio.run(run())
    assert calls == ["id"]
    assert len(sent) == 2 and sent[0] == sent[1]


@pytest.mark.skipif(os.getenv("RUN_AZURE_E2E") != "1", reason="Requiere Azure, genera consumo")
def test_real_azure_recommendation(tmp_path):
    with channel(tmp_path, None) as (_, send, url):
        reply = send("demo-question", QUESTION)
        print(reply)
        assert "8 tajadas" in reply and "28.90" in reply
        assert "Confirmo" in send(
            "demo-cart", "Quiero una Hawaiana para recojo en Aviación, pago en efectivo."
        )
        assert "recibido" in send("demo-confirm", "Confirmo", timestamp=int(time.time()) + 2)
        with TestClient(simulator(url, fake)) as admin:
            (order,) = admin.get("/api/v1/orders").json()
            assert order["channel"] == "whatsapp" and order["total"] == "28.90"


def test_order_notice_is_scoped_and_expires(tmp_path):
    from app.storage import connection, one
    from app.whatsapp.notices import send_notice

    with channel(tmp_path) as (_, send, url):
        assert "Confirmo" in send("n1", "Quiero una Vienesa")
        assert "recibido" in send("n2", "Confirmo", timestamp=int(time.time()) + 2)
    with TestClient(simulator(url, fake)) as admin:
        (order,) = admin.get("/api/v1/orders").json()
        path = "/api/v1/orders/" + order["id"] + "/status"
        engine = admin.app.state.engine
        state = admin.get("/api/v1/workspace", params={"selected": order["conversation_id"]}).json()
        assert state["messages"][-1]["role"] == "assistant"
        assert state["cart"]["id"] == order["conversation_id"]
        assert "51000000001" not in str(state["contacts"])
        assert admin.get("/api/v1/workspace?selected=not-a-channel").status_code == 404
        assert admin.patch(path, json={"status": "PREPARING"}).status_code == 200
        sent = []

        def capture(request):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"messages": [{"id": "test-notice"}]})

        async def dispatch():
            async with httpx.AsyncClient(transport=httpx.MockTransport(capture)) as client:
                return await send_notice(engine, client, CONFIG)

        assert asyncio.run(dispatch())
        assert not asyncio.run(dispatch())
        assert len(sent) == 1 and sent[0]["to"] == "51000000001"
        assert "en preparación" in sent[0]["text"]["body"]
        assert admin.get("/api/v1/orders").json()[0]["notice"] == "accepted"
        assert admin.patch(path, json={"status": "READY"}).status_code == 200
        with connection(engine) as db:
            db.execute("UPDATE order_notice SET expires=0 WHERE state='pending'")
            db.execute("UPDATE whatsapp_contact SET last_inbound=0")
        assert not asyncio.run(dispatch())
        assert admin.patch(path, json={"status": "DELIVERED"}).status_code == 200
        assert not asyncio.run(dispatch())
        with connection(engine) as db:
            assert one(db, "SELECT count(*) AS n FROM order_notice")["n"] == 2
            assert one(db, "SELECT seq FROM order_notice WHERE state='expired'")
        assert len(sent) == 1
