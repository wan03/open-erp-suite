# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Browser journeys of step 2: the wizard from a quotation (R1.3, R3, R5.2,
R8, R9, R10; Screens) on a desktop and at 375 x 667, and "Asignar a un
pedido" (R64). Paying in the browser is step 5's."""

from odoo.tests import tagged

from .common import SaleChargeCommon


class SaleTourCommon(SaleChargeCommon):
    def setUp(self):
        super().setUp()
        # A browser needs time to pass.
        self._stop_freezer()

    def _wizard_journey(self):
        self.set_policy("manual")
        order = self.create_order(validity=False)
        self.start_tour(
            f"/odoo/action-sale.action_quotations_with_onboarding/{order.id}",
            "payment_charge_request_sale_wizard_tour",
            login=self.rosa.login,
        )
        charge = self.env["payment.charge.request"].search([])
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.sale_order_id, order)
        self.assertEqual(charge.amount, 11800.0)
        self.assertEqual(charge.description, f"Cotización {order.name}")
        self.assertEqual(charge.partner_id, self.brisa)


@tagged("post_install", "-at_install")
class TestSaleToursDesktop(SaleTourCommon):
    def test_tour_wizard_desktop(self):
        """R1.3, R3, R5.2, R8, R9, R10: the wizard from a quotation."""
        self._wizard_journey()

    def test_tour_assign_order(self):
        """R64: "Asignar a un pedido" on a paid charge without order."""
        self.set_policy("manual")
        charge = self.create_charge(partner=self.brisa)
        self.pay(charge)
        order = self.create_order(validity=False)
        self.start_tour(
            f"/odoo/action-payment_charge_request.action_payment_charge_request/{charge.id}",
            "payment_charge_request_sale_assign_tour",
            login=self.rosa.login,
        )
        self.assertEqual(charge.sale_order_id, order)
        self.assertEqual(order.amount_paid, 5900.0)


@tagged("post_install", "-at_install")
class TestSaleToursPhone(SaleTourCommon):
    browser_size = "375x667"
    touch_enabled = True

    def test_tour_wizard_phone(self):
        """Screens, R2: the same journey at 375 x 667."""
        self._wizard_journey()
