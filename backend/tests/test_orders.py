import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from app.azure import Unavailable, run_metered
from app.domain import Plan, RuleError
from app.orders import cart, operate, orders
from app.storage import conversation, history, migrate, one, uid
from app.tools import apply_turn


def plan(intent="checkout", changes=(), **fields):
    return Plan.model_validate(
        {
            "intent": intent,
            "products": [],
            "mode": None,
            "branch": None,
            "address": None,
            "zone": None,
            "payment": None,
            "changes": [{"product": p, "operation": op, "quantity": n} for p, op, n in changes],
            **fields,
        }
    )


PIZZAS = [("hawaiana", "add", 1), ("vienesa", "add", 1)]
DELIVERY = dict(mode="delivery", zone="Surco", address="Calle Demo 123", payment="efectivo")


class OrdersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.connect()
        self.cid = conversation(self.db, "+51000000001")
        self.db.commit()

    def connect(self):
        self.db = sqlite3.connect(Path(self.tmp.name) / "test.db")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        migrate(self.db)

    def turn(self, proposal=None, text="mensaje de prueba", event=None, revision=None):
        with self.db:
            return apply_turn(self.db, self.cid, event or uid(), text, revision, proposal)

    def confirm(self):
        return self.turn(text="¡Confirmo!", revision=cart(self.db, self.cid)["revision"])

    def test_informal_group_and_offer(self):
        self.turn(
            plan("recommend", guests=4, appetite="hungry", products=["hawaiana", "vienesa", "polly"])
        )
        reply = history(self.db, self.cid)[-1]["body"]
        self.assertIn("16 en total", reply)
        self.assertIn("57.80", reply)
        self.turn(plan("clarify"), "Ya dame 1 de cada una")
        self.assertEqual(cart(self.db, self.cid)["total"], 5780)
        self.assertIn("ajo", history(self.db, self.cid)[-1]["body"])
        self.turn(plan("clarify"), "Agrégale pe")
        self.assertEqual(cart(self.db, self.cid)["total"], 6770)
        self.turn(plan(changes=[(p, "set", 1) for p in ("hawaiana", "vienesa", "ajo")], mode="recojo"))
        self.assertEqual(cart(self.db, self.cid)["total"], 6770)
        self.turn(plan(branch="olimpo", payment="efectivo"))
        self.assertIn("Confirmo", history(self.db, self.cid)[-1]["body"])
        self.assertFalse(orders(self.db))
        self.confirm()
        self.assertEqual(orders(self.db)[0]["total"], 6770)

    def test_one_yes_only_accepts_visible_suggestion(self):
        self.turn(plan("recommend", guests=4, products=["hawaiana", "vienesa"]))
        self.turn(plan("clarify"), "Sí")
        self.assertEqual(cart(self.db, self.cid)["total"], 5780)
        self.turn(
            plan(offer_response="decline", changes=[("inca", "add", 1)]), "Sin ajo, mejor una Inca"
        )
        self.assertEqual(cart(self.db, self.cid)["total"], 6580)
        self.assertFalse(orders(self.db))

    def test_abbreviated_flavour(self):
        self.turn(plan("recommend", guests=2, appetite="light", products=["hawaiana", "vienesa"]))
        self.turn(plan("clarify"), "sí")
        self.assertFalse(cart(self.db, self.cid)["items"])
        self.turn(plan("clarify"), "la hawa")
        self.assertEqual(cart(self.db, self.cid)["items"][0]["id"], "hawaiana")
        self.turn(plan(changes=[("hawaiana", "set", 1), ("ajo", "set", 1)]))
        self.assertEqual(cart(self.db, self.cid)["total"], 3880)

    def test_expired_offer_does_not_add_products(self):
        self.turn(plan(changes=PIZZAS))
        self.db.execute("UPDATE dialogue SET updated=0")
        self.turn(plan("clarify", offer_response="accept"), "sí")
        self.assertEqual(cart(self.db, self.cid)["total"], 5780)

    def test_budget_limits_upsell(self):
        self.turn(plan("recommend", guests=4, appetite="hungry", budget_soles=30))
        self.turn(plan("clarify"), "dale")
        self.assertEqual(cart(self.db, self.cid)["total"], 2890)
        self.assertNotIn("ajo", history(self.db, self.cid)[-1]["body"])

    def test_delivery(self):
        self.turn(plan("recommend", products=["vienesa", "hawaiana"]))
        self.assertIn("8 tajadas", history(self.db, self.cid)[-1]["body"])
        self.turn(plan(changes=PIZZAS))
        self.turn(plan(changes=[("ajo", "add", 1)], **DELIVERY))
        self.assertIn("72.70", history(self.db, self.cid)[-1]["body"])
        self.assertEqual(orders(self.db), [])
        self.confirm()
        (o,) = orders(self.db)
        self.assertEqual(
            (o["branch"], o["subtotal"], o["fee"], o["total"]), ("aviacion", 6770, 500, 7270)
        )
        self.assertEqual(o["status"], "CONFIRMED")
        self.assertTrue(o["customer_confirmed_at"])
        self.assertIsNone(o["accepted_at"])
        with self.assertRaises(RuleError):
            operate(self.db, o["id"], "READY")
        for target in ["PREPARING", "READY", "OUT_FOR_DELIVERY", "DELIVERED"]:
            operate(self.db, o["id"], target)
        self.assertTrue(orders(self.db)[0]["accepted_at"])
        self.assertFalse(one(self.db, "SELECT * FROM order_notice"))
        self.assertIn("entregado", history(self.db, self.cid)[-1]["body"])

    def test_pickup(self):
        self.turn(plan(changes=PIZZAS, mode="recojo", branch="olimpo", payment="yape"))
        self.turn(plan(changes=[("vienesa", "remove", 1), ("hawaiana", "set", 2)]))
        self.confirm()
        (o,) = orders(self.db)
        self.assertEqual((o["total"], o["fee"], o["address"]), (5780, 0, None))
        self.assertEqual(o["items"][0]["qty"], 2)
        operate(self.db, o["id"], "PREPARING")
        operate(self.db, o["id"], "READY")
        with self.assertRaises(RuleError):
            operate(self.db, o["id"], "OUT_FOR_DELIVERY")
        operate(self.db, o["id"], "DELIVERED")

    def test_rejection(self):
        self.turn(plan(changes=PIZZAS, **DELIVERY))
        self.confirm()
        (o,) = orders(self.db)
        with self.assertRaises(RuleError):
            operate(self.db, o["id"], "CANCELLED")
        operate(self.db, o["id"], "CANCELLED", "Prueba sin stock")
        self.assertIn("sin stock", history(self.db, self.cid)[-1]["body"])
        self.assertIsNone(orders(self.db)[0]["accepted_at"])

    def test_stale_summary(self):
        self.turn(plan(changes=PIZZAS, **DELIVERY))
        old = cart(self.db, self.cid)["revision"]
        self.turn(plan(changes=[("vienesa", "set", 2)]))
        self.turn(text="confirmo", revision=old)
        self.assertFalse(orders(self.db))
        self.confirm()
        self.assertEqual(orders(self.db)[0]["total"], 9170)

    def test_ambiguous(self):
        self.turn(plan(changes=PIZZAS, **DELIVERY))
        self.turn(plan("clarify"), "No confirmo todavía")
        self.confirm()
        self.assertFalse(orders(self.db))

    def test_incomplete(self):
        self.turn(plan(changes=PIZZAS, mode="delivery", zone="Ate"))
        self.confirm()
        self.assertFalse(orders(self.db))

    def test_invalid_batch_atomic(self):
        for change in [("unicornio", "add", 1), ("ajo", "add", -2), ("ajo", "add", 21)]:
            self.assertEqual(self.turn(plan(changes=PIZZAS + [change])), "invalid")
            self.assertFalse(cart(self.db, self.cid)["items"])

    def test_duplicate_and_restart(self):
        key = uid()
        self.turn(plan(changes=PIZZAS, **DELIVERY), event=key)
        self.db.close()
        self.connect()
        self.assertEqual(self.turn(plan(changes=PIZZAS), event=key), "duplicate")
        self.confirm()
        self.confirm()
        self.assertEqual(len(orders(self.db)), 1)
        self.assertEqual(orders(self.db)[0]["total"], 6280)

    def test_zone_change(self):
        self.turn(plan(changes=PIZZAS, **DELIVERY))
        self.turn(plan(zone="Miraflores"))
        self.confirm()
        self.assertFalse(orders(self.db))
        self.turn(plan(zone="Santa Anita"))
        self.assertEqual(cart(self.db, self.cid)["fee"], 700)
        self.assertIsNone(cart(self.db, self.cid)["address"])

    def test_snapshot_change(self):
        self.turn(plan(changes=PIZZAS, **DELIVERY))
        self.db.execute("UPDATE branch_product SET cents=1 WHERE product_id='hawaiana'")
        self.confirm()
        self.assertFalse(orders(self.db))
        self.assertEqual(cart(self.db, self.cid)["status"], "DRAFT")

    def test_handoff(self):
        self.turn(plan(changes=PIZZAS, **DELIVERY))
        self.confirm()
        self.turn(plan(changes=[("ajo", "add", 1)]))
        self.assertEqual(orders(self.db)[0]["total"], 6280)
        self.assertTrue(one(self.db, "SELECT paused FROM conversation WHERE id=?", self.cid)["paused"])

    def test_isolation(self):
        self.turn(plan(changes=PIZZAS, **DELIVERY))
        other = conversation(self.db, "+51000000002")
        self.assertFalse(history(self.db, other))
        self.assertFalse(cart(self.db, other)["items"])

    def test_reject_price_injection(self):
        with self.assertRaises(ValidationError):
            plan(total=0)
        with self.assertRaises(ValidationError):
            plan(intent="confirm")

    def test_failed_call(self):
        def fail(ctx):
            raise TimeoutError()

        with self.assertRaises(Unavailable):
            run_metered(self.db, self.cid, {}, fail)
        self.assertEqual(one(self.db, "SELECT outcome FROM agent_run")["outcome"], "TimeoutError")
        self.assertFalse(orders(self.db))

    def test_spending(self):
        with patch.dict(os.environ, {"DEMO_BUDGET_USD": "0.00001"}):
            with self.assertRaises(Unavailable):
                run_metered(self.db, self.cid, {}, lambda _: self.fail())
        self.assertFalse(one(self.db, "SELECT * FROM agent_run"))

    def test_demo_history(self):
        from app.seed import seed

        seed(self.db)
        self.assertEqual([o["status"] for o in orders(self.db)], ["DELIVERED", "DELIVERED"])
        with self.assertRaises(SystemExit):
            seed(self.db)

    def test_tool_failure_rollback(self):
        self.db.execute("""CREATE TRIGGER broken BEFORE INSERT ON order_item
                        BEGIN SELECT RAISE(ABORT, 'fail'); END;""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.turn(plan(changes=PIZZAS, **DELIVERY))
        self.assertFalse(history(self.db, self.cid))
        self.assertFalse(cart(self.db, self.cid)["items"])
        self.assertFalse(one(self.db, "SELECT * FROM orders"))

    def test_cost(self):
        with patch.dict(os.environ, {"INPUT_USD_PER_MILLION": "1", "OUTPUT_USD_PER_MILLION": "5"}):
            run_metered(self.db, self.cid, {}, lambda _: (plan("recommend"), 100, 30))
        self.assertEqual(one(self.db, "SELECT cost_usd FROM agent_run")["cost_usd"], "0.00025")

    def test_sensitive_data(self):
        from app.domain import validate_customer_text

        validate_customer_text("Quiero pagar con tarjeta al recibir")
        with self.assertRaises(RuleError):
            validate_customer_text("CVV 000")
        with self.assertRaises(RuleError):
            validate_customer_text("0000 0000 0000 0000")

    def test_removed_listing(self):
        self.turn(plan(changes=PIZZAS, **DELIVERY))
        self.db.execute("DELETE FROM branch_product WHERE product_id='vienesa'")
        self.confirm()
        self.assertFalse(orders(self.db))
        self.turn(plan(changes=[("vienesa", "remove", 1)]))
        self.confirm()
        self.assertEqual(orders(self.db)[0]["total"], 3390)
