# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import RentalDepositCommon


@tagged("post_install", "-at_install")
class TestReceive(RentalDepositCommon):
    def test_t20_receive_under_guarantee(self):
        """T20 (R89, R91, R92, R98, R99): U-MGR registers 10,000.00 in cash
        on 2027-02-28: one posted inbound payment for P1, Dr the account
        Community picks / Cr 21059000 with partner P1 and the deposit; the
        deposit is collected; receipt DEP/2027/xxxxx-1 attached, saying it is
        not a fiscal document, and emailed to P1; no income, no tax."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        self.assertEqual(deposit.tax_treatment, "guarantee")
        payment = self._register(deposit)
        self.assertEqual(payment.payment_type, "inbound")
        self.assertEqual(payment.partner_id, self.customer)
        self.assertEqual(payment.amount, 10000.0)
        self.assertIn(payment.state, ("in_process", "paid"))
        self.assertEqual(str(payment.date), "2027-02-28")
        lines = payment.move_id.line_ids
        self.assertEqual(len(lines), 2)
        debit = lines.filtered(lambda line: line.debit)
        credit = lines.filtered(lambda line: line.credit)
        self.assertEqual(debit.debit, 10000.0)
        self.assertIn(
            debit.account_id,
            payment.payment_method_line_id.payment_account_id
            | payment.journal_id.default_account_id
            | payment.outstanding_account_id,
        )
        self.assertEqual(credit.account_id, self.deposit_account)
        self.assertEqual(credit.credit, 10000.0)
        self.assertEqual(credit.partner_id, self.customer)
        self.assertEqual(credit.rental_deposit_id, deposit)
        self.assertFalse(
            lines.filtered(
                lambda line: line.account_id.internal_group == "income"
                or line.tax_line_id
                or line.tax_ids
            )
        )
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(deposit.amount_received, 10000.0)
        self.assertEqual(deposit.amount_held, 10000.0)
        self.assertEqual(deposit.amount_outstanding, 0.0)
        # R98: the receipt
        self.assertEqual(payment.rental_deposit_receipt_number, f"{deposit.name}-1")
        attachment = payment.rental_deposit_receipt_attachment_id
        self.assertEqual(attachment.res_model, "rental.deposit")
        self.assertEqual(attachment.res_id, deposit.id)
        content = base64.b64decode(attachment.datas).decode()
        self.assertIn("This receipt is not a fiscal document.", content)
        self.assertIn(f"{deposit.name}-1", content)
        self.assertIn(order.name, content)
        self.assertIn("Generador eléctrico 5 kW", content)
        message = deposit.message_ids.filtered(lambda m: attachment in m.attachment_ids)
        self.assertEqual(len(message), 1)
        self.assertIn(self.customer, message.partner_ids)
        self.assertTrue(
            self.env["mail.mail"]
            .sudo()
            .search([("mail_message_id", "=", message.id)])
            .recipient_ids
            & self.customer
            or message.notification_ids.filtered(
                lambda n: n.res_partner_id == self.customer
            )
        )

    def test_r98_receipts_numbered(self):
        """R98: each payment gets the next receipt number; R91: a payment
        above the outstanding amount is allowed, with a warning."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        first = self._register(deposit, 4000.0)
        wizard = self.env["rental.deposit.register.wizard"].create(
            {"deposit_id": deposit.id}
        )
        self.assertEqual(wizard.amount, 6000.0)
        self.assertEqual(wizard.memo, f"Deposit {deposit.name} — {order.name}")
        wizard.amount = 7000.0
        self.assertEqual(wizard.warning, "The amount is above the required deposit")
        second = self._register(deposit, 7000.0, journal=self.bank)
        self.assertEqual(first.rental_deposit_receipt_number, f"{deposit.name}-1")
        self.assertEqual(second.rental_deposit_receipt_number, f"{deposit.name}-2")
        self.assertEqual(deposit.amount_received, 11000.0)
        self.assertEqual(deposit.amount_held, 11000.0)
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(deposit.receipt_count, 2)

    def test_r98_no_email_when_off(self):
        """R98, R34: the receipt is not emailed when the setting is off."""
        self.company.rental_deposit_send_receipt = False
        order = self._so_a()
        payment = self._register(order.rental_deposit_id)
        attachment = payment.rental_deposit_receipt_attachment_id
        self.assertTrue(attachment)
        self.assertFalse(
            order.rental_deposit_id.message_ids.filtered(
                lambda m: attachment in m.attachment_ids
            )
        )

    def test_r90_request_email(self):
        """R90: the request email goes to the customer with the amount and a
        payment link; R34: the conditions."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        message = deposit.message_ids.filtered(lambda m: self.customer in m.partner_ids)
        self.assertEqual(len(message), 1)
        self.assertEqual(message.subject, f"Security deposit request — {order.name}")
        self.assertIn("/payment/pay?", message.body)
        self.assertIn(f"rental_deposit_id={deposit.id}", message.body)
        self.assertRegex(message.body, r"10[,.]000[.,]00")

    def test_r90_request_pdf(self):
        """R90: the request can be printed."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html(
                "rental_deposit.action_report_rental_deposit_request", deposit.ids
            )[0]
            .decode()
        )
        self.assertIn(deposit.name, html)
        self.assertIn("Security deposit request", html)

    def test_t20_rights(self):
        """T20, R5, R91: a user without "invoicing" does not see "Register
        deposit" and cannot register."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        with self.assertRaises(AccessError):
            deposit.with_user(self.user_sal).action_register()
        with self.assertRaises(AccessError):
            deposit.with_user(self.user_sal)._rental_deposit_register_payment(
                self.cash,
                self.cash.inbound_payment_method_line_ids[:1],
                10000.0,
                "2027-02-28",
            )
        view = self.env.ref("rental_deposit.rental_deposit_view_form")
        arch = (
            self.env["rental.deposit"]
            .with_user(self.user_sal)
            .get_views([(view.id, "form")])["views"]["form"]["arch"]
        )
        self.assertNotIn('name="action_register"', arch)
        arch = (
            self.env["rental.deposit"]
            .with_user(self.user_mgr)
            .get_views([(view.id, "form")])["views"]["form"]["arch"]
        )
        self.assertIn('name="action_register"', arch)

    def test_r92_deposit_account_required(self):
        """R92: no deposit is requested before the account is chosen."""
        self.company.rental_deposit_account_id = False
        with self.assertRaises(UserError):
            self._so_a()

    def test_r92_create_account(self):
        """R92: "Create account" asks for a code and creates a reconcilable
        current-liability account."""
        self.company.rental_deposit_account_id = False
        wizard = (
            self.env["rental.deposit.account.wizard"]
            .with_user(self.user_acc)
            .create({"company_id": self.company.id, "code": "21059900"})
        )
        wizard.action_confirm()
        account = self.company.rental_deposit_account_id
        self.assertEqual(account.with_company(self.company).code, "21059900")
        self.assertEqual(account.account_type, "liability_current")
        self.assertTrue(account.reconcile)
        self.company.rental_deposit_account_id = self.deposit_account

    def test_r92_account_type(self):
        """R92: the deposit account is a reconcilable current liability."""
        income = self.income_account
        with self.assertRaises(UserError):
            self.company.rental_deposit_account_id = income
