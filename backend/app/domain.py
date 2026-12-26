import re
from decimal import Decimal
from typing import Literal
from unicodedata import combining, normalize

from pydantic import BaseModel, ConfigDict


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Change(Strict):
    product: str
    operation: Literal["add", "set", "remove"]
    quantity: int


class Plan(Strict):
    intent: Literal[
        "menu",
        "recommend",
        "details",
        "cart",
        "checkout",
        "coverage",
        "branches",
        "status",
        "human",
        "clarify",
        "unknown",
        "promotions",
    ]
    changes: list[Change]
    products: list[str]
    mode: Literal["delivery", "recojo"] | None
    branch: str | None
    zone: str | None
    address: str | None
    payment: Literal["efectivo", "yape", "tarjeta al recibir"] | None
    guests: int | None = None
    appetite: Literal["light", "regular", "hungry"] | None = None
    budget_soles: int | None = None
    offer_response: Literal["accept", "decline"] | None = None


class RuleError(ValueError):
    pass


def validate_customer_text(text: str) -> None:
    if re.search(r"(?:[0-9][ -]?){13,}|(?:cvv|cvc)\s*[:=]?\s*\d{3,4}", text, re.IGNORECASE):
        raise RuleError("No compartas datos de tarjetas. Solo necesitamos tu preferencia de pago.")


def plain(value: str) -> str:
    return "".join(c for c in normalize("NFD", value.lower()) if not combining(c)).strip()


def money(cents: int) -> str:
    return format(Decimal(cents) / 100, ".2f")


def calculate(items: list[dict], fee: int) -> dict:
    subtotal = sum((Decimal(item["cents"]) * item["qty"] for item in items), Decimal(0))
    return {"subtotal": int(subtotal), "fee": fee, "total": int(subtotal + Decimal(fee))}


def quantities(current: dict[str, int], changes: list[Change], allowed: set[str]) -> dict[str, int]:
    result = current.copy()
    if len(changes) > 12:
        raise RuleError("Vamos por partes. Indícame hasta 12 cambios por mensaje.")
    for change in changes:
        key, qty = change.product, change.quantity
        if key not in allowed and not (change.operation == "remove" and key in result):
            raise RuleError("Ese producto no está disponible. ¿Te muestro la carta?")
        if change.operation == "remove" and key not in result:
            raise RuleError("Ese producto aún no está en tu carrito.")
        if change.operation == "remove":
            del result[key]
        else:
            new = result.get(key, 0) + qty if change.operation == "add" else qty
            if not 1 <= qty <= 20 or new > 20:
                raise RuleError("Indícame una cantidad entre 1 y 20 por producto.")
            result[key] = new
    return result


def transition(order: dict, target: str, reason: str = "") -> str:
    following = {
        "CONFIRMED": {"PREPARING", "CANCELLED"},
        "PREPARING": {"READY"},
        "READY": {"OUT_FOR_DELIVERY" if order["mode"] == "delivery" else "DELIVERED"},
        "OUT_FOR_DELIVERY": {"DELIVERED"},
    }
    if target not in following.get(order["status"], set()):
        raise RuleError("El estado del pedido cambió o la transición no es válida.")
    if target == "CANCELLED" and not reason.strip():
        raise RuleError("Indica el motivo del rechazo.")
    return {
        "PREPARING": "¡Aceptamos tu pedido! Ya está en preparación.",
        "READY": "¡Tu pedido está listo!",
        "OUT_FOR_DELIVERY": "Tu pedido está en camino.",
        "DELIVERED": "¡Pedido entregado! Gracias por elegir Don Pizza.",
        "CANCELLED": f"No pudimos aceptar tu pedido. {reason}",
    }[target]
