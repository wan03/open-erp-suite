# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.10 (tests 38-40): R60-R63."""

from odoo.exceptions import AccessError
from odoo.tests import freeze_time, new_test_user, tagged

from .common import LEGAL, NOW, WhatsAppHelpdeskCommon, text_of

SERVICE = "odoo.addons.mail_gateway_whatsapp_helpdesk.models.mail_gateway_whatsapp"


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestRights(WhatsAppHelpdeskCommon):
    def test_38_button_and_composer(self):
        """Test 38 (R61): no WhatsApp button for users outside the gateway
        group; the composer needs read access to the ticket."""
        ticket = self.ticket(user_id=self.agent2.id)
        view_id = self.env.ref("helpdesk_mgmt.ticket_view_form").id
        Ticket = self.env["helpdesk.ticket"]
        arch = Ticket.with_user(self.agent).get_view(view_id, "form")["arch"]
        self.assertIn('name="action_whatsapp_open_composer"', arch)
        arch = Ticket.with_user(self.plain).get_view(view_id, "form")["arch"]
        self.assertNotIn('name="action_whatsapp_open_composer"', arch)
        with self.assertRaises(AccessError):
            ticket.with_user(self.plain).action_whatsapp_open_composer()
        own = new_test_user(
            self.env,
            login="wa_own",
            groups="base.group_user,mail_gateway.gateway_user,"
            "helpdesk_mgmt.group_helpdesk_user_own",
            company_id=self.c1.id,
            company_ids=[(6, 0, self.c1.ids)],
        )
        with self.assertRaises(AccessError):
            ticket.with_user(own).action_whatsapp_open_composer()
        with self.assertRaises(AccessError):
            self.send_template(ticket, self.ta, user=own, gateway_id=self.g1.id)
        self.assertFalse(self.meta.message_calls())
        action = ticket.with_user(self.agent).action_whatsapp_open_composer()
        self.assertEqual(action["res_model"], "whatsapp.composer")

    def test_39_webhook_user_without_rights(self):
        """Test 39 (R60): a webhook user who is not a helpdesk user creates
        neither tickets nor contacts; the message stays in the conversation
        and a warning names the gateway."""
        self.hook.write(
            {"group_ids": [(3, self.env.ref("helpdesk_mgmt.group_helpdesk_user").id)]}
        )
        self.assertFalse(self.hook.has_group("helpdesk_mgmt.group_helpdesk_user_own"))
        with self.assertLogs(SERVICE, "WARNING") as logs:
            self.post_webhook(self.M())
        self.assertFalse(self.tickets_of(self.p1))
        self.assertIn("Soporte", logs.output[0])
        self.assertIn("helpdesk", logs.output[0])
        channel = self.conversation()
        self.assertEqual(text_of(self.comments(channel)[-1]), "Hola")
        with self.assertLogs(SERVICE, "WARNING") as logs:
            self.post_webhook(
                self.M(from_="18095550199", id_="wamid.IN30", user_id=False)
            )
        self.assertIn("Soporte", logs.output[0])
        self.assertFalse(
            self.env["res.partner"].search([("phone", "=", "+18095550199")])
        )
        self.assertTrue(self.conversation(token="18095550199"))

    def test_40_other_company(self):
        """Test 40 (R63): a number of the second company only uses tickets of
        its company and team."""
        ts2 = self.env["helpdesk.ticket.team"].create(
            {"name": "Soporte C2", "company_id": self.c2.id}
        )
        g2 = self.env["mail.gateway"].create(
            {
                "name": "Soporte C2",
                "gateway_type": "whatsapp",
                "token": "TEST-TOKEN-2",
                "whatsapp_from_phone": "100000000000002",
                "whatsapp_account_id": "200000000000001",
                "whatsapp_version": "27.0",
                "company_id": self.c2.id,
                "webhook_user_id": self.hook.id,
                "whatsapp_route": "support",
                **LEGAL,
                "whatsapp_ticket_team_id": ts2.id,
            }
        )
        c1_ticket = self.ticket()
        count = len(self.comments(c1_ticket))
        self.post_webhook(self.M(phone_number_id="100000000000002"))
        new = self.tickets_of(self.p1) - c1_ticket
        self.assertEqual(len(new), 1)
        self.assertEqual(new.team_id, ts2)
        self.assertEqual(new.company_id, self.c2)
        self.assertEqual(new.whatsapp_channel_id.gateway_id, g2)
        self.assertEqual(len(self.comments(c1_ticket)), count)
