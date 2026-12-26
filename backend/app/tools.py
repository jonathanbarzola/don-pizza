from .dialogue import Dialogue
from .domain import Plan, RuleError, money, plain, quantities
from .orders import cart, catalog, confirm, invalidate, last_order, missing, prepare
from .storage import message, one, rows

STATES = {
    "CONFIRMED": "pendiente de aceptación",
    "PREPARING": "en preparación",
    "READY": "listo",
    "OUT_FOR_DELIVERY": "en camino",
    "DELIVERED": "entregado",
    "CANCELLED": "cancelado",
}


def duplicate(db, cid, event):
    return bool(one(db, "SELECT seq FROM message WHERE conversation_id=? AND external_id=?", cid, event))


def is_confirmation(text: str) -> bool:
    return plain(text).strip(" .¡!✅") in {
        "confirmo",
        "confirmo mi pedido",
        "si, confirmo",
        "confirmar pedido",
    }


def resolve(value: str, available: list[dict]) -> dict:
    for option in available:
        if plain(value) in {plain(option["id"]), plain(option.get("name", option["id"]))}:
            return option
    return {}


def update_cart(db, cid: str, plan: Plan) -> str:
    data = cart(db, cid)
    mode, branch, zone, address, payment = (
        data[k] for k in ("mode", "branch", "zone", "address", "payment")
    )
    if plan.mode and plan.mode != mode:
        mode, branch, zone, address = plan.mode, None, None, None
    if plan.branch and plan.mode == "delivery":
        raise RuleError("Para delivery, dime el distrito y asignaré la sede según la cobertura.")
    if plan.zone or plan.address:
        if mode == "recojo":
            raise RuleError("¿Quieres cambiar de recojo a delivery?")
        mode = "delivery"
    if plan.zone:
        match = resolve(plan.zone, rows(db, "SELECT * FROM delivery_zone"))
        if not match:
            invalidate(db, cid)
            db.execute(
                "UPDATE cart SET mode='delivery',branch=NULL,zone=NULL,address=NULL WHERE id=?", (cid,)
            )
            return "La zona está fuera de nuestra cobertura de prueba. ¿Prefieres recojo en Aviación o Los Quechuas?"
        if zone != match["id"]:
            address = None
        zone, branch = match["id"], match["branch_id"]
    if plan.branch and mode != "delivery":
        match = resolve(plan.branch, rows(db, "SELECT * FROM branch"))
        if not match:
            raise RuleError("¿Qué sede prefieres, Aviación o Los Quechuas?")
        mode, branch = "recojo", match["id"]
    if plan.address:
        address = " ".join(plan.address.split())
        if not 5 <= len(address) <= 180 or not any(c.isdigit() for c in address):
            raise RuleError("Indícame calle y número de prueba para el delivery.")
    available = {p["id"] for p in catalog(db, branch or "olimpo")}
    items = quantities({i["id"]: i["qty"] for i in data["items"]}, plan.changes, available)
    if items.keys() - available:
        raise RuleError("Un producto no está disponible en esa sede. Revisa el carrito.")
    invalidate(db, cid)
    db.execute(
        "UPDATE cart SET mode=?,branch=?,zone=?,address=?,payment=? WHERE id=?",
        (mode, branch, zone, address, plan.payment or payment, cid),
    )
    db.execute("DELETE FROM cart_item WHERE cart_id=?", (cid,))
    db.executemany("INSERT INTO cart_item VALUES(?,?,?)", [(cid, k, q) for k, q in items.items()])
    return ""


def execute(db, cid: str, plan: Plan, dialogue: Dialogue) -> str:
    intent = plan.intent
    offer = dialogue.offer
    dialogue.offer = None
    dialogue.suggested = {}
    if intent != "clarify":
        dialogue.choices = []
    data = cart(db, cid)
    last = last_order(db, cid)
    active = last and last["status"] not in {"DELIVERED", "CANCELLED"}
    if intent == "human" or (active and (plan.changes or intent in {"checkout", "cart"})):
        db.execute("UPDATE conversation SET paused=1 WHERE id=?", (cid,))
        return "Dejé tu consulta para el operador de prueba. La atención automática está en pausa."
    if intent == "status":
        if not last:
            return "Aún no tienes pedidos confirmados."
        return f"Pedido #{last['id'][:6].upper()} · {STATES[last['status']]}."
    if intent == "clarify":
        if offer:
            product = one(db, "SELECT name FROM product WHERE id=?", offer)
            dialogue.offer = offer
            return f"¿Te refieres a agregar {product['name']} al pedido?"
        return "¿Qué producto te gustaría y cuántos te pongo?"
    if intent == "unknown":
        return "No encuentro esa opción en la carta de prueba. ¿Te muestro las disponibles?"
    if intent == "promotions":
        return "No tengo promociones verificadas. ¿Te muestro la carta?"
    if intent == "branches":
        return "\n".join(f"{b['address']} · {b['phone']}" for b in rows(db, "SELECT * FROM branch"))
    if (
        intent == "coverage"
        and not plan.changes
        and not plan.address
        and not (plan.zone and data["items"] and data["mode"] == "delivery")
    ):
        zones = rows(db, "SELECT z.*,b.name FROM delivery_zone z JOIN branch b ON z.branch_id=b.id")
        if plan.zone:
            match = resolve(plan.zone, zones)
            if not match:
                return "No cubrimos ese distrito en la demo. ¿Prefieres recojo?"
            zones = [match]
        return "Delivery de prueba\n" + "\n".join(
            f"{z['id']} · S/ {money(z['fee'])} desde {z['name']}" for z in zones
        )
    products = catalog(db, data["branch"] or "olimpo")
    if intent in {"menu", "details", "recommend"} and not plan.changes:
        selected = [p for p in products if p["id"] in plan.products]
        if intent == "details":
            if not selected:
                return "¿Qué producto te interesa?"
            return "\n".join(
                f"{p['name']} · S/ {money(p['cents'])}\n{p['detail']}" for p in selected[:3]
            )
        intro = "¡Hola! 🍕 Nuestra carta de prueba"
        if intent == "recommend":
            return dialogue.recommend(products, plan)
        return "\n".join(
            [
                intro,
                *[f"{p['name']} · S/ {money(p['cents'])}" for p in selected or products],
                "¿Cuál te provoca?",
            ]
        )
    if plan.changes or plan.mode or plan.zone or plan.address or plan.payment or plan.branch:
        if active:
            raise RuleError("Ya hay un pedido activo. Pide ayuda al operador para cambiarlo.")
        if reply := update_cart(db, cid, plan):
            return reply
        data = cart(db, cid)
    if question := missing(data):
        if not data["items"]:
            return question
        summary = ", ".join(f"{i['qty']} × {i['name']}" for i in data["items"])
        if plan.changes and not data["mode"] and not dialogue.offered:
            keys = {i["id"] for i in data["items"]}
            addon = next((p for p in products if p["id"] == "ajo"), None)
            pizza = any(p["category"] == "Pizzas" and p["id"] in keys for p in products)
            if addon and pizza and not keys.intersection({"ajo", "especial"}):
                if (
                    dialogue.budget_soles is None
                    or data["total"] + addon["cents"] <= dialogue.budget_soles * 100
                ):
                    dialogue.offer = addon["id"]
                    dialogue.offered = True
                    question = f"¿Le sumamos un pan al ajo clásico por S/ {money(addon['cents'])}?"
        if plan.changes:
            return f"{summary}. Van S/ {money(data['total'])}.\n{question}"
        if plan.mode == "recojo" and not data["branch"]:
            return "Perfecto, recojo. ¿En Aviación o en Los Quechuas?"
        return question
    return prepare(db, cid)


def apply_turn(db, cid: str, event: str, text: str, revision: int | None, plan: Plan | None):
    if duplicate(db, cid, event):
        return "duplicate"
    if one(db, "SELECT paused FROM conversation WHERE id=?", cid)["paused"]:
        raise RuleError("La conversación está pausada.")
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    message(db, cid, "customer", text, event)
    if not is_confirmation(text) and cart(db, cid)["status"] == "PENDING_CONFIRMATION":
        invalidate(db, cid)
    db.execute("SAVEPOINT actions")
    try:
        if is_confirmation(text):
            reply = confirm(db, cid, revision)
            if cart(db, cid)["status"] != "PENDING_CONFIRMATION":
                db.execute("DELETE FROM dialogue WHERE conversation_id=?", (cid,))
            action = "confirm"
        elif plan:
            dialogue = Dialogue.load(db, cid)
            plan = dialogue.interpret(plan, text)
            reply = execute(db, cid, plan, dialogue)
            dialogue.greeted = True
            dialogue.save(db, cid)
            action = plan.intent
        else:
            raise RuleError("No entendí el pedido. ¿Me das más detalles?")
    except RuleError as error:
        db.execute("ROLLBACK TO actions")
        reply = str(error)
        action = "invalid"
    db.execute("RELEASE actions")
    message(db, cid, "assistant", reply, "reply:" + event)
    return action
