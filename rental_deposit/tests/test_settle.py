# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import ast
import base64

from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import freeze_time, tagged

from .common import RentalDepositCommon, local


@tagged("post_install", "-at_install")
class TestSettle(RentalDepositCommon):
    def _ra_paid_and_delivered(self):
        order = self._so_a()
        deposit = order.rental_deposit_id
        self._register(deposit)
        self._deliver(order, "2027-03-01 09:00")
        return order, deposit

    def test_t21_refused_before_return(self):
        """T21 (R100): before RA is returned, "Settle deposit" is refused."""
        order, deposit = self._ra_paid_and_delivered()
        with self.assertRaises(UserError) as error:
            deposit.with_user(self.user_mgr).action_settle()
        self.assertEqual(
            str(error.exception),
            f"Some rented items of {order.name} have not been returned yet.",
        )

    def test_t21_settle_under_guarantee(self):
        """T21 (R100 to R102, R105): after the return and a charge invoice of
        1,600.00: the wizard shows held 10,000.00, one document for 1,600.00,
        refund 8,400.00. Settled on 2027-03-05 by bank: an entry in the
        miscellaneous journal Dr 21059000 1,600 / Cr receivable reconciled
        with the invoice (paid); an outbound payment of 8,400 to 21059000;
        all the deposit's lines on 21059000 reconciled, balance 0; the
        deposit settled; statement attached and emailed."""
        order, deposit = self._ra_paid_and_delivered()
        self._return_all(order)
        _charge, invoice = self._charge_invoice(order)
        wizard = self._settle_wizard(deposit)
        self.assertEqual(wizard.amount_held, 10000.0)
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(wizard.line_ids.move_id, invoice)
        self.assertEqual(wizard.line_ids.amount_residual, 1600.0)
        self.assertEqual(wizard.line_ids.amount_apply, 1600.0)
        self.assertEqual(wizard.line_ids.kind, "Charge invoice")
        self.assertEqual(wizard.amount_refund, 8400.0)
        self.assertEqual(wizard.journal_id, self.cash)
        self.assertFalse(wizard.charges_warning)
        self.assertFalse(wizard.provider_refund_available)
        wizard.journal_id = self.bank
        with freeze_time(local("2027-03-05 10:00")):
            wizard.action_confirm()
        # R102.1
        entry = deposit.move_ids.filtered(lambda m: m.rental_deposit_role == "apply")
        self.assertEqual(entry.journal_id, self.misc)
        self.assertEqual(str(entry.date), "2027-03-05")
        self.assertEqual(entry.state, "posted")
        dr = entry.line_ids.filtered(lambda line: line.debit)
        cr = entry.line_ids.filtered(lambda line: line.credit)
        self.assertEqual((dr.account_id, dr.debit), (self.deposit_account, 1600.0))
        self.assertEqual(dr.partner_id, self.customer)
        self.assertEqual(cr.account_id.account_type, "asset_receivable")
        self.assertEqual(cr.credit, 1600.0)
        self.assertTrue(cr.reconciled)
        self.assertIn(invoice.payment_state, ("paid", "in_payment"))
        # R102.2
        refund = deposit.payment_ids.filtered(lambda p: p.payment_type == "outbound")
        self.assertEqual(refund.amount, 8400.0)
        self.assertEqual(refund.journal_id, self.bank)
        self.assertEqual(refund.destination_account_id, self.deposit_account)
        self.assertEqual(refund.partner_id, self.customer)
        # R102.3
        lines = deposit.move_line_ids.filtered(
            lambda line: line.account_id == self.deposit_account
        )
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(lines.mapped("reconciled")))
        self.assertEqual(sum(lines.mapped("balance")), 0.0)
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(deposit.amount_applied, 1600.0)
        self.assertEqual(deposit.amount_refunded, 8400.0)
        self.assertEqual(deposit.amount_held, 0.0)
        # R105
        statement = deposit.settlement_attachment_id
        self.assertTrue(statement)
        content = base64.b64decode(statement.datas).decode()
        self.assertIn(invoice.name, content)
        self.assertIn("Deposit settlement", content)
        message = deposit.message_ids.filtered(lambda m: statement in m.attachment_ids)
        self.assertIn(self.customer, message.partner_ids)
        # The required amount is kept once settled
        self.assertEqual(deposit.amount_required, 10000.0)
        self.assertEqual(
            deposit._rental_deposit_last_return().date().isoformat(), "2027-03-03"
        )

    def test_t21_charge_to_review_blocks(self):
        """T21 (R101): with a charge still to review, settling is refused."""
        order, deposit = self._ra_paid_and_delivered()
        self._return_all(order)
        self.env["rental.charge"].with_user(self.user_mgr)._rental_create_charge(
            self._rental(order), "other", 1, 500.0, "Limpieza"
        )
        with self.assertRaises(UserError) as error:
            self._settle_wizard(deposit)
        self.assertEqual(
            str(error.exception),
            f"Review the pending charges of {order.name} before settling the deposit.",
        )

    def test_r101_uninvoiced_charge_warning(self):
        """R101, Q2: confirmed charges not invoiced are pointed out; there is
        no field to keep money without a document."""
        order, deposit = self._ra_paid_and_delivered()
        self._return_all(order)
        charge = (
            self.env["rental.charge"]
            .with_user(self.user_mgr)
            ._rental_create_charge(self._rental(order), "other", 1, 500.0, "Limpieza")
        )
        charge.action_confirm()
        wizard = self._settle_wizard(deposit)
        self.assertEqual(
            wizard.charges_warning,
            "There are confirmed charges not invoiced yet: invoice the charges "
            "before applying the deposit.",
        )
        self.assertEqual(wizard.amount_refund, 10000.0)
        self.assertFalse(
            {"amount_kept", "kept_amount", "keep_amount"}
            & set(self.env["rental.deposit.settle.wizard"]._fields)
        )

    def test_r101_order_invoice_and_partial(self):
        """R101: the order's own unpaid invoice is offered too, oldest first,
        up to the amount held; a user can apply less."""
        order, deposit = self._ra_paid_and_delivered()
        self._return_all(order)
        with freeze_time(local("2027-03-04 09:00")):
            order_invoice = order._create_invoices()
            order_invoice.action_post()
        _charge, charge_invoice = self._charge_invoice(
            order, 1600.0, "2027-03-04 11:00"
        )
        wizard = self._settle_wizard(deposit)
        self.assertEqual(wizard.line_ids.move_id, order_invoice | charge_invoice)
        first, second = wizard.line_ids.sorted(lambda line: line.move_id.id)
        self.assertEqual(first.move_id, order_invoice)
        self.assertEqual(first.amount_apply, 9000.0)
        self.assertEqual(second.amount_apply, 1000.0)
        self.assertEqual(wizard.amount_refund, 0.0)
        second.amount_apply = 600.0
        first.amount_apply = 8000.0
        self.assertEqual(wizard.amount_refund, 1400.0)
        wizard.journal_id = self.bank
        with freeze_time(local("2027-03-05 10:00")):
            wizard.action_confirm()
        self.assertEqual(order_invoice.amount_residual, 1000.0)
        self.assertEqual(charge_invoice.amount_residual, 1000.0)
        self.assertEqual(deposit.amount_applied, 8600.0)
        self.assertEqual(deposit.amount_refunded, 1400.0)
        self.assertEqual(deposit.state, "settled")

    def test_r101_amounts_checked(self):
        """R101: an amount above the amount due, or a total above the amount
        held, is refused."""
        order, deposit = self._ra_paid_and_delivered()
        self._return_all(order)
        _charge, invoice = self._charge_invoice(order)
        with self.assertRaises(UserError):
            deposit.with_user(self.user_mgr)._rental_deposit_settle(
                "2027-03-05",
                [(invoice, 1700.0)],
                self.bank,
                self.bank.outbound_payment_method_line_ids[:1],
            )
        self.assertEqual(deposit.state, "paid")

    def test_settlement_confirmed_twice(self):
        """A settlement confirmed twice (two wizards, or the same button
        twice) is done once: the second is refused and changes nothing."""
        order, deposit = self._ra_paid_and_delivered()
        self._return_all(order)
        self._charge_invoice(order)
        first = self._settle_wizard(deposit)
        second = self._settle_wizard(deposit)
        with freeze_time(local("2027-03-05 10:00")):
            first.action_confirm()
        moves = deposit.move_ids
        payments = deposit.payment_ids
        with self.assertRaises(UserError), freeze_time(local("2027-03-05 10:01")):
            second.action_confirm()
        with self.assertRaises(UserError), freeze_time(local("2027-03-05 10:02")):
            first.action_confirm()
        self.assertEqual(deposit.move_ids, moves)
        self.assertEqual(deposit.payment_ids, payments)
        self.assertEqual(len(deposit.application_ids), 1)
        self.assertEqual(deposit.amount_applied, 1600.0)
        self.assertEqual(deposit.amount_refunded, 8400.0)
        self.assertEqual(deposit.state, "settled")

    def test_t26_settle_rights(self):
        """T26 (R5): U-SAL cannot settle; U-MGR without invoicing cannot
        register or settle a deposit."""
        order, deposit = self._ra_paid_and_delivered()
        self._return_all(order)
        with self.assertRaises(AccessError):
            deposit.with_user(self.user_sal).action_settle()
        with self.assertRaises(AccessError):
            deposit.with_user(self.user_sal)._rental_deposit_settle(
                "2027-03-05",
                [],
                self.bank,
                self.bank.outbound_payment_method_line_ids[:1],
            )
        self.user_mgr.group_ids -= self.env.ref("account.group_account_invoice")
        with self.assertRaises(AccessError):
            deposit.with_user(self.user_mgr).action_settle()
        with self.assertRaises(AccessError):
            deposit.with_user(self.user_mgr).action_register()

    def test_r106_cancel(self):
        """R106: cancelling an order cancels its unpaid deposit; a deposit with
        money held stays, and the order says so until it is settled."""
        order = self._so_a()
        order._action_cancel()
        self.assertEqual(order.rental_deposit_id.state, "cancel")
        other = self._so_a()
        deposit = other.rental_deposit_id
        self._register(deposit)
        other._action_cancel()
        self.assertEqual(deposit.state, "paid")
        self.assertRegex(
            other.rental_deposit_warning, r"Deposit still to be returned: .*10[,.]000"
        )
        self._settle(deposit, journal=self.cash)
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(deposit.amount_refunded, 10000.0)
        self.assertFalse(other.rental_deposit_warning)

    def test_r100_settle_reminder(self):
        """R100: when the deposit is still held 7 days after the last return,
        the salesperson gets a to-do "Settle deposit", once."""
        order, deposit = self._ra_paid_and_delivered()
        self._return_all(order)
        with freeze_time(local("2027-03-09 08:00")):
            self.env["rental.deposit"]._cron_settle_reminder()
        self.assertFalse(deposit.activity_ids)
        with freeze_time(local("2027-03-10 08:00")):
            self.env["rental.deposit"]._cron_settle_reminder()
            self.env["rental.deposit"]._cron_settle_reminder()
        self.assertEqual(len(deposit.activity_ids), 1)
        self.assertEqual(deposit.activity_ids.summary, "Settle deposit")
        self.assertEqual(deposit.activity_ids.user_id, self.user_sal)
        self._settle(deposit, at="2027-03-10 09:00", journal=self.cash)
        self.assertFalse(deposit.activity_ids)

    def test_r110_filters(self):
        """R110: the filters of the deposits list."""
        order, deposit = self._ra_paid_and_delivered()
        Deposit = self.env["rental.deposit"]
        view = self.env.ref("rental_deposit.rental_deposit_view_search")
        filters = {
            node.get("name"): ast.literal_eval(node.get("domain"))
            for node in etree.fromstring(view.arch_db).iter("filter")
            if node.get("domain")
        }

        def search(name):
            return Deposit.search(filters[name])

        self.assertIn(deposit, search("held"))
        self.assertNotIn(deposit, search("to_settle"))
        self.assertNotIn(deposit, search("to_collect"))
        self._return_all(order)
        self.assertIn(deposit, search("to_settle"))
        self._settle(deposit, journal=self.cash)
        self.assertIn(deposit, search("settled"))
        self.assertNotIn(deposit, search("held"))
        self.assertEqual(self._rental(order).rental_deposit_held, 0.0)
