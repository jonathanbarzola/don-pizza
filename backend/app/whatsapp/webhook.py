"""Public surface for the Meta test number. Run with one Uvicorn worker."""

import asyncio
import hmac
import logging
import re
import sqlite3
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .cloud import ROOT, Settings, TextMessage
from .queue import Inbox, process_one
from .responder import responder

log = logging.getLogger("uvicorn.error")
PATH = "/webhooks/whatsapp"
MAX_BYTES = 3 * 1024 * 1024


class Incoming(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(min_length=1, max_length=512)
    sender: str = Field(alias="from", pattern=r"^[0-9]{6,15}$")
    timestamp: int = Field(gt=0, lt=10**12)
    type: str
    text: dict | None = None


class Receipt(BaseModel):
    id: str = Field(min_length=1, max_length=512)
    status: str
    errors: list[dict] = Field(default_factory=list)


class Value(BaseModel):
    metadata: dict = Field(default_factory=dict)
    messaging_product: str = ""
    messages: list[dict] = Field(default_factory=list)
    statuses: list[dict] = Field(default_factory=list)


class Change(BaseModel):
    field: str
    value: dict


class Entry(BaseModel):
    id: str
    changes: list[Change]


class Notification(BaseModel):
    object: str
    entry: list[Entry]


def extract(payload: Notification, config: Settings):
    texts, receipts = [], []
    if payload.object != "whatsapp_business_account":
        return texts, receipts
    for entry in payload.entry:
        if entry.id != config.business_id:
            continue
        for change in entry.changes:
            if change.field != "messages":
                continue
            value = Value.model_validate(change.value)
            if (
                value.messaging_product != "whatsapp"
                or value.metadata.get("phone_number_id") != config.phone_id
            ):
                continue
            for raw in value.messages:
                if raw.get("type") != "text":
                    continue
                try:
                    item = Incoming.model_validate(raw)
                except ValidationError:
                    continue
                body = (item.text or {}).get("body")
                if isinstance(body, str) and body.strip():
                    texts.append(TextMessage(item.id, item.sender, item.timestamp, body.strip()[:2000]))
            for raw in value.statuses:
                try:
                    receipt = Receipt.model_validate(raw)
                except ValidationError:
                    continue
                if receipt.status in {"sent", "delivered", "read", "failed", "deleted"}:
                    code = receipt.errors[0].get("code") if receipt.errors else None
                    receipts.append(
                        (receipt.id, receipt.status, code if isinstance(code, int) else None)
                    )
    return texts, receipts


def create_app(
    settings: Callable[[], Settings] = Settings.load,
    path: Path = ROOT / "backend/data/whatsapp-echo.db",
    transport=None,
    database_url=None,
    provider=None,
):
    @asynccontextmanager
    async def lifespan(api):
        mode, phone_id = settings().mode, settings().phone_id
        if not settings().secret:
            log.warning("WHATSAPP_APP_SECRET missing. POST disabled until configured.")
        inbox = Inbox(path)
        api.state.inbox = inbox
        wake = asyncio.Event()
        api.state.wake = wake
        stop = False

        async def worker(client, respond):
            while not stop:
                try:
                    config = settings()
                    if config.mode != mode or config.phone_id != phone_id:
                        raise RuntimeError("Reinicia el webhook después de cambiar el modo.")
                    processed = await process_one(inbox, client, config, respond)
                    if mode == "agent":
                        from .notices import send_notice

                        if await send_notice(respond.engine, client, config):
                            continue
                    if processed:
                        continue
                except Exception as exc:
                    log.error("WhatsApp worker error: %s", type(exc).__name__)
                try:
                    await asyncio.wait_for(wake.wait(), timeout=2)
                except TimeoutError:
                    pass
                wake.clear()

        async with httpx.AsyncClient(
            transport=transport, timeout=10, follow_redirects=False, trust_env=False
        ) as client:
            with responder(mode, database_url, provider, phone_id) as respond:
                log.info("WhatsApp worker ready: %s", mode)
                task = asyncio.create_task(worker(client, respond))
                try:
                    yield
                finally:
                    stop = True
                    wake.set()
                    await task

    api = FastAPI(
        lifespan=lifespan, openapi_url=None, docs_url=None, redoc_url=None, redirect_slashes=False
    )

    @api.get(PATH, response_class=PlainTextResponse)
    async def verify(request: Request):
        query = request.query_params
        challenge = query.get("hub.challenge")
        token = query.get("hub.verify_token", "")
        if (
            query.get("hub.mode") != "subscribe"
            or not challenge
            or not hmac.compare_digest(token.encode(), settings().verifier.encode())
        ):
            raise HTTPException(403)
        log.info("WhatsApp webhook verification succeeded")
        return challenge

    @api.post(PATH, response_class=PlainTextResponse)
    async def notify(request: Request):
        config = settings()
        if not config.secret:
            raise HTTPException(503)
        signature = request.headers.get("x-hub-signature-256", "")
        if not re.fullmatch("sha256=[0-9a-f]{64}", signature):
            raise HTTPException(403)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BYTES:
                raise HTTPException(413)
            body.extend(chunk)
        expected = hmac.digest(config.secret.encode(), body, "sha256").hex()
        if not hmac.compare_digest(signature[7:], expected):
            raise HTTPException(403)
        try:
            payload = Notification.model_validate_json(body)
            messages, receipts = extract(payload, config)
        except (ValidationError, ValueError, RecursionError):
            raise HTTPException(400) from None
        if messages or receipts:
            try:
                count = api.state.inbox.ingest(messages, receipts)
            except sqlite3.Error:
                raise HTTPException(503) from None
            log.info(
                "WhatsApp new=%d duplicates_or_stale=%d receipts=%d",
                count,
                len(messages) - count,
                len(receipts),
            )
            if count:
                api.state.wake.set()
        return "OK"

    return api


app = create_app()
