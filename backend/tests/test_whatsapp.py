import asyncio
import hashlib
import hmac
import json
import time
from dataclasses import replace
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient

from app.whatsapp.cloud import Settings, TextMessage
from app.whatsapp.queue import Inbox, process_one
from app.whatsapp.webhook import PATH, create_app

CONFIG = Settings("v25.0", "123", "456", "token-test", "verifier-test", "secret-test")


def payload(**updates):
    value = {
        "messaging_product": "whatsapp",
        "metadata": {"phone_number_id": "123"},
        "messages": [
            {
                "id": "wamid.test",
                "from": "51000000000",
                "timestamp": str(int(time.time())),
                "type": "text",
                "text": {"body": "Hola"},
            }
        ],
        **updates,
    }
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "456", "changes": [{"field": "messages", "value": value}]}],
    }


def signed(data):
    body = json.dumps(data, ensure_ascii=False).encode()
    digest = hmac.new(CONFIG.secret.encode(), body, hashlib.sha256).hexdigest()
    return dict(content=body, headers={"X-Hub-Signature-256": "sha256=" + digest})


def test_verification_and_isolation(tmp_path):
    config = replace(CONFIG, secret="")
    with TestClient(create_app(lambda: config, tmp_path / "q.db")) as client:
        params = {
            "hub.mode": "subscribe",
            "hub.verify_token": CONFIG.verifier,
            "hub.challenge": "001234",
        }
        result = client.get(PATH, params=params)
        assert result.status_code == 200 and result.content == b"001234"
        assert result.headers["content-type"].startswith("text/plain")
        for key in params:
            assert client.get(PATH, params={**params, key: ""}).status_code == 403
        assert client.get(PATH, params={**params, "hub.verify_token": "wrong"}).status_code == 403
        assert client.post(PATH, **signed(payload())).status_code == 503
        for url in ["/docs", "/api/v1/orders", "/openapi.json", "/api/v1/simulator/1"]:
            assert client.get(url).status_code == 404


def test_invalid_signature_and_wrong_sources(tmp_path):
    def forbidden(request):
        pytest.fail("An ignored event must not trigger an outbound message")

    with TestClient(
        create_app(lambda: CONFIG, tmp_path / "q.db", httpx.MockTransport(forbidden))
    ) as client:
        args = signed(payload())
        assert client.post(PATH, content=args["content"]).status_code == 403
        args["content"] += b" "
        assert client.post(PATH, **args).status_code == 403
        assert client.post(PATH, **signed({"entry": []})).status_code == 400
        wrong = payload()
        wrong["entry"][0]["id"] = "different"
        for sample in (
            wrong,
            payload(metadata={"phone_number_id": "different"}),
            payload(messages=[{"type": "audio"}]),
            payload(messages=[{"type": "text"}]),
        ):
            assert client.post(PATH, **signed(sample)).status_code == 200
        with client.app.state.inbox.db() as db:
            assert db.execute("SELECT count(*) FROM inbox").fetchone()[0] == 0


def test_echo_async_duplicate_and_receipts(tmp_path):
    started = Event()
    release = Event()
    requests = []

    async def mock(request):
        requests.append(request)
        started.set()
        assert await asyncio.to_thread(release.wait, 4)
        return httpx.Response(200, json={"messages": [{"id": "wamid.out"}]})

    path = tmp_path / "events.db"
    app = create_app(lambda: CONFIG, path, httpx.MockTransport(mock))
    event = signed(payload())
    with TestClient(app) as client:
        assert client.post(PATH, **event).status_code == 200
        assert started.wait(2)
        assert client.post(PATH, **event).status_code == 200
        assert len(requests) == 1
        request = requests[0]
        assert str(request.url) == "https://graph.facebook.com/v25.0/123/messages"
        assert request.headers["authorization"] == "Bearer token-test"
        data = json.loads(request.content)
        assert data["to"] == "51000000000"
        assert data["text"]["body"].endswith("Eco: Hola")
        release.set()
    with TestClient(app) as client:
        assert client.post(PATH, **event).status_code == 200
        status = signed(payload(messages=[], statuses=[{"id": "wamid.out", "status": "delivered"}]))
        for _ in range(2):
            assert client.post(PATH, **status).status_code == 200
        with app.state.inbox.db() as db:
            assert tuple(db.execute("SELECT state,sender,body FROM inbox").fetchone()) == (
                "accepted",
                None,
                None,
            )
            assert db.execute("SELECT count(*) FROM receipts").fetchone()[0] == 1
    assert len(requests) == 1


def test_batch_stale_and_recovery(tmp_path):
    path = tmp_path / "q.db"
    inbox = Inbox(path)
    now = int(time.time())
    msg = TextMessage("first", "51000000000", now, "Hola")
    assert (
        inbox.ingest(
            [msg, msg, replace(msg, id="old", timestamp=now - 90000), replace(msg, id="second")], []
        )
        == 2
    )
    assert inbox.claim()["mid"] == "first"
    after = Inbox(path)
    assert after.claim()["mid"] == "second"
    assert after.claim() is None
    with after.db() as db:
        assert db.execute("SELECT state FROM inbox WHERE mid='first'").fetchone()[0] == "unknown"


@pytest.mark.parametrize(
    "status,expected", [(401, "failed"), (429, "pending"), (503, "unknown"), (None, "unknown")]
)
def test_send_failures(tmp_path, status, expected):
    inbox = Inbox(tmp_path / "q.db")
    inbox.ingest([TextMessage("id", "51000000000", int(time.time()), "Hola")], [])

    def fake(request):
        if status is None:
            raise httpx.ReadTimeout("timeout")
        return httpx.Response(status, json={"error": {"code": 190}})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(fake)) as client:
            assert await process_one(inbox, client, CONFIG)
            assert not await process_one(inbox, client, CONFIG)

    asyncio.run(run())
    with inbox.db() as db:
        assert db.execute("SELECT state FROM inbox").fetchone()[0] == expected


@pytest.mark.parametrize(
    "field,callback_matches,number_count,expected",
    [(False, True, 1, False), (True, False, 1, False), (True, True, 1, True), (True, True, 2, False)],
)
def test_subscribe_only_when_ready(field, callback_matches, number_count, expected):
    from app.whatsapp.check import check

    callback = "https://demo.example/webhooks/whatsapp"
    apps = ["previous"]
    writes = []

    def graph(request):
        path = request.url.path
        if path == "/app":
            return httpx.Response(200, json={"id": "987"})
        if path == "/987/subscriptions":
            data = [
                {
                    "object": "whatsapp_business_account",
                    "active": True,
                    "callback_url": callback if callback_matches else "https://other.example/",
                    "fields": [{"name": "messages"}] if field else [],
                }
            ]
        elif path == "/456/phone_numbers":
            data = [{"id": "123"}, {"id": "888"}][:number_count]
        elif path == "/456/subscribed_apps":
            if request.method == "POST":
                writes.append(path)
                apps.append("987")
                return httpx.Response(200, json={"success": True})
            data = [{"whatsapp_business_api_data": {"id": item}} for item in apps]
        else:
            pytest.fail("Unexpected endpoint")
        return httpx.Response(200, json={"data": data})

    with httpx.Client(base_url="https://example.test", transport=httpx.MockTransport(graph)) as client:
        if number_count > 1:
            with pytest.raises(RuntimeError):
                check(CONFIG, callback, True, client)
        else:
            assert not check(CONFIG, callback, False, client)
            assert check(CONFIG, callback, True, client) is expected
            assert check(CONFIG, callback, True, client) is expected
    assert len(writes) == int(expected)
    assert "previous" in apps
