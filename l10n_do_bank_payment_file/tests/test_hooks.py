# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
"""The hooks that other modules use to change what a Banesco file says about a
beneficiary (specs/payroll_payment_batch.md R49, R48, R50; step 5): by default
they return what the file wrote before they existed (R26, R36.3, R43, R45, R46
of specs/l10n_do_bank_payment_file.md)."""

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import BanescoCommon

ORDER_MODEL = "odoo.addons.l10n_do_bank_payment_file.models.account_payment_order"


@tagged("post_install", "-at_install")
class TestHooks(BanescoCommon):
    def _order_at09(self):
        return self._order(
            self.b1 | self.b2 | self.b3 | self.b4,
            description="Pago suplidores diciembre",
        )

    def _patch(self, name, function):
        return patch(f"{ORDER_MODEL}.AccountPaymentOrder.{name}", function)

    def test_defaults(self):
        """R26, R43, R45, R46: by default the identification of a line and of a
        payment is the tax ID of the partner's commercial entity, and the contact
        data are the partner's (or the commercial entity's) email and phone."""
        order = self._order_at09()
        line = order.payment_line_ids.filtered(lambda x: x.partner_id == self.s1)[:1]
        self.assertEqual(order._l10n_do_line_identification(line), "1-99-00008-2")
        self.assertEqual(order._l10n_do_banesco_transaction_type(), "PP")
        order.draft2open()
        payment = order.payment_ids.filtered(lambda p: p.partner_id == self.s2)
        self.assertEqual(
            order._l10n_do_payment_identification(payment), "001-0000000-9"
        )
        self.assertEqual(order._l10n_do_payment_contact(payment), ("", ""))
        payment = order.payment_ids.filtered(lambda p: p.partner_id == self.s1)
        self.assertEqual(
            order._l10n_do_payment_contact(payment),
            ("pagos@suplidora.example", "+1 809-555-0101"),
        )
        # The file is still byte for byte the one of AT-9.
        order.open2generated()
        self.assertEqual(
            order.payment_file_id.raw, self._expected("at09_banesco_ach.txt")
        )

    def test_payment_identification_hook(self):
        """R49 (payroll spec): what the payment hook returns is normalised (R43)
        and written in the detail record."""

        def identification(order, payment):
            return "abc-123/45" if payment.partner_id == self.s2 else "199000082"

        with self._patch("_l10n_do_payment_identification", identification):
            records = self._records(self._generate(self._order_at09()))
        self.assertEqual(records[2][77:92], "ABC12345".ljust(15))
        self.assertEqual(records[1][77:92], "199000082".ljust(15))

    def test_line_identification_hook(self):
        """R26 through the line hook: an empty or a too long identification
        stops the confirmation."""
        order = self._order_at09()
        with self._patch("_l10n_do_line_identification", lambda order, line: ""):
            with self.assertRaises(UserError) as error:
                order.draft2open()
        self.assertIn("José Pérez Núñez", str(error.exception))
        self.assertEqual(order.state, "draft")
        with self._patch(
            "_l10n_do_line_identification", lambda order, line: "1234567890123456"
        ):
            with self.assertRaises(UserError) as error:
                order.draft2open()
        self.assertIn("1234567890123456", str(error.exception))

    def test_contact_and_type_hooks(self):
        """R48, R50 (payroll spec): the transaction type of the header and the
        email and phone of a detail come from their hooks."""

        def contact(order, payment):
            if payment.partner_id == self.s2:
                return "jose@prueba.example", "+1 809-555-0199"
            return "", ""

        with (
            self._patch("_l10n_do_payment_contact", contact),
            self._patch("_l10n_do_banesco_transaction_type", lambda order: "PN"),
        ):
            records = self._records(self._generate(self._order_at09()))
        self.assertEqual(records[0][31:33], "PN")
        self.assertEqual(records[2][122:172], "jose@prueba.example".ljust(50))
        self.assertEqual(records[2][172:188], "8095550199".ljust(16))
        self.assertEqual(records[1][122:188], " " * 66)
