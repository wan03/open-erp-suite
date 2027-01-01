# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Settings «Código por WhatsApp» (R134, R141, R144) and the request form
(R48 with the delivery status)."""

from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from .common import WhatsAppSignCommon


@tagged("post_install", "-at_install")
class TestSettings(WhatsAppSignCommon):
    def test_r134_settings_form(self):
        """R134, R141: an administrator chooses the account, the template and the
        fallback in Settings; the fallback is off by default."""
        company = self._make_company_c2()
        self.assertFalse(company.sign_workflow_whatsapp_email_fallback)
        self.company.write(
            {
                "sign_workflow_whatsapp_gateway_id": False,
                "sign_workflow_whatsapp_template_id": False,
            }
        )
        settings = Form(self.env["res.config.settings"].with_user(self.u2))
        settings.sign_workflow_whatsapp_gateway_id = self.g1
        settings.sign_workflow_whatsapp_template_id = self.wa_template
        settings.sign_workflow_whatsapp_email_fallback = True
        settings.save().execute()
        self.assertEqual(self.company.sign_workflow_whatsapp_gateway_id, self.g1)
        self.assertEqual(
            self.company.sign_workflow_whatsapp_template_id, self.wa_template
        )
        self.assertTrue(self.company.sign_workflow_whatsapp_email_fallback)

    def test_r134_account_of_the_company(self):
        """R134, R144: the account is a WhatsApp gateway of the company or of no
        company; the template is an authentication template of that account."""
        c2 = self._make_company_c2()
        other = self.g1.copy(
            {
                "name": "Otra cuenta",
                "token": "OTRO-TOKEN",
                "webhook_key": "otra-clave",
                "company_id": c2.id,
            }
        )
        with self.assertRaises(ValidationError):
            self.company.sign_workflow_whatsapp_gateway_id = other
        other.company_id = False
        self.company.write(
            {
                "sign_workflow_whatsapp_gateway_id": other.id,
                "sign_workflow_whatsapp_template_id": False,
            }
        )
        with self.assertRaises(ValidationError):
            # A template of G1 does not belong to the other account.
            self.company.sign_workflow_whatsapp_template_id = self.wa_template
        self.company.write(
            {
                "sign_workflow_whatsapp_gateway_id": self.g1.id,
                "sign_workflow_whatsapp_template_id": self.wa_template.id,
            }
        )
        utility = self.env["mail.whatsapp.template"].create(
            {
                "name": "Aviso",
                "category": "utility",
                "language": "es",
                "body": "Aviso de prueba.",
                "gateway_id": self.g1.id,
            }
        )
        with self.assertRaises(ValidationError):
            self.company.sign_workflow_whatsapp_template_id = utility

    def test_r48_request_form(self):
        """R48: the request form shows each signer's delivery status of the last
        code, and never a code."""
        q1 = self.make_wa_q1()
        view = self.env.ref("sign_oca_workflow.sign_oca_request_form_view")
        arch = (
            self.env["sign.oca.request"]
            .with_user(self.u1)
            .get_views([(view.id, "form")])["views"]["form"]["arch"]
        )
        self.assertIn('name="otp_delivery_status"', arch)
        self.assertNotIn("code_hmac", arch)
        self.assertFalse(self.signer(q1, self.p1).otp_delivery_status)
