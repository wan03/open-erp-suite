# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Common data of specs/payment_charge_request.md for step 4 (section K,
acceptance tests 66 and 67): the charges' common data, plus the gateway, the
templates and the fake Meta of specs/mail_gateway_whatsapp_document.md 10.1.

All data is fictional. No test opens a network connection: every call of the
gateway modules goes to the fake Meta, and an unforeseen URL fails the test.
"""

import json
from contextlib import contextmanager
from datetime import datetime, timezone
from unittest.mock import patch

import requests

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.mail_gateway_whatsapp_document.tests.common import (
    FakeMeta,
    WhatsAppCommon,
)
from odoo.addons.payment_charge_request.tests.common import (
    LANG,
    TZ,
    ChargeCommon,
)

CHARGE = "payment.charge.request"
JUAN_DIGITS = "18295550102"
JUAN_BSUID = "DO.2000000000000000002"


def epoch(moment):
    """Seconds since 1970 of a UTC moment written "YYYY-MM-DD HH:MM:SS"."""
    value = datetime.strptime(moment, "%Y-%m-%d %H:%M:%S")
    return str(int(value.replace(tzinfo=timezone.utc).timestamp()))


class ChargeWhatsAppCommon(ChargeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            [
                "mail_gateway",
                "mail_gateway_whatsapp",
                "mail_gateway_whatsapp_document",
                "payment_charge_request_whatsapp",
            ],
            [LANG],
            overwrite=True,
        )
        gateway_user = cls.env.ref("mail_gateway.gateway_user")
        # Marta is the WhatsApp agent of the common data (step 4 tests).
        cls.marta.group_ids = [Command.link(gateway_user.id)]
        cls.hook = new_test_user(
            cls.env,
            login="wa.hook",
            name="Webhook",
            groups="base.group_user,mail_gateway.gateway_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
            tz=TZ,
            lang=LANG,
        )
        # The gateways of the tests are named (WA spec 10.1): demo ones go.
        cls.env["mail.gateway"].sudo().search(
            [("gateway_type", "=", "whatsapp")]
        ).unlink()
        cls.gateway = cls._create_gateway("Ventas", cls.company)
        cls.consent_juan = cls.env["mail.whatsapp.consent"].create(
            {
                "company_id": cls.company.id,
                "phone_sanitized": f"+{JUAN_DIGITS}",
                "state": "opt_in",
                "source": "web_form",
            }
        )
        # R98: a template on charges, with the link and the formatted amount.
        cls.link_template = cls._charge_template(
            "Enlace de cobro",
            "Hola {{1}}, puede pagar {{2}} por {{3}} aquí: {{4}}",
            "300000000000101",
            ["partner_id.name", "description", "amount_display", "public_url"],
            template_name="charge_link",
        )
        # R99a: the reminder template.
        cls.reminder_template = cls._charge_template(
            "Recordatorio de cobro",
            "Hola {{1}}, le recordamos el pago de {{2}} por {{3}}: {{4}}",
            "300000000000102",
            ["partner_id.name", "description", "amount_display", "public_url"],
            template_name="charge_reminder",
        )

    @classmethod
    def _create_gateway(cls, name, company, suffix=""):
        return (
            cls.env["mail.gateway"]
            .sudo()
            .create(
                {
                    "name": name,
                    "gateway_type": "whatsapp",
                    "token": f"TEST-TOKEN{suffix}",
                    "webhook_key": f"wa-test-key{suffix}",
                    "webhook_secret": "test-app-secret",
                    "whatsapp_security_key": "verify-me",
                    "whatsapp_from_phone": f"10000000000000{suffix or 1}",
                    "whatsapp_account_id": "200000000000001",
                    "whatsapp_version": "27.0",
                    "company_id": company.id if company else False,
                    "member_ids": [Command.set(cls.marta.ids)],
                    "webhook_user_id": cls.hook.id,
                    "integrated_webhook_state": "integrated",
                }
            )
        )

    @classmethod
    def _charge_template(
        cls, name, body, uid, fields, template_name=None, state="approved"
    ):
        template = (
            cls.env["mail.whatsapp.template"]
            .sudo()
            .create(
                {
                    "name": name,
                    "category": "utility",
                    "language": "es",
                    "body": body,
                    "model_id": cls.env["ir.model"]._get_id(CHARGE),
                    "gateway_id": cls.gateway.id,
                    "variable_ids": [
                        Command.create(
                            {
                                "name": f"{{{{{index}}}}}",
                                "line_type": "body",
                                "field_name": field,
                            }
                        )
                        for index, field in enumerate(fields, start=1)
                    ],
                }
            )
        )
        template.write(
            {
                "state": state,
                "is_supported": True,
                "template_uid": uid,
                "template_name": template_name or template.template_name,
            }
        )
        return template

    def setUp(self):
        super().setUp()
        self.meta = FakeMeta(real_get=requests.get, real_post=requests.post)
        post_patch = patch("requests.post", side_effect=self.meta.post)
        get_patch = patch("requests.get", side_effect=self.meta.get)
        post_patch.start()
        get_patch.start()
        self.addCleanup(post_patch.stop)
        self.addCleanup(get_patch.stop)

    def tearDown(self):
        self.assertEqual(self.meta.unexpected, [], "Unforeseen URL called")
        super().tearDown()

    # ------------------------------------------------------------------ WhatsApp

    def incoming(self, moment, text="Hola", wamid="wamid.IN1", digits=JUAN_DIGITS):
        """Juan writes on WhatsApp at `moment` (UTC): the service window opens
        for 24 hours (WA R20)."""
        payload = WhatsAppCommon.envelope(
            {
                "contacts": [
                    WhatsAppCommon.contact(digits, name="Juan", user_id=JUAN_BSUID)
                ],
                "messages": [
                    WhatsAppCommon.message(
                        digits, wamid, epoch(moment), text, user_id=JUAN_BSUID
                    )
                ],
            }
        )
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
        response = self.url_open(
            "/gateway/whatsapp/wa-test-key/update",
            data=body,
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": WhatsAppCommon.sign(body),
            },
        )
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()

    @contextmanager
    def assertNoCall(self):
        before = len(self.meta.calls)
        yield
        self.assertEqual(len(self.meta.calls), before, "Unexpected HTTP call")

    def open_composer(self, charge, user=None):
        """R97: "Send by WhatsApp" on the charge, as the client opens it."""
        user = user or self.marta
        action = charge.with_user(user).action_send_whatsapp()
        self.assertEqual(action["res_model"], "whatsapp.composer")
        context = dict(action.get("context") or {})
        return (
            self.env["whatsapp.composer"].with_user(user).with_context(**context)
        ).create({})

    def gateway_notification(self, message):
        return message.sudo().notification_ids.filtered(
            lambda n: n.notification_type == "gateway"
        )

    def whatsapp_messages(self, record):
        return (
            record.sudo()
            .message_ids.filtered(lambda m: m.gateway_type == "whatsapp")
            .sorted("id")
        )

    def set_reminder_channel(self, channel, template=None):
        values = {"charge_reminder_channel": channel}
        if template is not None:
            values["charge_reminder_whatsapp_template_id"] = template.id
        self.set_settings(**values)
