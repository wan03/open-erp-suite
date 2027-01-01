# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.9 (tests 33 and 34): /soporte (R26) and the transcript (R27)."""

from datetime import datetime

from odoo.exceptions import AccessError, UserError
from odoo.tests import freeze_time, new_test_user, tagged

from .common import NOW, WhatsAppHelpdeskCommon, text_of


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestCommand(WhatsAppHelpdeskCommon):
    def soporte(self, channel, body="/soporte", user=None):
        return channel.with_user(user or self.agent).execute_command_soporte(body=body)

    def test_33_soporte_for_unknown_number(self):
        """Test 33 (R26, R27): on a number that only keeps conversations,
        /soporte makes a contact and a ticket with the transcript."""
        self.g1.whatsapp_route = "none"
        self.post_webhook(self.M(from_="18095550198", id_="wamid.IN31", user_id=False))
        self.assertFalse(
            self.env["res.partner"].search([("phone", "=", "+18095550198")])
        )
        channel = self.conversation(token="18095550198")
        self.assertFalse(channel.whatsapp_document_model)
        with self.assertNoCall():
            ticket_id = self.soporte(channel)
        self.env.invalidate_all()
        ticket = self.Ticket.browse(ticket_id)
        partner = ticket.partner_id
        self.assertEqual(partner.name, "Ana")
        self.assertEqual(partner.phone, "+18095550198")
        self.assertTrue(partner.whatsapp_auto_created)
        self.assertEqual(partner.gateway_channel_ids.gateway_token, "18095550198")
        self.assertEqual(ticket.team_id, self.ts)
        self.assertFalse(ticket.user_id)
        self.assertFalse(ticket.whatsapp_created_by_route)
        self.assertEqual(ticket.name, "Ana: Hola")
        self.assertIn("<b>04/01/2027 09:55 Ana:</b> Hola", ticket.description)
        self.assertEqual(channel.whatsapp_document_model, "helpdesk.ticket")
        self.assertEqual(channel.whatsapp_document_id, ticket.id)
        self.assertEqual(ticket.whatsapp_channel_id, channel)
        note = channel.message_ids.sorted("id")[-1]
        self.assertEqual(
            text_of(note), f"Conversation linked to ticket {ticket.number}."
        )
        self.assertIn(f'data-oe-id="{ticket.id}"', note.body)
        self.assertEqual(note.author_id, self.agent.partner_id)
        # later messages of the number reach the ticket, from the contact
        self.post_webhook(
            self.M(from_="18095550198", id_="wamid.IN32", text="Gracias", user_id=False)
        )
        self.assertEqual(self.comments(ticket)[-1].author_id, partner)
        # an unknown ticket number changes nothing
        messages = len(channel.message_ids)
        with self.assertNoCall(), self.assertRaises(UserError) as error:
            self.soporte(channel, "/soporte HT99999")
        self.assertEqual(str(error.exception), "No ticket HT99999 was found.")
        self.assertEqual(len(channel.message_ids), messages)
        self.assertEqual(channel.whatsapp_document_id, ticket.id)

    def test_33_no_support_team(self):
        """Test 33 (R26): a number without support team says so."""
        self.post_webhook(self.M())
        channel = self.conversation()
        self.g1.write({"whatsapp_route": "none", "whatsapp_ticket_team_id": False})
        count = self.Ticket.search_count([])
        with self.assertNoCall(), self.assertRaises(UserError) as error:
            self.soporte(channel)
        self.assertEqual(
            str(error.exception), "This number has no support team for hand-overs."
        )
        self.assertEqual(self.Ticket.search_count([]), count)

    def test_34_soporte_with_closed_ticket(self):
        """Test 34 (R26): /soporte with the number of a closed ticket reopens
        it, links it, and tells the contact's chatter."""
        self.send_template(self.p1, self.t1)
        channel = self.conversation()
        self.assertEqual(channel.whatsapp_document_model, "res.partner")
        x = self.close(self.ticket(), datetime(2026, 12, 1))
        with self.assertNoCall():
            self.soporte(channel, f"/soporte {x.number}")
        self.assertFalse(x.stage_id.closed)
        self.assertEqual(x.stage_id, self.stage_new)
        self.assertEqual(channel.whatsapp_document_id, x.id)
        self.assertEqual(channel.whatsapp_document_model, "helpdesk.ticket")
        note = self.p1.message_ids.sorted("id")[-1]
        self.assertEqual(
            text_of(note), f"The WhatsApp conversation moved to ticket {x.number}."
        )
        self.assertTrue(note.subtype_id.internal)

    def test_26_soporte_joins_open_ticket(self):
        """R26: without argument, the contact's open ticket is used, whatever
        the route."""
        self.g1.whatsapp_route = "none"
        ticket = self.ticket()
        self.post_webhook(self.M())
        channel = self.conversation()
        count = self.Ticket.search_count([])
        self.assertEqual(self.soporte(channel), ticket.id)
        self.assertEqual(self.Ticket.search_count([]), count)
        self.assertEqual(channel.whatsapp_document_id, ticket.id)

    def test_26_rights(self):
        """R26, R61: /soporte needs the gateway group and a helpdesk group,
        and a ticket the user can read."""
        self.post_webhook(self.M())
        channel = self.conversation()
        ticket = self.tickets_of(self.p1)
        ticket.user_id = self.agent2
        plain_agent = new_test_user(
            self.env,
            login="wa_gateway_only",
            groups="base.group_user,mail_gateway.gateway_user",
            company_id=self.c1.id,
            company_ids=[(6, 0, self.c1.ids)],
        )
        with self.assertRaises(AccessError):
            self.soporte(channel, user=plain_agent)
        own = new_test_user(
            self.env,
            login="wa_own",
            groups="base.group_user,mail_gateway.gateway_user,"
            "helpdesk_mgmt.group_helpdesk_user_own",
            company_id=self.c1.id,
            company_ids=[(6, 0, self.c1.ids)],
        )
        with self.assertRaises(AccessError):
            self.soporte(channel, f"/soporte {ticket.number}", user=own)
        self.assertEqual(channel.whatsapp_document_id, ticket.id)

    def test_27_transcript(self):
        """R27: the last 20 messages that are not internal notes, oldest first,
        in the user's time zone, attachments by name."""
        self.g1.whatsapp_route = "none"
        for index in range(22):
            self.post_webhook(
                self.M(
                    id_=f"wamid.T{index}",
                    ts=str(1799070900 + index * 60),
                    text=f"Mensaje {index}",
                )
            )
        channel = self.conversation()
        channel.sudo().message_post(
            body="Nota interna",
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        transcript = channel.with_user(self.agent)._whatsapp_transcript()
        self.assertEqual(transcript.count("<p>"), 20)
        self.assertNotIn("Mensaje 1<", transcript)
        self.assertNotIn("Nota interna", transcript)
        self.assertTrue(
            transcript.startswith("<p><b>04/01/2027 09:57 Ana Pérez:</b> Mensaje 2</p>")
        )
        self.assertTrue(transcript.endswith("Mensaje 21</p>"))
