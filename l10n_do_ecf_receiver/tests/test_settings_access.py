# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Issue #256: the R23 rate limits are for accounting administrators only, and a
system administrator without accounting rights can still save the general
settings."""

from odoo.exceptions import AccessError
from odoo.tests import Form, HttpCase, TransactionCase, new_test_user, tagged

from ..const import FAILURE_LIMIT_PARAM, GLOBAL_LIMIT_PARAM, RATE_LIMIT_PARAM

RESTRICT_TEMPLATES = "mail.restrict.template.rendering"
LIMITS = {
    RATE_LIMIT_PARAM % ("seed", "minute"): "7",
    RATE_LIMIT_PARAM % ("seed", "hour"): "70",
    RATE_LIMIT_PARAM % ("validate", "minute"): "8",
    RATE_LIMIT_PARAM % ("validate", "hour"): "80",
    RATE_LIMIT_PARAM % ("reception", "minute"): "9",
    RATE_LIMIT_PARAM % ("reception", "hour"): "90",
    RATE_LIMIT_PARAM % ("approval", "minute"): "11",
    RATE_LIMIT_PARAM % ("approval", "hour"): "110",
    GLOBAL_LIMIT_PARAM: "333",
    FAILURE_LIMIT_PARAM: "13",
}


class SettingsAccessCommon:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The e-CF settings are shown for Dominican companies only.
        country_do = cls.env.ref("base.do")
        cls.env.company.write(
            {"country_id": country_do.id, "account_fiscal_country_id": country_do.id}
        )
        cls.sysadmin = new_test_user(
            cls.env,
            "ecf_rcv_sysadmin",
            groups="base.group_user,base.group_system",
        )
        cls.accounting_admin = new_test_user(
            cls.env,
            "ecf_rcv_accounting_admin",
            groups="base.group_user,base.group_system,account.group_account_manager",
        )
        cls.icp = cls.env["ir.config_parameter"].sudo()
        for key, value in LIMITS.items():
            cls.icp.set_param(key, value)
        cls.icp.set_param(RESTRICT_TEMPLATES, False)

    def assertLimitsUnchanged(self):
        self.assertEqual({key: self.icp.get_param(key) for key in LIMITS}, LIMITS)


@tagged("post_install", "-at_install")
class TestSettingsAccess(SettingsAccessCommon, TransactionCase):
    def test_01_sysadmin_saves_settings(self):
        """Issue #256: a system administrator without accounting rights opens the
        settings, changes an unrelated option and saves; the R23 limits keep
        their values."""
        self.assertFalse(self.sysadmin.has_group("account.group_account_manager"))
        with Form(self.env["res.config.settings"].with_user(self.sysadmin)) as form:
            form.restrict_template_rendering = True
        form.record.execute()
        self.assertTrue(self.icp.get_param(RESTRICT_TEMPLATES))
        self.assertLimitsUnchanged()

    def test_02_sysadmin_neither_sees_nor_changes_limits(self):
        """Issue #256, R23: the limits stay hidden from, and closed to, a system
        administrator without accounting rights."""
        Settings = self.env["res.config.settings"].with_user(self.sysadmin)
        self.assertFalse(
            [name for name in Settings.fields_get() if "_rcv_limit_" in name]
        )
        settings = Settings.create({})
        with self.assertRaises(AccessError):
            settings.read(["l10n_do_ecf_rcv_limit_seed_minute"])
        with self.assertRaises(AccessError):
            Settings.create({"l10n_do_ecf_rcv_limit_seed_minute": 1}).execute()
        self.assertLimitsUnchanged()

    def test_03_accounting_admin_changes_limits(self):
        """R23: an accounting administrator still sees and changes the limits."""
        Settings = self.env["res.config.settings"].with_user(self.accounting_admin)
        with Form(Settings) as form:
            self.assertEqual(form.l10n_do_ecf_rcv_limit_seed_minute, 7)
            self.assertEqual(form.l10n_do_ecf_rcv_limit_failures, 13)
            form.l10n_do_ecf_rcv_limit_seed_minute = 5
            form.l10n_do_ecf_rcv_limit_failures = 4
        form.record.execute()
        self.assertEqual(
            self.icp.get_param(RATE_LIMIT_PARAM % ("seed", "minute")), "5"
        )
        self.assertEqual(self.icp.get_param(FAILURE_LIMIT_PARAM), "4")
        self.assertEqual(self.icp.get_param(GLOBAL_LIMIT_PARAM), "333")


@tagged("post_install", "-at_install")
class TestSettingsAccessTour(SettingsAccessCommon, HttpCase):
    def test_sysadmin_saves_settings_in_browser(self):
        """Issue #256 through the user interface: a system administrator without
        accounting rights changes an unrelated option and saves."""
        self.start_tour(
            "/odoo/settings",
            "l10n_do_ecf_receiver_settings_tour",
            login=self.sysadmin.login,
        )
        self.assertTrue(self.icp.get_param(RESTRICT_TEMPLATES))
        self.assertLimitsUnchanged()
