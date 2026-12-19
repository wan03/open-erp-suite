# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Settlement of results through OCA commissions (spec section F)."""

from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged

from .common import TargetPlanCommon


@tagged("post_install", "-at_install")
class TestSettlement(TargetPlanCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Settlement = cls.env["commission.settlement"]

    def _confirm_test5(self):
        """Acceptance test 5: Ana has 800,000 in Q1 and 300,000 in Q2."""
        self.invoice_amount(date(2027, 2, 10), 900000, self.user_ana)
        self.invoice_amount(
            date(2027, 3, 5), 100000, self.user_ana, move_type="out_refund"
        )
        self.invoice_amount(date(2027, 4, 2), 300000, self.user_ana)
        self.plan_pq.action_confirm()
        return self.result(self.plan_pq, self.ana, "2027 Q1")

    def _settle_wizard(self, date_to, agents=None):
        wizard = self.env["commission.make.settle"].create(
            {
                "settlement_type": "target",
                "date_to": date_to,
                "agent_ids": [Command.set(agents.ids)] if agents else [],
            }
        )
        return wizard.action_settle()

    def _target_settlements(self):
        return self.Settlement.search([("settlement_type", "=", "target")])

    @freeze_time("2027-04-05")
    def test_14_settle_wizard(self):
        """Test 14 (R26, R27, R28, R32, R33, R34): settle, freeze, cancel."""
        ana_q1 = self._confirm_test5()
        self.assertEqual(ana_q1.state, "to_settle")
        action = self._settle_wizard(date(2027, 4, 5))
        settlement = self._target_settlements()
        self.assertEqual(len(settlement), 1)
        self.assertEqual(action["domain"], [["id", "in", settlement.ids]])
        self.assertEqual(settlement.agent_id, self.ana)
        self.assertEqual(settlement.date_from, date(2027, 1, 1))
        self.assertEqual(settlement.date_to, date(2027, 3, 31))
        self.assertEqual(settlement.company_id, self.company)
        self.assertEqual(settlement.currency_id, self.dop)
        self.assertEqual(settlement.total, 21000.0)
        self.assertFalse(settlement.can_edit)
        line = settlement.line_ids
        self.assertEqual(len(line), 1)
        self.assertEqual(line.date, date(2027, 3, 31))
        self.assertEqual(line.commission_id, self.payout_commission)
        self.assertEqual(line.settled_amount, 21000.0)
        self.assertEqual(line.target_result_id, ana_q1)
        self.assertEqual(ana_q1.state, "settled")
        self.assertTrue(ana_q1.settled)
        luis_q1 = self.result(self.plan_pq, self.luis, "2027 Q1")
        self.assertEqual(luis_q1.state, "nothing_due")
        ana_q2 = self.result(self.plan_pq, self.ana, "2027 Q2")
        self.assertEqual(ana_q2.state, "in_progress")
        # Running again creates nothing
        self.assertFalse(self._settle_wizard(date(2027, 4, 5)))
        self.assertEqual(len(self._target_settlements()), 1)
        # A settled result is frozen
        self.invoice_amount(
            date(2027, 3, 30), 200000, self.user_ana, move_type="out_refund"
        )
        self.plan_pq.action_update_results()
        self.assertEqual(ana_q1.achieved, 800000.0)
        self.assertEqual(ana_q1.payout_amount, 21000.0)
        with self.assertRaisesRegex(UserError, "settled"):
            self.plan_pq.action_draft()
        # Cancelling the settlement frees the result again
        settlement.action_cancel()
        self.assertEqual(ana_q1.state, "to_settle")
        self.assertFalse(ana_q1.settled)
        self.plan_pq.action_update_results()
        self.assertEqual(ana_q1.achieved, 600000.0)
        self.assertEqual(ana_q1.completion, 60.0)
        self.assertAlmostEqual(ana_q1.payout_rate, 40.0, places=4)
        self.assertEqual(ana_q1.payout_amount, 12000.0)
        # Settling again does not reuse the cancelled settlement
        self._settle_wizard(date(2027, 4, 5), agents=self.ana)
        new_settlement = self._target_settlements() - settlement
        self.assertEqual(new_settlement.total, 12000.0)
        self.assertEqual(ana_q1.state, "settled")

    @freeze_time("2027-04-05")
    def test_14_settle_wizard_agents_and_dates(self):
        """R33: only selected agents, only periods that ended before the date."""
        ana_q1 = self._confirm_test5()
        self.assertFalse(self._settle_wizard(date(2027, 3, 31)))
        self.assertFalse(self._settle_wizard(date(2027, 4, 5), agents=self.luis))
        self.assertEqual(ana_q1.state, "to_settle")
        self._settle_wizard(date(2027, 4, 1), agents=self.ana)
        self.assertEqual(ana_q1.state, "settled")

    @freeze_time("2027-04-05")
    def test_14_reuse_settlement(self):
        """R34: an open target settlement with the same keys is reused."""
        ana_q1 = self._confirm_test5()
        existing = self.Settlement.create(
            {
                "agent_id": self.ana.id,
                "date_from": date(2027, 1, 1),
                "date_to": date(2027, 3, 31),
                "company_id": self.company.id,
                "currency_id": self.dop.id,
                "settlement_type": "target",
            }
        )
        self._settle_wizard(date(2027, 4, 5))
        self.assertEqual(self._target_settlements(), existing)
        self.assertEqual(ana_q1.settlement_line_ids.settlement_id, existing)
        self.assertEqual(existing.total, 21000.0)

    @freeze_time("2027-04-05")
    def test_15_vendor_bill(self):
        """Test 15 (R36): OCA's make-invoice wizard bills a target settlement."""
        self._confirm_test5()
        self._settle_wizard(date(2027, 4, 5))
        settlement = self._target_settlements()
        product = self.env["product.product"].create(
            {
                "name": "Comisión por metas",
                "type": "service",
                "supplier_taxes_id": [Command.clear()],
            }
        )
        wizard = self.env["commission.make.invoice"].create(
            {
                "journal_id": self.company_data["default_journal_purchase"].id,
                "product_id": product.id,
                "settlement_ids": [Command.set(settlement.ids)],
            }
        )
        action = wizard.button_create()
        bill = self.env["account.move"].search(action["domain"])
        self.assertEqual(bill.move_type, "in_invoice")
        self.assertEqual(bill.state, "draft")
        self.assertEqual(bill.partner_id, self.ana)
        self.assertEqual(bill.amount_total, 21000.0)
        self.assertEqual(settlement.state, "invoiced")

    @freeze_time("2027-07-02")
    def test_16_settle_button(self):
        """Test 16 (R35): the plan's Settle button settles all its results."""
        self.invoice_amount(date(2027, 2, 10), 800000, self.user_ana)
        self.invoice_amount(date(2027, 5, 10), 600000, self.user_ana)
        self.plan_pq.action_confirm()
        self.assertEqual(
            self.result(self.plan_pq, self.ana, "2027 Q1").state, "to_settle"
        )
        self.assertEqual(
            self.result(self.plan_pq, self.ana, "2027 Q2").state, "to_settle"
        )
        action = self.plan_pq.action_settle()
        settlements = self.Settlement.search(action["domain"]).sorted("date_from")
        self.assertEqual(settlements, self._target_settlements().sorted("date_from"))
        self.assertEqual(
            [(s.agent_id, s.date_from, s.date_to, s.total) for s in settlements],
            [
                (self.ana, date(2027, 1, 1), date(2027, 3, 31), 21000.0),
                (self.ana, date(2027, 4, 1), date(2027, 6, 30), 12000.0),
            ],
        )
        self.assertFalse(
            self.plan_pq.result_ids.filtered(lambda r: r.state == "to_settle")
        )
