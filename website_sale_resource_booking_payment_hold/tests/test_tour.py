# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R105 in the browser: the setting on the payment provider's form."""

from odoo import Command
from odoo.tests import HttpCase, tagged

from .common import MODULE


@tagged("post_install", "-at_install")
class TestProviderTour(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_ES")
        cls.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_ES"], overwrite=True
        )
        cls.env.ref("base.user_admin").lang = "es_ES"
        pm_unknown = cls.env.ref("payment.payment_method_unknown")
        cls.provider = cls.env["payment.provider"].create(
            {
                "name": "Fictional slow provider",
                "code": "none",
                "state": "test",
                "payment_method_ids": [Command.set(pm_unknown.ids)],
            }
        )
        pm_unknown.active = True

    def test_r105_provider_form(self):
        """R105: an administrator opens a provider, sees the setting with
        its Spanish label in the configuration tab, sets 48 hours and
        saves."""
        self.assertEqual(self.provider.booking_hold_hours, 0)
        self.start_tour(
            f"/odoo/action-payment.action_payment_provider/{self.provider.id}",
            "website_sale_resource_booking_payment_hold_provider",
            login="admin",
        )
        self.assertEqual(self.provider.booking_hold_hours, 48)
