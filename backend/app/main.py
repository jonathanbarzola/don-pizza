import os
from contextlib import asynccontextmanager
from decimal import Decimal
from threading import Lock
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import Field

from .agent import invoke
from .azure import Unavailable, configured, infer
from .domain import RuleError, Strict, money, validate_customer_text
from .orders import cart, catalog, operate, orders
from .runtime import agent_runtime
from .storage import ROOT, connection, conversation, history, one, rows

load_dotenv(ROOT.parent / ".env")


class Incoming(Strict):
    phone: str = Field(pattern=r"^\+5100000000[123]$")
    event_id: str = Field(pattern="^[a-f0-9-]{32,36}$")
    text: str = Field(min_length=1, max_length=800, pattern=r"\S")
    revision: int | None = Field(default=None, ge=0)


class Update(Strict):
    status: Literal["PREPARING", "READY", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"]
    reason: str = Field(default="", max_length=150)


def present(record: dict) -> dict:
    result = dict(record)
    for key in ("total", "subtotal", "fee"):
        if key in result:
            result[key] = money(result[key])
    if "cents" in result:
        if "qty" in result:
            result["line_total"] = money(result["cents"] * result["qty"])
        result["price"] = money(result.pop("cents"))
    if "items" in result:
        result["items"] = [present(i) for i in result["items"]]
    return result


def create_app(database_url=None, provider=infer):
    lock = Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if os.getenv("MESSAGING_PROVIDER", "simulator") != "simulator":
            raise RuntimeError("El simulador no admite envíos externos.")
        with agent_runtime(database_url, provider) as (engine, graph):
            app.state.engine = engine
            app.state.graph = graph
            yield

    api = FastAPI(title="Don Pizza · Simulador", lifespan=lifespan, docs_url=None, redoc_url=None)
    ready = lambda: provider is not infer or configured()

    @api.middleware("http")
    async def local_only(request: Request, call_next):
        if request.headers.get("origin") not in {None, "http://localhost:3000", "http://127.0.0.1:3000"}:
            return JSONResponse({"detail": "Origen no permitido."}, status_code=403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @api.exception_handler(RuleError)
    async def invalid(request, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @api.exception_handler(Unavailable)
    async def unavailable(request, error):
        return JSONResponse({"detail": str(error)}, status_code=503)

    @api.get("/api/v1/health")
    def health():
        return {"demo": True, "azure_configured": ready()}

    @api.get("/api/v1/catalog")
    def menu(branch: Literal["olimpo", "aviacion"] = "olimpo"):
        with connection(api.state.engine) as db:
            return [present(i) for i in catalog(db, branch)]

    @api.get("/api/v1/workspace")
    def workspace(selected: str = "1"):
        return snapshot(selected)

    @api.get("/api/v1/simulator/{customer}")
    def simulator_snapshot(customer: Literal["1", "2", "3"]):
        return snapshot(customer)

    def snapshot(customer: str):
        with connection(api.state.engine) as db:
            if customer in {"1", "2", "3"}:
                cid = conversation(db, "+5100000000" + customer)
            else:
                cid = customer
                if not one(db, "SELECT id FROM conversation WHERE channel='whatsapp' AND id=?", cid):
                    raise HTTPException(404, "Conversación desconocida.")
            if not db.in_transaction:
                db.execute("BEGIN")
            usage = rows(db, "SELECT input_tokens,output_tokens,cost_usd FROM agent_run")
            contacts = rows(
                db,
                """SELECT CASE WHEN v.channel='whatsapp' THEN v.id
                                  ELSE substr(c.phone,-1) END AS selection, v.id, c.name, v.channel,
                                  v.paused, m.created, substr(m.body,1,85) AS preview
                               FROM customer c LEFT JOIN conversation v ON c.id=v.customer_id
                               LEFT JOIN message m ON m.seq=(SELECT MAX(seq) FROM message
                                                          WHERE conversation_id=v.id)
                               WHERE c.business_id='don' ORDER BY m.seq DESC, c.rowid""",
            )
            return {
                "contacts": contacts,
                "messages": history(db, cid),
                "cart": present(cart(db, cid)),
                "paused": bool(one(db, "SELECT paused FROM conversation WHERE id=?", cid)["paused"]),
                "orders": [present(o) for o in orders(db)],
                "configured": ready(),
                "usage": {
                    "tokens": sum(r["input_tokens"] + r["output_tokens"] for r in usage),
                    "usd": format(sum((Decimal(r["cost_usd"]) for r in usage), Decimal(0)), ".5f"),
                },
            }

    @api.post("/api/v1/simulator/messages")
    def send(body: Incoming):
        validate_customer_text(body.text)
        if not ready():
            raise Unavailable("Configura Azure OpenAI en .env y reinicia la API.")
        with lock:
            with connection(api.state.engine) as db:
                cid = conversation(db, body.phone)
            invoke(api.state.graph, cid, body.event_id, body.text.strip(), body.revision)
        return {"ok": True}

    @api.post("/api/v1/simulator/{customer}/resume")
    def resume(customer: Literal["1", "2", "3"]):
        with lock, connection(api.state.engine) as db:
            cid = conversation(db, "+5100000000" + customer)
            db.execute("UPDATE conversation SET paused=0 WHERE id=?", (cid,))
        return {"ok": True}

    @api.post("/api/v1/conversations/{cid}/resume")
    def resume_agent(cid: str):
        with lock, connection(api.state.engine) as db:
            if not db.execute("UPDATE conversation SET paused=0 WHERE id=?", (cid,)).rowcount:
                raise HTTPException(404, "Conversación desconocida.")
        return {"ok": True}

    @api.get("/api/v1/orders")
    def listing():
        with connection(api.state.engine) as db:
            return [present(o) for o in orders(db)]

    @api.get("/api/v1/orders/{oid}")
    def detail(oid: str):
        with connection(api.state.engine) as db:
            for order in orders(db):
                if order["id"] == oid:
                    return present(order)
        raise HTTPException(404, "Pedido desconocido.")

    @api.patch("/api/v1/orders/{oid}/status")
    def change(oid: str, body: Update):
        with lock, connection(api.state.engine) as db:
            db.execute("BEGIN IMMEDIATE")
            operate(db, oid, body.status, body.reason)
        return {"ok": True}

    return api


app = create_app()
