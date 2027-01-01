# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import freeze_time, tagged

from .common import RentalReturnCommon, local


@tagged("post_install", "-at_install")
class TestLegalSettings(RentalReturnCommon):
    def setUp(self):
        super().setUp()
        dop = self.env.ref("base.DOP")
        self.company3 = self._create_rental_company("Ficticia Tres SRL", dop)
        self.env.user.company_ids = [Command.link(self.company3.id)]
        self.user_acc.company_ids = [Command.link(self.company3.id)]
        self.user_mgr.company_ids = [Command.link(self.company3.id)]
        self.user_sal.company_ids = [Command.link(self.company3.id)]

    def test_r30_no_default(self):
        """R30: a new company has no legal setting, and an action that needs
        one is refused with the message naming the setting and the
        company."""
        for key in ("deposit", "late", "damage", "loss", "compensation_tax"):
            self.assertFalse(self.company3._rental_legal_value(key))
        with self.assertRaisesRegex(
            UserError, "«Security deposits when collected».*Ficticia Tres SRL"
        ):
            self.company3._rental_check_legal_setting("deposit")
        with self.assertRaisesRegex(UserError, "«Damage charges»"):
            self.company3._rental_charge_treatment("damage")
        # L5 is needed by a compensation treatment.
        self.company3.with_user(self.user_acc).sudo().write(
            {"rental_tax_treatment_damage": "compensation"}
        )
        with self.assertRaisesRegex(UserError, "«Tax for compensation»"):
            self.company3._rental_charge_treatment("damage")

    def test_t24_who_chooses_and_log(self):
        """T24 (R30, R33): U-SAL and U-MGR cannot write a setting. U-ACC sets
        guarantee at 2027-02-01 10:00: one log row (C3, L1, guarantee, U-ACC,
        2027-02-01 14:00 UTC). Changing it adds a row and keeps the first;
        deleting or editing a row is refused."""
        for user in (self.user_sal, self.user_mgr):
            with self.assertRaises(AccessError):
                self.company3.with_user(user).write(
                    {"rental_tax_treatment_deposit": "guarantee"}
                )
            with self.assertRaises(AccessError):
                self.env["rental.legal.settings.wizard"].with_user(user).action_open(
                    self.company3
                )
        Wizard = self.env["rental.legal.settings.wizard"].with_user(self.user_acc)
        with freeze_time(local("2027-02-01 10:00")):
            action = Wizard.action_open(self.company3)
            wizard = Wizard.browse(action["res_id"])
            self.assertIn("IAS 32", wizard.deposit_help)
            self.assertEqual(wizard.deposit_chosen, "Not chosen yet")
            wizard.deposit = "guarantee"
            wizard.action_save()
        choices = self.env["rental.legal.choice"].search(
            [("company_id", "=", self.company3.id)]
        )
        self.assertEqual(len(choices), 1)
        self.assertEqual(choices.setting, "deposit")
        self.assertEqual(choices.value, "guarantee")
        self.assertEqual(choices.user_id, self.user_acc)
        self.assertEqual(choices.chosen_at, datetime(2027, 2, 1, 14, 0))
        self.assertIn("IAS 32", choices.sources_text)
        self.assertEqual(self.company3.rental_tax_treatment_deposit, "guarantee")
        with freeze_time(local("2027-02-02 10:00")):
            action = Wizard.action_open(self.company3)
            wizard = Wizard.browse(action["res_id"])
            self.assertIn("Contadora Ficticia", wizard.deposit_chosen)
            wizard.deposit = "fiscal_document"
            wizard.action_save()
        choices = self.env["rental.legal.choice"].search(
            [("company_id", "=", self.company3.id)]
        )
        self.assertEqual(choices.mapped("value"), ["fiscal_document", "guarantee"])
        with self.assertRaises(UserError):
            choices.with_user(self.user_acc).unlink()
        with self.assertRaises(UserError):
            choices.sudo().unlink()
        with self.assertRaises(UserError):
            choices[0].sudo().write({"value": "guarantee"})
        self.assertEqual(
            self.env["rental.legal.choice"]
            .with_user(self.user_acc)
            .with_context(allowed_company_ids=self.company3.ids)
            .search_count([("company_id", "=", self.company3.id)]),
            2,
        )
        # The log is shown to accounting administrators only.
        with self.assertRaises(AccessError):
            self.env["rental.legal.choice"].with_user(self.user_mgr).search([])

    def test_r33_compensation_tax_log(self):
        """R33: L5 logs the tax chosen, or "none"."""
        tax = self.env["account.tax"].create(
            {
                "name": "Exento ficticio",
                "amount": 0.0,
                "type_tax_use": "sale",
                "company_id": self.company3.id,
            }
        )
        Wizard = self.env["rental.legal.settings.wizard"].with_user(self.user_acc)
        wizard = Wizard.browse(Wizard.action_open(self.company3)["res_id"])
        wizard.write({"compensation_tax_mode": "tax", "compensation_tax_id": tax.id})
        wizard.action_save()
        wizard = Wizard.browse(Wizard.action_open(self.company3)["res_id"])
        wizard.compensation_tax_mode = "none"
        wizard.action_save()
        choices = self.env["rental.legal.choice"].search(
            [("company_id", "=", self.company3.id)], order="id"
        )
        self.assertEqual(choices.mapped("value"), ["tax", "none"])
        self.assertEqual(choices[0].tax_id, tax)
        self.assertTrue(self.company3.rental_compensation_tax_none)
        self.assertFalse(self.company3.rental_compensation_tax_id)
        with self.assertRaises(ValidationError):
            self.company3.sudo().write(
                {
                    "rental_compensation_tax_id": tax.id,
                    "rental_compensation_tax_none": True,
                }
            )

    def test_r32_snapshot(self):
        """R32: a charge keeps the treatment it was created under."""
        order, rental = self._rental_ra()
        charge = self.env["rental.charge"]._rental_create_charge(
            rental, "damage", 1, 500.0, "Daño de prueba"
        )
        self.assertEqual(charge.tax_treatment, "service")
        self._choose_legal_settings(
            self.company, damage="compensation", compensation_tax="none"
        )
        self.assertEqual(charge.tax_treatment, "service")
        self.assertEqual(
            self.env["rental.charge"]
            ._rental_create_charge(rental, "damage", 1, 500.0, "Otro daño")
            .tax_treatment,
            "compensation",
        )

    def test_r30_settings_form_saves_unchanged_values(self):
        """R30: an administrator who is not an accounting administrator can
        still save the settings form; the legal settings stay unchanged."""
        admin = self._create_user(
            "u_admin", "Administradora Ficticia", "base.group_system"
        )
        settings = (
            self.env["res.config.settings"]
            .with_user(admin)
            .with_company(self.company)
            .create({"rental_return_cutoff": 17.5})
        )
        settings.execute()
        self.assertEqual(self.company.rental_return_cutoff, 17.5)
        self.assertEqual(self.company.rental_tax_treatment_damage, "service")
