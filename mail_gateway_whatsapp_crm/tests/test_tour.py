# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec 10.7: tour 38 (R10, R12, R52, R60)."""

from odoo.tests import tagged

from .common import WhatsAppCrmCommon


@tagged("post_install", "-at_install")
class TestTour(WhatsAppCrmCommon):
    def test_38_send_from_lead(self):
        """Test 38: an agent sends the lead template from the lead form."""
        self.start_tour(
            # Open the lead through the pipeline window action: "/odoo/crm" is a
            # server action, which Community now confirms in a dialog when it is
            # loaded from a URL.
            f"/odoo/action-crm.crm_lead_action_pipeline/{self.l1.id}",
            "mail_gateway_whatsapp_crm_send_from_lead",
            login="wa_agent",
        )
        message = self.comments(self.l1)[-1]
        self.assertIn("gracias por su interés", message.body)
        notification = self.gateway_notifications(message)
        self.assertEqual(notification.notification_status, "sent")
        self.assertEqual(len(self.meta.message_calls()), 1)
