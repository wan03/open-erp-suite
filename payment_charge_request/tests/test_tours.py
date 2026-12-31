# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Browser journeys of specs/payment_charge_request.md for step 1: the wizard
(R1, R2, R9, R10, R20; Screens) on a desktop and at 375 x 667, and the public
page (R42, R43, R47) at 375 x 667. Paying in the browser is step 5's
(section 0.5, tests 70-73)."""

from odoo.tests import tagged

from .common import ChargeCommon


class TourCommon(ChargeCommon):
    def setUp(self):
        super().setUp()
        # A browser needs time to pass.
        self._stop_freezer()

    def _wizard_journey(self):
        self.set_policy("manual")
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.juan.id}",
            "payment_charge_request_wizard_tour",
            login=self.rosa.login,
        )
        charge = self.env["payment.charge.request"].search([])
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.amount, 5900.0)
        self.assertEqual(charge.description, "Juego de sillas (anticipo)")
        self.assertEqual(charge.user_id, self.rosa)
        self.assertEqual(charge.state, "sent")
        self.assertEqual(charge.share_channel_ids.mapped("code"), ["link"])

    def _page_journey(self):
        self.set_policy("manual")
        wizard = self.wizard(self.juan)
        wizard.write(
            {
                "amount": 3000.0,
                "description": "Mesa (abono)",
                "allow_partial": True,
                "min_partial_amount": 1000.0,
            }
        )
        wizard.action_preview()
        wizard.action_create_link()
        charge = wizard.charge_id
        self.start_tour(
            f"/cobro/{charge.sudo().access_key}", "payment_charge_request_page_tour"
        )
        # R47: the page's script counted one opening.
        charge.invalidate_recordset()
        self.assertEqual(charge.open_count, 1)
        self.assertEqual(charge.state, "opened")


@tagged("post_install", "-at_install")
class TestToursDesktop(TourCommon):
    def test_70_wizard_desktop(self):
        """R1, R2, R9, R10, R20: the wizard from a contact, on a desktop."""
        self._wizard_journey()


@tagged("post_install", "-at_install")
class TestToursPhone(TourCommon):
    browser_size = "375x667"
    touch_enabled = True

    def test_71_wizard_phone(self):
        """Screens, R2: the same journey at 375 x 667."""
        self._wizard_journey()

    def test_71_page_phone(self):
        """R42, R43, R47: the public page at 375 x 667, without horizontal
        scrolling."""
        self._page_journey()
