"""Settings, rule values, legal settings and rights (R2-R4, R43, R50-R54,
R70) and acceptance test 28."""

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .test_bill import BillCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSettings(BillCommon):
    def settings(self, user):
        return self.as_user(self.env["l10n_do_bill.settings"], user).create({})

    def test_28_rights(self):
        """Test 28."""
        reading, _bill = self.upload("B01")
        # Luis: no switch, no legal setting, no rate, no layout.
        for values in (
            {"l10n_do_bill_enabled": False},
            {"l10n_do_bill_p1_printout": "wait_xml"},
            {"l10n_do_bill_p2_expired": "warn"},
            {"l10n_do_bill_p3_check_record": "required"},
        ):
            with self.subTest(values), self.assertRaises(AccessError):
                self.company.with_user(self.luis).write(values)
            with self.subTest(values), self.assertRaises(AccessError):
                self.company.with_user(self.luis)._l10n_do_bill_set(values)
        wizard = self.settings(self.luis)
        wizard.p1_printout = "wait_xml"
        with self.assertRaises(AccessError):
            wizard.action_save()
        rate = self.company.l10n_do_bill_itbis_rate_ids[:1]
        with self.assertRaises(AccessError):
            rate.with_user(self.luis).write({"indicator": "2"})
        with self.assertRaises(AccessError):
            self.env["l10n_do_bill.itbis_rate"].with_user(self.luis).create(
                {"company_id": self.company.id, "rate": 8, "indicator": "3"}
            )
        self.assertFalse(self.company.l10n_do_bill_p1_printout)

        # Marta: each change writes a history line.
        Log = self.env["l10n_do_bill.setting_log"]
        wizard = self.settings(self.marta)
        wizard.write(
            {
                "p1_printout": "manual_check",
                "p2_expired": "block",
                "p3_check_record": "not_recorded",
            }
        )
        wizard.action_save()
        self.assertEqual(self.company.l10n_do_bill_p1_printout, "manual_check")
        self.assertEqual(self.company.l10n_do_bill_p1_printout_by_id, self.marta)
        rate = self.company.l10n_do_bill_itbis_rate_ids.filtered(
            lambda row: row.rate == 16
        )
        rate.with_user(self.marta).write({"indicator": "3"})
        self.company.with_user(self.marta)._l10n_do_bill_set(
            {"l10n_do_bill_non_expiring_types": "02,04,12,32,34,15"}
        )
        history = Log.with_user(self.marta).search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(
            sorted(history.mapped("setting")),
            [
                "itbis_rates",
                "non_expiring_types",
                "p1_printout",
                "p2_expired",
                "p3_check_record",
            ],
        )
        self.assertEqual(set(history.user_id), {self.marta})
        with self.assertRaises(UserError):
            history[:1].with_user(self.marta).write({"new_value": "x"})
        with self.assertRaises(UserError):
            history[:1].with_user(self.marta).unlink()
        with self.assertRaises(AccessError):
            history.with_user(self.luis).read(["setting"])

        # A user of the other company only cannot read the reading.
        other = self.setup_other_company(name="Otra Ficticia SRL")["company"]
        stranger = self.make_user(
            "Ana Otra",
            "ana_otra",
            self.groups("account.group_account_invoice"),
            companies=other,
        )
        with self.assertRaises(AccessError):
            reading.with_user(stranger).read(["name"])
        with self.assertRaises(AccessError):
            reading.bill_id.with_user(stranger).read(["name"])

    def test_r50_no_clearing_and_chosen_by(self):
        """R50.1: a chosen legal setting cannot go back to "not chosen"; the
        form says who chose each value and when."""
        self.set_setting("l10n_do_bill_p2_expired", "warn")
        with self.assertRaises(UserError):
            self.set_setting("l10n_do_bill_p2_expired", False)
        wizard = self.settings(self.luis)
        self.assertTrue(wizard.p2_expired_info.startswith("Elegido por Marta Gerente"))
        self.assertEqual(wizard.p1_printout_info, "Aún no elegido")
        self.assertIn("Tasa general del ITBIS: 18 %", wizard.rules_html)
        self.assertIn("Ley 11-92", wizard.rules_html)
        self.assertIn("02, 04, 12, 32", wizard.rules_html)

    def test_r51_s1_scope_on_the_import_form(self):
        """R51: the import's settings form shows that S1 also governs read
        consumer invoices."""
        arch = self.env.ref(
            "l10n_do_ecf_receiver_import.view_l10n_do_ecf_import_settings_form"
        ).get_combined_arch()
        self.assertIn(
            "Also applies to consumer invoices read from PDF files or photos "
            "(B02 and type 32).",
            arch,
        )

    def test_r54_business_choice_note(self):
        """R54: the settings form states that the choices are the company's,
        and shows each option with its source line."""
        view = self.env.ref("l10n_do_bill_pdf_text.view_l10n_do_bill_settings_form")
        arch = view.with_context(lang="es_DO").get_combined_arch()
        self.assertIn("Estas decisiones son de la empresa.", arch)
        wizard = self.settings(self.marta)
        for text in ("Ley 32-23, art. 14", "Norma General 06-2018, art. 6"):
            self.assertIn(text, wizard.p1_help_html + wizard.p2_help_html)
        self.assertIn("Decreto 254-06, art. 27", wizard.p3_help_html)

    def test_r2_switch_through_the_settings(self):
        """R2: Marta switches reading off on the settings form; uploads then
        go to Community (R5)."""
        wizard = self.settings(self.marta)
        wizard.enabled = False
        wizard.action_save()
        self.assertFalse(self.company.l10n_do_bill_enabled)
        _action, readings = self.upload_files([self.file("B01")])
        self.assertFalse(readings)
