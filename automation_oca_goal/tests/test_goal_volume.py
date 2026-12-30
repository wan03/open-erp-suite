# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 7 of "A and B: goals": the goal job and the figures use
a number of queries that does not depend on the number of participants."""

from odoo.tests import tagged

from .common import DAY, HOUR, T0, GoalCase


@tagged("post_install", "-at_install")
class TestGoalVolume(GoalCase):
    def _create_many(self, prefix, count, won):
        """An automation over ``count`` leads named "<prefix> 0001"..., with
        one root server-action step and G1's goal; the first ``won`` leads
        are won at T0 + 1 day."""
        leads = self.env["crm.lead"].create(
            [
                {
                    "name": f"{prefix} {number:04d}",
                    "type": "lead",
                    "email_from": f"{prefix.lower()}{number:04d}@example.com",
                    "expected_revenue": 10,
                }
                for number in range(1, count + 1)
            ]
        )
        configuration = self._create_configuration(
            f"{prefix} leads",
            domain=f"[('type', '=', 'lead'), ('name', '=like', '{prefix} %')]",
        )
        configuration.write(self._document_goal())
        self._create_step(
            configuration,
            "Mark hot",
            "action",
            server_action_id=self.action_mark_hot.id,
        )
        self.enrol(configuration, T0)
        self.run_steps_at(T0)
        self.set_won(leads[:won], T0 + DAY)
        return configuration

    def _count_queries(self, function):
        self.env.flush_all()
        self.env.invalidate_all()
        before = self.env.cr.sql_log_count
        function()
        self.env.flush_all()
        return self.env.cr.sql_log_count - before

    def _read_figures(self, configuration):
        configuration.read(
            [
                "goal_enrolled_count",
                "goal_met_at_entry_count",
                "goal_reached_count",
                "goal_reach_rate",
                "goal_attributed_count",
                "goal_conversion_rate",
                "goal_revenue",
                "goal_attributed_revenue",
            ]
        )

    def test_ag07_many_leads(self):
        """AG-7 (R16, R6): 2,000 participants, 300 hits, as many queries as
        20 participants and 3 hits."""
        warm_up = self._create_many("Warm", 5, 1)
        g6 = self._create_many("Goal", 2000, 300)
        small = self._create_many("Small", 20, 3)
        with self.at(T0 + DAY + HOUR):
            # The first check fills the caches (external ids, defaults).
            self._count_queries(warm_up._check_goals)
            many_queries = self._count_queries(g6._check_goals)
            small_queries = self._count_queries(small._check_goals)
        self.assertEqual(len(self.hits(g6)), 300)
        self.assertEqual(len(self.hits(small)), 3)
        self.assertEqual(many_queries, small_queries)
        self._count_queries(lambda: self._read_figures(warm_up))
        many_queries = self._count_queries(lambda: self._read_figures(g6))
        small_queries = self._count_queries(lambda: self._read_figures(small))
        self.assertEqual(many_queries, small_queries)
        self.assertRecordValues(
            g6,
            [
                {
                    "goal_enrolled_count": 2000,
                    "goal_reached_count": 300,
                    "goal_reach_rate": 15.0,
                    "goal_revenue": 3000.0,
                }
            ],
        )

    def test_r16_job_checks_every_automation(self):
        """R16: the job checks every automation with a goal that is not in
        draft, and the button does the same for one automation."""
        g1, _e1, _e2, _e3 = self._create_g1()
        draft, _e1, _e2, _e3 = self._create_g1(name="Lead to win (draft)")
        with self.mock_mail_gateway(), self.mockSMSGateway():
            self.enrol(g1, T0)
            with self.at(T0):
                draft.run_automation()
            self.set_won(self.lead_1, T0 + HOUR)
            self.run_goal_job(T0 + 2 * HOUR)
            self.assertEqual(len(self.hits(g1)), 1)
            self.assertFalse(self.hits(draft))
            self.set_won(self.lead_2, T0 + 3 * HOUR)
            with self.at(T0 + 4 * HOUR):
                g1.action_check_goals()
            self.assertEqual(len(self.hits(g1)), 2)
        cron = self.env.ref("automation_oca_goal.ir_cron_check_goals")
        self.assertEqual((cron.interval_number, cron.interval_type), (1, "hours"))
        self.assertEqual(cron.code.strip(), "model._cron_check_goals()")
