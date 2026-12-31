# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

PARAM = "l10n_do_ecf_receiver.rate_limit_seed_minute"


@tagged("post_install", "-at_install")
class TestReceiverSettingsRights(TransactionCase):
    """R3: only an accounting manager changes the rate limits of R23. Any
    other settings administrator can still save the settings, which leaves
    the rate limits as they are (found with every module installed: the
    rental settings could not be saved, issue #285)."""

    def test_r3_settings_saved_without_rate_limits(self):
        ICP = self.env["ir.config_parameter"].sudo()
        ICP.set_param(PARAM, "7")
        admin = new_test_user(
            self.env, login="rcv_settings_admin", groups="base.group_system"
        )
        Settings = self.env["res.config.settings"].with_user(admin)
        Settings.create({}).execute()
        self.assertEqual(ICP.get_param(PARAM), "7")
        with self.assertRaises(AccessError):
            Settings.create({"l10n_do_ecf_rcv_limit_seed_minute": 9})
        manager = new_test_user(
            self.env,
            login="rcv_settings_manager",
            groups="base.group_system,account.group_account_manager",
        )
        settings = (
            self.env["res.config.settings"]
            .with_user(manager)
            .create({"l10n_do_ecf_rcv_limit_seed_minute": 9})
        )
        self.assertEqual(settings.l10n_do_ecf_rcv_limit_seed_minute, 9)
        settings.execute()
        self.assertEqual(ICP.get_param(PARAM), "9")
