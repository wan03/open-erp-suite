# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import datetime

from freezegun import freeze_time

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import LanguageModelCommon


@tagged("post_install", "-at_install")
class TestLegalChoices(LanguageModelCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["language_model_provider"], ["es_ES"], overwrite=True
        )
        cls.pa = cls.env["language.model.provider"].create(
            {
                "name": "Exterior",
                "kind": "fake",
                "model_name": "modelo-prueba",
                "location": "abroad",
            }
        )

    def _choices(self, company, code="language_model_personal_data_basis"):
        return (
            self.env["language.model.legal.choice"]
            .sudo()
            .search([("company_id", "=", company.id), ("setting", "=", code)])
        )

    def test_12_switch_needs_choice_and_history(self):
        """Test 12 (R30, R31, R32): the switch needs L1; each change of L1 is
        kept with user and time, and nobody can change or delete it; the
        settings show who chose and when."""
        c2 = self.as_admin(self.c2)
        self.assertFalse(c2.language_model_personal_data_basis)
        self.assertFalse(c2.language_model_transfer_basis)
        with self.assertRaises(ValidationError) as caught:
            c2.with_context(lang="es_ES").write({"language_model_enabled": True})
        self.assertEqual(
            caught.exception.args[0],
            "Antes de activar los modelos de lenguaje, elija la base para enviar "
            "datos personales.",
        )
        with freeze_time("2026-12-31 10:00:00"):
            c2.write({"language_model_personal_data_basis": "relationship"})
        choice = self._choices(self.c2)
        self.assertEqual(len(choice), 1)
        self.assertEqual(choice.company_id, self.c2)
        self.assertEqual(choice.setting, "language_model_personal_data_basis")
        self.assertEqual(choice.value, "relationship")
        self.assertEqual(choice.source, "Ley 172-13, art. 27, numeral 4")
        self.assertEqual(choice.user_id, self.admin)
        self.assertEqual(choice.date, datetime(2026, 12, 31, 10, 0, 0))
        self.assertEqual(
            choice.with_context(lang="en_US").value_label,
            "Commercial or contractual relationship with the contact",
        )
        self.assertEqual(
            choice.with_context(lang="es_ES").value_label,
            "Relación comercial o contractual con el contacto",
        )
        self.assertEqual(
            choice.with_context(lang="es_ES").setting_label,
            "Base para enviar datos personales al modelo",
        )
        with freeze_time("2026-12-31 10:05:00"):
            c2.write({"language_model_personal_data_basis": "dissociated"})
            # Writing the same value again is not a change.
            c2.write({"language_model_personal_data_basis": "dissociated"})
        choices = self._choices(self.c2)
        self.assertEqual(len(choices), 2)
        self.assertEqual(choices[0].value, "dissociated")
        self.assertEqual(choices[0].date, datetime(2026, 12, 31, 10, 5, 0))
        for row in choices:
            row = self.as_admin(row)
            with self.assertRaises(AccessError), mute_logger("odoo.models"):
                row.write({"value": "consent"})
            with self.assertRaises(AccessError), mute_logger("odoo.models"):
                row.unlink()
            with self.assertRaises(AccessError):
                row.with_user(self.u1).read(["value"])
        # The switch can now be turned on.
        c2.write({"language_model_enabled": True})
        self.assertTrue(self.c2.language_model_enabled)
        # The settings show who chose and when, in the admin's language.
        self.admin.lang = "es_ES"
        settings = (
            self.env["res.config.settings"]
            .with_user(self.admin)
            .with_context(lang="es_ES", allowed_company_ids=[self.c2.id])
            .create({})
        )
        self.assertEqual(settings.company_id, self.c2)
        self.assertEqual(
            settings.language_model_personal_data_basis_chosen,
            f"Elegido por {self.admin.name} el 31/12/2026",
        )
        self.assertFalse(settings.language_model_transfer_basis_chosen)

    def test_12_settings_switch_and_choice_in_one_save(self):
        """R30, R32: the settings can set L1 and turn the switch on in one save;
        L2 is kept in the history with its source."""
        with freeze_time("2026-12-31 11:00:00"):
            settings = (
                self.env["res.config.settings"]
                .with_user(self.admin)
                .with_context(allowed_company_ids=[self.c2.id])
                .create(
                    {
                        "language_model_enabled": True,
                        "language_model_personal_data_basis": "consent",
                        "language_model_transfer_basis": "none",
                        "language_model_monthly_requests": 20,
                    }
                )
            )
            settings.execute()
        self.assertTrue(self.c2.language_model_enabled)
        self.assertEqual(self.c2.language_model_personal_data_basis, "consent")
        self.assertEqual(self.c2.language_model_monthly_requests, 20)
        transfer = self._choices(self.c2, "language_model_transfer_basis")
        self.assertEqual(transfer.value, "none")
        self.assertEqual(
            transfer.with_context(lang="en_US").source, "Decision of the business"
        )
        self.assertEqual(
            transfer.with_context(lang="es_ES").source, "Decisión de la empresa"
        )
        self.assertEqual(
            transfer.with_context(lang="es_ES").value_label,
            "No enviar datos fuera del país",
        )
        consent = self._choices(self.c2)
        self.assertEqual(
            consent.with_context(lang="es_ES").source,
            "Ley 172-13, art. 5, numeral 4, y art. 27",
        )
        # Turning L1 back to empty while on is refused.
        with self.assertRaises(ValidationError):
            self.as_admin(self.c2).write({"language_model_personal_data_basis": False})

    def test_14_partner_block(self):
        """Test 14 (R33, R34, R35): the table of block reasons."""
        c1, p0, p1 = self.c1, self.p0, self.p1
        rows = [
            # L1, L2, P1 state, PF, PA
            ("relationship", "precontractual", "plain", False, False),
            ("relationship", "precontractual", "p0_excluded", "excluded", "excluded"),
            ("consent", "precontractual", "plain", "no_consent", "no_consent"),
            ("consent", "precontractual", "consent", False, False),
            ("consent", "precontractual", "consent_p0", "no_consent", "no_consent"),
            ("relationship", "consent", "plain", False, "transfer_no_consent"),
            ("relationship", "consent", "consent", False, False),
            ("relationship", "none", "consent", False, "transfer_not_allowed"),
            ("consent", "consent", "consent_excluded", "excluded", "excluded"),
        ]
        for l1, l2, state, expected_pf, expected_pa in rows:
            with self.subTest(l1=l1, l2=l2, state=state):
                c1.write(
                    {
                        "language_model_personal_data_basis": l1,
                        "language_model_transfer_basis": l2,
                    }
                )
                (p0 | p1).write(
                    {
                        "language_model_excluded": False,
                        "language_model_consent_date": False,
                        "language_model_consent_user_id": False,
                    }
                )
                consent = {"language_model_consent_date": "2026-12-01 00:00:00"}
                if state == "p0_excluded":
                    p0.language_model_excluded = True
                elif state == "consent":
                    p1.write(consent)
                elif state == "consent_p0":
                    p0.write(consent)
                elif state == "consent_excluded":
                    p1.write(dict(consent, language_model_excluded=True))
                self.assertEqual(
                    c1._language_model_partner_block(p1, self.pf), expected_pf
                )
                self.assertEqual(
                    c1._language_model_partner_block(p1, self.pa), expected_pa
                )

    def test_14_empty_partner(self):
        """R35: an empty partner is not excluded and has no consent."""
        empty = self.env["res.partner"]
        self.c1.language_model_personal_data_basis = "relationship"
        self.assertFalse(self.c1._language_model_partner_block(empty, self.pf))
        self.c1.language_model_personal_data_basis = "consent"
        self.assertEqual(
            self.c1._language_model_partner_block(empty, self.pf), "no_consent"
        )

    def test_14_consent_buttons(self):
        """Test 14 (R34): "Record consent" and "Withdraw consent"."""
        p1 = self.as_admin(self.p1).with_context(lang="es_ES")
        with freeze_time("2026-12-31 11:00:00"):
            p1.action_language_model_consent_register()
        self.assertEqual(
            self.p1.language_model_consent_date, datetime(2026, 12, 31, 11, 0, 0)
        )
        self.assertEqual(self.p1.language_model_consent_user_id, self.admin)
        note = self.p1.message_ids[0]
        self.assertEqual(note.subtype_id, self.env.ref("mail.mt_note"))
        self.assertIn(
            "Consentimiento para modelos de lenguaje registrado por "
            f"{self.admin.name}.",
            note.body,
        )
        self.assertTrue(self.p1._language_model_has_consent())
        p1.action_language_model_consent_withdraw()
        self.assertFalse(self.p1.language_model_consent_date)
        self.assertFalse(self.p1.language_model_consent_user_id)
        self.assertIn(
            f"Consentimiento para modelos de lenguaje retirado por {self.admin.name}.",
            self.p1.message_ids[0].body,
        )
        self.assertFalse(self.p1._language_model_has_consent())
        # Plain internal users cannot record consent or exclude a contact.
        with self.assertRaises(AccessError):
            self.p1.with_user(self.u1).action_language_model_consent_register()
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.p1.with_user(self.u1).write({"language_model_excluded": True})
        self.assertFalse(self.p1.with_user(self.u1).language_model_excluded)
