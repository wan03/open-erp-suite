# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser tours: acceptance test 41 of specs/payroll_payment_batch.md and the
screens of cancellation, held amounts, files made again and rejected payments."""

from freezegun import freeze_time

from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import MODULE, D, PayrollPaymentCommon


@tagged("post_install", "-at_install")
class TestTours(PayrollPaymentCommon, HttpCase):
    freeze_tick = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_february()
        cls._setup_march()

    def _order_url(self, order):
        return f"/odoo/action-{MODULE}.action_payroll_payment_order/{order.id}"

    def _march_order(self):
        return self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))[
            "order"
        ]

    def test_41_journey(self):
        """Test 41 (R11, R29, R33, R39): pay the March run by bank, approve it
        after reviewing test 15's changed account, generate it and mark it
        uploaded, each as the fixtures' roles do."""
        with freeze_time("2026-03-20 14:00:00"):
            account = self.env["res.partner.bank"].create(
                {
                    "acc_number": "001234500099",
                    "partner_id": self.ana.work_contact_id.id,
                    "bank_id": self.bank_uno.id,
                }
            )
            self.ana.bank_account_ids = [Command.set(account.ids)]
        with freeze_time("2026-03-21 14:00:00"):
            account.with_user(self.manager).allow_out_payment = True
        self.start_tour(
            f"/odoo/action-payroll.hr_payslip_run_action/{self.run_mar.id}",
            "payroll_payment_batch_pay_tour",
            login=self.manager.login,
        )
        order = self.env["account.payment.order"].search(
            [("payroll_order", "=", True), ("state", "=", "open")], limit=1
        )
        self.assertEqual(order.payroll_confirm_uid, self.manager)
        self.assertEqual(len(order.payment_line_ids), 5)
        self.start_tour(
            f"/odoo/action-{MODULE}.action_payroll_payment_order",
            "payroll_payment_batch_approve_tour",
            login=self.approver.login,
        )
        self.assertEqual(order.payroll_approval_state, "approved")
        self.assertEqual(order.payroll_approve_uid, self.approver)
        self.start_tour(
            self._order_url(order),
            "payroll_payment_batch_generate_tour",
            login=self.manager.login,
        )
        self.assertEqual(order.state, "generated")
        self.start_tour(
            self._order_url(order),
            "payroll_payment_batch_upload_tour",
            login=self.treasurer.login,
        )
        self.assertEqual(order.state, "uploaded")
        self.assertEqual(self.slip_101._net_pay_item().amount_residual, 0.0)

    def test_23_cancel_and_release(self):
        """R23, R24: cancel a generated order with "No lo sé", then release
        Ana's held amount with a reason."""
        order = self._march_order()
        self._confirm(order)
        self._approve(order)
        self._generate(order)
        self.start_tour(
            self._order_url(order),
            "payroll_payment_batch_cancel_tour",
            login=self.manager.login,
        )
        self.assertEqual(order.state, "cancel")
        self.assertEqual(order.payroll_cancel_answer, "unknown")
        self.assertEqual(order.payroll_cancel_note, "Sin confirmación del banco")
        released = order.payroll_hold_ids.filtered(
            lambda hold: hold.state == "released"
        )
        self.assertEqual(released.payslip_id, self.slip_101)
        self.assertEqual(
            released.reason, "El banco confirma que el lote no se ejecutó, ref. 7781"
        )

    def test_25_generate_again(self):
        """R25: generating again shows the earlier file and its answer."""
        order = self._march_order()
        self._confirm(order)
        self._approve(order)
        self._generate(order)
        order.with_user(self.manager)._payroll_cancel("not_sent", "")
        order.with_user(self.manager).cancel2draft()
        self._confirm(order)
        self._approve(order)
        self.start_tour(
            self._order_url(order),
            "payroll_payment_batch_regenerate_tour",
            login=self.manager.login,
        )
        self.assertEqual(order.state, "generated")
        self.assertEqual(order.payroll_file_ids.mapped("sequence"), [1, 2])

    def test_26_reject(self):
        """R26: the officer marks Ana's payment rejected by the bank."""
        order = self._march_order()
        self._process(order)
        self.start_tour(
            self._order_url(order),
            "payroll_payment_batch_reject_tour",
            login=self.officer.login,
        )
        payment = order.payment_ids.filtered(
            lambda pay: pay.partner_id == self.ana.work_contact_id
        )
        self.assertTrue(payment.payroll_rejected)
        self.assertEqual(payment.payroll_reject_reason, "Cuenta cerrada")
        self.assertEqual(payment.state, "canceled")
