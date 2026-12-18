# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The module's Spanish translation (issue #148), as loaded for es_DO."""

from odoo.tests import tagged

from .common import WhatsAppCrmCommon

LANG = "es_DO"


@tagged("post_install", "-at_install")
class TestTranslations(WhatsAppCrmCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["mail_gateway_whatsapp_crm"], [LANG], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang=LANG))

    def test_lead_team_setting(self):
        """R60, R61: the setting for leads from new conversations and the
        WhatsApp button's field are in Spanish."""
        field = self.env_es["mail.gateway"]._fields["whatsapp_lead_team_id"]
        self.assertEqual(
            field._description_string(self.env_es), "Leads de conversaciones nuevas"
        )
        self.assertIn("equipo de ventas", field._description_help(self.env_es))
        availability = self.env_es["crm.lead"]._fields["whatsapp_available"]
        self.assertEqual(
            availability._description_string(self.env_es), "WhatsApp disponible"
        )
