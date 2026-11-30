# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spec 10.2: the webhook endpoint (R1-R8, R20, R46, R47, R58)."""

from datetime import datetime

from odoo.tests import tagged
from odoo.tools import html2plaintext, mute_logger

from .common import BSUID_P1, PHONE_P1, WhatsAppCommon

CONTROLLER_LOG = "odoo.addons.mail_gateway_whatsapp_document.controllers.main"
SERVICE_LOG = "odoo.addons.mail_gateway_whatsapp_document.models.mail_gateway_whatsapp"


def text_of(message):
    return html2plaintext(message.body or "").strip()


@tagged("post_install", "-at_install")
class TestWebhook(WhatsAppCommon):
    @mute_logger(CONTROLLER_LOG)
    def test_01_signature(self):
        """Test 1 (R1): constant-time HMAC check, 403 when missing, wrong or
        without secret."""
        body = b'{"object":"whatsapp_business_account","entry":[]}'
        good = "sha256=c84a394cc475525991e78ff16e430b02e47f953877d2af0ade26956ce6f384dc"
        self.assertEqual(self.sign(body), good)
        response = self.post_webhook(raw=body, signature=good)
        self.assertEqual(response.status_code, 200)
        other = (
            "sha256=427319d9da742e75b6d633ec37fe8951457dd74f4362f2f7f3024b7047b06d2b"
        )
        self.assertEqual(self.post_webhook(raw=body, signature=other).status_code, 403)
        self.assertEqual(self.post_webhook(raw=body, signature=False).status_code, 403)
        count = self.env["mail.message"].search_count([])
        response = self.post_webhook(self.M(), signature="sha256=0000")
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.env["mail.message"].search_count([]), count)
        self.g1.webhook_secret = False
        response = self.post_webhook(raw=body, signature=good)
        self.assertEqual(response.status_code, 403)

    @mute_logger(CONTROLLER_LOG)
    def test_02_unknown_key_and_bad_json(self):
        """Test 2 (R2): unknown key gives 404, a body that is not JSON 400."""
        response = self.post_webhook(self.M(), key="no-such-key")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(self.conversation())
        response = self.post_webhook(raw=b"not json")
        self.assertEqual(response.status_code, 400)

    @mute_logger(CONTROLLER_LOG)
    def test_03_handshake(self):
        """Test 3 (R4): the handshake is answered when pending and when
        integrated; a wrong verify token gets 403."""
        self.g1.set_webhook()
        self.assertEqual(self.g1.integrated_webhook_state, "pending")
        url = (
            "/gateway/whatsapp/wa-test-key/update?hub.mode=subscribe"
            "&hub.verify_token={}&hub.challenge=1158201444"
        )
        response = self.url_open(url.format("verify-me"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, "1158201444")
        self.env.invalidate_all()
        self.assertEqual(self.g1.integrated_webhook_state, "integrated")
        response = self.url_open(url.format("verify-me"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text, "1158201444")
        response = self.url_open(url.format("wrong"))
        self.assertEqual(response.status_code, 403)
        response = self.url_open(
            "/gateway/whatsapp/no-such-key/update?hub.mode=subscribe"
            "&hub.verify_token=verify-me&hub.challenge=1"
        )
        self.assertEqual(response.status_code, 403)

    def test_04_incoming_text_and_duplicate(self):
        """Test 4 (R3, R5, R20, R58): incoming text creates the conversation with
        the BSUID and last incoming time; a repeated wamid is skipped."""
        response = self.post_webhook(self.M())
        self.assertEqual(response.status_code, 200)
        channel = self.conversation()
        self.assertEqual(len(channel), 1)
        self.assertEqual(channel.whatsapp_user_id, BSUID_P1)
        self.assertEqual(
            channel.whatsapp_last_inbound_date, datetime(2026, 12, 1, 10, 0, 0)
        )
        messages = self.comments(channel)
        self.assertEqual(len(messages), 1)
        self.assertEqual(text_of(messages), "Hola")
        self.assertEqual(messages.author_id, self.p1)
        self.assertEqual(messages.whatsapp_wamid, "wamid.IN1")
        response = self.post_webhook(self.M())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.comments(channel)), 1)

    @mute_logger(SERVICE_LOG)
    def test_05_batch_isolation_media_failure(self):
        """Test 5 (R3, R47): a media download error keeps the caption and does
        not stop the next message of the batch."""
        self.meta.get_answers["https://graph.facebook.com/v27.0/555"] = (500, {})
        image = self.message(id_="wamid.IN2", text=None)
        image.update(
            {
                "type": "image",
                "image": {"id": "555", "mime_type": "image/jpeg", "caption": "Foto"},
            }
        )
        payload = self.envelope(
            {
                "contacts": [self.contact()],
                "messages": [image, self.message(id_="wamid.IN3", text="Sigue")],
            }
        )
        self.assertEqual(self.post_webhook(payload).status_code, 200)
        messages = self.comments(self.conversation())
        self.assertEqual(
            [text_of(m) for m in messages],
            ["Foto (The image could not be downloaded.)", "Sigue"],
        )
        self.assertFalse(messages[0].attachment_ids)

    @mute_logger(SERVICE_LOG)
    def test_06_bsuid_only_user(self):
        """Test 6 (R5, R6, R7, R8): a user known only by BSUID gets a
        conversation under that BSUID and a guest author; a message with no
        identity is skipped without failing the batch."""
        bsuid = "DO.1000000000000000009"
        payload = self.envelope(
            {
                "contacts": [
                    {
                        "profile": {"name": "Carla", "username": "carla.r"},
                        "user_id": bsuid,
                    }
                ],
                "messages": [self.message(from_=False, id_="wamid.IN4", user_id=bsuid)],
            }
        )
        self.assertEqual(self.post_webhook(payload).status_code, 200)
        channel = self.conversation(token=bsuid)
        self.assertEqual(len(channel), 1)
        message = self.comments(channel)
        self.assertFalse(message.author_id)
        self.assertEqual(message.author_guest_id.name, "Carla")
        payload = self.envelope(
            {
                "contacts": [self.contact()],
                "messages": [
                    self.message(from_=False, id_="wamid.NOID", user_id=False),
                    self.message(id_="wamid.IN5"),
                ],
            }
        )
        self.assertEqual(self.post_webhook(payload).status_code, 200)
        self.assertEqual(
            self.comments(self.conversation()).mapped("whatsapp_wamid"),
            ["wamid.IN5"],
        )

    @mute_logger(SERVICE_LOG)
    def test_07_routing_by_phone_number_id(self):
        """Test 7 (R4a): an update is handled by the gateway of its phone
        number ID; an unknown phone number ID is ignored."""
        g2 = self.g1.copy(
            {
                "name": "Second",
                "token": "TEST-TOKEN-2",
                "webhook_key": "wa-test-key-2",
                "whatsapp_from_phone": "100000000000002",
                "company_id": self.c2.id,
                "integrated_webhook_state": "integrated",
            }
        )
        response = self.post_webhook(self.M(phone_number_id="100000000000002"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.conversation())
        self.assertTrue(self.conversation(gateway=g2))
        count = self.env["discuss.channel"].search_count([])
        response = self.post_webhook(
            self.M(id_="wamid.IN99", phone_number_id="100000000000999")
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.env["discuss.channel"].search_count([]), count)

    def test_08_message_types(self):
        """Test 8 (R47): button, interactive, reaction, removed reaction and
        unsupported messages."""
        self.send_template(self.p1, self.t1)  # test 11: wamid.OUT1
        channel = self.conversation()
        out1 = channel.message_ids.filtered(
            lambda m: "wamid.OUT1"
            in m.notification_ids.mapped("gateway_message_id")
        )
        self.assertEqual(len(out1), 1)
        cases = [
            (
                "wamid.IN20",
                {
                    "type": "button",
                    "button": {"text": "Sí, llámenme", "payload": "Sí, llámenme"},
                },
            ),
            (
                "wamid.IN21",
                {
                    "type": "interactive",
                    "interactive": {
                        "type": "button_reply",
                        "button_reply": {"id": "b1", "title": "Mañana"},
                    },
                },
            ),
            (
                "wamid.IN22",
                {
                    "type": "reaction",
                    "reaction": {"message_id": "wamid.OUT1", "emoji": "👍"},
                },
            ),
            (
                "wamid.IN23",
                {"type": "reaction", "reaction": {"message_id": "wamid.OUT1"}},
            ),
            (
                "wamid.IN24",
                {"type": "unsupported", "unsupported": {"type": "edit"}},
            ),
        ]
        for wamid, extra in cases:
            message = self.message(id_=wamid, text=None)
            message.update(extra)
            payload = self.envelope(
                {"contacts": [self.contact()], "messages": [message]}
            )
            self.assertEqual(self.post_webhook(payload).status_code, 200)
        incoming = self.comments(channel).filtered("whatsapp_wamid")
        by_wamid = {m.whatsapp_wamid: m for m in incoming}
        self.assertEqual(text_of(by_wamid["wamid.IN20"]), "Sí, llámenme")
        self.assertEqual(text_of(by_wamid["wamid.IN21"]), "Mañana")
        self.assertEqual(text_of(by_wamid["wamid.IN22"]), "👍")
        self.assertEqual(by_wamid["wamid.IN22"].parent_id, out1)
        self.assertNotIn("wamid.IN23", by_wamid)
        self.assertEqual(
            text_of(by_wamid["wamid.IN24"]),
            "(Message of type edit that cannot be shown here.)",
        )

    def test_08b_contacts_and_system(self):
        """R47: shared contacts are listed; system messages stay in the
        conversation."""
        message = self.message(id_="wamid.IN30", text=None)
        message.update(
            {
                "type": "contacts",
                "contacts": [
                    {
                        "name": {"formatted_name": "Pedro Ruiz"},
                        "phones": [
                            {"phone": "+1 809 555 0103"},
                            {"phone": "+1 809 555 0104"},
                        ],
                    }
                ],
            }
        )
        payload = self.envelope({"contacts": [self.contact()], "messages": [message]})
        self.assertEqual(self.post_webhook(payload).status_code, 200)
        message = self.comments(self.conversation())
        self.assertEqual(
            text_of(message), "Pedro Ruiz: +1 809 555 0103, +1 809 555 0104"
        )

    def test_44_incoming_errors(self):
        """Test 44 (R46): the errors of an incoming message are appended."""
        errors = [
            {
                "code": 131052,
                "title": "Media download error",
                "message": "Media download error",
                "error_data": {"details": "Could not download"},
            }
        ]
        payload = self.M(text="Mire", errors=errors)
        self.assertEqual(self.post_webhook(payload).status_code, 200)
        self.assertEqual(
            text_of(self.comments(self.conversation())),
            "Mire (WhatsApp could not deliver part of this message: "
            "[131052] Could not download)",
        )

    def test_r7_bsuid_on_contact_link(self):
        """R5, R7: the BSUID is stored on the contact link, which then finds the
        author of a message that comes with the BSUID only."""
        self.post_webhook(self.M())
        link = self.p1.gateway_channel_ids.filtered(lambda r: r.gateway_id == self.g1)
        self.assertEqual(link.gateway_token, PHONE_P1)
        self.assertEqual(link.whatsapp_user_id, BSUID_P1)
        payload = self.envelope(
            {
                "contacts": [self.contact(from_=False)],
                "messages": [self.message(from_=False, id_="wamid.IN40")],
            }
        )
        self.post_webhook(payload)
        # R6: found by whatsapp_user_id, not a new BSUID conversation
        self.assertFalse(self.conversation(token=BSUID_P1))
        message = self.comments(self.conversation())[-1]
        self.assertEqual(message.whatsapp_wamid, "wamid.IN40")
        self.assertEqual(message.author_id, self.p1)
