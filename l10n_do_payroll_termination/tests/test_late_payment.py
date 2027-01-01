# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R76 (late payment, acceptance test E2), R70 (the record paid), R77 (the
payees' net pay) and R81 (the settlement document, test E16) of
specs/l10n_do_payroll_statutory_pay.md."""

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .settlement import DoSettlementCase

T = D(2026, 9, 30)
NET = 507530.72


@tagged("post_install", "-at_install")
class TestLatePayment(DoSettlementCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.company.id)], limit=1
        )
        cls.payable = cls._account("21010600")

    def net_lines(self, slip):
        return slip.move_id.line_ids.filtered(
            lambda line: line.account_id == self.payable
        )

    def pay(self, slip, day, amount=None, partner=None):
        """The bank payment of the net pay on ``day``, reconciled with it."""
        lines = self.net_lines(slip)
        amount = amount if amount is not None else sum(lines.mapped("credit"))
        partner = partner or slip.employee_id.work_contact_id
        payment = self.env["account.move"].create(
            {
                "journal_id": self.bank.id,
                "date": day,
                "line_ids": [
                    Command.create(
                        {
                            "account_id": self.payable.id,
                            "partner_id": partner.id,
                            "debit": amount,
                            "name": "Pago de prueba",
                        }
                    ),
                    Command.create(
                        {
                            "account_id": self.bank.default_account_id.id,
                            "credit": amount,
                            "name": "Pago de prueba",
                        }
                    ),
                ],
            }
        )
        payment.action_post()
        (
            lines | payment.line_ids.filtered(lambda x: x.account_id == self.payable)
        ).reconcile()
        return payment

    def settlement(self, pay_date):
        self.history_for(self.ana, T)
        record = self.record(self.ana, T, "desahucio_empleador")
        record.with_user(self.officer).action_confirm()
        settlement = record.settlement_id
        settlement.l10n_do_pay_date = pay_date
        self.recompute(settlement)
        return self.settle(settlement)

    def test_e2_late_days(self):
        """E2 (R76): planned for 2026-10-08, paid on 2026-10-13: 3 days late
        (deadline 2026-10-10); the complement pays 7,553.50 in October, ISR
        0.00 with either D6 option."""
        settlement = self.settlement(D(2026, 10, 8))
        record = settlement.l10n_do_termination_id
        self.assertAmounts(settlement, {"DO_ATRASO": None, "DO_NETO": NET})
        self.assertEqual(record.pay_deadline, D(2026, 10, 10))
        self.assertEqual(settlement.l10n_do_term_deadline, D(2026, 10, 10))
        self.pay(settlement, D(2026, 10, 13))
        self.assertEqual(record.state, "pagada")
        self.assertEqual(record.date_paid, D(2026, 10, 13))
        self.assertEqual(record.late_days_further, 3)
        record.with_user(self.officer).action_create_late_complement()
        complement = record.late_complement_ids
        self.assertEqual(complement.l10n_do_month, D(2026, 10, 1))
        self.assertEqual(complement.l10n_do_late_days, 3)
        for option in ("anualizar_todo", "marginal"):
            with self.subTest(option=option):
                self.use("D6", option)
                self.assertAmounts(
                    self.recompute(complement),
                    {
                        "DO_SAL": None,
                        "DO_NAV": None,
                        "DO_ATRASO": 7553.50,
                        "DO_ISR": 0.00,
                        "DO_NETO": 7553.50,
                    },
                )
        self.assertEqual(record.late_days_further, 0)
        with self.assertRaises(UserError):
            record.action_create_late_complement()
        # E17: debit 61010700, credit 21010600 with Ana.
        self.settle(complement)
        move = complement.move_id
        debit = move.line_ids.filtered(lambda x: x.account_id.code == "61010700")
        credit = move.line_ids.filtered(lambda x: x.account_id == self.payable)
        self.assertEqual((debit.debit, credit.credit), (7553.50, 7553.50))
        self.assertEqual(credit.partner_id, self.ana.work_contact_id)

    def test_e2_paid_on_the_deadline(self):
        """E2: paid on 2026-10-10: nothing further."""
        settlement = self.settlement(D(2026, 10, 8))
        record = settlement.l10n_do_termination_id
        self.pay(settlement, D(2026, 10, 10))
        self.assertEqual(record.state, "pagada")
        self.assertEqual(record.late_days_further, 0)

    def test_r76_planned_late(self):
        """R76, T-W2: planned after the deadline, the settlement adds the late
        days and warns; paid later still, the record counts from the date
        used."""
        settlement = self.settlement(D(2026, 10, 15))
        record = settlement.l10n_do_termination_id
        self.assertAmounts(settlement, {"DO_ATRASO": 12589.17})
        self.assertTrue(self.messages(settlement, "T-W2"))
        self.pay(settlement, D(2026, 10, 17))
        self.assertEqual(record.late_days_further, 2)

    def test_r76_late_warning_in_spanish(self):
        """R76, Appendix C: T-W2 in Spanish."""
        self.history_for(self.ana, T)
        record = self.record(self.ana, T, "desahucio_empleador")
        record.with_user(self.officer).action_confirm()
        settlement = record.settlement_id.with_context(lang="es_DO")
        settlement.l10n_do_pay_date = D(2026, 10, 15)
        self.recompute(settlement)
        self.assertEqual(
            self.messages(settlement, "T-W2"),
            [
                "La liquidación se paga 5 días después del plazo de diez días "
                "(CT art. 86)."
            ],
        )

    def test_r76_only_notice_and_severance(self):
        """R76: without notice or severance, a late settlement adds nothing."""
        self.history_for(self.ana, T)
        record = self.record(self.ana, T, "mutuo_consentimiento")
        record.with_user(self.officer).action_confirm()
        settlement = record.settlement_id
        settlement.l10n_do_pay_date = D(2026, 10, 20)
        self.assertAmounts(self.recompute(settlement), {"DO_ATRASO": None})
        self.assertFalse(self.messages(settlement, "T-W2"))

    def test_r70_payment_undone(self):
        """R70: a payment taken back returns the record to "settled"."""
        settlement = self.settlement(D(2026, 10, 8))
        record = settlement.l10n_do_termination_id
        payment = self.pay(settlement, D(2026, 10, 13))
        self.assertEqual(record.state, "pagada")
        payment.line_ids.remove_move_reconcile()
        self.assertEqual(record.state, "liquidada")
        self.assertFalse(record.date_paid)
        self.assertEqual(record.late_days_further, 0)
