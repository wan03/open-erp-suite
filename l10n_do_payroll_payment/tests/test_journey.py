# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""One journey with every payroll payment module installed (issue #342): a
Dominican pay run is confirmed and ordered, approved by another person after a
salary account changed, its Banesco file made and uploaded; the bank refuses one
payment, which is paid again; a payslip is corrected afterwards. At the end each
employee got exactly their net pay, once (R19, R20, R26, R29-R36, R45-R53)."""

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import D, DoPaymentCase


@tagged("post_install", "-at_install")
class TestJourney(DoPaymentCase):
    def _paid_to(self, employee):
        """What the employee received: posted payments to their work contact
        that the bank did not reject."""
        payments = (
            self.env["account.payment"]
            .sudo()
            .search(
                [
                    ("partner_id", "=", employee.work_contact_id.id),
                    ("state", "in", ("in_process", "paid")),
                ]
            )
        )
        return round(sum(payments.mapped("amount")), 2)

    def _net(self, slip):
        return slip.line_ids.filtered(lambda line: line.code == "DO_NETO").total

    def _process(self, order):
        content = self.generate(order)
        self.upload(order)
        return content

    def test_journey(self):
        # February: Ana and Darío are paid to their accounts of the fixtures.
        feb_ana = self._confirmed(self.ana, 2026, 2)
        feb_dario = self._confirmed(self.dario, 2026, 2)
        feb_order = self.pay(feb_ana | feb_dario, date=D(2026, 3, 31))["order"]
        self._process(feb_order)
        self.assertTrue(feb_ana.paid and feb_dario.paid)

        # Ana's HR record gets a new salary account, which the payroll manager
        # trusts.
        with freeze_time("2026-03-20 14:00:00"):
            new_account = self.env["res.partner.bank"].create(
                {
                    "acc_number": "001234500099",
                    "partner_id": self.ana.work_contact_id.id,
                    "bank_id": self.bank_banesco.id,
                    "l10n_do_account_type": "savings",
                }
            )
            self.ana.bank_account_ids = [Command.set(new_account.ids)]
        with freeze_time("2026-03-21 14:00:00"):
            new_account.with_user(self.manager).allow_out_payment = True

        # The March run is confirmed and ordered by the payroll manager.
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Marzo 2026",
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        slips = self.env["hr.payslip"]
        for employee in (self.ana, self.dario):
            slip = self.payslip(employee, 2026, 3)
            slip.payslip_run_id = run
            slips |= slip
        for slip in slips:
            slip.action_payslip_done()
        run.close_payslip_run()
        mar_ana, mar_dario = slips
        wizard = (
            self.env["payroll.pay.bank"]
            .with_user(self.manager)
            .with_context(active_model="hr.payslip.run", active_id=run.id)
            .create({"payment_method_line_id": self.method_line.id})
        )
        self.assertEqual(wizard.date, D(2026, 3, 31))
        self.assertEqual(wizard.description, "Nómina Marzo 2026")
        order = wizard._payroll_pay()["order"]
        self.assertEqual(
            self.lines_table(order),
            [
                ("Ana Ficticia Pérez", "001234500099", 52967.35),
                ("Darío Muestra Peña", "0712300044", 37193.35),
            ],
        )
        self.confirm(order)

        # Another person approves it, after reviewing Ana's changed account.
        with self.assertRaises(UserError):
            order.with_user(self.manager)._payroll_approve(reviewed=True)
        with self.assertRaises(UserError):
            order.with_user(self.approver)._payroll_approve(reviewed=False)
        self.approve(order)
        self.assertEqual(order.payroll_approval_state, "approved")
        self.assertEqual(order.payroll_approve_uid, self.approver)
        changes = order.sudo().payroll_change_ids
        self.assertEqual(
            [(c.employee_name, c.kind, c.account_masked) for c in changes],
            [("Ana Ficticia Pérez", "other", "••••0099")],
        )
        self.assertEqual(order.sudo().payroll_approve_change_count, 1)

        # The file is made, with PN and the new account, and uploaded.
        records = self.records(self._process(order))
        self.assertEqual(records[0][31:33], "PN")
        self.assertEqual(records[1][32:52].strip(), "001234500099")
        self.assertEqual(records[2][77:92].strip(), "99900000045")

        # The bank refuses Darío's payment; he is paid again.
        payment = order.sudo().payment_ids.filtered(
            lambda pay: pay.partner_id == self.dario.work_contact_id
        )
        payment.with_user(self.manager).action_payroll_reject("Cuenta cerrada")
        self.assertFalse(mar_dario.paid)
        again = self.pay(mar_dario)["order"]
        self.assertEqual(
            self.lines_table(again), [("Darío Muestra Peña", "0712300044", 37193.35)]
        )
        self._process(again)
        self.assertTrue(mar_dario.paid)

        # Ana's March payslip is corrected afterwards: a commission of
        # 5,000.00 was missing. The payroll manager reverses it and confirms
        # the corrected payslip; only the difference is paid.
        self.env["l10n_do.payroll.payslip.reverse"].with_user(self.manager).create(
            {"payslip_id": mar_ana.id, "reason": "Faltó la comisión de marzo"}
        ).action_reverse()
        refund = mar_ana.refunded_id
        self.assertTrue(refund.credit_note)
        action = mar_ana.with_user(self.manager).action_l10n_do_create_correction()
        corrected = self.env["hr.payslip"].browse(action["res_id"])
        corrected.input_line_ids.filtered(lambda x: x.code == "DO_COM").amount = 5000.0
        corrected.compute_sheet()
        corrected.action_payslip_done()
        difference = round(self._net(corrected) - self._net(mar_ana), 2)
        self.assertGreater(difference, 0)
        result = self.pay(corrected)
        adjustment = result["order"]
        self.assertEqual(
            self.lines_table(adjustment),
            [("Ana Ficticia Pérez", "001234500099", difference)],
        )
        self.assertEqual(
            adjustment.sudo().payment_line_ids.communication, "Ajuste nómina 2026-03"
        )
        self._process(adjustment)

        # Nothing is left to pay, and nothing can be paid twice.
        for slip in (feb_ana, feb_dario, mar_ana, refund, corrected, mar_dario):
            self.assertEqual(slip._net_pay_item().amount_residual, 0.0, slip.number)
        with self.assertRaises(UserError) as error:
            self.pay(feb_ana | feb_dario | mar_ana | mar_dario | corrected)
        self.assertIn("ya está pagada", str(error.exception))

        # Each employee got exactly their net pay once: February plus the
        # corrected March for Ana, February plus March for Darío.
        self.assertEqual(
            self._paid_to(self.ana), round(self._net(feb_ana) + self._net(corrected), 2)
        )
        self.assertEqual(
            self._paid_to(self.dario),
            round(self._net(feb_dario) + self._net(mar_dario), 2),
        )
        self.assertEqual(
            self._paid_to(self.ana) + self._paid_to(self.dario),
            round(52967.35 + 37193.35 + 52967.35 + difference + 37193.35, 2),
        )
