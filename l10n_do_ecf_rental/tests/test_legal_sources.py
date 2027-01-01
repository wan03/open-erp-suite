# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R125: the legal settings of a Dominican company show the Dominican
sources of each option, and add no default (R30)."""

from odoo.tests import tagged

from .common import EcfRentalCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestLegalSources(EcfRentalCommon):
    def _wizard(self, company):
        return (
            self.env["rental.legal.settings.wizard"]
            .with_user(self.user_acc)
            .with_company(company)
            .create({"company_id": company.id})
        )

    def test_r125_dominican_sources(self):
        """R125: each help text of C-DO's legal settings ends with what the
        option means for the e-CF, with the Dominican sources."""
        wizard = self._wizard(self.company)
        general = self.env["res.company"]._rental_legal_sources()
        local = self.env["res.company"]._l10n_do_ecf_rental_legal_sources()
        for key in ("deposit", "late", "damage", "loss", "compensation_tax"):
            help_text = wizard[f"{key}_help"]
            self.assertTrue(help_text.startswith(general[key]), key)
            self.assertTrue(help_text.endswith(local[key]), key)
            self.assertIn("Dominican Republic", help_text)
        self.assertIn("e-CF 34", wizard.deposit_help)
        self.assertIn("Reglamento 293-11, arts. 7, 8 and 28", wizard.deposit_help)
        self.assertIn("written as exempt", wizard.late_help)
        self.assertIn("Ley 11-92", wizard.loss_help)

    def test_r125_logged_with_the_choice(self):
        """R125, R33: a choice logs the sources text shown, Dominican sources
        included."""
        self._choose_legal_settings(self.company, late="compensation")
        choice = self.env["rental.legal.choice"].search(
            [("company_id", "=", self.company.id), ("setting", "=", "late")],
            order="id desc",
            limit=1,
        )
        self.assertEqual(choice.value, "compensation")
        self.assertIn("Dominican Republic", choice.sources_text)

    def test_r125_other_countries_unchanged(self):
        """R125: a company of another country keeps the general text."""
        other = self.env["res.company"].create(
            {
                "name": "Alquileres Ficticios de Otro País",
                "country_id": self.env.ref("base.us").id,
            }
        )
        self.user_acc.company_ids |= other
        wizard = self._wizard(other)
        general = self.env["res.company"]._rental_legal_sources()
        for key in ("deposit", "late", "damage", "loss", "compensation_tax"):
            self.assertEqual(wizard[f"{key}_help"], general[key])

    def test_r125_r30_no_default(self):
        """R125, R30: a new Dominican company has no legal setting chosen."""
        company = self.env["res.company"].create(
            {
                "name": "Alquileres Ficticios Nuevos SRL",
                "country_id": self.env.ref("base.do").id,
            }
        )
        for key in ("deposit", "late", "damage", "loss", "compensation_tax"):
            self.assertFalse(company._rental_legal_value(key), key)
