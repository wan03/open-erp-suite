# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 1, 2, 3 and 6 of "A and B: goals": automation G1 over
fixture FG, with document goals. Each test runs inside one email and one
SMS gateway mock, so no real message goes out."""

from odoo.tests import tagged

from .common import DAY, HOUR, T0, GoalCase


@tagged("post_install", "-at_install")
class TestGoalScenario(GoalCase):
    def _figures(self, configuration):
        configuration.invalidate_recordset()
        return {
            "goal_enrolled_count": configuration.goal_enrolled_count,
            "goal_met_at_entry_count": configuration.goal_met_at_entry_count,
            "goal_reached_count": configuration.goal_reached_count,
            "goal_reach_rate": configuration.goal_reach_rate,
            "goal_attributed_count": configuration.goal_attributed_count,
            "goal_conversion_rate": configuration.goal_conversion_rate,
            "goal_revenue": configuration.goal_revenue,
            "goal_attributed_revenue": configuration.goal_attributed_revenue,
        }

    def _step_figures(self, step):
        step.invalidate_recordset()
        return (step.goal_conversion_count, step.goal_revenue)

    def test_ag01_document_goal(self):
        """AG-1 (R10, R11, R12, R14, R15, R17, R30, R31, R33, R34): G1 over
        fixture FG."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, e1, e2, e3, _lead_5 = self.run_scenario_1()
        self.assertEqual(
            self._figures(g1),
            {
                "goal_enrolled_count": 4,
                "goal_met_at_entry_count": 1,
                "goal_reached_count": 2,
                "goal_reach_rate": 66.67,
                "goal_attributed_count": 2,
                "goal_conversion_rate": 66.67,
                "goal_revenue": 1500.0,
                "goal_attributed_revenue": 1500.0,
            },
        )
        self.assertEqual(g1.reporting_currency_id, self.usd)
        self.assertEqual(self._step_figures(e1), (1, 1000.0))
        self.assertEqual(self._step_figures(e2), (0, 0.0))
        self.assertEqual(self._step_figures(e3), (1, 500.0))
        self.assertEqual(len(self.emails_to("ana@example.com")), 1)

    def test_ag01_figure_lists(self):
        """R33: each figure opens the matching participants, or hits."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, _e1, _e2, _e3, lead_5 = self.run_scenario_1()
        expected = {
            "enrolled": self.leads | lead_5,
            "met_at_entry": lead_5,
            "reached": self.lead_1 | self.lead_2,
            "attributed": self.lead_1 | self.lead_2,
        }
        for figure, leads in expected.items():
            action = g1.with_context(
                automation_goal_figure=figure
            ).action_view_goal_participants()
            self.assertEqual(action["res_model"], "automation.record")
            participants = self.env["automation.record"].search(action["domain"])
            self.assertEqual(set(participants.mapped("res_id")), set(leads.ids), figure)
        for figure in ("revenue", "attributed_revenue"):
            action = g1.with_context(
                automation_goal_figure=figure
            ).action_view_goal_hits()
            self.assertEqual(action["res_model"], "automation.goal.hit")
            self.assertEqual(
                self.env["automation.goal.hit"].search(action["domain"]),
                self.hits(g1),
            )

    def test_ag01_participant_form(self):
        """R19: the participant form shows the goal, met at entry, the first
        goal time and the hits."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, e1, _e2, _e3, _lead_5 = self.run_scenario_1()
        arch = self.env["automation.record"].get_view(view_type="form")["arch"]
        for name in (
            "goal_reached",
            "goal_met_at_entry",
            "goal_reached_date",
            "goal_hit_ids",
        ):
            self.assertIn(f'name="{name}"', arch)
        hit = self.participant(g1, self.lead_1).goal_hit_ids
        self.assertEqual(hit.goal_record_name, self.lead_1.display_name)
        self.assertEqual(hit.configuration_step_id, e1)
        action = hit.action_open_goal_record()
        self.assertEqual(
            (action["res_model"], action["res_id"]), ("crm.lead", self.lead_1.id)
        )

    def test_ag02_basis_clicked(self):
        """AG-2 (R30, basis "clicked"): only L1 clicked, so only L1's hit is
        attributed."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g2, e1, e2, _e3 = self._create_g1(
                name="Lead to win (clicks)", attribution_basis="click"
            )
            self.enrol(g2, T0)
            self.run_steps_at(T0)
            short_link = next(
                url
                for url in self.links(self.sent_email("ana@example.com")["body"])
                if "/r/" in url
            )
            with self.at(T0 + HOUR):
                response = self._http_request(
                    self.url_open, self.url_path(short_link), allow_redirects=False
                )
            self.assertEqual(response.status_code, 301)
            self.assertEqual(
                self.traces(e1, self.lead_1).links_click_datetime, T0 + HOUR
            )
            self.set_won(self.lead_1 | self.lead_2, T0 + DAY)
            self.run_goal_job(T0 + DAY + HOUR)
        self.assertRecordValues(
            self.hits(g2, self.lead_1),
            [{"attributed": True, "configuration_step_id": e1.id}],
        )
        self.assertRecordValues(
            self.hits(g2, self.lead_2),
            [{"attributed": False, "configuration_step_id": False, "trace_id": False}],
        )
        for lead in self.lead_1 | self.lead_2:
            self.assertEqual(self.record_step(e2, lead).state, "cancel")
        g2.invalidate_recordset()
        self.assertRecordValues(
            g2,
            [
                {
                    "goal_reached_count": 2,
                    "goal_reach_rate": 66.67,
                    "goal_attributed_count": 1,
                    "goal_conversion_rate": 33.33,
                    "goal_revenue": 1500.0,
                    "goal_attributed_revenue": 1000.0,
                }
            ],
        )

    def test_ag02_basis_opened(self):
        """R30, basis "opened": L1 opened its email, L2 did not."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g2, e1, _e2, _e3 = self._create_g1(
                name="Lead to win (opens)", attribution_basis="open"
            )
            self.enrol(g2, T0)
            self.run_steps_at(T0)
            pixel_url = self.record_step(e1, self.lead_1)._get_mail_tracking_url()
            with self.at(T0 + HOUR):
                self._http_request(self.url_open, self.url_path(pixel_url))
            self.assertEqual(self.traces(e1, self.lead_1).open_datetime, T0 + HOUR)
            self.set_won(self.lead_1 | self.lead_2, T0 + DAY)
            self.run_goal_job(T0 + DAY + HOUR)
        self.assertRecordValues(
            self.hits(g2, self.lead_1),
            [{"attributed": True, "configuration_step_id": e1.id}],
        )
        self.assertRecordValues(self.hits(g2, self.lead_2), [{"attributed": False}])

    def test_ag03_stop_off(self):
        """AG-3 (R14, stop off): the hit is recorded and the journey goes
        on."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, _e1, e2, _e3 = self._create_g1(goal_stop=False)
            self.enrol(g1, T0)
            self.run_steps_at(T0)
            self.set_won(self.lead_1, T0 + DAY)
            self.run_goal_job(T0 + DAY + HOUR)
            self.assertEqual(len(self.hits(g1, self.lead_1)), 1)
            self.assertEqual(self.record_step(e2, self.lead_1).state, "scheduled")
            self.run_steps_at(T0 + 3 * DAY)
            self.assertEqual(self.record_step(e2, self.lead_1).state, "done")
            self.assertEqual(len(self.emails_to("ana@example.com")), 2)

    def _setup_g5(self):
        """G5: as G1, but E2 waits for E1's email to be opened; only L1 is
        enrolled. L1 is won at T0 + 30 min, then opens E1 at T0 + 1 h."""
        g5 = self._create_configuration(
            "Lead to win (opened)",
            domain="[('type', '=', 'lead'), ('email_from', '=', 'ana@example.com')]",
        )
        g5.write(self._document_goal())
        e1 = self._create_step(g5, "First note", "mail")
        e2 = self._create_step(
            g5, "Second note", "mail", parent=e1, trigger_type="mail_open"
        )
        self.enrol(g5, T0)
        self.run_steps_at(T0)
        self.set_won(self.lead_1, T0 + HOUR / 2)
        pixel_url = self.record_step(e1, self.lead_1)._get_mail_tracking_url()
        with self.at(T0 + HOUR):
            self._http_request(self.url_open, self.url_path(pixel_url))
        record_step = self.record_step(e2, self.lead_1)
        self.assertEqual(record_step.state, "scheduled")
        self.assertEqual(record_step.scheduled_date, T0 + HOUR)
        self.assertFalse(self.hits(g5))
        return g5, record_step

    def _check_g5_stopped(self, g5, record_step):
        self.assertEqual(record_step.state, "cancel")
        self.assertRecordValues(
            self.hits(g5, self.lead_1),
            [{"goal_date": T0 + HOUR / 2, "amount": 1000.0, "attributed": True}],
        )
        with self.at(T0 + HOUR):
            self.process_mail_queue()
        self.assertEqual(len(self.emails_to("ana@example.com")), 1)

    def test_ag06_run_button(self):
        """AG-6 (R14 run paths): the run button checks the goal first."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g5, record_step = self._setup_g5()
            with self.at(T0 + HOUR):
                record_step.action_run()
            self._check_g5_stopped(g5, record_step)

    def test_ag06_step_job(self):
        """AG-6 (R14 run paths): the step job checks the goal of its batch
        first."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g5, record_step = self._setup_g5()
            with self.at(T0 + HOUR):
                self.run_step_job()
            self._check_g5_stopped(g5, record_step)

    def test_r14_hit_participant_never_runs(self):
        """R14: a step of a participant that already has a hit is cancelled
        instead of run, here a step retried after the hit."""
        with self.mock_mail_gateway(), self.mockSMSGateway():
            g1, _e1, e2, _e3 = self._create_g1()
            self.enrol(g1, T0)
            self.run_steps_at(T0)
            self.set_won(self.lead_1, T0 + DAY)
            self.run_goal_job(T0 + DAY + HOUR)
            record_step = self.record_step(e2, self.lead_1)
            self.assertEqual(record_step.state, "cancel")
            record_step.retry()
            self.assertEqual(record_step.state, "scheduled")
            with self.at(T0 + 2 * DAY):
                record_step.action_run()
            self.assertEqual(record_step.state, "cancel")
            self.run_steps_at(T0 + 3 * DAY)
            self.assertEqual(len(self.emails_to("ana@example.com")), 1)
