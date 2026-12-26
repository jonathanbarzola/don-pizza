import json
import logging
from time import monotonic
from typing import NotRequired, TypedDict

from langgraph.graph import END, START, StateGraph

from .azure import infer, run_metered
from .dialogue import Dialogue
from .domain import Plan, RuleError
from .orders import cart, catalog, last_order
from .storage import connection, one, rows
from .tools import apply_turn, duplicate, is_confirmation

logger = logging.getLogger("uvicorn.error")


class State(TypedDict):
    cid: str
    event: str
    text: str
    revision: int | None
    plan: dict | None
    action: str
    recent: NotRequired[list[dict]]
    order_id: NotRequired[str | None]


def recent(db, cid: str):
    return rows(
        db,
        """SELECT seq,role,body FROM message WHERE conversation_id=?
                       ORDER BY seq DESC LIMIT 8""",
        cid,
    )[::-1]


def build_graph(engine, saver, provider=infer):
    def interpret(state: State):
        cid = state["cid"]
        with connection(engine) as db:
            if duplicate(db, cid, state["event"]) or is_confirmation(state["text"]):
                return {"plan": None}
            if one(db, "SELECT paused FROM conversation WHERE id=?", cid)["paused"]:
                raise RuleError("La conversación está pausada.")
            data = cart(db, cid)
            messages = state.get("recent", [])
            latest = one(db, "SELECT MAX(seq) AS seq FROM message WHERE conversation_id=?", cid)
            if not messages or messages[-1]["seq"] != latest["seq"]:
                messages = recent(db, cid)
            # A quoted bot reply is context, never a fresh shopping instruction.
            text = state["text"]
            for prior in reversed(messages):
                if prior["role"] == "assistant" and text.startswith(prior["body"]):
                    text = text[len(prior["body"]) :].strip()
                    break
            context = {
                "dialogue": Dialogue.load(db, cid).model_dump(),
                "catalog": catalog(db, data["branch"] or "olimpo"),
                "branches": rows(db, "SELECT id,name,address FROM branch"),
                "cart": data,
                "last_status": last_order(db, cid).get("status"),
                "history": messages,
                "message": text,
            }
            plan = run_metered(db, cid, context, provider)
            return {"plan": plan.model_dump()}

    def apply(state: State):
        with connection(engine) as db:
            plan = Plan.model_validate(state["plan"]) if state["plan"] else None
            cid = state["cid"]
            action = apply_turn(db, cid, state["event"], state["text"], state["revision"], plan)
            return {
                "action": action,
                "recent": recent(db, cid),
                "order_id": last_order(db, cid).get("id"),
            }

    graph = StateGraph(State)
    graph.add_node("interpret", interpret)
    graph.add_node("tools", apply)
    graph.add_edge(START, "interpret")
    graph.add_edge("interpret", "tools")
    graph.add_edge("tools", END)
    return graph.compile(checkpointer=saver)


def invoke(graph, cid: str, event: str, text: str, revision: int | None):
    start = monotonic()
    action = "error"
    order_id = None
    try:
        state = graph.invoke(
            {"cid": cid, "event": event, "text": text, "revision": revision, "plan": None, "action": ""},
            {"configurable": {"thread_id": cid}, "recursion_limit": 5},
        )
        action = state["action"]
        order_id = state.get("order_id")
    finally:
        logger.info(
            json.dumps(
                {
                    "conversation": cid,
                    "event": event,
                    "tool": action,
                    "order": order_id,
                    "latency_ms": round((monotonic() - start) * 1000),
                }
            )
        )
