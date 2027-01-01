# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.tests import freeze_time, tagged

from .common import RentalDepositCommon, local


@tagged("post_install", "-at_install")
class TestOrdinarySale(RentalDepositCommon):
    def _so_n(self):
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "warehouse_id": self.warehouse.id,
                "order_line": [
                    Command.create(
                        {
                            "product_id": self.cable.id,
                            "product_uom_qty": 1,
                            "price_unit": 500.0,
                        }
                    )
                ],
            }
        )
        return order

    def test_t18_no_deposit_on_ordinary_sale(self):
        """T18 (R2, R85): SO-N with only CAB: no deposit, no block."""
        order = self._so_n()
        self.assertFalse(order.rental_deposit_applies)
        self.assertEqual(order.rental_deposit_required, 0.0)
        with freeze_time(local("2027-02-25 10:00")):
            order.action_confirm()
        self.assertFalse(order.rental_deposit_id)
        picking = order.picking_ids
        picking.move_ids.write({"quantity": 1, "picked": True})
        picking.button_validate()
        self.assertEqual(picking.state, "done")

    def test_t18_downpayment_unchanged(self):
        """T18 (R2, R96): Community's 10 % down payment on SO-N makes its
        usual down-payment invoice."""
        order = self._so_n()
        order.action_confirm()
        wizard = (
            self.env["sale.advance.payment.inv"]
            .with_context(active_model="sale.order", active_ids=order.ids)
            .create({"advance_payment_method": "percentage", "amount": 10})
        )
        wizard.create_invoices()
        invoice = order.invoice_ids
        self.assertEqual(len(invoice), 1)
        self.assertEqual(len(invoice.invoice_line_ids.filtered("is_downpayment")), 1)
        self.assertEqual(invoice.amount_untaxed, 50.0)

    def test_t18_final_invoice_without_downpayment(self):
        """T18 (R96, R3): SO-A's final invoice, after its deposit was
        received, has no down-payment line, and the order's figures do not
        count the deposit."""
        order = self._so_a()
        deposit = order.rental_deposit_id
        before = {
            "amount_total": order.amount_total,
            "invoice_status": order.invoice_status,
            "lines": order.order_line,
        }
        self._register(deposit)
        self.assertEqual(order.amount_total, before["amount_total"])
        self.assertEqual(order.order_line, before["lines"])
        self.assertEqual(order.invoice_status, before["invoice_status"])
        self.assertFalse(order.invoice_ids)
        self._deliver(order, "2027-03-01 09:00")
        invoice = order._create_invoices()
        self.assertFalse(invoice.invoice_line_ids.filtered("is_downpayment"))
        self.assertEqual(invoice.amount_total, 9000.0)
        self.assertEqual(order.invoice_ids, invoice)
