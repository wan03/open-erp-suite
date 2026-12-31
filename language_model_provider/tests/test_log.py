# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import datetime

from dateutil.relativedelta import relativedelta
from freezegun import freeze_time
from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools import mute_logger
from odoo.tools.safe_eval import safe_eval

from .common import LanguageModelCommon


@tagged("post_install", "-at_install")
class TestRequestLog(LanguageModelCommon):
    def test_16_access(self):
        """Test 16 (R50, R55): users read their own rows; managers read every
        row of their allowed companies; nobody writes."""
        own = self.make_log("2026-12-10 10:00:00", user=self.u1)
        other = self.make_log("2026-12-10 10:00:00", user=self.u2)
        on_c2 = self.make_log("2026-12-10 10:00:00", user=self.u1, company=self.c2)
        Log = self.env["language.model.request"]
        all_rows = own | other | on_c2
        self.assertEqual(
            Log.with_user(self.u1).search([("id", "in", all_rows.ids)]), own
        )
        manager = new_test_user(
            self.env,
            login="gestor.prueba",
            name="Gestor Prueba",
            groups="base.group_user,language_model_provider.group_language_model_manager",
            company_id=self.c1.id,
            company_ids=[Command.set(self.c1.ids)],
        )
        self.assertEqual(
            Log.with_user(manager).search([("id", "in", all_rows.ids)]), own | other
        )
        manager.company_ids = [Command.link(self.c2.id)]
        self.assertEqual(
            Log.with_user(manager)
            .with_context(allowed_company_ids=[self.c1.id, self.c2.id])
            .search([("id", "in", all_rows.ids)]),
            all_rows,
        )
        self.assertTrue(
            self.env.ref("base.group_system").all_implied_ids
            & self.env.ref("language_model_provider.group_language_model_manager")
        )
        for user in (self.u1, manager, self.admin):
            with self.assertRaises(AccessError), mute_logger("odoo.models"):
                own.with_user(user).write({"status": "error"})
            with self.assertRaises(AccessError), mute_logger("odoo.models"):
                own.with_user(user).unlink()
            with self.assertRaises(AccessError), mute_logger("odoo.models"):
                Log.with_user(user).create(
                    {
                        "user_id": user.id,
                        "company_id": self.c1.id,
                        "purpose": "x",
                        "status": "ok",
                    }
                )

    def test_17_retention(self):
        """Test 17 (R56): rows older than the retention are deleted."""
        self.assertEqual(self.c1.language_model_log_retention_days, 400)
        old = self.make_log("2025-11-25 12:00:00")
        kept = self.make_log("2025-11-27 12:00:00")
        with freeze_time("2026-12-31 12:00:00"):
            self.env["language.model.request"]._gc_language_model_requests()
        self.assertFalse(old.exists())
        self.assertTrue(kept.exists())

    def test_17_retention_minimum(self):
        """R56: at least 30 days."""
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.c1.language_model_log_retention_days = 29
        self.c1.language_model_log_retention_days = 30

    def _filter_domain(self, name):
        arch = self.env["language.model.request"].get_view(view_type="search")["arch"]
        node = etree.fromstring(arch).xpath(f"//filter[@name='{name}']")[0]
        return safe_eval(
            node.get("domain"),
            {
                "context_today": lambda: datetime.now().date(),
                "relativedelta": relativedelta,
                "uid": self.u1.id,
            },
        )

    @freeze_time("2026-12-20 12:00:00")
    def test_19_figures(self):
        """Test 19 (R54): figures per user, the filters and the pivot's
        default grouping."""
        Log = self.env["language.model.request"]
        rows = (
            self.make_log(
                "2026-12-02 10:00:00",
                input_tokens=100,
                output_tokens=20,
                cost_company=0.0216,
            )
            | self.make_log(
                "2026-12-03 10:00:00",
                input_tokens=300,
                output_tokens=40,
                cost_company=0.0552,
            )
            | self.make_log("2026-12-04 10:00:00", status="cache", sent=False)
            | self.make_log(
                "2026-12-05 10:00:00", user=self.u2, status="error", error_kind="server"
            )
        )
        nov = self.make_log("2026-11-15 10:00:00", user=self.u2)
        groups = Log._read_group(
            [("id", "in", rows.ids)],
            ["user_id"],
            ["__count", "input_tokens:sum", "output_tokens:sum", "cost_company:sum"],
        )
        figures = {user: values for user, *values in groups}
        self.assertEqual(figures[self.u1][:3], [3, 400, 60])
        self.assertAlmostEqual(figures[self.u1][3], 0.0768, places=6)
        self.assertEqual(figures[self.u2], [1, 0, 0, 0.0])
        all_rows = rows | nov
        for name, expected in (
            ("reused", rows[2]),
            ("errors", rows[3]),
            ("refused", Log),
            ("this_month", rows),
            ("last_month", nov),
            ("mine", rows[:3]),
        ):
            domain = [("id", "in", all_rows.ids)] + self._filter_domain(name)
            self.assertEqual(Log.search(domain), expected, name)
        action = self.env.ref("language_model_provider.language_model_request_action")
        context = safe_eval(action.context)
        self.assertEqual(context["pivot_row_groupby"], ["user_id"])
        self.assertEqual(context["pivot_column_groupby"], ["date:month"])
        self.assertIn("pivot", action.view_mode)
        self.assertIn("graph", action.view_mode)
