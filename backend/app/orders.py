from .domain import RuleError, calculate, money, transition
from .storage import message, now, one, rows, uid


def catalog(db, branch: str = "olimpo") -> list[dict]:
    return rows(
        db,
        """SELECT p.id,p.name,p.detail,p.category,b.cents FROM product p
        JOIN branch_product b ON p.id=b.product_id WHERE b.branch_id=? AND b.available=1
        ORDER BY p.rowid""",
        branch,
    )


def cart(db, cid: str) -> dict:
    data = one(db, "SELECT * FROM cart WHERE id=?", cid)
    items = rows(
        db,
        """SELECT p.id,p.name,i.qty,COALESCE(b.cents,0) AS cents,COALESCE(b.available,0) AS available FROM cart_item i
        JOIN product p ON p.id=i.product_id LEFT JOIN branch_product b ON b.product_id=i.product_id
        AND b.branch_id=? WHERE i.cart_id=? ORDER BY i.rowid""",
        data["branch"] or "olimpo",
        cid,
    )
    fee = one(db, "SELECT fee FROM delivery_zone WHERE id=?", data["zone"]).get("fee", 0)
    pending = one(
        db,
        """SELECT id FROM orders WHERE conversation_id=? AND revision=?
                        AND status='PENDING_CONFIRMATION'""",
        cid,
        data["revision"],
    )
    return {
        **data,
        "items": items,
        **calculate(items, fee),
        "status": "PENDING_CONFIRMATION" if pending else "DRAFT",
    }


def last_order(db, cid: str) -> dict:
    return one(
        db,
        """SELECT * FROM orders WHERE conversation_id=? AND customer_confirmed_at IS NOT NULL
                      ORDER BY rowid DESC LIMIT 1""",
        cid,
    )


def orders(db) -> list[dict]:
    result = rows(
        db,
        """SELECT o.*,c.name,v.channel,
        (SELECT state FROM order_notice WHERE order_id=o.id ORDER BY seq DESC LIMIT 1) AS notice,
        CASE WHEN v.channel='whatsapp' THEN '••••' || substr(c.phone,-4) ELSE c.phone END AS phone
        FROM orders o
        JOIN conversation v ON v.id=o.conversation_id JOIN customer c ON c.id=v.customer_id
        WHERE o.customer_confirmed_at IS NOT NULL ORDER BY o.rowid DESC""",
    )
    for order in result:
        order["items"] = rows(db, "SELECT * FROM order_item WHERE order_id=?", order["id"])
    return result


def audit(db, oid, status, actor, reason=""):
    db.execute(
        """INSERT INTO order_history(order_id,status,actor,reason,created)
                  VALUES(?,?,?,?,?)""",
        (oid, status, actor, reason, now()),
    )


def invalidate(db, cid: str):
    old = one(db, "SELECT id FROM orders WHERE conversation_id=? AND status='PENDING_CONFIRMATION'", cid)
    if old:
        db.execute("UPDATE orders SET status='DRAFT' WHERE id=?", (old["id"],))
        audit(db, old["id"], "DRAFT", "system", "Resumen reemplazado")
    db.execute("UPDATE cart SET revision=revision+1 WHERE id=?", (cid,))


def missing(data: dict) -> str:
    if not data["items"]:
        return "¿Qué te gustaría pedir?"
    if any(not i["available"] for i in data["items"]):
        return "Un producto dejó de estar disponible. Retíralo para continuar."
    if not data["mode"]:
        return "¿Prefieres delivery o recojo?"
    if data["mode"] == "delivery":
        if not data["zone"]:
            return "¿En qué distrito estás?"
        if not data["address"]:
            return "¿Cuál es tu dirección de entrega? Usa una dirección ficticia."
    if not data["branch"]:
        return "¿Recoges en Aviación o Los Quechuas?"
    if not data["payment"]:
        return "¿Cómo prefieres pagar en la demo? Efectivo, Yape o tarjeta al recibir."
    return ""


def prepare(db, cid: str) -> str:
    data = cart(db, cid)
    if question := missing(data):
        raise RuleError(question)
    oid = uid()
    if data["status"] == "DRAFT":
        db.execute(
            """INSERT INTO orders VALUES(?,?,?,'PENDING_CONFIRMATION',?,?,?,?,?,?,?,?,NULL,NULL)""",
            (
                oid,
                cid,
                data["revision"],
                data["branch"],
                data["mode"],
                data["address"],
                data["payment"],
                data["subtotal"],
                data["fee"],
                data["total"],
                now(),
            ),
        )
        db.executemany(
            "INSERT INTO order_item VALUES(?,?,?,?,?)",
            [(oid, i["id"], i["name"], i["qty"], i["cents"]) for i in data["items"]],
        )
        audit(db, oid, "PENDING_CONFIRMATION", "system")
    branch = one(db, "SELECT name FROM branch WHERE id=?", data["branch"])["name"]
    where = f"Delivery a {data['address']}, {data['zone']}" if data["zone"] else "Recojo"
    lines = [f"{i['qty']} × {i['name']} · S/ {money(i['qty'] * i['cents'])}" for i in data["items"]]
    return "\n".join(
        [
            "Tu pedido de prueba",
            *lines,
            f"{where} · Sede {branch}",
            f"Pago: {data['payment']} · Subtotal S/ {money(data['subtotal'])}",
            f"Envío S/ {money(data['fee'])} · Total S/ {money(data['total'])}",
            "¿Todo bien? Responde «Confirmo» para registrarlo.",
        ]
    )


def confirm(db, cid: str, revision: int | None) -> str:
    data = cart(db, cid)
    if revision != data["revision"] or data["status"] != "PENDING_CONFIRMATION":
        return "Necesito un resumen vigente. Pídeme revisar el carrito antes de confirmar."
    order = one(db, "SELECT * FROM orders WHERE conversation_id=? AND revision=?", cid, revision)
    snapshot = rows(
        db,
        "SELECT product_id AS id,qty,cents FROM order_item WHERE order_id=? ORDER BY product_id",
        order["id"],
    )
    current = sorted(
        ({k: item[k] for k in ("id", "qty", "cents")} for item in data["items"]),
        key=lambda item: item["id"],
    )
    if missing(data) or snapshot != current or order["fee"] != data["fee"]:
        invalidate(db, cid)
        return "Cambió el precio o la disponibilidad. Revisa el carrito nuevamente."
    db.execute(
        "UPDATE orders SET status='CONFIRMED',customer_confirmed_at=? WHERE id=?", (now(), order["id"])
    )
    audit(db, order["id"], "CONFIRMED", "customer")
    db.execute("DELETE FROM cart_item WHERE cart_id=?", (cid,))
    db.execute(
        """UPDATE cart SET revision=revision+1,mode=NULL,branch=NULL,zone=NULL,
                  address=NULL,payment=NULL WHERE id=?""",
        (cid,),
    )
    return f"¡Pedido #{order['id'][:6].upper()} recibido! Esperamos la aceptación del local."


def operate(db, oid: str, target: str, reason: str = ""):
    order = one(db, "SELECT * FROM orders WHERE id=?", oid)
    if not order:
        raise RuleError("Pedido desconocido.")
    text = transition(order, target, reason)
    db.execute(
        """UPDATE orders SET status=?,accepted_at=COALESCE(accepted_at,?) WHERE id=?""",
        (target, now() if target == "PREPARING" else None, oid),
    )
    audit(db, oid, target, "operator", reason)
    seq = message(db, order["conversation_id"], "operator", text)
    db.execute(
        """INSERT INTO order_notice(seq, order_id, expires, phone_id)
                  SELECT ?, ?, last_inbound+86400, phone_id FROM whatsapp_contact
                  WHERE conversation_id=? AND last_inbound+86400>unixepoch()""",
        (seq, oid, order["conversation_id"]),
    )
