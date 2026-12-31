# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of section K of specs/payment_charge_request.md: "Enviar
por WhatsApp" on the charge form (R97-R99) on a desktop, the same from the
wizard's "Compartir" step at 375 x 667 (Screens: one column, no horizontal
scrolling), and the reminder settings (R99a, R100)."""

import time

from odoo.tests import tagged

from .common import JUAN_DIGITS, ChargeWhatsAppCommon


class WhatsAppTourCommon(ChargeWhatsAppCommon):
    def setUp(self):
        super().setUp()
        # A browser needs time to pass.
        self._stop_freezer()

    def _open_window(self):
        """Juan wrote an hour ago: free text is allowed (WA R20)."""
        moment = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - 3600))
        self.incoming(moment)

    def _assert_sent(self, charge):
        self.env.invalidate_all()
        bodies = self.meta.bodies()
        self.assertEqual(len(bodies), 1)
        self.assertEqual(bodies[0]["to"], f"+{JUAN_DIGITS}")
        self.assertIn(charge.public_url, bodies[0]["text"]["body"])
        self.assertIn("whatsapp", charge.share_channel_ids.mapped("code"))
        self.assertEqual(charge.state, "sent")


@tagged("post_install", "-at_install")
class TestWhatsAppToursDesktop(WhatsAppTourCommon):
    def test_66_charge_form(self):
        """R97, R98, R99: from the charge form, the composer opens prefilled
        and sends; the charge then shows WhatsApp among its channels."""
        charge = self.create_charge()
        self._open_window()
        self.start_tour(
            "/odoo/action-payment_charge_request.action_payment_charge_request/"
            f"{charge.id}",
            "payment_charge_request_whatsapp_form_tour",
            login=self.marta.login,
        )
        self._assert_sent(charge)

    def test_99a_settings(self):
        """R99a, R100: the reminder channel and template in the settings."""
        # Community's accounting test data has cash-basis taxes; with the
        # company's cash-basis setting off, any change in the settings form
        # shows Community's warning about it.
        self.company.tax_exigibility = True
        self.start_tour(
            "/odoo/action-account.action_account_config",
            "payment_charge_request_whatsapp_settings_tour",
            login=self.ana.login,
        )
        self.assertEqual(self.company.charge_reminder_channel, "whatsapp")
        self.assertEqual(
            self.company.charge_reminder_whatsapp_template_id, self.reminder_template
        )


@tagged("post_install", "-at_install")
class TestWhatsAppToursPhone(WhatsAppTourCommon):
    browser_size = "375x667"
    touch_enabled = True

    def test_66_share_step_phone(self):
        """R97, Screens: Marta charges Juan from his contact on a phone and
        sends the link by WhatsApp from the "Compartir" step."""
        self.set_policy("manual")
        self._open_window()
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.juan.id}",
            "payment_charge_request_whatsapp_share_tour",
            login=self.marta.login,
        )
        charge = self.env["payment.charge.request"].search([])
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.user_id, self.marta)
        self._assert_sent(charge)
