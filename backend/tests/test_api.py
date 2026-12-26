from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.domain import Plan
from app.main import create_app


def test_api_graph_checkpoint_and_operator(tmp_path):
    calls = []

    def provider(context):
        calls.append(context["message"])
        return (
            Plan(
                intent="checkout",
                products=[],
                mode="recojo",
                branch="aviacion",
                payment="efectivo",
                zone=None,
                address=None,
                changes=[{"product": "vienesa", "operation": "add", "quantity": 1}],
            ),
            100,
            30,
        )

    url = "sqlite:///" + str(tmp_path / "demo.db")
    prefix = "/api/v1"
    route = prefix + "/simulator/messages"
    event = {
        "phone": "+51000000001",
        "event_id": uuid4().hex,
        "text": "Una Vienesa para recojo en Aviación, efectivo",
    }
    with TestClient(create_app(url, provider)) as client:
        assert client.get(prefix + "/health").json()["demo"]
        assert client.post(route, json=event).status_code == 200
        assert client.post(route, json=event).status_code == 200
        assert calls == [event["text"]]
        assert client.get(prefix + "/orders").json() == []
        state = client.get(prefix + "/simulator/1").json()
        assert state["cart"]["total"] == "28.90"
        assert state["usage"]["tokens"] == 130
        assert state["cart"]["status"] == "PENDING_CONFIRMATION"
        config = {"configurable": {"thread_id": state["cart"]["id"]}}
    with TestClient(create_app(url, provider)) as client:
        assert client.app.state.graph.get_state(config).values["event"] == event["event_id"]
        confirmation = dict(
            event, text="Confirmo", revision=state["cart"]["revision"], event_id=uuid4().hex
        )
        for _ in range(2):
            assert client.post(route, json=confirmation).status_code == 200
        (o,) = client.get(prefix + "/orders").json()
        assert o["status"] == "CONFIRMED"
        change = prefix + "/orders/" + o["id"] + "/status"
        assert client.patch(change, json={"status": "READY"}).status_code == 409
        assert client.patch(change, json={"status": "PREPARING"}).status_code == 200
        assert client.get(prefix + "/simulator/1").json()["messages"][-1]["role"] == "operator"
        assert client.get(prefix + "/simulator/2").json()["messages"] == []


@pytest.mark.parametrize("text", ["", "   ", "x" * 801])
def test_invalid_input(tmp_path, text):
    with TestClient(create_app("sqlite:///" + str(tmp_path / "demo.db"))) as client:
        data = {"text": text, "phone": "+51000000001", "event_id": uuid4().hex}
        assert client.post("/api/v1/simulator/messages", json=data).status_code == 422


def test_no_cloud_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("AZURE_OPENAI_AUTH", "api_key")
    monkeypatch.delenv("AZURE_OPENAI_API_KEY", raising=False)
    with TestClient(create_app("sqlite:///" + str(tmp_path / "demo.db"))) as client:
        data = {"text": "hola", "phone": "+51000000001", "event_id": uuid4().hex}
        assert client.post("/api/v1/simulator/messages", json=data).status_code == 503
        assert not client.get("/api/v1/simulator/1").json()["messages"]
