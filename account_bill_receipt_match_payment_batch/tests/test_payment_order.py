# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.account_bill_receipt_match.tests.common import ReceiptMatchCommon


@tagged("post_install", "-at_install")
class TestPaymentOrder(ReceiptMatchCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.user.group_ids |= cls.env.ref(
            "account_payment_batch_oca.group_account_payment"
        )
        cls.marta.group_ids |= cls.env.ref(
            "account_payment_batch_oca.group_account_payment"
        )
        cls.bank_journal = cls.env["account.journal"].create(
            {
                "name": "Banco Demo DOP",
                "code": "BDOP",
                "type": "bank",
                "company_id": cls.company.id,
            }
        )
        cls.transfer_method = (
            cls.env["account.payment.method"]
            .sudo()
            .create(
                {
                    "name": "Transferencia DOP",
                    "code": "transfer_dop_demo",
                    "payment_type": "outbound",
                    "payment_order_ok": True,
                    "bank_account_required": False,
                }
            )
        )
        cls.transfer_line = cls.env["account.payment.method.line"].create(
            {
                "name": "Transferencia DOP",
                "company_id": cls.company.id,
                "journal_id": cls.bank_journal.id,
                "payment_method_id": cls.transfer_method.id,
                "selectable": True,
            }
        )
        cls.assertTrue(cls, cls.transfer_line.payment_order_ok)
        cls.vendor.with_company(
            cls.company
        ).property_outbound_payment_method_line_id = cls.transfer_line
        cls.env["account.payment.order"].search(
            [("state", "=", "draft"), ("company_id", "=", cls.company.id)]
        ).unlink()

    def _matched_bill(self, qty):
        po = self._create_po([(self.p1, qty, 410.0)])
        self._receive(po, qty)
        bill = self._create_bill(po)
        self._end_transaction()
        self.assertEqual(bill.receipt_check_state, "matched")
        self.assertEqual(bill.preferred_payment_method_line_id, self.transfer_line)
        return po, bill

    def _payable(self, bill):
        return bill.line_ids.filtered(
            lambda line: line.account_type == "liability_payable"
        )

    def _new_order(self):
        return self.env["account.payment.order"].create(
            {
                "payment_type": "outbound",
                "payment_method_line_id": self.transfer_line.id,
                "journal_id": self.bank_journal.id,
                "company_id": self.company.id,
            }
        )

    def _wizard(self, order):
        return (
            self.env["account.payment.line.create"]
            .with_context(active_model="account.payment.order", active_id=order.id)
            .create(
                {
                    "partner_ids": [Command.set(self.vendor.ids)],
                    "date_type": "due",
                    "due_date": "2030-12-31",
                    "target_move": "posted",
                    "invoice": True,
                    "payment_mode": "any",
                }
            )
        )

    def _add_through_wizard(self, order, bill):
        wizard = self._wizard(order)
        self.assertIn(self._payable(bill), wizard.eligible_move_line_ids)
        wizard.move_line_ids = self._payable(bill)
        wizard.create_payment_lines()
        self.assertIn(self._payable(bill), order.payment_line_ids.move_line_id)

    def test_20_payment_orders(self):
        """Test 20 (R45-R50): bills on receipt hold stay out of payment orders."""
        po_h, bill_h = self._make_h()
        self.assertEqual(bill_h.receipt_check_state, "hold")
        _po_m3, bill_m3 = self._matched_bill(10)
        orders_before = self.env["account.payment.order"].search([])

        # R45
        with self.assertRaisesRegex(UserError, bill_h.name):
            bill_h.create_account_payment_line()
        with self.assertRaisesRegex(UserError, bill_h.name) as error:
            (bill_h + bill_m3).create_account_payment_line()
        self.assertNotIn(bill_m3.name, str(error.exception))
        self.assertFalse(
            self.env["account.payment.line"].search(
                [("move_line_id.move_id", "in", (bill_h + bill_m3).ids)]
            )
        )
        self.assertEqual(self.env["account.payment.order"].search([]), orders_before)

        bill_m3.create_account_payment_line()
        order_1 = self._payable(bill_m3).payment_line_ids.order_id
        self.assertEqual(len(order_1), 1)
        self.assertEqual(order_1.state, "draft")

        # R46: the button is hidden on held bills only. Evaluate its modifier
        # with each bill's values, as the web client does.
        xpath = (
            ".//button[@name='create_account_payment_line']"
            "[@string='Add to Payment Order']"
        )
        node = Form(bill_h)._view["tree"].find(xpath)
        self.assertIsNotNone(node)
        expression = node.get("invisible")
        names = (
            "payment_order_ok",
            "state",
            "move_type",
            "payment_state",
            "receipt_check_state",
        )
        for bill, hidden in ((bill_h, True), (bill_m3, False)):
            values = {name: bill[name] for name in names}
            self.assertEqual(bool(safe_eval(expression, values)), hidden, bill.name)

        # R47
        po_m4, bill_m4 = self._matched_bill(8)
        order_2 = self._new_order()
        wizard = self._wizard(order_2)
        self.assertIn(self._payable(bill_m4), wizard.eligible_move_line_ids)
        self.assertNotIn(self._payable(bill_h), wizard.eligible_move_line_ids)

        # R48
        # assertRaises (not assertRaisesRegex) rolls the failed insert back.
        with self.assertRaises(ValidationError) as error:
            self.env["account.payment.line"].create(
                {
                    "order_id": order_2.id,
                    "move_line_id": self._payable(bill_h).id,
                    "partner_id": self.vendor.id,
                    "amount_currency": 100.0,
                    "currency_id": self.company.currency_id.id,
                }
            )
        self.assertIn(bill_h.name, str(error.exception))
        self.assertFalse(self._payable(bill_h).payment_line_ids)

        # R49, R50: a bill that went on hold after it was added.
        self._add_through_wizard(order_2, bill_m4)
        self._return(po_m4, 2)
        self._end_transaction()
        self.assertEqual(bill_m4.receipt_check_state, "hold")
        note = str(self._notes(bill_m4)[0].body)
        self.assertIn(order_2.name, note)
        self.assertIn("Draft", note)
        self.assertNotIn("on its way", note)
        payment_line = self._payable(bill_m4).payment_line_ids
        with self.assertRaisesRegex(UserError, bill_m4.name) as error:
            order_2.draft2open()
        self.assertIn(payment_line.name, str(error.exception))
        self.assertEqual(order_2.state, "draft")
        self.assertFalse(order_2.payment_ids)
        self.assertFalse(order_2.payment_lot_ids)

        # R50: a confirmed order is left alone, with a warning.
        po_m5, bill_m5 = self._matched_bill(6)
        order_3 = self._new_order()
        self._add_through_wizard(order_3, bill_m5)
        order_3.draft2open()
        self.assertEqual(order_3.state, "open")
        payments = order_3.payment_ids
        self.assertTrue(payments)
        self._return(po_m5, 1)
        self._end_transaction()
        self.assertEqual(bill_m5.receipt_check_state, "hold")
        note = str(self._notes(bill_m5)[0].body)
        self.assertIn(order_3.name, note)
        self.assertIn("Confirmed", note)
        self.assertIn("on its way to the bank", note)
        self.assertEqual(order_3.state, "open")
        self.assertEqual(order_3.payment_ids, payments)

        # Released: H can be added again.
        bill_h.with_user(self.marta)._receipt_release(
            "El proveedor emitirá nota de crédito por 10 sacos."
        )
        self._end_transaction()
        self.assertEqual(bill_h.receipt_check_state, "released")
        bill_h.create_account_payment_line()
        self.assertTrue(self._payable(bill_h).payment_line_ids)
