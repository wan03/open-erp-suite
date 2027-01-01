# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import SuggestionCommon


@tagged("post_install", "-at_install")
class TestSettings(SuggestionCommon):
    def _es(self, records):
        return self.as_admin(records).with_context(lang="es_ES")

    def _refused(self, company, values, message):
        with self.assertRaises(ValidationError) as caught:
            self._es(company).write(values)
        self.assertEqual(caught.exception.args[0], message)

    def test_41_turning_on(self):
        """R121 (test 41): each missing item is named, in Spanish."""
        self.as_admin(self.c1).write({"lead_suggestion_enabled": False})
        self.as_admin(self.c1).write({"language_model_enabled": False})
        self._refused(
            self.c1,
            {"lead_suggestion_enabled": True},
            "Active primero los modelos de lenguaje en Ajustes generales.",
        )
        self.as_admin(self.c1).write({"language_model_enabled": True})
        self.as_admin(self.c1).write({"lead_suggestion_provider_id": False})
        self._refused(self.c1, {"lead_suggestion_enabled": True}, "Elija un proveedor.")
        self.as_admin(self.c1).write(
            {
                "lead_suggestion_provider_id": self.pf.id,
                "lead_suggestion_disclosure": False,
            }
        )
        self._refused(
            self.c1,
            {"lead_suggestion_enabled": True},
            "Elija si los borradores llevan un aviso.",
        )

    def test_41_provider_abroad(self):
        """R121 (test 41): a provider abroad needs the transfer choice."""
        pa = self.pf.copy({"name": "Externo", "location": "abroad"})
        self._refused(
            self.c1,
            {"lead_suggestion_provider_id": pa.id},
            "Para usar un proveedor en otro país, elija antes la base para enviar "
            "datos fuera del país (Ajustes generales).",
        )
        self.as_admin(self.c1).write({"language_model_transfer_basis": "none"})
        self._refused(
            self.c1,
            {"lead_suggestion_provider_id": pa.id},
            "Su empresa decidió no enviar datos fuera del país.",
        )
        self.as_admin(self.c1).write(
            {"language_model_transfer_basis": "precontractual"}
        )
        self.as_admin(self.c1).write({"lead_suggestion_provider_id": pa.id})
        self.assertEqual(self.c1.lead_suggestion_provider_id, pa)

    # Far ahead: the choices made in the set-up have the real date, and the
    # settings show the latest one.
    @freeze_time("2099-12-31 12:00:00")
    def test_41_disclosure_is_a_legal_choice(self):
        """R125, R32 (test 41): choosing the notice writes a legal choice row,
        with its source in English and Spanish."""
        Choice = self.env["language.model.legal.choice"]
        before = Choice.search([("setting", "=", "crm_lead_suggestion_disclosure")])
        self.as_admin(self.c1).write({"lead_suggestion_disclosure": "footer"})
        row = (
            Choice.search([("setting", "=", "crm_lead_suggestion_disclosure")]) - before
        )
        self.assertEqual(len(row), 1)
        self.assertEqual(row.company_id, self.c1)
        self.assertEqual(row.value, "footer")
        self.assertEqual(row.user_id, self.admin)
        self.assertEqual(str(row.date), "2099-12-31 12:00:00")
        self.assertEqual(
            row.with_context(lang="en_US").source, "Decision of the business"
        )
        self.assertEqual(
            row.with_context(lang="es_ES").source, "Decisión de la empresa"
        )
        self.assertEqual(
            row.with_context(lang="es_ES").value_label,
            "Añadir un aviso al final del borrador",
        )
        settings = (
            self.env["res.config.settings"]
            .with_user(self.admin)
            .with_context(allowed_company_ids=self.c1.ids, lang="es_ES")
            .create({})
        )
        self.admin.lang = "es_ES"
        self.assertEqual(
            settings.lead_suggestion_disclosure_chosen,
            f"Elegido por {self.admin.name} el 31/12/2099",
        )

    def test_51_provider_of_another_company(self):
        """R5, R121 (test 51): a provider restricted to C2 cannot be turned on
        for C1."""
        self.as_admin(self.c1).write({"lead_suggestion_enabled": False})
        self.pf.company_ids = self.c2
        self._refused(
            self.c1,
            {"lead_suggestion_enabled": True},
            "Este proveedor no se puede usar para Comercial Ejemplo SRL.",
        )

    def test_45_mask_forced_when_dissociated(self):
        """R120, R31 (test 45): masking is forced on and read-only under L1
        "dissociated"."""
        self.as_admin(self.c1).write({"lead_suggestion_mask": False})
        self.assertFalse(self.c1.lead_suggestion_mask)
        self.as_admin(self.c1).write(
            {"language_model_personal_data_basis": "dissociated"}
        )
        self.assertTrue(self.c1.lead_suggestion_mask)
        self.as_admin(self.c1).write({"lead_suggestion_mask": False})
        self.assertTrue(self.c1.lead_suggestion_mask)
        Settings = (
            self.env["res.config.settings"]
            .with_user(self.admin)
            .with_context(allowed_company_ids=self.c1.ids)
        )
        settings = Settings.create({})
        self.assertTrue(settings.lead_suggestion_mask_forced)
        arch = etree.fromstring(Settings.get_view(view_type="form")["arch"])
        [mask] = arch.xpath("//field[@name='lead_suggestion_mask']")
        self.assertEqual(mask.get("readonly"), "lead_suggestion_mask_forced")

    def test_settings_saved_together(self):
        """R120, R121: the settings screen writes the company's fields in one
        save, so turning on and choosing what it needs can be done together."""
        self.as_admin(self.c1).write(
            {
                "lead_suggestion_enabled": False,
                "lead_suggestion_disclosure": False,
                "lead_suggestion_provider_id": False,
            }
        )
        settings = (
            self.env["res.config.settings"]
            .with_user(self.admin)
            .with_context(allowed_company_ids=self.c1.ids)
            .create(
                {
                    "lead_suggestion_enabled": True,
                    "lead_suggestion_provider_id": self.pf.id,
                    "lead_suggestion_disclosure": "footer",
                    "lead_suggestion_max_messages": 5,
                }
            )
        )
        settings.execute()
        self.assertTrue(self.c1.lead_suggestion_enabled)
        self.assertEqual(self.c1.lead_suggestion_provider_id, self.pf)
        self.assertEqual(self.c1.lead_suggestion_disclosure, "footer")
        self.assertEqual(self.c1.lead_suggestion_max_messages, 5)

    def test_r120_ranges(self):
        """R120: the limits of the numeric settings."""
        for name, bad in (
            ("lead_suggestion_max_messages", 0),
            ("lead_suggestion_max_messages", 51),
            ("lead_suggestion_max_message_chars", 199),
            ("lead_suggestion_max_message_chars", 20001),
            ("lead_suggestion_max_total_chars", 999),
            ("lead_suggestion_max_total_chars", 100001),
            ("lead_suggestion_reuse_days", -1),
            ("lead_suggestion_retention_days", 6),
        ):
            with self.subTest(name=name, value=bad), self.assertRaises(ValidationError):
                self.as_admin(self.c1).write({name: bad})
        self.as_admin(self.c1).write({"lead_suggestion_reuse_days": 0})

    def test_r122_fields_that_may_be_sent(self):
        """R122: only the fields of the spec's table, each in its own list;
        the salesperson is never one of them."""
        Fields = self.env["ir.model.fields"]
        user_field = Fields._get("crm.lead", "user_id")
        email = Fields._get("crm.lead", "email_from")
        name = Fields._get("crm.lead", "name")
        with self.assertRaises(ValidationError):
            self.as_admin(self.c1).write(
                {"lead_suggestion_field_ids": [(4, user_field.id)]}
            )
        with self.assertRaises(ValidationError):
            self.as_admin(self.c1).write({"lead_suggestion_field_ids": [(4, email.id)]})
        with self.assertRaises(ValidationError):
            self.as_admin(self.c1).write(
                {"lead_suggestion_personal_field_ids": [(4, name.id)]}
            )
        self.as_admin(self.c1).write(
            {"lead_suggestion_personal_field_ids": [(4, email.id)]}
        )
        domain = self.env["res.company"]._fields["lead_suggestion_field_ids"].domain
        allowed = Fields.search(domain).mapped("name")
        self.assertNotIn("user_id", allowed)
        self.assertIn("description", allowed)
