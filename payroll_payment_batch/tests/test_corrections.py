# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 7-9 and 12-14 of specs/payroll_payment_batch.md (step 2:
corrections, cancellation answers, held amounts, file records, rejected
payments), and attempts to pay a salary twice through them (R19, R25)."""

import hashlib

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import D, PayrollPaymentCommon


@tagged("post_install", "-at_install")
class TestCorrections(PayrollPaymentCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_february()
        cls._setup_march()

    def _march_order(self, user=None):
        return self._pay_by_bank(
            user or self.manager, run=self.run_mar, date=D(2026, 3, 31)
        )["order"]

    def _refund_and_correct(self, inputs):
        """SLIP/101 is refunded (refund SLIP/104) and the corrected payslip
        SLIP/105 for March is confirmed. OCA's payroll_account posts their
        journal entries with the user's rights, which the payroll manager of
        the fixtures does not have, so the administrator of the test does it
        (see the PR's questions)."""
        self.slip_101.refund_sheet()
        refund = self.slip_101.refunded_id
        refund.number = "SLIP/104"
        corrected = self._payslip(
            self.ana, D(2026, 3, 1), D(2026, 3, 31), "SLIP/105", inputs=inputs
        )
        corrected.action_payslip_done()
        return refund, corrected

    def residual(self, slip):
        return slip._net_pay_item().amount_residual

    # Test 7

    def test_07_correction_after_payment(self):
        """Test 7 (R20, R13): after Ana was paid 60,000.00, a correction with a
        bonus of 2,500.00 pays only the difference, as an adjustment."""
        order = self._march_order()
        self._process(order)
        refund, corrected = self._refund_and_correct({"BONO": 2500.0})
        result = self._pay_by_bank(self.manager, slips=corrected, date=D(2026, 3, 31))
        self.assertEqual(
            self.lines_table(result["order"]),
            [("Ana Ficticia Pérez", "001234500011", 2500.0)],
        )
        self.assertEqual(
            result["order"].sudo().payment_line_ids.communication,
            "Ajuste nómina 2026-03",
        )
        self._process(result["order"])
        for slip in (self.slip_101, refund, corrected):
            self.assertEqual(self.residual(slip), 0.0)
        payments = (
            (order | result["order"])
            .sudo()
            .payment_ids.filtered(
                lambda pay: pay.partner_id == self.ana.work_contact_id
            )
        )
        self.assertEqual(sum(payments.mapped("amount")), 62500.0)

    # Test 8

    def test_08_correction_owed(self):
        """Test 8 (R20): a correction that lowers the net pay leaves money the
        employee owes: nothing is paid, P-S8 names it, and it is not recovered."""
        self._process(self._march_order())
        refund, corrected = self._refund_and_correct({"DESC": 2000.0})
        with self.assertRaises(UserError) as error:
            self._pay_by_bank(self.manager, slips=corrected, date=D(2026, 3, 31))
        self.assertIn(
            "SLIP/105 (Ana Ficticia Pérez): debe 2,000.00 por la corrección de "
            "SLIP/101",
            str(error.exception),
        )
        self.assertEqual(self.residual(corrected), 0.0)
        self.assertEqual(self.residual(refund), 2000.0)
        self.assertEqual(refund.with_user(self.manager).net_pay_owed, 2000.0)
        self.assertEqual(corrected.with_user(self.manager).net_pay_owed, 2000.0)

    # Test 9

    def test_09_correction_before_payment(self):
        """Test 9 (R20, R13): SLIP/101 was never ordered; its refund offsets it,
        and the corrected payslip is paid in full as ordinary pay."""
        refund, corrected = self._refund_and_correct({"BONO": 2500.0})
        result = self._pay_by_bank(
            self.manager, slips=self.run_mar.slip_ids | corrected, date=D(2026, 3, 31)
        )
        self.assertEqual(self.residual(self.slip_101), 0.0)
        self.assertEqual(self.residual(refund), 0.0)
        ana_lines = (
            result["order"]
            .sudo()
            .payment_line_ids.filtered(
                lambda line: line.partner_id == self.ana.work_contact_id
            )
        )
        self.assertEqual(ana_lines.payroll_payslip_id, corrected)
        self.assertEqual(ana_lines.partner_bank_id.acc_number, "001234500011")
        self.assertEqual(ana_lines.amount_currency, 62500.0)
        self.assertEqual(ana_lines.communication, "Nómina 2026-03")
        self.assertEqual(self.skipped(result), {"SLIP/101": "P-S2"})
        self.assertTrue(self.slip_101.paid)

    def test_08_owed_not_recovered(self):
        """R20 step 3: what Ana owes is not taken from anyone's pay. With only
        Ana paid before her correction, Pagar por banco on the run and SLIP/105
        pays Bruno and Darío in full and nothing to Ana, whose refund still
        shows 2,000.00."""
        self._process(
            self._pay_by_bank(self.manager, slips=self.slip_101, date=D(2026, 3, 31))[
                "order"
            ]
        )
        refund, corrected = self._refund_and_correct({"DESC": 2000.0})
        result = self._pay_by_bank(
            self.manager, slips=self.run_mar.slip_ids | corrected, date=D(2026, 3, 31)
        )
        self.assertEqual(
            sorted(self.lines_table(result["order"])),
            [
                ("Bruno Inventado Gómez", "0712300022", 250000.0),
                ("Bruno Inventado Gómez", "0712300099", 50000.0),
                ("Darío Muestra Peña", "2345670033", 28000.0),
                ("Darío Muestra Peña", "9600123445", 12000.0),
            ],
        )
        self.assertEqual(self.skipped(result), {"SLIP/101": "P-S2", "SLIP/105": "P-S8"})
        self.assertEqual(self.residual(refund), 2000.0)
        self.assertEqual(self.residual(corrected), 0.0)

    # Test 12

    def _generated_order(self):
        order = self._march_order()
        self._confirm(order)
        self._approve(order)
        self._generate(order)
        return order

    def test_12a_not_sent(self):
        """Test 12 (a) (R23): the officer cancels a generated order with "No se
        envió": cancelled, and Pagar por banco adds all three payslips again."""
        order = self._generated_order()
        order.with_user(self.officer)._payroll_cancel("not_sent", "")
        self.assertEqual(order.state, "cancel")
        self.assertEqual(order.payroll_cancel_answer, "not_sent")
        self.assertEqual(order.payroll_cancel_uid, self.officer)
        self.assertTrue(order.payroll_cancel_date)
        result = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))
        self.assertFalse(result["skipped"])
        self.assertEqual(len(result["order"].payment_line_ids), 5)

    def test_12b_held(self):
        """Test 12 (b) (R23, R24): "No lo sé" holds each line's amount; the
        officer cannot release; the manager releases Ana's and confirms Bruno's
        two held amounts paid."""
        order = self._generated_order()
        order.with_user(self.officer)._payroll_cancel(
            "unknown", "Sin confirmación del banco"
        )
        self.assertEqual(order.payroll_cancel_note, "Sin confirmación del banco")
        holds = self.env["payroll.payment.hold"].search([("order_id", "=", order.id)])
        self.assertEqual(
            sorted(
                (hold.payslip_id.number, hold.partner_bank_id.acc_number, hold.amount)
                for hold in holds
            ),
            [
                ("SLIP/101", "001234500011", 60000.0),
                ("SLIP/102", "0712300022", 250000.0),
                ("SLIP/102", "0712300099", 50000.0),
                ("SLIP/103", "2345670033", 28000.0),
                ("SLIP/103", "9600123445", 12000.0),
            ],
        )
        self.assertEqual(set(holds.mapped("state")), {"held"})
        self.assertEqual(self.slip_101.with_user(self.manager).net_pay_held, 60000.0)
        with self.assertRaises(UserError) as error:
            self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))
        message = str(error.exception)
        self.assertIn(
            f"SLIP/101 (Ana Ficticia Pérez): 60,000.00 está retenido por la orden "
            f"{order.name}: el archivo pudo llegar al banco.",
            message,
        )
        self.assertIn("SLIP/102 (Bruno Inventado Gómez): 300,000.00", message)
        ana_hold = holds.filtered(lambda hold: hold.payslip_id == self.slip_101)
        with self.assertRaises(AccessError):
            ana_hold.with_user(self.officer).action_release(
                "El banco confirma que el lote no se ejecutó (ref. 7781)"
            )
        ana_hold.with_user(self.manager).action_release(
            "El banco confirma que el lote no se ejecutó (ref. 7781)"
        )
        self.assertEqual(ana_hold.state, "released")
        self.assertEqual(ana_hold.resolve_uid, self.manager)
        self.assertTrue(ana_hold.resolve_date)
        self.assertEqual(
            ana_hold.reason, "El banco confirma que el lote no se ejecutó (ref. 7781)"
        )
        result = self._pay_by_bank(
            self.manager, slips=self.slip_101, date=D(2026, 3, 31)
        )
        self.assertEqual(
            self.lines_table(result["order"]),
            [("Ana Ficticia Pérez", "001234500011", 60000.0)],
        )
        bruno_holds = holds.filtered(lambda hold: hold.payslip_id == self.slip_102)
        bruno_holds.with_user(self.manager).action_confirm_paid(
            "Débito visto en el estado de cuenta"
        )
        payments = bruno_holds.payment_id
        self.assertEqual(len(payments), 2)
        self.assertEqual(
            sorted(
                (pay.amount, pay.date, pay.journal_id, pay.partner_bank_id.acc_number)
                for pay in payments
            ),
            [
                (50000.0, D(2026, 3, 31), self.bank_journal, "0712300099"),
                (250000.0, D(2026, 3, 31), self.bank_journal, "0712300022"),
            ],
        )
        self.assertTrue(all(pay.state in ("in_process", "paid") for pay in payments))
        self.assertEqual(self.residual(self.slip_102), 0.0)
        self.assertTrue(self.slip_102.paid)
        for hold in bruno_holds:
            self.assertEqual(hold.state, "paid")
            self.assertEqual(hold.resolve_uid, self.manager)
            self.assertEqual(hold.reason, "Débito visto en el estado de cuenta")
        # A resolved hold cannot be resolved again.
        with self.assertRaises(UserError):
            ana_hold.with_user(self.manager).action_confirm_paid("Otra vez")

    def test_12b_reason_required(self):
        """R24: each resolution needs a reason."""
        order = self._generated_order()
        order.with_user(self.officer)._payroll_cancel("sent", "")
        hold = self.env["payroll.payment.hold"].search(
            [("order_id", "=", order.id)], limit=1
        )
        with self.assertRaises(UserError):
            hold.with_user(self.manager).action_release("")

    def test_12c_uploaded(self):
        """Test 12 (c) (R23, P-E9, P-E10): the officer cannot cancel an uploaded
        order; the manager must answer the question."""
        order = self._march_order()
        self._process(order)
        with self.assertRaises(UserError) as error:
            order.with_user(self.officer)._payroll_cancel("unknown", "")
        self.assertIn("Solo un gerente de nómina", str(error.exception))
        with self.assertRaises(UserError) as error:
            order.with_user(self.manager).action_cancel()
        self.assertIn("Indique qué pasó con el archivo", str(error.exception))
        order.with_user(self.manager)._payroll_cancel("sent", "")
        self.assertEqual(order.state, "cancel")
        # The bank may have paid: everything stays held, nothing is available.
        self.assertEqual(self.residual(self.slip_101), -60000.0)
        with self.assertRaises(UserError):
            self._march_order()

    def test_12_cancel_wizard(self):
        """R23: the button opens the question for a generated order; without an
        answer nothing is cancelled."""
        order = self._generated_order()
        action = order.with_user(self.officer).action_payroll_cancel()
        self.assertEqual(action["res_model"], "payroll.order.cancel")
        wizard = (
            self.env["payroll.order.cancel"]
            .with_user(self.officer)
            .with_context(**action["context"])
            .create({})
        )
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertEqual(order.state, "generated")
        wizard.write({"answer": "not_sent", "note": "Revisado en el portal"})
        wizard.action_confirm()
        self.assertEqual(order.state, "cancel")
        self.assertEqual(order.payroll_cancel_note, "Revisado en el portal")
        # Draft and confirmed orders are cancelled without the question.
        order2 = self._march_order()
        self.assertFalse(order2.with_user(self.officer).action_payroll_cancel())
        self.assertEqual(order2.state, "cancel")

    # Test 13

    def test_13_file_records(self):
        """Test 13 (R25): generating, cancelling with "No se envió", back to
        draft and generating again keeps two file records; the second
        generation shows the first record."""
        order = self._generated_order()
        order.with_user(self.manager)._payroll_cancel("not_sent", "")
        order.with_user(self.manager).cancel2draft()
        self._confirm(order)
        self._approve(order)
        action = order.with_user(self.manager).action_payroll_generate()
        self.assertEqual(action["res_model"], "payroll.order.generate")
        wizard = (
            self.env["payroll.order.generate"]
            .with_user(self.manager)
            .with_context(**action["context"])
            .create({})
        )
        first = order.payroll_file_ids
        self.assertEqual(wizard.file_ids, first)
        self.assertEqual(first.sequence, 1)
        self.assertEqual(first.cancel_answer, "not_sent")
        wizard.action_confirm()
        self.assertEqual(order.state, "generated")
        records = order.payroll_file_ids.sorted("sequence")
        self.assertEqual(records.mapped("sequence"), [1, 2])
        empty = hashlib.sha256(b"").hexdigest()
        for record in records:
            self.assertEqual(record.sha256, empty)
            self.assertEqual(record.payment_count, 5)
            self.assertEqual(record.total, 400000.0)
            self.assertEqual(record.user_id, self.manager)
            self.assertTrue(record.date)
        self.assertEqual(records[0].cancel_answer, "not_sent")
        self.assertFalse(records[1].cancel_answer)

    def test_13_first_generation_has_no_dialog(self):
        """R25: the first generation goes straight to the file."""
        order = self._march_order()
        self._confirm(order)
        self._approve(order)
        order.with_user(self.manager).action_payroll_generate()
        self.assertEqual(order.state, "generated")
        self.assertEqual(len(order.payroll_file_ids), 1)

    def test_13_again_after_held(self):
        """R19, R25: an order cancelled with "No lo sé" cannot go back to live
        with its lines while their amounts are held: the same salaries would be
        in two files the bank might both execute."""
        order = self._generated_order()
        order.with_user(self.manager)._payroll_cancel("unknown", "")
        with self.assertRaisesRegex(UserError, "ya está comprometido"):
            order.with_user(self.manager).cancel2draft()
        self.assertEqual(order.state, "cancel")

    # Test 14

    def test_14_rejected(self):
        """Test 14 (R26, R12 step 2): the officer marks Ana's payment rejected;
        it is cancelled, her residual returns, the chatter names the rejection
        without the amount, and the next order pays her again."""
        order = self._march_order()
        self._process(order)
        payment = order.sudo().payment_ids.filtered(
            lambda pay: pay.partner_id == self.ana.work_contact_id
        )
        payment.with_user(self.officer).action_payroll_reject("Cuenta cerrada")
        self.assertEqual(payment.state, "canceled")
        self.assertTrue(payment.payroll_rejected)
        self.assertEqual(payment.payroll_reject_reason, "Cuenta cerrada")
        self.assertEqual(payment.payroll_reject_uid, self.officer)
        self.assertEqual(self.residual(self.slip_101), -60000.0)
        self.assertFalse(self.slip_101.paid)
        messages = order.message_ids.filtered(lambda m: "rechaz" in (m.body or ""))
        self.assertTrue(messages)
        self.assertNotIn("60,000", messages[0].body)
        self.assertIn("Cuenta cerrada", messages[0].body)
        result = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))
        self.assertEqual(
            self.lines_table(result["order"]),
            [("Ana Ficticia Pérez", "001234500011", 60000.0)],
        )

    def test_14_reject_only_uploaded(self):
        """R26: only a payment of an uploaded payroll order can be rejected, and
        a reason is required."""
        order = self._march_order()
        self._confirm(order)
        payment = order.sudo().payment_ids[:1]
        with self.assertRaises(UserError):
            payment.with_user(self.manager).action_payroll_reject("Cuenta cerrada")
        self._approve(order)
        self._generate(order)
        self._upload(order)
        with self.assertRaises(UserError):
            payment.with_user(self.manager).action_payroll_reject("")

    # Attempts to pay a salary twice (R19)

    def _ana_total_paid(self):
        payments = self.env["account.payment"].search(
            [
                ("partner_id", "=", self.ana.work_contact_id.id),
                ("state", "in", ("in_process", "paid")),
                ("date", ">=", D(2026, 3, 31)),
            ]
        )
        return sum(payments.mapped("amount"))

    def _held_then_corrected(self):
        """Test 2's order generated, cancelled with "No lo sé"; then SLIP/101 is
        corrected (SLIP/105, bonus 2,500.00) and paid by bank."""
        order = self._generated_order()
        order.with_user(self.manager)._payroll_cancel("unknown", "")
        _refund, corrected = self._refund_and_correct({"BONO": 2500.0})
        result = self._pay_by_bank(self.manager, slips=corrected, date=D(2026, 3, 31))
        self.assertEqual(
            self.lines_table(result["order"]),
            [("Ana Ficticia Pérez", "001234500011", 2500.0)],
        )
        self._process(result["order"])
        return order

    def test_19_corrected_while_held_then_paid(self):
        """R19, R20: the bank had paid the held 60,000.00: Ana receives 62,500.00
        in total."""
        order = self._held_then_corrected()
        hold = order.payroll_hold_ids.filtered(
            lambda hold: hold.payslip_id == self.slip_101
        )
        hold.with_user(self.manager).action_confirm_paid("Visto en el banco")
        self.assertEqual(self._ana_total_paid(), 62500.0)
        with self.assertRaises(UserError):
            self._pay_by_bank(self.manager, slips=self.slip_101, date=D(2026, 3, 31))

    def test_19_corrected_while_held_then_released(self):
        """R19, R20: the bank had not paid: once released, the original's
        60,000.00 is paid; Ana receives 62,500.00 in total."""
        order = self._held_then_corrected()
        hold = order.payroll_hold_ids.filtered(
            lambda hold: hold.payslip_id == self.slip_101
        )
        hold.with_user(self.manager).action_release("El banco no lo ejecutó")
        result = self._pay_by_bank(
            self.manager, slips=self.slip_101, date=D(2026, 3, 31)
        )
        self._process(result["order"])
        self.assertEqual(self._ana_total_paid(), 62500.0)

    def test_19_manual_payment_while_held(self):
        """R19: no payment registered by hand on an amount that is held."""
        order = self._generated_order()
        order.with_user(self.manager)._payroll_cancel("unknown", "")
        with self.assertRaisesRegex(UserError, "ya está comprometido"):
            self._register(self.slip_101, 60000.0)

    def test_19_manual_reconcile_while_in_order(self):
        """R19: no manual match of a net-pay item that a live order includes."""
        self._march_order()
        item = self.slip_101._net_pay_item()
        move = self.env["account.move"].create(
            {
                "journal_id": self.journal_nomina.id,
                "date": D(2026, 3, 30),
                "line_ids": [
                    Command.create(
                        {
                            "account_id": item.account_id.id,
                            "partner_id": item.partner_id.id,
                            "debit": 60000.0,
                        }
                    ),
                    Command.create(
                        {"account_id": self.account_transit.id, "credit": 60000.0}
                    ),
                ],
            }
        )
        move.action_post()
        counterpart = move.line_ids.filtered(lambda line: line.debit)
        with self.assertRaisesRegex(UserError, "ya está comprometido"):
            (item | counterpart).reconcile()

    def test_19_rejected_then_cancelled(self):
        """R19, R24, R26: cancelling an uploaded order after a rejection holds
        every line but the rejected one, which is paid again."""
        order = self._march_order()
        self._process(order)
        payment = order.sudo().payment_ids.filtered(
            lambda pay: pay.partner_id == self.ana.work_contact_id
        )
        payment.with_user(self.officer).action_payroll_reject("Cuenta cerrada")
        order.with_user(self.manager)._payroll_cancel("sent", "")
        self.assertEqual(
            sorted(order.payroll_hold_ids.payslip_id.mapped("number")),
            ["SLIP/102", "SLIP/103"],
        )
        result = self._pay_by_bank(self.manager, run=self.run_mar, date=D(2026, 3, 31))
        self.assertEqual(
            self.lines_table(result["order"]),
            [("Ana Ficticia Pérez", "001234500011", 60000.0)],
        )
        self.assertEqual(self.skipped(result), {"SLIP/102": "P-S4", "SLIP/103": "P-S4"})

    def test_19_hold_resolved_once(self):
        """R24: a held amount cannot be both released and confirmed paid."""
        order = self._generated_order()
        order.with_user(self.manager)._payroll_cancel("unknown", "")
        hold = order.payroll_hold_ids[:1]
        hold.with_user(self.manager).action_confirm_paid("Visto en el banco")
        with self.assertRaises(UserError):
            hold.with_user(self.manager).action_release("Error")
        self.assertEqual(len(hold.payment_id), 1)
