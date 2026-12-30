# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 8 and 9 of "A and B: goals" (rights, export), and the
common rules R2 and R3 for this module."""

import json

from lxml import etree

from odoo.exceptions import AccessError
from odoo.tests import tagged

from odoo.addons.mail.tests.common import mail_new_test_user

from .common import DAY, HOUR, T0, GoalCase

GOAL_SETTINGS = [
    "goal_kind",
    "goal_domain",
    "goal_model_id",
    "goal_related_domain",
    "goal_link_field_id",
    "goal_date_field_id",
    "goal_amount_field_id",
    "goal_stop",
    "attribution_days",
    "attribution_basis",
]


@tagged("post_install", "-at_install")
class TestGoalRules(GoalCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_automation_reader = mail_new_test_user(
            cls.env,
            login="automation_reader",
            name="Rita Reader",
            email="rita.reader@example.com",
            groups="base.group_user,automation_oca.group_automation_user,"
            "sales_team.group_sale_salesman_all_leads",
        )

    def test_ag08_rights(self):
        """AG-8 (R39, R5): an automation user sees counts and rates, not
        revenue or amounts, and cannot write hits or check goals."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, e1, _e2, _e3, _lead_5 = self.run_scenario_1()
        g1_user = g1.with_user(self.user_automation_reader)
        g1_user.invalidate_recordset()
        self.assertEqual(g1_user.goal_reached_count, 2)
        self.assertEqual(g1_user.goal_conversion_rate, 66.67)
        self.assertEqual(
            e1.with_user(self.user_automation_reader).goal_conversion_count, 1
        )
        with self.assertRaises(AccessError):
            g1_user.read(["goal_revenue"])
        with self.assertRaises(AccessError):
            g1_user.read(["goal_attributed_revenue"])

        Configuration = self.env["automation.configuration"].with_user(
            self.user_automation_reader
        )
        arch = Configuration.get_view(view_type="form")["arch"]
        self.assertIn('name="goal_reached_count"', arch)
        self.assertIn('name="goal_conversion_rate"', arch)
        self.assertNotIn('name="goal_revenue"', arch)
        self.assertNotIn('name="goal_attributed_revenue"', arch)
        self.assertNotIn('name="action_check_goals"', arch)
        manager_arch = (
            self.env["automation.configuration"]
            .with_user(self.user_automation)
            .get_view(view_type="form")["arch"]
        )
        self.assertIn('name="goal_revenue"', manager_arch)
        self.assertIn('name="action_check_goals"', manager_arch)

        Hit = self.env["automation.goal.hit"].with_user(self.user_automation_reader)
        hits = Hit.search([("configuration_id", "=", g1.id)])
        self.assertEqual(len(hits), 2)
        list_arch = Hit.get_view(view_type="list")["arch"]
        self.assertNotIn('name="amount"', list_arch)
        with self.assertRaises(AccessError):
            hits.read(["amount"])
        with self.assertRaises(AccessError):
            hits[0].write({"attributed": False})
        with self.assertRaises(AccessError):
            hits.unlink()
        with self.assertRaises(AccessError):
            Hit.create(
                {
                    "configuration_id": g1.id,
                    "record_id": hits[0].record_id.id,
                    "res_model": "crm.lead",
                    "res_id": self.lead_3.id,
                }
            )
        with self.assertRaises(AccessError):
            g1_user.action_check_goals()
        # Managers read hits and amounts, and write none either.
        hits_manager = hits.with_user(self.user_automation)
        self.assertEqual(sum(hits_manager.mapped("amount")), 1500.0)
        with self.assertRaises(AccessError):
            hits_manager[0].write({"attributed": False})

    def test_r36_hits_list(self):
        """R36: the hits list sums amounts only when grouped by automation."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, _e1, _e2, _e3, _lead_5 = self.run_scenario_1()
        Hit = self.env["automation.goal.hit"].with_user(self.user_automation)
        by_automation = Hit.web_read_group(
            [], ["configuration_id"], ["amount:sum", "__count"]
        )["groups"]
        group = next(g for g in by_automation if g["configuration_id"][0] == g1.id)
        self.assertEqual(group["amount:sum"], 1500.0)
        by_step = Hit.web_read_group(
            [("configuration_id", "=", g1.id)],
            ["configuration_step_id"],
            ["amount:sum", "__count"],
        )["groups"]
        self.assertEqual(len(by_step), 2)
        for group in by_step:
            self.assertNotIn("amount:sum", group)
        by_month = Hit.web_read_group(
            [("configuration_id", "=", g1.id)],
            ["goal_date:month"],
            ["amount:sum", "__count"],
        )["groups"]
        self.assertNotIn("amount:sum", by_month[0])
        action = self.env.ref("automation_oca_goal.automation_goal_hit_act_window")
        self.assertEqual(action.res_model, "automation.goal.hit")
        menu = self.env.ref("automation_oca_goal.automation_goal_hit_menu")
        self.assertEqual(menu.action, action)
        search_arch = etree.fromstring(Hit.get_view(view_type="search")["arch"])
        filters = {node.get("name") for node in search_arch.iter("filter")}
        self.assertLessEqual(
            {"attributed", "group_configuration", "group_step", "group_month"},
            filters,
        )

    def test_ag09_export_import(self):
        """AG-9 (R18, R4): the goal settings survive an export and import;
        hits do not."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, _e1, _e2, _e3, _lead_5 = self.run_scenario_1()
        g1.write({"attribution_days": 10, "attribution_basis": "open"})
        data = json.loads(json.dumps(g1._export_configuration()))
        copy = self.env["automation.configuration"]._create_document_from_data(data)
        self.assertNotEqual(copy, g1)
        for name in GOAL_SETTINGS:
            self.assertEqual(copy[name], g1[name], name)
        self.assertFalse(self.hits(copy))
        # R4: a file without the goal keys imports with no goal.
        for key in list(data):
            if key.startswith("goal"):
                data.pop(key)
        old = self.env["automation.configuration"]._create_document_from_data(data)
        self.assertEqual(old.goal_kind, "none")
        self.assertTrue(old.goal_stop)
        self.assertEqual(old.attribution_days, 7)
        self.assertEqual(old.attribution_basis, "sent")

    def test_r18_export_related_goal(self):
        """R18: a related goal's model and fields are exported by external
        id."""
        g1, _e1, _e2, _e3 = self._create_g1()
        g1.write(
            {
                "goal_kind": "related",
                "goal_model_id": self.model_lead.id,
                "goal_related_domain": "[('type', '=', 'opportunity')]",
                "goal_link_field_id": self.field("crm.lead", "partner_id").id,
            }
        )
        data = g1._export_configuration()
        self.assertEqual(data["goal"]["model_id"], "crm.model_crm_lead")
        self.assertEqual(
            data["goal"]["link_field_id"], "crm.field_crm_lead__partner_id"
        )
        copy = self.env["automation.configuration"]._create_document_from_data(
            json.loads(json.dumps(data))
        )
        for name in GOAL_SETTINGS:
            self.assertEqual(copy[name], g1[name], name)

    def test_r02_no_goal(self):
        """R2: without a goal, nothing is checked or stopped, and nothing of
        sections A and B is computed."""
        g1, _e1, e2, _e3 = self._create_g1(goal_kind="none")
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(g1, T0)
            self.run_steps_at(T0)
            self.set_won(self.lead_1, T0 + DAY)
            self.run_goal_job(T0 + DAY + HOUR)
            with self.at(T0 + DAY + HOUR):
                g1.action_check_goals()
            self.run_steps_at(T0 + 3 * DAY)
        self.assertFalse(self.hits(g1))
        self.assertEqual(self.record_step(e2, self.lead_1).state, "done")
        self.assertEqual(len(self.emails_to("ana@example.com")), 2)
        g1.invalidate_recordset()
        self.assertEqual(g1.goal_enrolled_count, 0)
        self.assertEqual(g1.goal_revenue, 0.0)

    def test_r03_failing_goal_check(self):
        """R3: a goal check that fails puts the step in error and keeps
        nothing of it; other steps of the batch run."""
        g1, e1, _e2, _e3 = self._create_g1()
        other = self._create_configuration(
            "Plain welcome", domain="[('type', '=', 'lead')]"
        )
        welcome = self._create_step(other, "Welcome", "mail")
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(g1, T0)
            self.enrol(other, T0)
            # A goal filter on a field that does not exist fails when used.
            self.env.flush_all()
            self.env.cr.execute(
                "UPDATE automation_configuration SET goal_domain = %s WHERE id = %s",
                ["[('no_such_field', '=', 1)]", g1.id],
            )
            g1.invalidate_recordset()
            self.run_steps_at(T0)
        for lead in self.leads:
            record_step = self.record_step(e1, lead)
            self.assertEqual(record_step.state, "error")
            self.assertIn("no_such_field", record_step.error_trace)
            self.assertFalse(self.traces(e1, lead))
            self.assertEqual(self.record_step(welcome, lead).state, "done")
            self.assertEqual(len(self.emails_to(lead.email_from)), 1)
        self.assertFalse(self.hits(g1))
        # The run button reports the same error on the step.
        record_step = self.record_step(e1, self.lead_1)
        record_step.retry()
        with self.at(T0 + HOUR):
            record_step.action_run()
        self.assertEqual(record_step.state, "error")

    def test_r11_hit_already_recorded(self):
        """R11: recording a hit again adds nothing and raises no duplicate key
        error, which would put the participant's steps in error."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, _e1, _e2, _e3, _lead_5 = self.run_scenario_1()
        Hit = self.env["automation.goal.hit"].sudo()
        hits = Hit.search([("configuration_id", "=", g1.id)])
        self.assertTrue(hits)
        self.assertFalse(
            Hit._create_hits(
                [
                    {
                        "configuration_id": hit.configuration_id.id,
                        "record_id": hit.record_id.id,
                        "res_model": hit.res_model,
                        "res_id": hit.res_id,
                        "goal_date": hit.goal_date,
                        "currency_id": hit.currency_id.id,
                        "amount": hit.amount,
                        "attributed": False,
                    }
                    for hit in hits
                ]
            )
        )
        self.assertEqual(Hit.search([("configuration_id", "=", g1.id)]), hits)
