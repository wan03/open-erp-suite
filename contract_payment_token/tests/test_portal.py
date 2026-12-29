# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R37 of specs/contract_recurring_revenue.md: the contract's portal page
without a payment provider. Tests 40 and 41 are in
contract_payment_token_demo_test."""

from odoo.tests import HttpCase, new_test_user, tagged

from .common import ContractChargeCommon


@tagged("post_install", "-at_install")
class TestChargePortal(ContractChargeCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.portal_alfa = new_test_user(
            cls.env,
            login="alfa.portal",
            password="alfa.portal",
            groups="base.group_portal",
            partner_id=cls.alfa.id,
        )
        cls.ca.message_subscribe(partner_ids=cls.alfa.ids)

    def test_40b_section_only_with_automatic_charging(self):
        """R37: the section is shown only when Charge automatically is on."""
        self.ca.charge_automatically = False
        self.authenticate("alfa.portal", "alfa.portal")
        page = self.url_open(f"/my/contracts/{self.ca.id}")
        self.assertNotIn('id="contract_payment_method"', page.text)
