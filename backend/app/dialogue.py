"""Short-lived, per-conversation references to options the customer actually saw."""

import re
import time
from math import ceil

from pydantic import BaseModel, Field

from .domain import Change, Plan, money, plain
from .storage import one


class Dialogue(BaseModel):
    guests: int | None = None
    appetite: str | None = None
    budget_soles: int | None = None
    choices: list[str] = Field(default_factory=list)
    suggested: dict[str, int] = Field(default_factory=dict)
    offer: str | None = None
    offered: bool = False
    greeted: bool = False

    @classmethod
    def load(cls, db, cid):
        row = one(
            db,
            "SELECT state FROM dialogue WHERE conversation_id=? AND updated>?",
            cid,
            int(time.time()) - 1800,
        )
        return cls.model_validate_json(row["state"]) if row else cls()

    def save(self, db, cid):
        db.execute(
            "INSERT OR REPLACE INTO dialogue VALUES(?,?,?)",
            (cid, self.model_dump_json(), int(time.time())),
        )

    def interpret(self, plan: Plan, text: str) -> Plan:
        if plan.intent in {"human", "status", "details", "promotions", "coverage", "branches"}:
            return plan
        phrase = plain(text).strip("¡!., ")
        chosen = []
        yes = re.fullmatch(
            r"(?:si|dale|ya|ok|de acuerdo|ponle|agregale|anadele|sumale)(?: pe| pues| ps)?", phrase
        )
        if self.offer:
            if re.fullmatch(r"no( gracias)?|sin eso", phrase):
                return plan.model_copy(update={"intent": "checkout", "changes": []})
            if plan.offer_response == "decline":
                remaining = [
                    c for c in plan.changes if c.product != self.offer or c.operation == "remove"
                ]
                return plan.model_copy(update={"intent": "checkout", "changes": remaining})
            if yes or (plan.offer_response == "accept" and not plan.changes):
                chosen = [self.offer]
        elif yes and self.suggested:
            changes = [
                Change(product=key, operation="add", quantity=qty) for key, qty in self.suggested.items()
            ]
            return plan.model_copy(update={"intent": "checkout", "changes": changes})
        elif yes and self.choices:
            return plan.model_copy(update={"intent": "clarify", "changes": []})
        if self.choices:
            if re.fullmatch(r"(?:ya )?(?:dame |quiero )?(?:1|una?|uno) de cada(?: una?| uno)?", phrase):
                chosen = self.choices
            elif len(self.choices) == 2 and re.fullmatch(
                r"(?:ya )?(?:dame )?(?:las dos|ambas|las 2)", phrase
            ):
                chosen = self.choices
            else:
                short = re.sub(r"^(?:la|una|un) ", "", phrase)
                matches = [key for key in self.choices if len(short) >= 4 and key.startswith(short)]
                if len(matches) == 1:
                    chosen = matches
        if chosen:
            changes = [Change(product=key, operation="add", quantity=1) for key in chosen]
            return plan.model_copy(update={"intent": "checkout", "changes": changes})
        return plan

    def recommend(self, products: list[dict], plan: Plan) -> str:
        if plan.guests and 1 <= plan.guests <= 50:
            self.guests = plan.guests
        if plan.appetite:
            self.appetite = plan.appetite
        if plan.budget_soles is not None and plan.budget_soles >= 0:
            self.budget_soles = plan.budget_soles
        pizzas = {p["id"]: p for p in products if p["category"] == "Pizzas"}
        if not pizzas:
            return "Hoy no tengo familiares disponibles. ¿Te muestro las pastas?"
        ordered = [pizzas[k] for k in dict.fromkeys(plan.products) if k in pizzas]
        if not ordered:
            ordered = list(pizzas.values())
        limit = self.budget_soles * 100 if self.budget_soles is not None else None
        if limit is not None:
            ordered = [p for p in ordered if p["cents"] <= limit]
            if not ordered:
                return "Con ese presupuesto no tengo una familiar entre esas opciones. ¿Vemos otra categoría?"
        choices = ordered[:2]
        self.choices = [p["id"] for p in choices]
        intro = "" if self.greeted else "¡Hola! 🍕 "
        self.greeted = True
        names = " y ".join(p["name"] for p in choices)
        price = (
            f"{names} a S/ {money(choices[0]['cents'])} cada una"
            if len(choices) == 2 and choices[0]["cents"] == choices[1]["cents"]
            else " o ".join(f"{p['name']} a S/ {money(p['cents'])}" for p in choices)
        )
        if not self.guests:
            return f"{intro}Te recomiendo {price}. Son familiares de 32 cm y 8 tajadas.\n¿Cuántos van a compartir?"
        portions = {"light": 2, "hungry": 4}.get(self.appetite, 3)
        count = ceil(self.guests * portions / 8)
        total = sum(choices[i % len(choices)]["cents"] for i in range(count))
        if limit is not None and total > limit:
            affordable = min(choices, key=lambda p: p["cents"])
            count = min(count, limit // affordable["cents"])
            self.choices = [affordable["id"]]
            self.suggested = {affordable["id"]: count}
            return (
                f"{intro}Con S/ {self.budget_soles} te alcanza para {count} × {affordable['name']} "
                f"({8 * count} tajadas) por S/ {money(count * affordable['cents'])} sin envío. ¿Te va?"
            )
        group = f"Para {self.guests}" if self.guests > 1 else "Para ti"
        if count == 1:
            reason = "Como comen poquito, " if self.appetite == "light" and self.guests > 1 else ""
            return (
                f"{intro}{reason}{group.lower() if reason else group} sugeriría una familiar de 8 tajadas.\n"
                f"Hay {price}. ¿Cuál te provoca?"
            )
        reason = "con esa hambre, " if self.appetite == "hungry" else ""
        split = f", {8 * count // self.guests} por persona" if 8 * count % self.guests == 0 else ""
        question = (
            "¿Va una de cada sabor?" if count == 2 and len(choices) == 2 else "¿Qué sabores prefieren?"
        )
        if count == 2 and len(choices) == 2:
            self.suggested = dict.fromkeys(self.choices, 1)
        return (
            f"{intro}{group}, {reason}les sugiero {count} familiares de 8 tajadas. "
            f"Son {8 * count} en total{split}.\n{price}. "
            f"En total S/ {money(total)} sin envío.\n{question}"
        )
