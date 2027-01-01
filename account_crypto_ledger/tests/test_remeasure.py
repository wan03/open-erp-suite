# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance tests 12 and 13 of specs/payment_crypto_treasury.md:
period-end remeasurement (W8) and a sale after it (W9)."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import CryptoLedgerCommon

# W8: option -> (entry on 31 Jan, entry on 28 Feb, carrying after)
W8 = {
    ("cost", None): ([], [], 9150.00),
    ("cost_impairment", "no"): (
        [("6201.03", 780.00, 0.0, None), ("1105.90", 0.0, 780.00, None)],
        [],
        8370.00,
    ),
    ("cost_impairment", "yes"): (
        [("6201.03", 780.00, 0.0, None), ("1105.90", 0.0, 780.00, None)],
        [("1105.90", 780.00, 0.0, None), ("4201.02", 0.0, 780.00, None)],
        9150.00,
    ),
    ("revaluation", None): (
        [("6201.03", 780.00, 0.0, None), ("1105.90", 0.0, 780.00, None)],
        [
            ("1105.90", 1302.00, 0.0, None),
            ("4201.02", 0.0, 780.00, None),
            ("3501.01", 0.0, 522.00, None),
        ],
        9672.00,
    ),
    ("fair_value_pl", None): (
        [("6201.03", 780.00, 0.0, None), ("1105.90", 0.0, 780.00, None)],
        [("1105.90", 1302.00, 0.0, None), ("4201.02", 0.0, 1302.00, None)],
        9672.00,
    ),
    ("inventory_nrv", None): (
        [("6201.03", 821.85, 0.0, None), ("1105.90", 0.0, 821.85, None)],
        [("1105.90", 821.85, 0.0, None), ("4201.02", 0.0, 821.85, None)],
        9150.00,
    ),
    ("broker_fv_less_costs", None): (
        [("6201.03", 821.85, 0.0, None), ("1105.90", 0.0, 821.85, None)],
        [("1105.90", 1295.49, 0.0, None), ("4201.02", 0.0, 1295.49, None)],
        9623.64,
    ),
}


@tagged("post_install", "-at_install")
class TestRemeasure(CryptoLedgerCommon):
    def setup_w8(self, option, reversal=None, transfer=None):
        choices = {"measurement": option}
        if option == "cost_impairment":
            choices["impairment_reversal"] = reversal
        if option in ("inventory_nrv", "broker_fv_less_costs"):
            choices["selling_costs_pct"] = "0.50"
        if option == "revaluation":
            choices["surplus_transfer"] = transfer or "no"
        self.make_policy(**choices)
        lot = self.opening(
            self.p_btc_w, "0.00300000", 9150.00, "2027-01-15 14:00:00"
        ).created_lot_ids
        # 23:59:59 in Santo Domingo (UTC-4) is 03:59:59 UTC the next day
        self.price(self.btc, "45000.00", "2027-02-01 03:59:59")
        self.price(self.btc, "52000.00", "2027-03-01 03:59:59")
        return lot

    def remeasure(self, date):
        wizard = self.env["account.crypto.remeasure.wizard"].create(
            {"company_id": self.company.id, "date": date}
        )
        before = self.Movement.search([("kind", "=", "remeasurement")])
        wizard.action_post()
        return self.Movement.search([("kind", "=", "remeasurement")]) - before

    def run_w8(self, option, reversal=None):
        lot = self.setup_w8(option, reversal)
        january, february, carrying = W8[(option, reversal)]
        first = self.remeasure("2027-01-31")
        self.assertEntry(first.move_id, january) if january else self.assertFalse(first)
        if january:
            self.assertEqual(str(first.move_id.date), "2027-01-31")
        second = self.remeasure("2027-02-28")
        if february:
            self.assertEntry(second.move_id, february)
        else:
            self.assertFalse(second)
        self.assertEqual(lot.carrying_amount, carrying)
        self.assertLedgerAgrees()
        return lot

    def test_12_cost(self):
        """Test 12 (R28-R30, W8): P4 cost, no entries."""
        self.run_w8("cost")

    def test_12_cost_impairment_no_reversal(self):
        """Test 12 (R30, W8): cost less impairment, P5 no."""
        self.run_w8("cost_impairment", "no")

    def test_12_cost_impairment_reversal(self):
        """Test 12 (R30, W8): cost less impairment, P5 yes, reversal up to
        cost."""
        self.run_w8("cost_impairment", "yes")

    def test_12_revaluation(self):
        """Test 12 (R30, W8): revaluation; the rise first reverses the loss,
        the rest goes to the surplus."""
        lot = self.run_w8("revaluation")
        self.assertEqual(lot.remaining_surplus, 522.00)

    def test_12_fair_value_pl(self):
        """Test 12 (R30, W8): fair value through profit or loss."""
        self.run_w8("fair_value_pl")

    def test_12_inventory_nrv(self):
        """Test 12 (R30, W8): lower of cost and net realisable value."""
        self.run_w8("inventory_nrv")

    def test_12_broker(self):
        """Test 12 (R30, W8): broker-trader at fair value less costs to
        sell."""
        self.run_w8("broker_fv_less_costs")

    def test_12_missing_price(self):
        """Test 12 (R29): no price on the date blocks the wizard."""
        self.setup_w8("fair_value_pl")
        wizard = self.env["account.crypto.remeasure.wizard"].create(
            {"company_id": self.company.id, "date": "2027-03-31"}
        )
        message = "Falta el precio de cierre de BTC para el 31/03/2027."
        self.assertIn(message, wizard.summary_html)
        with self.assertRaisesRegex(UserError, message):
            wizard.action_post()

    def test_12_typed_price_and_preview(self):
        """R28, R29: the wizard shows quantity, carrying amount, price, fair
        value, target and adjustment; a price typed in it is recorded as a
        manual price at the cut-off."""
        self.make_policy(measurement="fair_value_pl")
        self.opening(self.p_btc_w, "0.00300000", 9150.00, "2027-01-15 14:00:00")
        wizard = self.env["account.crypto.remeasure.wizard"].create(
            {
                "company_id": self.company.id,
                "date": "2027-01-31",
                "price_line_ids": [
                    (0, 0, {"coin_id": self.btc.id, "price_text": "45000.00"})
                ],
            }
        )
        for text in ("0.00300000 BTC", "9,150.00", "8,370.00", "-780.00"):
            self.assertIn(text, wizard.summary_html)
        movement = self.remeasure_with(wizard)
        self.assertEqual(movement.price_id.source, "manual")
        self.assertEqual(str(movement.price_id.time), "2027-02-01 03:59:59")
        self.assertEqual(movement.remeasure_amount, -780.00)

    def remeasure_with(self, wizard):
        action = wizard.action_post()
        return self.Movement.browse(action["res_id"])

    def test_13_sale_after_remeasurement(self):
        """Test 13 (R27, R33, W9): the adjustment is released with the cost;
        the tax gain uses the tax basis."""
        self.run_w8("fair_value_pl")
        sale = self.sale(self.p_btc_w, "0.00300000", "2027-03-05 15:00:00", net=160.00)
        self.assertEntry(
            sale.move_id,
            [
                ("1106.01", 9920.00, 0.0, 160.00),
                ("1105.01", 0.0, 9150.00, None),
                ("1105.90", 0.0, 522.00, None),
                ("4201.01", 0.0, 248.00, None),
            ],
        )
        self.assertEqual(sale.book_gain, 248.00)
        self.assertEqual(sale.tax_gain, 770.00)
        self.assertLedgerAgrees()

    def test_13_sale_after_revaluation_surplus_transfer(self):
        """Test 13 (R31, W9): under revaluation with P7 yes, the sale also
        moves the lot's surplus to retained earnings."""
        self.setup_w8("revaluation", transfer="yes")
        self.remeasure("2027-01-31")
        self.remeasure("2027-02-28")
        sale = self.sale(self.p_btc_w, "0.00300000", "2027-03-05 15:00:00", net=160.00)
        self.assertEntry(
            sale.move_id,
            [
                ("1106.01", 9920.00, 0.0, 160.00),
                ("1105.01", 0.0, 9150.00, None),
                ("1105.90", 0.0, 522.00, None),
                ("4201.01", 0.0, 248.00, None),
                ("3501.01", 522.00, 0.0, None),
                ("3502.01", 0.0, 522.00, None),
            ],
        )
        self.assertLedgerAgrees()
