# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec 10.3, 10.8 and 10.9: sending, window, templates (R9-R29, R59)."""

import base64
from datetime import datetime

from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, freeze_time, tagged
from odoo.tools import html2plaintext

from .common import PHONE_P1, WhatsAppCommon

WINDOW_REASON = (
    "The 24-hour service window is closed. Send an approved template instead."
)


@tagged("post_install", "-at_install")
@freeze_time("2026-12-01 12:00:00")
class TestSend(WhatsAppCommon):
    def _incoming(self, **kw):
        self.assertEqual(self.post_webhook(self.M(**kw)).status_code, 200)
        return self.conversation()

    def _post_in_discuss(self, channel, body, user=None):
        message = (
            channel.with_user(user or self.agent)
            .with_context(mail_post_autofollow_author_skip=True)
            .message_post(
                body=body, message_type="comment", subtype_xmlid="mail.mt_comment"
            )
        )
        self.env.invalidate_all()
        return message

    def test_09_recipient_field(self):
        """Test 9 (R9): `to` carries a + and the digits; a BSUID conversation is
        addressed with `recipient`."""
        channel = self._incoming()
        self._post_in_discuss(channel, "Gracias")
        self.assertEqual(
            self.meta.bodies()[-1],
            {
                "messaging_product": "whatsapp",
                "recipient_type": "individual",
                "to": "+18095550101",
                "type": "text",
                "text": {"preview_url": False, "body": "Gracias"},
            },
        )
        bsuid = "DO.1000000000000000009"
        payload = self.envelope(
            {
                "contacts": [{"profile": {"name": "Carla"}, "user_id": bsuid}],
                "messages": [self.message(from_=False, id_="wamid.IN4", user_id=bsuid)],
            }
        )
        self.post_webhook(payload)
        bsuid_channel = self.conversation(token=bsuid)
        self._post_in_discuss(bsuid_channel, "Hola Carla")
        body = self.meta.bodies()[-1]
        self.assertEqual(body["recipient"], bsuid)
        self.assertNotIn("to", body)

    def test_09b_authentication_template_to_bsuid(self):
        """R9: an authentication template is never sent to a BSUID."""
        bsuid = "DO.1000000000000000009"
        payload = self.envelope(
            {
                "contacts": [{"profile": {"name": "Carla"}, "user_id": bsuid}],
                "messages": [self.message(from_=False, id_="wamid.IN4", user_id=bsuid)],
            }
        )
        self.post_webhook(payload)
        channel = self.conversation(token=bsuid)
        code = self._template(
            "Codigo", "authentication", "Su código es {{1}}.", "300000000000009"
        )
        with self.assertNoCall():
            message = (
                channel.with_user(self.agent)
                .with_context(whatsapp_template_id=code.id)
                .message_post(
                    body="Su código",
                    message_type="comment",
                    subtype_xmlid="mail.mt_comment",
                )
            )
        notification = self.gateway_notifications(message)
        self.assertEqual(notification.notification_status, "exception")
        self.assertIn("phone number", notification.failure_reason)

    def test_10_service_window(self):
        """Test 10 (R20, R21, R22): the window lasts 24 hours from the last
        incoming message, on every path."""
        channel = self._incoming()
        with freeze_time("2026-12-02 09:59:59"):
            composer = self.composer(self.p1, body="¿Le sirve mañana?")
            self.assertTrue(composer.window_open)
            self.assertEqual(
                composer.window_summary,
                "Free messages allowed until 12/02/2026 06:00:00",
            )
            self.assertFalse(composer.is_required_template)
            composer.action_send_whatsapp()
            self.env.invalidate_all()
            self.assertEqual(len(self.meta.message_calls()), 1)
            message = self.comments(self.p1)[-1]
            self.assertIn("¿Le sirve mañana?", message.body)
            notification = self.gateway_notifications(message)
            self.assertEqual(notification.notification_status, "sent")
            self.assertEqual(notification.gateway_message_id, "wamid.OUT1")
        with freeze_time("2026-12-02 10:00:00"):
            composer = self.composer(self.p1, body="¿Le sirve mañana?")
            self.assertFalse(composer.window_open)
            self.assertEqual(
                composer.window_summary,
                "Only an approved template can be sent: the customer has not "
                "written in the last 24 hours.",
            )
            self.assertTrue(composer.is_required_template)
            with self.assertNoCall():
                message = self._post_in_discuss(channel, "¿Le sirve mañana?")
            notification = self.gateway_notifications(message)
            self.assertEqual(notification.notification_status, "exception")
            self.assertEqual(notification.failure_type, "unknown")
            self.assertEqual(notification.whatsapp_error_code, 131047)
            self.assertEqual(notification.failure_reason, WINDOW_REASON)
        with freeze_time("2026-12-01 20:00:00"):
            self._post_in_discuss(channel, "Hasta mañana")
        self.assertEqual(
            channel.whatsapp_last_inbound_date, datetime(2026, 12, 1, 10, 0, 0)
        )
        with freeze_time("2026-12-02 10:30:00"):
            self.assertFalse(self.composer(self.p1).window_open)

    def test_11_send_template_from_contact(self):
        """Test 11 (R10, R13, R26, R41): the template is posted on the contact and
        on the conversation, both notifications carry the wamid."""
        self.send_template(self.p1, self.t1)
        self.assertEqual(
            self.meta.bodies(),
            [
                {
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": "+18095550101",
                    "type": "template",
                    "template": {
                        "name": "order_ready",
                        "language": {"code": "es"},
                        "components": [
                            {
                                "type": "body",
                                "parameters": [{"type": "text", "text": "Ana Pérez"}],
                            }
                        ],
                    },
                }
            ],
        )
        message = self.comments(self.p1)[-1]
        self.assertEqual(
            html2plaintext(message.body).strip(),
            "Hola Ana Pérez, su pedido está listo.",
        )
        self.assertEqual(message.gateway_type, "whatsapp")
        self.assertEqual(message.subtype_id, self.env.ref("mail.mt_comment"))
        notification = self.gateway_notifications(message)
        self.assertEqual(notification.notification_status, "sent")
        self.assertEqual(notification.gateway_message_id, "wamid.OUT1")
        channel = self.conversation()
        self.assertEqual(len(channel), 1)
        channel_message = self.comments(channel)
        self.assertEqual(len(channel_message), 1)
        channel_notification = self.gateway_notifications(channel_message)
        self.assertEqual(channel_notification.gateway_message_id, "wamid.OUT1")
        self.assertNotEqual(channel_notification, notification)
        self.assertEqual(channel.whatsapp_document_model, "res.partner")
        self.assertEqual(channel.whatsapp_document_id, self.p1.id)
        self.assertEqual(channel.whatsapp_document_date, datetime(2026, 12, 1, 12))
        links = self.p1.gateway_channel_ids.filtered(lambda r: r.gateway_id == self.g1)
        self.assertEqual(links.gateway_token, PHONE_P1)

    def test_12_contact_link_locks_number(self):
        """Test 12 (R13): an existing contact link fixes the number."""
        self.env["res.partner.gateway.channel"].create(
            {
                "partner_id": self.p1.id,
                "gateway_id": self.g1.id,
                "gateway_token": PHONE_P1,
            }
        )
        self.p1.phone = "+1 809 555 0177"
        composer = self.composer(self.p1)
        self.assertEqual(composer.phone, "+18095550101")
        self.assertTrue(composer.phone_readonly)
        self.send_template(self.p1, self.t1)
        self.assertEqual(self.meta.bodies()[-1]["to"], "+18095550101")
        self.assertEqual(len(self.p1.gateway_channel_ids), 1)

    def test_13_parameter_order(self):
        """Test 13 (R27): parameters follow the numeric order of placeholders."""
        salesperson = self.env["res.users"].create({"name": "v10", "login": "v10"})
        category = self.env["res.partner.category"].create({"name": "v11"})
        fields = [
            "name",
            "ref",
            "street",
            "street2",
            "city",
            "zip",
            "function",
            "email",
            "company_name",
        ]
        values = {field: f"v{index}" for index, field in enumerate(fields, start=1)}
        values.update(
            {
                "phone": "+1 809 555 0199",
                "user_id": salesperson.id,
                "category_id": [(6, 0, category.ids)],
            }
        )
        partner = self.env["res.partner"].create(values)
        fields += ["user_id.name", "category_id.name"]
        self.env["mail.whatsapp.consent"].create(
            {"phone_sanitized": "+18095550199", "state": "opt_in", "source": "other"}
        )
        bindings = {f"{{{{{i}}}}}": field for i, field in enumerate(fields, start=1)}
        template = self._template(
            "Once",
            "utility",
            " ".join(f"{{{{{i}}}}}" for i in range(1, 12)),
            "300000000000011",
            fields=bindings,
        )
        self.send_template(partner, template)
        parameters = self.meta.bodies()[-1]["template"]["components"][0]["parameters"]
        self.assertEqual(
            [p["text"] for p in parameters], [f"v{i}" for i in range(1, 12)]
        )
        message = self.comments(partner)[-1]
        self.assertEqual(
            html2plaintext(message.body).strip(),
            " ".join(f"v{i}" for i in range(1, 12)),
        )

    def test_14_document_link_needs_portal(self):
        """Test 14 (R25): a document-link variable needs a portal page."""
        with self.assertRaisesRegex(
            ValidationError, "This model has no customer portal page."
        ):
            self._template(
                "Enlace",
                "utility",
                "Hola {{1}}: {{2}}",
                "300000000000012",
                fields={"{{1}}": "name", "{{2}}": "document_link"},
            )

    def test_15_template_status_webhook(self):
        """Test 15 (R28, R29): template events and template errors change the
        template's state."""

        def event(name, template_id=300000000000001):
            return self.envelope(
                {
                    "event": name,
                    "message_template_id": template_id,
                    "message_template_name": "order_ready",
                    "message_template_language": "es",
                    "reason": None,
                },
                field="message_template_status_update",
            )

        self.assertEqual(self.post_webhook(event("PAUSED")).status_code, 200)
        self.assertEqual(self.t1.state, "paused")
        self.assertNotIn(self.t1, self.composer(self.p1).available_template_ids)
        self.post_webhook(event("APPROVED"))
        self.assertEqual(self.t1.state, "approved")
        self.assertIn(self.t1, self.composer(self.p1).available_template_ids)
        self.post_webhook(event("FLAGGED"))
        self.assertEqual(self.t1.state, "approved")
        self.post_webhook(event("PAUSED", 999))
        self.assertEqual(self.t1.state, "approved")
        self.meta.queue_error(132016, "Template disabled", "Disabled")
        self.send_template(self.p1, self.t2)
        self.assertEqual(self.t2.state, "disabled")

    def test_16_media_outside_window(self):
        """Test 16 (R14, R21): outside the window the template is sent but the
        attachment is not."""
        with freeze_time("2026-12-02 12:00:00"):
            attachment = (
                self.env["ir.attachment"]
                .with_user(self.agent)
                .create(
                    {
                        "name": "pedido.pdf",
                        "raw": b"%PDF-1.4 test",
                        "mimetype": "application/pdf",
                        "res_model": "whatsapp.composer",
                    }
                )
            )
            self.send_template(
                self.p1, self.t1, attachment_ids=[(6, 0, attachment.ids)]
            )
            self.assertEqual(len(self.meta.message_calls()), 1)
            self.assertEqual(self.meta.bodies()[0]["type"], "template")
            self.assertFalse(self.meta.media_calls())
            messages = self.comments(self.p1)
            template_message = messages.filtered(lambda m: not m.attachment_ids)
            media_message = messages.filtered("attachment_ids")
            self.assertEqual(
                self.gateway_notifications(template_message).notification_status,
                "sent",
            )
            notification = self.gateway_notifications(media_message)
            self.assertEqual(notification.notification_status, "exception")
            self.assertEqual(notification.whatsapp_error_code, 131047)

    def test_16b_media_inside_window(self):
        """R14: inside the window the attachment is sent after the text."""
        self._incoming()
        attachment = (
            self.env["ir.attachment"]
            .with_user(self.agent)
            .create(
                {
                    "name": "pedido.pdf",
                    "datas": base64.b64encode(b"%PDF-1.4 test"),
                    "mimetype": "application/pdf",
                    "res_model": "whatsapp.composer",
                }
            )
        )
        composer = self.composer(
            self.p1, body="Su pedido", attachment_ids=[(6, 0, attachment.ids)]
        )
        composer.action_send_whatsapp()
        bodies = self.meta.bodies()
        self.assertEqual([b["type"] for b in bodies], ["text", "document"])
        self.assertEqual(bodies[1]["document"]["filename"], "pedido.pdf")
        self.assertEqual(len(self.meta.media_calls()), 1)

    def test_22_composer_requires_template_when_closed(self):
        """R22: the template field is required when the window is closed."""
        form = Form(
            self.env["whatsapp.composer"]
            .with_user(self.agent)
            .with_context(default_res_model="res.partner", default_res_id=self.p1.id)
        )
        self.assertTrue(form._get_modifier("template_id", "required"))
        form.template_id = self.t1
        composer = form.save()
        self.assertEqual(composer.body, "Hola Ana Pérez, su pedido está listo.")

    def test_40_version(self):
        """Test 40 (R59): new gateways use 27.0; old versions show a warning."""
        gateway = self.env["mail.gateway"].create(
            {"name": "New", "gateway_type": "whatsapp", "token": "NEW-TOKEN"}
        )
        self.assertEqual(gateway.whatsapp_version, "27.0")
        self.assertFalse(gateway.whatsapp_version_warning)
        gateway.whatsapp_version = "23.0"
        self.assertIn("2027-10-08", gateway.whatsapp_version_warning)
        gateway.whatsapp_version = "24.0"
        self.assertFalse(gateway.whatsapp_version_warning)

    def test_41_composer_creates_nothing(self):
        """Test 41 (R15, R16): opening the composer creates neither a contact
        link nor a conversation; the contact form has the button for agents."""
        links = self.env["res.partner.gateway.channel"].search_count([])
        channels = self.env["discuss.channel"].search_count([])
        composer = self.composer(self.p2)
        self.assertEqual(composer.partner_id, self.p2)
        self.assertEqual(composer.phone, "+18095550102")
        self.assertEqual(
            self.env["res.partner.gateway.channel"].search_count([]), links
        )
        self.assertEqual(self.env["discuss.channel"].search_count([]), channels)
        arch = (
            self.env["res.partner"]
            .with_user(self.agent)
            .get_view(self.env.ref("base.view_partner_form").id, "form")["arch"]
        )
        self.assertIn('name="action_whatsapp_open_composer"', arch)
        arch = (
            self.env["res.partner"]
            .with_user(self.plain)
            .get_view(self.env.ref("base.view_partner_form").id, "form")["arch"]
        )
        self.assertNotIn('name="action_whatsapp_open_composer"', arch)
        self.assertTrue(self.p1.with_user(self.agent).whatsapp_available)
        action = self.p1.with_user(self.agent).action_whatsapp_open_composer()
        self.assertEqual(action["res_model"], "whatsapp.composer")
        self.assertEqual(action["context"]["default_res_id"], self.p1.id)

    def test_42_meta_window_refusal(self):
        """Test 42 (R24): Meta's own 131047 fails the message and keeps the last
        incoming time."""
        channel = self._incoming()
        self.meta.queue_error(131047, "Re-engagement message", "More than 24 hours")
        message = self._post_in_discuss(channel, "Hola")
        notification = self.gateway_notifications(message)
        self.assertEqual(notification.notification_status, "exception")
        self.assertEqual(notification.failure_reason, "[131047] More than 24 hours")
        self.assertEqual(notification.whatsapp_error_code, 131047)
        self.assertFalse(notification.whatsapp_next_retry_date)
        self.assertEqual(
            channel.whatsapp_last_inbound_date, datetime(2026, 12, 1, 10, 0, 0)
        )

    def test_r11_invalid_number_blocks(self):
        """R11: a number that cannot be normalised blocks sending."""
        partner = self.env["res.partner"].create({"name": "Sin número", "phone": "12"})
        composer = self.composer(partner, template_id=self.t1.id)
        self.assertEqual(
            composer.block_reason, "This phone number is not valid for WhatsApp."
        )
        with self.assertRaises(UserError), self.assertNoCall():
            composer.action_send_whatsapp()
