# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Kraken's final refusals and what the engine does after them (issue
#292, with R55, R60, R64 and R70 of specs/payment_crypto_treasury.md), with
the fake Kraken (R89): a refused key or permission stops the account, a
refused order holds its queue, and nothing is sent again by itself."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import Errors, KrakenCommon


@tagged("post_install", "-at_install")
class TestKrakenRefusals(KrakenCommon):
    def conversions(self, rule=None):
        return self.Conversion.search([("rule_id", "=", self.rule.id)], order="id")

    def private_calls(self):
        return [
            request
            for request in self.fake.requests
            if request["path"].startswith("/0/private/")
            and request["name"] != "GetApiKeyInfo"
        ]

    def test_292_invalid_key_on_add_order(self):
        """#292 point 1, R70: AddOrder answers EAPI:Invalid key: the
        conversion fails, the account goes back to dry run with an activity
        for the administrators and a log row, and later runs send nothing
        to Kraken; a passed check lifts the stop but keeps dry run."""
        self.go_live_kraken()
        self.receipt_kraken()
        self.fake.answers["AddOrder"] = Errors("EAPI:Invalid key")
        self.run_kraken()
        conversion = self.conversions()
        self.assertEqual(conversion.state, "failed")
        self.assertTrue(self.kraken.dry_run)
        self.assertIn("EAPI:Invalid key", self.kraken.key_refused_reason)
        self.assertTrue(
            set(self.kraken.activity_ids.user_id.ids) >= {self.ana.id, self.beto.id}
        )
        self.assertTrue(
            self.Log.search(
                [
                    ("kind", "=", "refusal"),
                    ("res_model", "=", self.kraken._name),
                    ("res_id", "=", self.kraken.id),
                ]
            )
        )
        self.fake.answers.pop("AddOrder")
        sent = len(self.private_calls())
        for minute in (5, 10, 15):
            self.tick(f"2027-01-15 14:{minute:02d}:00")
            self.run_kraken()
        self.assertEqual(len(self.private_calls()), sent, "nothing more to Kraken")
        self.assertEqual(len(self.conversions()), 1)
        with self.assertRaisesRegex(UserError, "rechazó esta clave"):
            self.kraken.with_user(self.ana).dry_run = False
        self.kraken.with_user(self.ana).action_check_access()
        self.assertFalse(self.kraken.key_refused_at)
        self.assertTrue(self.kraken.dry_run)
        self.tick("2027-01-15 14:20:00")
        self.run_kraken()
        validated = self.fake.calls("AddOrder")[-1]["fields"]
        self.assertEqual(validated.get("validate"), "true", "dry run only")
        self.assertEqual(self.conversions()[-1].state, "simulated")

    def test_292_permission_denied_on_fees(self):
        """#292 point 1, R70: a permission Kraken denies before the order
        (TradeVolume, for the quote) stops the account the same way; no
        AddOrder is ever sent."""
        self.go_live_kraken()
        self.receipt_kraken()
        self.fake.answers["TradeVolume"] = Errors("EGeneral:Permission denied")
        self.run_kraken()
        self.assertTrue(self.kraken.dry_run)
        self.assertIn("EGeneral:Permission denied", self.kraken.key_refused_reason)
        self.assertFalse(self.fake.calls("AddOrder"))
        self.tick("2027-01-15 14:05:00")
        self.run_kraken()
        self.assertEqual(len(self.fake.calls("TradeVolume")), 1)
        self.assertFalse(self.fake.calls("AddOrder"))

    def test_292_order_minimum_holds_the_queue(self):
        """#292 point 2, R70: AddOrder answers EOrder:Order minimum not
        met: the account stays live, the same queue is not sent again; a
        new receipt changes the queue and it goes."""
        self.go_live_kraken()
        self.receipt_kraken()
        self.fake.answers["AddOrder"] = Errors("EOrder:Order minimum not met")
        self.run_kraken()
        self.assertEqual(self.conversions().state, "failed")
        self.assertFalse(self.kraken.dry_run)
        self.assertFalse(self.kraken.key_refused_at)
        self.fake.answers.pop("AddOrder")
        for minute in (5, 10, 15):
            self.tick(f"2027-01-15 14:{minute:02d}:00")
            self.run_kraken()
        self.assertEqual(len(self.fake.calls("AddOrder")), 1)
        self.assertIn("no se vuelve a enviar", self.rule.status_message)
        self.receipt_kraken("0.00100000", "2027-01-15 14:16:00")
        self.tick("2027-01-15 14:20:00")
        self.run_kraken()
        calls = self.fake.calls("AddOrder")
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[-1]["fields"]["volume"], "0.00300000")

    def test_292_market_change_lifts_the_hold(self):
        """#292 point 2, R71: after EGeneral:Invalid arguments, a change of
        Kraken's market (here its minimum) lets the same queue go again."""
        self.go_live_kraken()
        self.receipt_kraken()
        self.fake.answers["AddOrder"] = Errors("EGeneral:Invalid arguments")
        self.run_kraken()
        self.fake.answers.pop("AddOrder")
        self.tick("2027-01-15 14:05:00")
        self.run_kraken()
        self.assertEqual(len(self.fake.calls("AddOrder")), 1)
        self.fake.pairs["XXBTZUSD"]["ordermin"] = "0.0001"
        self.tick("2027-01-15 14:10:00")
        self.run_kraken()
        self.assertEqual(len(self.fake.calls("AddOrder")), 2)
        self.assertEqual(self.conversions()[-1].state, "filled")
