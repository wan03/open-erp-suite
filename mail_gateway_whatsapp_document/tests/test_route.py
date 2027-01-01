# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""S1-R1 and S1-R5 of specs/mail_gateway_whatsapp_helpdesk.md: one route per
gateway decides what a message that reaches no document creates."""

from types import SimpleNamespace
from unittest.mock import patch

from lxml import etree

from odoo.tests import freeze_time, tagged

from .common import WhatsAppCommon


@tagged("post_install", "-at_install")
@freeze_time("2026-12-01 12:00:00")
class TestRoute(WhatsAppCommon):
    def test_s1_r1_route_field(self):
        """S1-R1: a required selection, ``none`` by default, holding one value."""
        field = self.env["mail.gateway"]._fields["whatsapp_route"]
        self.assertEqual(field.type, "selection")
        self.assertTrue(field.required)
        values = dict(field._description_selection(self.env))
        self.assertEqual(values["none"], "Only in the conversation")
        self.assertEqual(self.g1.whatsapp_route, "none")
        gateway = self.env["mail.gateway"].create(
            {"name": "Otro", "gateway_type": "whatsapp", "token": "OTHER"}
        )
        self.assertEqual(gateway.whatsapp_route, "none")

    def test_s1_r1_none_copies_nowhere(self):
        """S1-R1: with route ``none`` a message from a new number stays only in
        the conversation."""
        self.post_webhook(self.M(from_="18095550199", id_="wamid.IN12", user_id=False))
        channel = self.conversation(token="18095550199")
        message = self.comments(channel)[-1]
        self.assertEqual(message.whatsapp_wamid, "wamid.IN12")
        self.assertFalse(message.gateway_message_id)
        self.assertFalse(channel.whatsapp_document_model)

    def test_s1_r1_only_the_route_handler_runs(self):
        """S1-R1: step 3 calls the handler of the gateway's route only, and
        nothing for ``none`` or for a value without handler."""
        Service = self.env["mail.gateway.whatsapp"]
        calls = []

        def handler(route):
            def run(self, gateway, *args):
                calls.append(route)
                return f"document of {route}"

            return run

        cls = type(Service)
        with (
            patch.object(
                cls, "_whatsapp_incoming_document_one", handler("one"), create=True
            ),
            patch.object(
                cls, "_whatsapp_incoming_document_two", handler("two"), create=True
            ),
        ):
            args = (None, None, "", "", {})
            result = Service._whatsapp_incoming_document(
                SimpleNamespace(whatsapp_route="two"), *args
            )
            self.assertEqual(result, "document of two")
            self.assertEqual(calls, ["two"])
            for route in ("none", "three", False):
                self.assertIsNone(
                    Service._whatsapp_incoming_document(
                        SimpleNamespace(whatsapp_route=route), *args
                    )
                )
            self.assertEqual(calls, ["two"])

    def test_s1_r5_form(self):
        """S1-R5: the route is at the top of the WhatsApp page, with its help."""
        arch = self.env["mail.gateway"].get_view(
            self.env.ref("mail_gateway_whatsapp_document.mail_gateway_form_view").id,
            "form",
        )["arch"]
        page = etree.fromstring(arch).xpath("//page[@name='whatsapp_document']")[0]
        first = page.xpath(".//field")[0]
        self.assertEqual(first.get("name"), "whatsapp_route")
        help_text = self.env["mail.gateway"]._fields["whatsapp_route"].help
        self.assertEqual(
            help_text,
            "One number serves sales or support, never both. For both, use two "
            "numbers.",
        )
