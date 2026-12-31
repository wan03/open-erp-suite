# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Section B of specs/payment_charge_request.md: acceptance tests 10, 11."""

import base64

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import ChargeCommon, text


@tagged("post_install", "-at_install")
class TestShare(ChargeCommon):
    def test_10_link_and_qr(self):
        """R20 (test 10): the link has a copy button, the QR code is
        Community's QR of the link, and copying marks the charge sent."""
        self.set_policy("manual")
        wizard = self.wizard(self.juan)
        wizard.write({"amount": 5900.0, "description": "Juego de sillas (anticipo)"})
        wizard.action_preview()
        wizard.action_create_link()
        charge = wizard.charge_id
        arch = wizard.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn('widget="charge_link"', arch)
        expected = self.env["ir.actions.report"].barcode(
            "QR", charge.public_url, width=300, height=300
        )
        self.assertEqual(base64.b64decode(wizard.qr_image), expected)
        self.assertEqual(charge.state, "issued")
        wizard.action_link_copied()
        self.assertEqual(charge.state, "sent")
        self.assertEqual(charge.shared_date, self.utc("2027-01-04 14:00:00"))
        self.assertEqual(charge.share_channel_ids.mapped("code"), ["link"])
        self.assertEqual(
            charge.share_channel_ids.with_context(lang="es_DO").name, "Enlace"
        )
        # "Show full size" opens the QR code alone, and also counts as shared.
        action = wizard.action_show_qr()
        self.assertEqual(action["type"], "ir.actions.act_url")
        self.authenticate("rosa.ventas", "rosa.ventas")
        response = self.url_open(action["url"])
        self.assertEqual(response.status_code, 200)
        self.assertIn("data:image/png;base64,", response.text)
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        # "Done" opens the charge.
        self.assertEqual(wizard.action_done()["res_id"], charge.id)

    def test_11_email(self):
        """R21, R22 (test 11): the request by email."""
        charge = self.create_charge().with_user(self.rosa)
        action = charge.action_send_email()
        template = self.env.ref("payment_charge_request.mail_template_charge_request")
        self.assertEqual(action["context"]["default_template_id"], template.id)
        self.assertEqual(
            template.with_context(lang="es_DO").name, "Cobro: solicitud de pago"
        )
        composer = (
            self.env["mail.compose.message"]
            .with_user(self.rosa)
            .with_context(**action["context"])
            .create({})
        )
        self.assertEqual(composer.partner_ids, self.juan)
        with self.mock_mail_gateway():
            composer._action_send_mail()
        mails = self.mails_to("juan@cliente.test")
        self.assertEqual(len(mails), 1)
        body = text(mails.body_html)
        for expected in (
            "Muebles Coral SRL",
            "Juego de sillas (anticipo)",
            "RD$ 5,900.00",
            "Pagar ahora",
            charge.public_url,
            "Vence el 11/01/2027 a las 10:00",
        ):
            self.assertIn(expected, body)
        self.assertNotIn("data:image/png", body)
        self.assertEqual(charge.state, "sent")
        self.assertIn("email", charge.share_channel_ids.mapped("code"))
        # No email: the button is disabled and the action refused.
        lucia = self.create_charge(partner=self.lucia, amount=100.0)
        self.assertFalse(lucia.partner_has_email)
        with self.assertRaises(UserError):
            lucia.with_user(self.rosa).action_send_email()

    def test_12_new_link(self):
        """R30: "Make a new link" replaces the key; refused once paid."""
        charge = self.create_charge()
        old = charge.sudo().access_key
        charge.with_user(self.rosa).action_regenerate_key()
        self.assertNotEqual(charge.sudo().access_key, old)
        self.assertEqual(len(charge.sudo().access_key), 43)
        self.pay(charge)
        self.assertEqual(charge.state, "paid")
        with self.assertRaises(UserError):
            charge.with_user(self.rosa).action_regenerate_key()
