# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Common data of the WhatsApp bridge tests (specs/sign_oca_workflow.md,
acceptance tests 71-75): gateway G1, the authentication template
`codigo_firma`, P1's WhatsApp consent and the fake Meta of
mail_gateway_whatsapp_document's tests.

Everything is fictional: example.com addresses, 555 numbers, made-up ids.
"""

import hashlib
import hmac
import json
from contextlib import contextmanager
from unittest.mock import patch

import requests

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.mail_gateway_whatsapp_document.tests.common import FakeMeta
from odoo.addons.sign_oca_workflow.tests.common import LANG
from odoo.addons.sign_oca_workflow.tests.test_signer_page import SignerPageCommon

PHONE_NUMBER_ID = "100000000000001"
WEBHOOK_KEY = "firmas-wa-key"
WEBHOOK_SECRET = "firmas-app-secret"
MASKED_PHONE = "+*******0101"
FAILED = (
    "No pudimos enviar el código. Inténtelo de nuevo en unos minutos o avise a "
    "Firmas de Prueba SRL."
)


def answer(wamid):
    """A success answer of Meta's messages endpoint with the given message id."""
    return (
        200,
        {
            "messaging_product": "whatsapp",
            "contacts": [{"input": "+18095550101", "wa_id": "18095550101"}],
            "messages": [{"id": wamid}],
        },
    )


class WhatsAppSignCommon(SignerPageCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            [
                "mail_gateway_whatsapp",
                "mail_gateway_whatsapp_document",
                "sign_oca_workflow_whatsapp",
            ],
            [LANG],
            overwrite=True,
        )
        cls.hook = new_test_user(
            cls.env,
            "wa_hook_firmas",
            name="Webhook de Prueba",
            groups="base.group_user,mail_gateway.gateway_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.g1 = cls.env["mail.gateway"].create(
            {
                "name": "Firmas WhatsApp",
                "gateway_type": "whatsapp",
                "token": "TOKEN-DE-PRUEBA",
                "webhook_key": WEBHOOK_KEY,
                "webhook_secret": WEBHOOK_SECRET,
                "whatsapp_security_key": "verificar-prueba",
                "whatsapp_from_phone": PHONE_NUMBER_ID,
                "whatsapp_account_id": "200000000000001",
                "whatsapp_version": "27.0",
                "company_id": cls.company.id,
                "webhook_user_id": cls.hook.id,
                "integrated_webhook_state": "integrated",
            }
        )
        cls.wa_template = cls.env["mail.whatsapp.template"].create(
            {
                "name": "Codigo firma",
                "category": "authentication",
                "language": "es",
                "body": "*{{1}}* es su código de verificación.",
                "gateway_id": cls.g1.id,
                "variable_ids": [
                    Command.create(
                        {"name": "{{1}}", "line_type": "body", "field_name": "name"}
                    )
                ],
            }
        )
        cls.wa_template.write(
            {
                "state": "approved",
                "is_supported": True,
                "template_uid": "300000000000009",
                "template_name": "codigo_firma",
            }
        )
        cls.company.write(
            {
                "sign_workflow_whatsapp_gateway_id": cls.g1.id,
                "sign_workflow_whatsapp_template_id": cls.wa_template.id,
            }
        )
        cls.consent = cls.env["mail.whatsapp.consent"].create(
            {
                "company_id": cls.company.id,
                "phone_sanitized": "+18095550101",
                "state": "opt_in",
                "source": "web_form",
            }
        )

    def setUp(self):
        super().setUp()
        self.meta = FakeMeta(real_get=requests.get, real_post=requests.post)
        for name in ("post", "get"):
            patcher = patch(f"requests.{name}", side_effect=getattr(self.meta, name))
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        self.assertEqual(self.meta.unexpected, [], "Unforeseen URL called")
        super().tearDown()

    @contextmanager
    def assertNoCall(self):
        before = len(self.meta.calls)
        yield
        self.assertEqual(len(self.meta.calls), before, "Unexpected HTTP call")

    # Requests ------------------------------------------------------------------
    def make_wa_q1(self):
        """Q1 with P1's code by WhatsApp."""
        q1 = self.make_q1()
        self.signer(q1, self.p1).otp_channel = "whatsapp"
        return q1

    # Webhooks ------------------------------------------------------------------
    def status_webhook(self, wamid, status, errors=None):
        """A status notification of G1, signed with its app secret."""
        info = {
            "id": wamid,
            "status": status,
            "timestamp": "1803992400",
            "recipient_id": "18095550101",
        }
        if errors:
            info["errors"] = errors
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "200000000000001",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {
                                    "display_phone_number": "18095550000",
                                    "phone_number_id": PHONE_NUMBER_ID,
                                },
                                "statuses": [info],
                            },
                        }
                    ],
                }
            ],
        }
        body = json.dumps(payload, separators=(",", ":")).encode()
        digest = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
        return body, {
            "Content-Type": "application/json",
            "X-Hub-Signature-256": f"sha256={digest}",
            # What a webhook from Meta carries; not the signer's browser.
            "User-Agent": "facebookexternalua",
        }

    def post_status(self, wamid, status, errors=None):
        body, headers = self.status_webhook(wamid, status, errors)
        response = self.url_open(
            f"/gateway/whatsapp/{WEBHOOK_KEY}/update", data=body, headers=headers
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.env.invalidate_all()
        return response
