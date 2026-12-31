# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import RentalReturnCommon


@tagged("post_install", "-at_install")
class TestOrdinarySale(RentalReturnCommon):
    def test_r2_ordinary_order(self):
        """R2: an order without rental lines gets no return button, no
        charge and no rental."""
        order = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "order_line": [Command.create({"product_id": self.cable.id})],
            }
        )
        order.action_confirm()
        self.assertFalse(order.is_rental_order)
        self.assertFalse(order.rental_has_pending)
        self.assertEqual(order.rental_charge_count, 0)
        self.assertFalse(order._rental_return_rentals())
        with self.assertRaises(UserError):
            order.action_rental_return()

    def test_r34_terms_block(self):
        """R34: the printed rental order carries the terms block with the
        cut-off time filled in; an ordinary order does not."""
        order, _rental = self._rental_ra()
        text = order._rental_terms_text()
        self.assertIn("18:00", text)
        self.assertNotIn("{cutoff}", text)
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html("sale.action_report_saleorder", order.ids)[0]
            .decode()
        )
        self.assertIn("rental_return_terms", html)
        ordinary = self.env["sale.order"].create(
            {
                "partner_id": self.customer.id,
                "company_id": self.company.id,
                "order_line": [Command.create({"product_id": self.cable.id})],
            }
        )
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html("sale.action_report_saleorder", ordinary.ids)[0]
            .decode()
        )
        self.assertNotIn("rental_return_terms", html)
