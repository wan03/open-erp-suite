# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.5 (tests 12-16): R10-R14, R24, R30-R34."""

import requests

from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from .common import LEGAL, NOW, WhatsAppHelpdeskCommon, text_of

BASE_SERVICE = "odoo.addons.mail_gateway_whatsapp_document.models.mail_gateway_whatsapp"
MEDIA_URL = "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid={}"


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestReplies(WhatsAppHelpdeskCommon):
    def setUp(self):
        super().setUp()
        # the media bytes the fake Meta serves (section 10.5, test 15)
        self.media_bytes = {}
        fake_get = requests.get.side_effect

        def get(url, headers=None, **kwargs):
            if url in self.media_bytes:
                self.meta.calls.append({"method": "GET", "url": url})
                response = requests.Response()
                response.status_code = 200
                response._content = self.media_bytes[url]
                response.url = url
                return response
            return fake_get(url, headers=headers, **kwargs)

        requests.get.side_effect = get

    def media(self, media_id, mimetype, content):
        url = MEDIA_URL.format(media_id)
        self.meta.get_answers[f"https://graph.facebook.com/v27.0/{media_id}"] = (
            200,
            {"url": url, "mime_type": mimetype, "id": media_id},
        )
        self.media_bytes[url] = content

    def media_message(self, id_, kind, media):
        message = self.message(id_=id_, ts="1799070900", text=None)
        message.update({"type": kind, kind: media})
        return self.envelope({"contacts": [self.contact()], "messages": [message]})

    def test_12_assignee_follows(self):
        """Test 12 (R30): the assignee is a follower, and is made one again
        before a customer message is posted."""
        self.post_webhook(self.M())
        ticket = self.tickets_of(self.p1)
        ticket.user_id = self.agent2
        self.assertIn(self.agent2.partner_id, ticket.message_partner_ids)
        ticket.message_unsubscribe(partner_ids=self.agent2.partner_id.ids)
        self.assertNotIn(self.agent2.partner_id, ticket.message_partner_ids)
        self.post_webhook(self.M(id_="wamid.IN2", text="¿Alguna novedad?"))
        self.assertIn(self.agent2.partner_id, ticket.message_partner_ids)
        copy = self.comments(ticket)[-1]
        self.assertEqual(text_of(copy), "¿Alguna novedad?")
        self.assertIn(self.agent2.partner_id, copy.notification_ids.res_partner_id)

    def test_13_agent_reply_from_discuss(self):
        """Test 13 (R14): an agent's reply in the conversation is sent once and
        kept on the ticket."""
        self.post_webhook(self.M())
        ticket = self.tickets_of(self.p1)
        channel = self.conversation()
        message = channel.with_user(self.agent).message_post(
            body="Ya lo revisamos",
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
        self.env.invalidate_all()
        calls = self.meta.message_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["json"]["to"], "+18095550101")
        self.assertEqual(calls[0]["json"]["text"]["body"], "Ya lo revisamos")
        copy = self.comments(ticket)[-1]
        self.assertEqual(text_of(copy), "Ya lo revisamos")
        self.assertEqual(copy.author_id, self.agent.partner_id)
        self.assertEqual(copy.gateway_type, "whatsapp")
        self.assertEqual(message.gateway_message_id, copy)
        self.assertEqual(ticket.whatsapp_last_message_date, copy.date)
        # a closed ticket gets no copy
        ticket.stage_id = self.stage_done
        count = len(self.comments(ticket))
        channel.with_user(self.agent).message_post(
            body="¿Algo más?", message_type="comment", subtype_xmlid="mail.mt_comment"
        )
        self.assertEqual(len(self.comments(ticket)), count)

    def test_14_send_from_ticket(self):
        """Test 14 (R10, R11, R12): the WhatsApp button opens the composer on
        P1, its number and G1; sending TA sends the ticket's values."""
        # another gateway of the company, which the base rule could pick
        self.env["mail.gateway"].create(
            {
                "name": "Otro",
                "gateway_type": "whatsapp",
                "token": "FIRST",
                "company_id": self.c1.id,
                "whatsapp_from_phone": "100000000000003",
            }
        )
        self.post_webhook(self.M())
        ticket = self.tickets_of(self.p1).with_user(self.agent)
        self.assertTrue(ticket.whatsapp_available)
        action = ticket.action_whatsapp_open_composer()
        composer = (
            self.env["whatsapp.composer"]
            .with_user(self.agent)
            .with_context(**action["context"])
            .create({})
        )
        self.assertEqual(composer.partner_id, self.p1)
        self.assertEqual(composer.phone, "+18095550101")
        self.assertEqual(composer.gateway_id, self.g1)
        composer.template_id = self.ta
        composer.onchange_template_id()
        composer.action_send_whatsapp()
        self.env.invalidate_all()
        body = self.meta.bodies()[-1]
        self.assertEqual(body["template"]["name"], "ticket_assigned")
        parameters = body["template"]["components"][0]["parameters"]
        self.assertEqual(
            [p["text"] for p in parameters], ["Ana Pérez", ticket.number, " "]
        )
        message = self.comments(ticket)[-1]
        self.assertIn(ticket.number, text_of(message))
        self.assertEqual(ticket.whatsapp_channel_id, self.conversation())
        self.assertEqual(ticket.whatsapp_last_message_date, message.date)

    def test_14_composer_gateway_without_conversation(self):
        """R11: a ticket without conversation uses a support gateway of its
        team, before the base rule."""
        self.env["mail.gateway"].create(
            {
                "name": "Ventas",
                "gateway_type": "whatsapp",
                "token": "SALES",
                "company_id": self.c1.id,
                "whatsapp_from_phone": "100000000000004",
            }
        )
        g2 = self.env["mail.gateway"].create(
            {
                "name": "Soporte 2",
                "gateway_type": "whatsapp",
                "token": "SUPPORT2",
                "company_id": self.c1.id,
                "whatsapp_from_phone": "100000000000005",
                "whatsapp_route": "support",
                **LEGAL,
                "whatsapp_ticket_team_id": self.tv.id,
            }
        )
        ticket = self.ticket(team_id=self.tv.id)
        self.assertEqual(self.default_composer(ticket).gateway_id, g2)
        ticket2 = self.ticket()
        self.assertEqual(self.default_composer(ticket2).gateway_id, self.g1)

    def default_composer(self, record):
        return (
            self.env["whatsapp.composer"]
            .with_user(self.agent)
            .with_context(default_res_model=record._name, default_res_id=record.id)
            .create({})
        )

    def test_15_media(self):
        """Test 15 (R31, R24): photos, audio and documents become attachments
        of the ticket; a photo without caption is titled by its type."""
        self.media("555", "image/jpeg", b"\xff\xd8\xff\xe0TEST")
        self.post_webhook(
            self.media_message(
                "wamid.IN1", "image", {"id": "555", "mime_type": "image/jpeg"}
            )
        )
        ticket = self.tickets_of(self.p1)
        self.assertEqual(ticket.name, "Ana Pérez: (imagen)")
        self.assertEqual(ticket.description, "<p>(imagen)</p>")
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)]
        )
        self.assertEqual(attachments.mapped("mimetype"), ["image/jpeg"])
        self.media("556", "audio/ogg", b"OggS\x00\x02TEST")
        self.post_webhook(
            self.media_message(
                "wamid.IN2", "audio", {"id": "556", "mime_type": "audio/ogg"}
            )
        )
        self.assertEqual(self.tickets_of(self.p1), ticket)
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)],
            order="id",
        )
        self.assertEqual(attachments.mapped("mimetype"), ["image/jpeg", "audio/ogg"])
        self.media("557", "application/pdf", b"%PDF-1.4 TEST")
        self.post_webhook(
            self.media_message(
                "wamid.IN3",
                "document",
                {
                    "id": "557",
                    "mime_type": "application/pdf",
                    "filename": "factura.pdf",
                    "caption": "Esta es la factura",
                },
            )
        )
        copy = self.comments(ticket)[-1]
        self.assertEqual(text_of(copy), "Esta es la factura")
        self.assertEqual(copy.attachment_ids.mapped("name"), ["factura.pdf"])
        self.assertIn("factura.pdf", ticket.attachment_ids.mapped("name"))

    @mute_logger(BASE_SERVICE)
    def test_16_failed_download_and_stage(self):
        """Test 16 (R32, R34): a photo that could not be downloaded opens a
        ticket with the base's notice; a customer message keeps the stage."""
        self.meta.get_answers["https://graph.facebook.com/v27.0/555"] = (500, {})
        self.post_webhook(
            self.media_message(
                "wamid.IN1",
                "image",
                {"id": "555", "mime_type": "image/jpeg", "caption": "Pantalla rota"},
            )
        )
        ticket = self.tickets_of(self.p1)
        self.assertEqual(
            ticket.name, "Ana Pérez: Pantalla rota (The image could not be downloaded.)"
        )
        self.assertFalse(
            self.env["ir.attachment"].search(
                [("res_model", "=", "helpdesk.ticket"), ("res_id", "=", ticket.id)]
            )
        )
        ticket.stage_id = self.stage_awaiting
        self.post_webhook(self.M(id_="wamid.IN2", text="¿Y?"))
        self.assertEqual(ticket.stage_id, self.stage_awaiting)
        self.assertEqual(text_of(self.comments(ticket)[-1]), "¿Y?")
