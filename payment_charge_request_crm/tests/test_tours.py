# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Browser journey of step 3: the wizard from an opportunity without
customer (R1.4, R3, R6, R9, R10; Screens), on a desktop and at 375 x 667.
Paying in the browser is step 5's (test 73)."""

from odoo.tests import tagged

from .common import CrmChargeCommon


class CrmTourCommon(CrmChargeCommon):
    def setUp(self):
        super().setUp()
        # A browser needs time to pass.
        self._stop_freezer()

    def _journey(self):
        self.set_policy("manual")
        lead = self.create_lead(
            contact_name="Pedro Ruiz", email_from="pedro@lobby.test"
        )
        self.start_tour(
            f"/odoo/action-crm.crm_lead_action_pipeline/{lead.id}",
            "payment_charge_request_crm_wizard_tour",
            login=self.rosa.login,
        )
        charge = self.env["payment.charge.request"].search([])
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.lead_id, lead)
        self.assertEqual(charge.amount, 5900.0)
        self.assertEqual(charge.partner_id.name, "Pedro Ruiz")
        self.assertEqual(lead.partner_id, charge.partner_id)


@tagged("post_install", "-at_install")
class TestCrmTourDesktop(CrmTourCommon):
    def test_tour_opportunity_desktop(self):
        """R1.4, R3, R6, R9, R10: the wizard from an opportunity."""
        self._journey()


@tagged("post_install", "-at_install")
class TestCrmTourPhone(CrmTourCommon):
    browser_size = "375x667"
    touch_enabled = True

    def test_tour_opportunity_phone(self):
        """Screens, R2: the same journey at 375 x 667."""
        self._journey()
