"""WhatsApp Cloud API adapter. No agent, order or simulator dependencies."""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    version: str
    phone_id: str
    business_id: str
    token: str = field(repr=False)
    verifier: str = field(repr=False)
    secret: str = field(repr=False)
    mode: str = "echo"

    @classmethod
    def load(cls):
        env = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}

        def read(key: str) -> str:
            return (env.get("WHATSAPP_" + key) or "").strip()

        config = cls(
            read("API_VERSION"),
            read("PHONE_NUMBER_ID"),
            read("BUSINESS_ACCOUNT_ID"),
            read("ACCESS_TOKEN"),
            read("VERIFY_TOKEN"),
            read("APP_SECRET"),
            read("MODE") or "echo",
        )
        if not (
            re.fullmatch(r"v[0-9]+\.[0-9]+", config.version)
            and re.fullmatch("[0-9]+", config.phone_id)
            and re.fullmatch("[0-9]+", config.business_id)
            and config.mode in {"echo", "agent"}
            and config.token
            and config.verifier
            and config.token != config.verifier
        ):
            raise RuntimeError("Revisa las variables WHATSAPP_* del .env local.")
        return config


@dataclass(frozen=True)
class TextMessage:
    id: str
    sender: str
    timestamp: int
    body: str


class Rejected(Exception):
    def __init__(self, status: int, code: int | None):
        self.status, self.code = status, code


async def send_text(client: httpx.AsyncClient, config: Settings, to: str, body: str) -> str:
    url = f"https://graph.facebook.com/{config.version}/{config.phone_id}/messages"
    response = await client.post(
        url,
        headers={"Authorization": f"Bearer {config.token}"},
        json={
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": body},
        },
    )
    if not response.is_success:
        try:
            code = response.json()["error"]["code"]
        except (KeyError, ValueError, TypeError):
            code = None
        raise Rejected(response.status_code, code if isinstance(code, int) else None)
    mid = response.json()["messages"][0]["id"]
    if not isinstance(mid, str) or not mid:
        raise ValueError("Missing WhatsApp message ID")
    return mid
