# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section K, R99a, and section M (R100) of specs/payment_charge_request.md:
the company settings of step 4, who may change them, and the Spanish of every
user-visible string."""

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import ChargeWhatsAppCommon


@tagged("post_install", "-at_install")
class TestWhatsAppSettings(ChargeWhatsAppCommon):
    def test_99a_defaults(self):
        """R99a: channel email, no template, in every company."""
        for company in (self.company, self.company_b):
            self.assertEqual(company.charge_reminder_channel, "email")
            self.assertFalse(company.charge_reminder_whatsapp_template_id)
        settings = self.env["res.config.settings"].with_user(self.ana).create({})
        self.assertEqual(settings.charge_reminder_channel, "email")

    def test_99a_rights(self):
        """R99a, R100: reminder settings are changed by a settings
        administrator who is also a sales administrator."""
        admin = new_test_user(
            self.env,
            login="it.admin",
            name="Iván Sistemas",
            groups="base.group_system,account.group_account_manager",
            company_id=self.company.id,
            company_ids=[Command.set(self.company.ids)],
        )
        with self.assertRaises(AccessError):
            self.company.with_user(admin).write({"charge_reminder_channel": "whatsapp"})
        with self.assertRaises(AccessError):
            self.company.with_user(admin).write(
                {"charge_reminder_whatsapp_template_id": self.reminder_template.id}
            )
        self.assertEqual(self.company.charge_reminder_channel, "email")
        # Ana is both: she changes them in the settings form.
        settings = (
            self.env["res.config.settings"]
            .with_user(self.ana)
            .create(
                {
                    "charge_reminder_channel": "whatsapp",
                    "charge_reminder_whatsapp_template_id": self.reminder_template.id,
                }
            )
        )
        settings.execute()
        self.assertEqual(self.company.charge_reminder_channel, "whatsapp")
        self.assertEqual(
            self.company.charge_reminder_whatsapp_template_id, self.reminder_template
        )

    def test_99a_template_of_charges_and_company(self):
        """R99a: the template is a template on charges, of a gateway of the
        company or of no company."""
        partner_template = self._charge_template(
            "Contacto", "Hola {{1}}", "300000000000120", ["name"]
        )
        partner_template.model_id = self.env["ir.model"]._get_id("res.partner")
        with self.assertRaises(ValidationError):
            self.set_settings(charge_reminder_whatsapp_template_id=partner_template.id)
        other_gateway = self._create_gateway("Export", self.company_b, suffix="2")
        other = self._charge_template(
            "Otra compañía", "Hola {{1}}", "300000000000121", ["partner_id.name"]
        )
        other.gateway_id = other_gateway
        with self.assertRaises(ValidationError):
            self.set_settings(charge_reminder_whatsapp_template_id=other.id)
        other_gateway.company_id = False
        self.set_settings(charge_reminder_whatsapp_template_id=other.id)
        self.assertEqual(self.company.charge_reminder_whatsapp_template_id, other)


@tagged("post_install", "-at_install")
class TestWhatsAppTranslations(ChargeWhatsAppCommon):
    def test_es_po_complete(self):
        """Every term of the module's POT has a Spanish translation, none
        fuzzy, and the POT knows every term of the Spanish file."""
        module = "payment_charge_request_whatsapp"
        po = PoFileReader(file_path(f"{module}/i18n/es.po")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        pot = PoFileReader(file_path(f"{module}/i18n/{module}.pot")).pofile
        self.assertFalse({e.msgid for e in pot} - {e.msgid for e in po})

    def test_labels_in_spanish(self):
        """R97, R99a, Screens: labels, buttons and texts in Spanish."""
        env = self.env(context=dict(self.env.context, lang="es_DO"))
        company = env["res.company"].fields_get(
            ["charge_reminder_channel", "charge_reminder_whatsapp_template_id"],
            ["string", "selection"],
        )
        self.assertEqual(
            company["charge_reminder_channel"]["string"], "Canal de los recordatorios"
        )
        self.assertEqual(
            dict(company["charge_reminder_channel"]["selection"]),
            {
                "email": "Correo electrónico",
                "whatsapp": "WhatsApp",
                "both": "Correo electrónico y WhatsApp",
            },
        )
        self.assertEqual(
            company["charge_reminder_whatsapp_template_id"]["string"],
            "Plantilla de WhatsApp para recordatorios",
        )
        for model in ("payment.charge.request", "payment.charge.request.wizard"):
            arch = (
                env[model]
                .with_user(self.marta)
                .get_views([(False, "form")])["views"]["form"]["arch"]
            )
            self.assertIn("Enviar por WhatsApp", arch, model)
        arch = env["res.config.settings"].get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        # The template's label comes from the field (checked above).
        for label in (
            "Canal de los recordatorios",
            "WhatsApp: un recordatorio que WhatsApp rechaza se envía por correo "
            "electrónico.",
        ):
            self.assertIn(label, arch)
        charge = self.create_charge()
        self.assertEqual(
            charge._charge_whatsapp_share_text(self.juan).split(",")[0],
            "Hola Juan Pérez",
        )
        self.assertIn(
            "le enviamos el enlace para pagar",
            charge._charge_whatsapp_share_text(self.juan),
        )
