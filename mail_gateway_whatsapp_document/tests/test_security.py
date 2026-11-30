# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec 10.6 (R70) and 10.7 (tour 39)."""

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import WhatsAppCommon


@tagged("post_install", "-at_install")
class TestSecurity(WhatsAppCommon):
    def test_r70_composer_needs_gateway_group(self):
        """R70: the composer action and the composer need the gateway group."""
        with self.assertRaises(AccessError):
            self.p1.with_user(self.plain).action_whatsapp_open_composer()
        with self.assertRaises(AccessError):
            self.composer(self.p1, user=self.plain)
        self.assertFalse(self.p1.with_user(self.plain).whatsapp_available)

    def test_r70_gateways_of_allowed_companies(self):
        """R70: only gateways of the user's companies are offered."""
        g2 = self.g1.copy(
            {
                "name": "Second",
                "token": "TEST-TOKEN-2",
                "webhook_key": "wa-test-key-2",
                "whatsapp_from_phone": "100000000000002",
                "company_id": self.c2.id,
            }
        )
        composer = self.composer(self.p1)
        self.assertEqual(composer.gateway_id, self.g1)
        self.assertNotIn(g2, composer.available_gateway_ids)
        self.assertFalse(composer.find_gateway)

    def test_39_tour_record_opt_in(self):
        """Test 39 (R33, R35): record an opt-in from the composer."""
        self.start_tour(
            f"/odoo/contacts/{self.p2.id}",
            "mail_gateway_whatsapp_document_record_opt_in",
            login="wa_agent",
        )
        consent = self.env["mail.whatsapp.consent"].search(
            [("phone_sanitized", "=", "+18095550102")]
        )
        self.assertEqual(consent.state, "opt_in")
        self.assertEqual(consent.source, "in_person")
        self.assertEqual(consent.change_user_id, self.agent)
