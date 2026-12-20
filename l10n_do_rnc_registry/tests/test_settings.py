from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import PARAM, RncCommon


@tagged("post_install", "-at_install")
class TestSettings(RncCommon):
    def settings(self, **values):
        return self.env["res.config.settings"].create(values)

    def test_at15_install_state_and_weekly_switch(self):
        """AT-15 (R3, R50, R51): nothing at install; the weekly download needs
        the terms confirmation."""
        cron = self.env.ref("l10n_do_rnc_registry.ir_cron_update")
        self.assertFalse(cron.active)
        self.assertEqual((cron.interval_number, cron.interval_type), (1, "weeks"))
        self.assertEqual(cron.nextcall.weekday(), 6)  # Sunday
        self.assertEqual((cron.nextcall.hour, cron.nextcall.minute), (8, 0))
        self.assertFalse(self.Entry.search_count([]))
        self.assertFalse(self.Run.search_count([]))
        self.assertFalse(self.Registry._get_state()["loaded"])
        self.assertEqual(self.icp.get_param(PARAM + "source"), "csv")
        self.assertEqual(self.icp.get_param(PARAM + "stale_days"), "14")
        self.assertEqual(
            self.env.company.l10n_do_rnc_post_policy, "warn"
        )  # R67 default
        with self.assertRaises(UserError):
            self.settings(l10n_do_rnc_weekly=True).execute()
        self.assertFalse(cron.active)
        self.settings(l10n_do_rnc_weekly=True, l10n_do_rnc_terms_read=True).execute()
        self.assertTrue(cron.active)
        self.assertEqual(
            self.icp.get_param(PARAM + "terms_confirmed_by"), str(self.env.uid)
        )
        self.assertTrue(self.icp.get_param(PARAM + "terms_confirmed_on"))
        settings = self.settings()
        self.assertTrue(settings.l10n_do_rnc_weekly)
        settings.l10n_do_rnc_weekly = False
        settings.execute()
        self.assertFalse(cron.active)

    def test_r45_settings_information(self):
        """R45, R51: list date, last check, listed count and last run; the
        source and the staleness limit are stored as parameters."""
        run = self.load()
        settings = self.settings()
        self.assertEqual(str(settings.l10n_do_rnc_list_date), "2026-11-28")
        self.assertTrue(settings.l10n_do_rnc_last_checked)
        self.assertEqual(settings.l10n_do_rnc_listed_count, 9)
        self.assertEqual(settings.l10n_do_rnc_last_run_id, run)
        self.settings(l10n_do_rnc_source="txt", l10n_do_rnc_stale_days=30).execute()
        self.assertEqual(self.icp.get_param(PARAM + "source"), "txt")
        self.assertEqual(self.icp.get_param(PARAM + "stale_days"), "30")

    def test_r49_import_now(self):
        """R49: Import now queues a run of the configured source and triggers
        the job; the job downloads it."""
        self.icp.set_param(PARAM + "source", "txt")
        from .fixtures import T1_LINES, txt_zip

        self.serve_txt(txt_zip(T1_LINES))
        triggers = self.env["ir.cron.trigger"].search_count([])
        self.Run.action_import_now()
        run = self.Run.search([], order="id desc", limit=1)
        self.assertEqual(run.state, "queued")
        self.assertEqual(run.source, "txt")
        self.assertEqual(run.user_id, self.env.user)
        self.assertGreater(self.env["ir.cron.trigger"].search_count([]), triggers)
        self.process()
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(self.server.requests[-1]["path"], "/DGII_RNC.zip")

    def test_at16_access_rights(self):
        """AT-16 (R17): an invoicing user reads entries only."""
        self.load()
        billing = new_test_user(
            self.env, login="rnc_billing", groups="account.group_account_invoice"
        )
        manager = new_test_user(
            self.env, login="rnc_manager", groups="account.group_account_manager"
        )
        entry = self.entry("199000005").with_user(billing)
        self.assertEqual(entry.legal_name, "ALFA PRUEBA SRL")
        with self.assertRaises(AccessError):
            entry.write({"legal_name": "X"})
        with self.assertRaises(AccessError):
            entry.unlink()
        with self.assertRaises(AccessError):
            self.Entry.with_user(billing).create({"number": "199000064"})
        with self.assertRaises(AccessError):
            self.Run.with_user(billing).search([])
        with self.assertRaises(AccessError):
            self.Run.with_user(billing).action_import_now()
        with self.assertRaises(AccessError):
            self.env["l10n_do_rnc.upload"].with_user(billing).create({})
        # The accounting manager reads runs and may start one.
        self.assertTrue(self.Run.with_user(manager).search([]))
        with self.assertRaises(AccessError):
            self.entry("199000005").with_user(manager).write({"legal_name": "X"})
