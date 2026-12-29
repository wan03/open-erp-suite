# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""specs/contract_recurring_revenue.md section B (R14-R17), acceptance test 9."""

from ast import literal_eval

from lxml import etree

from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from .common import D, RevenueDataMixin

MEASURES = {
    "opening_mrr_company",
    "closing_mrr_company",
    "movement_company",
    "currency_effect",
}


@tagged("post_install", "-at_install")
class TestRevenueScreens(RevenueDataMixin, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_revenue_data()
        cls._create_main_scenario()
        cls.company._contract_revenue_compute(D("2026-04-15"))
        user_vals = {
            "company_id": cls.company.id,
            "company_ids": [(6, 0, cls.company.ids)],
        }
        cls.billing_user = new_test_user(
            cls.env,
            "crr_screen_billing",
            groups="base.group_user,account.group_account_invoice",
            **user_vals,
        )
        cls.manager = new_test_user(
            cls.env,
            "crr_screen_manager",
            groups="base.group_user,account.group_account_manager",
            **user_vals,
        )

    def _arch(self, model, view_type, user):
        views = self.env[model].with_user(user).get_views([(False, view_type)])
        return etree.fromstring(views["views"][view_type]["arch"])

    def _visible_menus(self, user):
        return self.env["ir.ui.menu"].with_user(user)._visible_menu_ids()

    def test_01_menus(self):
        """R14, R15, R49 (acceptance tests 8, 9): both menus sit under Invoicing ▸
        Reporting and billing users and managers can open them."""
        summary_menu = self.env.ref("contract_revenue_report.menu_contract_revenue")
        rows_menu = self.env.ref(
            "contract_revenue_report.menu_contract_revenue_by_contract"
        )
        reporting = self.env.ref("account.menu_finance_reports")
        self.assertEqual(summary_menu.parent_id, reporting)
        self.assertEqual(rows_menu.parent_id, reporting)
        self.assertEqual(summary_menu.name, "Recurring revenue")
        self.assertEqual(rows_menu.name, "Recurring revenue by contract")
        for user in (self.billing_user, self.manager):
            visible = self._visible_menus(user)
            self.assertIn(summary_menu.id, visible, user.login)
            self.assertIn(rows_menu.id, visible, user.login)
            # The summary menu's server action runs for them and opens the list.
            action = summary_menu.action.with_user(user).run()
            self.assertEqual(action["res_model"], "contract.revenue.summary")
        billing = self.env.ref("account.group_account_invoice")
        self.assertEqual(summary_menu.group_ids, billing)
        self.assertEqual(rows_menu.group_ids, billing)

    def test_02_summary_screen(self):
        """R14 (acceptance tests 8, 9): latest month first, the month in progress
        marked, a line graph of closing MRR, the Recompute button for managers
        only."""
        action = self.env["contract.revenue.summary"].action_open_summary()
        self.assertEqual(action["res_model"], "contract.revenue.summary")
        self.assertIn("list", action["view_mode"])
        self.assertIn("graph", action["view_mode"])
        lines = self.env["contract.revenue.summary"].search([])
        self.assertEqual(
            lines.mapped("month"),
            [D("2026-04-01"), D("2026-03-01"), D("2026-02-01"), D("2026-01-01")],
        )
        self.assertTrue(lines[0].in_progress)
        self.assertEqual(lines[0].month_label, "2026-04")
        list_arch = self._arch("contract.revenue.summary", "list", self.manager)
        self.assertTrue(list_arch.xpath("//button[@name='action_recompute']"))
        self.assertTrue(list_arch.xpath("//field[@name='month_status']"))
        self.assertEqual(lines[0].month_status, "in_progress")
        self.assertEqual(lines[1].month_status, "closed")
        # R10: when the company was last computed is shown.
        self.assertTrue(lines[0].computed_at)
        computed = list_arch.xpath("//field[@name='computed_at']")
        self.assertEqual(computed[0].get("optional"), "show")
        self.assertIn("in_progress", list_arch.get("decoration-info", ""))
        billing_arch = self._arch("contract.revenue.summary", "list", self.billing_user)
        self.assertFalse(billing_arch.xpath("//button[@name='action_recompute']"))
        graph = self._arch("contract.revenue.summary", "graph", self.manager)
        self.assertEqual(graph.get("type"), "line")
        self.assertEqual(
            graph.xpath("//field[@name='month']")[0].get("interval"), "month"
        )
        self.assertEqual(
            graph.xpath("//field[@type='measure']")[0].get("name"), "closing_mrr"
        )

    def test_03_summary_grouped_by_company_when_several(self):
        """R14: the summary is grouped by company only when the user works in more
        than one company."""
        Summary = self.env["contract.revenue.summary"]
        one = Summary.with_company(self.company).action_open_summary()
        self.assertFalse(one["context"].get("group_by"))
        other = self.env["res.company"].create({"name": "Otra Empresa SRL"})
        several = Summary.with_context(
            allowed_company_ids=[self.company.id, other.id]
        ).action_open_summary()
        self.assertEqual(several["context"].get("group_by"), ["company_id"])

    def test_04_rows_pivot_graph_and_filters(self):
        """R15, R17 (acceptance test 9): the pivot and bar graph defaults, the
        filters and groupings, additive measures only, no rate."""
        Rows = self.env["contract.revenue.month"]
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "contract_revenue_report.contract_revenue_month_action"
        )
        self.assertEqual(action["view_mode"].split(",")[0], "pivot")
        self.assertIn("graph", action["view_mode"])
        self.assertIn("list", action["view_mode"])
        pivot = self._arch("contract.revenue.month", "pivot", self.manager)
        self.assertEqual(pivot.xpath("//field[@type='row']")[0].get("name"), "month")
        self.assertEqual(pivot.xpath("//field[@type='col']")[0].get("name"), "kind")
        self.assertEqual(
            [f.get("name") for f in pivot.xpath("//field[@type='measure']")],
            ["movement_company"],
        )
        graph = self._arch("contract.revenue.month", "graph", self.manager)
        self.assertEqual(graph.get("type"), "bar")
        self.assertEqual(graph.get("stacked"), "1")
        self.assertEqual(
            [(f.get("name"), f.get("type")) for f in graph.xpath("//field")],
            [("month", None), ("kind", None), ("movement_company", "measure")],
        )
        search = self._arch("contract.revenue.month", "search", self.manager)
        searchable = {f.get("name") for f in search.xpath("//field")}
        self.assertLessEqual(
            {
                "contract_id",
                "commercial_partner_id",
                "country_id",
                "user_id",
                "contract_template_id",
                "company_id",
                "kind",
            },
            searchable,
        )
        group_bys = {
            literal_eval(f.get("context"))["group_by"]
            for f in search.xpath("//filter[@context]")
        }
        self.assertLessEqual(
            {
                "month:month",
                "kind",
                "commercial_partner_id",
                "country_id",
                "user_id",
                "contract_template_id",
                "contract_id",
                "company_id",
            },
            group_bys,
        )
        self.assertTrue(search.xpath("//filter[@date='month']"))
        # Measures offered by pivot and graph: the additive company figures only.
        fields = Rows.fields_get(attributes=["type", "aggregator"])
        measures = {
            name
            for name, desc in fields.items()
            if desc["type"] in ("integer", "float", "monetary")
            and desc.get("aggregator")
        }
        self.assertEqual(measures, MEASURES)
        self.assertFalse([name for name in fields if "rate" in name])
        # March: expansion 1,000.00 and reactivation 1,500.00.
        groups = Rows._read_group(
            [("month", "=", D("2026-03-01"))], ["kind"], ["movement_company:sum"]
        )
        by_kind = dict(groups)
        self.assertEqual(by_kind["expansion"], 1000.0)
        self.assertEqual(by_kind["reactivation"], 1500.0)
        # Grouping by customer country gives one group.
        countries = Rows._read_group([], ["country_id"], ["__count"])
        self.assertEqual([c for c, _count in countries], [self.country_do])

    def test_05_revenue_history_button(self):
        """R16 (acceptance test 9): the contract's smart button opens its rows."""
        self.assertEqual(self.c2.with_user(self.billing_user).revenue_month_count, 4)
        action = self.c2.with_user(self.billing_user).action_view_revenue_months()
        self.assertEqual(action["res_model"], "contract.revenue.month")
        self.assertEqual(action["views"][0][1], "list")
        rows = self.env["contract.revenue.month"].search(action["domain"])
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows.contract_id, self.c2)
        form = (
            self.env["contract.contract"]
            .with_user(self.billing_user)
            .get_views(
                [
                    (
                        self.env.ref(
                            "contract.contract_contract_customer_form_view"
                        ).id,
                        "form",
                    )
                ]
            )
        )
        arch = etree.fromstring(form["views"]["form"]["arch"])
        self.assertTrue(arch.xpath("//button[@name='action_view_revenue_months']"))


@tagged("post_install", "-at_install")
class TestRevenueTour(RevenueDataMixin, HttpCase):
    def test_tour_recurring_revenue(self):
        """R14, R15 (acceptance test 9), in a browser: an account manager opens the
        month summary (April first, in progress, Recompute shown) and the
        revenue by contract pivot (March: expansion 1,000.00, reactivation
        1,500.00)."""
        self._setup_revenue_data()
        self._create_main_scenario()
        self.company._contract_revenue_compute(D("2026-04-15"))
        manager = new_test_user(
            self.env,
            "crr_tour_manager",
            password="crr_tour_manager",
            groups="base.group_user,account.group_account_manager",
            company_id=self.company.id,
            company_ids=[(6, 0, self.company.ids)],
        )
        self.assertTrue(manager)
        self.start_tour(
            "/odoo",
            "contract_revenue_report_tour",
            login="crr_tour_manager",
        )
