# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #256: the R12 freeze date is for account managers only (R49), and a
system administrator without accounting rights can still save the settings."""

from odoo.exceptions import AccessError
from odoo.tests import Form, HttpCase, TransactionCase, new_test_user, tagged

from .common import D

RESTRICT_TEMPLATES = "mail.restrict.template.rendering"


class SettingsAccessCommon:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.contract_revenue_freeze_date = D("2026-01-31")
        cls.sysadmin = new_test_user(
            cls.env,
            "crr_sysadmin",
            groups="base.group_user,base.group_system",
        )
        cls.account_manager = new_test_user(
            cls.env,
            "crr_settings_manager",
            groups="base.group_user,base.group_system,account.group_account_manager",
        )
        cls.icp = cls.env["ir.config_parameter"].sudo()
        cls.icp.set_param(RESTRICT_TEMPLATES, False)


@tagged("post_install", "-at_install")
class TestSettingsAccess(SettingsAccessCommon, TransactionCase):
    def test_01_sysadmin_saves_settings(self):
        """Issue #256: a system administrator without accounting rights changes an
        unrelated option and saves; the R12 freeze date keeps its value."""
        self.assertFalse(self.sysadmin.has_group("account.group_account_manager"))
        with Form(self.env["res.config.settings"].with_user(self.sysadmin)) as form:
            form.restrict_template_rendering = True
        form.record.execute()
        self.assertTrue(self.icp.get_param(RESTRICT_TEMPLATES))
        self.assertEqual(self.company.contract_revenue_freeze_date, D("2026-01-31"))

    def test_02_sysadmin_neither_sees_nor_changes_freeze_date(self):
        """Issue #256, R49: the freeze date stays hidden from, and closed to, a
        system administrator without accounting rights."""
        Settings = self.env["res.config.settings"].with_user(self.sysadmin)
        self.assertNotIn("contract_revenue_freeze_date", Settings.fields_get())
        settings = Settings.create({})
        with self.assertRaises(AccessError):
            settings.read(["contract_revenue_freeze_date"])
        with self.assertRaises(AccessError):
            Settings.create({"contract_revenue_freeze_date": D("2026-02-28")})
        self.assertEqual(self.company.contract_revenue_freeze_date, D("2026-01-31"))

    def test_03_account_manager_changes_freeze_date(self):
        """R12, R49: an account manager still sees and changes the freeze date."""
        Settings = self.env["res.config.settings"].with_user(self.account_manager)
        with Form(Settings) as form:
            self.assertEqual(form.contract_revenue_freeze_date, D("2026-01-31"))
            form.contract_revenue_freeze_date = D("2026-02-28")
        form.record.execute()
        self.assertEqual(self.company.contract_revenue_freeze_date, D("2026-02-28"))


@tagged("post_install", "-at_install")
class TestSettingsAccessTour(SettingsAccessCommon, HttpCase):
    def test_sysadmin_saves_settings_in_browser(self):
        """Issue #256 through the user interface: a system administrator without
        accounting rights changes an unrelated option and saves."""
        self.start_tour(
            "/odoo/settings",
            "contract_revenue_report_settings_tour",
            login=self.sysadmin.login,
        )
        self.assertTrue(self.icp.get_param(RESTRICT_TEMPLATES))
        self.assertEqual(self.company.contract_revenue_freeze_date, D("2026-01-31"))
