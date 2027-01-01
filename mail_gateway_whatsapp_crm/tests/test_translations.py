# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The module's Spanish translation (issue #148), as loaded for es_DO."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import freeze_time, tagged
from odoo.tools import html2plaintext

from .common import WhatsAppCrmCommon

LANG = "es_DO"


@tagged("post_install", "-at_install")
@freeze_time("2026-12-01 12:00:00")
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

    def test_s1_routing_texts(self):
        """S1-R2, S1-R4 (specs/mail_gateway_whatsapp_helpdesk.md, section 11):
        the sales route, its error and the /ventas messages are in Spanish."""
        field = self.env_es["mail.gateway"]._fields["whatsapp_route"]
        values = dict(field._description_selection(self.env_es))
        self.assertEqual(values["sales"], "Crear o continuar un lead")
        team = self.env["crm.team"].create({"name": "WhatsApp"})
        with self.assertRaises(ValidationError) as error:
            self.g1.with_env(self.env_es).whatsapp_route = "sales"
        self.assertEqual(
            str(error.exception),
            "Elija el equipo de ventas que recibe los leads de este número.",
        )
        self.post_webhook(self.M(id_="wamid.IN5"))
        channel = self.conversation().with_user(self.agent).with_context(lang=LANG)
        with self.assertRaises(UserError) as error:
            channel.execute_command_ventas(body="/ventas")
        self.assertEqual(
            str(error.exception),
            "Este número no tiene un equipo de ventas para traspasos.",
        )
        self.g1.whatsapp_lead_team_id = team
        with self.assertRaises(UserError) as error:
            channel.execute_command_ventas(body="/ventas 999999")
        self.assertEqual(str(error.exception), "No se encontró el lead 999999.")
        channel.execute_command_ventas(body=f"/ventas {self.l1.id}")
        self.assertEqual(
            html2plaintext(channel.message_ids.sorted("id")[-1].body).strip(),
            f"Conversación enlazada a {self.l1.name}.",
        )
        lead = self.env["crm.lead"].create({"name": "Otra", "partner_id": self.p1.id})
        channel.execute_command_ventas(body=f"/ventas {lead.id}")
        self.assertEqual(
            html2plaintext(self.l1.message_ids.sorted("id")[-1].body).strip(),
            "La conversación de WhatsApp pasó a Otra.",
        )
