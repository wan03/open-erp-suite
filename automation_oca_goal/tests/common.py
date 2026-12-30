# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/automation_oca_phase2.md, acceptance tests "A and B:
goals".

All data is fictional: example.com addresses and made-up names. T0 is
2026-03-02 09:00:00 UTC, as in phase 1. Fixture F1 (leads L1 to L3, MT1)
comes from automation_oca_mass_mailing's tests; fixture FG adds the expected
revenues and lead L5.
"""

from odoo.addons.automation_oca_mass_mailing.tests.common import (
    DAY,
    HOUR,
    T0,
    AutomationMassMailingCase,
)

__all__ = ["DAY", "HOUR", "T0", "GoalCase"]


class GoalCase(AutomationMassMailingCase):
    @classmethod
    def setUpClass(cls):
        # Leads that other modules' data may have created are kept out of the
        # automations' filters (archived documents are not enrolled).
        super().setUpClass()
        cls.env["crm.lead"].search([("id", "not in", cls.leads.ids)]).write(
            {"active": False}
        )
        cls.company_1 = cls.env.ref("base.main_company")
        cls.usd = cls.env.ref("base.USD")
        # Fixture FG
        cls.lead_1.expected_revenue = 1000
        cls.lead_2.expected_revenue = 500
        cls.lead_3.expected_revenue = 2000

    # ------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------

    def field(self, model, name):
        return self.env["ir.model.fields"]._get(model, name)

    def _create_lead_5(self):
        """Lead L5 "Eli Mora", won at T0 - 1 day."""
        with self.at(T0 - DAY):
            lead_5 = self.env["crm.lead"].create(
                {
                    "name": "Eli Mora",
                    "type": "lead",
                    "email_from": "eli@example.com",
                    "expected_revenue": 300,
                }
            )
            lead_5.action_set_won()
        self.assertEqual(lead_5.won_status, "won")
        return lead_5

    def _document_goal(self, **values):
        """The goal of G1: won leads, dated by their closing date, worth
        their expected revenue."""
        goal = {
            "goal_kind": "document",
            "goal_domain": "[('won_status', '=', 'won')]",
            "goal_date_field_id": self.field("crm.lead", "date_closed").id,
            "goal_amount_field_id": self.field("crm.lead", "expected_revenue").id,
            "goal_stop": True,
            "attribution_days": 7,
            "attribution_basis": "sent",
        }
        goal.update(values)
        return goal

    def _create_g1(self, name="Lead to win", domain="[('type', '=', 'lead')]", **goal):
        """Automation G1 "Lead to win" with email steps E1, E2 and E3."""
        g1 = self._create_configuration(name, domain=domain)
        g1.write(self._document_goal(**goal))
        e1 = self._create_step(g1, "First note", "mail")
        e2 = self._create_step(
            g1,
            "Second note",
            "mail",
            parent=e1,
            trigger_interval=2,
            trigger_interval_type="days",
        )
        e3 = self._create_step(
            g1,
            "Third note",
            "mail",
            parent=e2,
            trigger_interval=3,
            trigger_interval_type="days",
        )
        return g1, e1, e2, e3

    # ------------------------------------------------------------
    # Acceptance test 1
    # ------------------------------------------------------------

    def run_scenario_1(self):
        """Acceptance test 1, as a sequence other tests can replay.

        :return: G1 and its steps E1, E2, E3, and lead L5
        """
        lead_5 = self._create_lead_5()
        g1, e1, e2, e3 = self._create_g1()
        self.enrol(g1, T0)
        participants = self.env["automation.record"].search(
            [("configuration_id", "=", g1.id)]
        )
        self.assertEqual(len(participants), 4)
        # R17: L5 was won before it was enrolled.
        p5 = self.participant(g1, lead_5)
        self.assertTrue(p5.goal_met_at_entry)
        self.assertEqual(self.record_step(e1, lead_5).state, "cancel")
        self.assertEqual(p5.state, "done")
        for lead in self.leads:
            self.assertFalse(self.participant(g1, lead).goal_met_at_entry)
        self.run_steps_at(T0)
        for lead in self.leads:
            self.assertEqual(len(self.emails_to(lead.email_from)), 1)
        self.assertFalse(self.emails_to("eli@example.com"))

        # L1 is won a day later; the goal job finds it.
        self.set_won(self.lead_1, T0 + DAY)
        self.run_goal_job(T0 + DAY + HOUR)
        hit = self.hits(g1, self.lead_1)
        self.assertRecordValues(
            hit,
            [
                {
                    "goal_date": T0 + DAY,
                    "amount": 1000.0,
                    "currency_id": self.usd.id,
                    "attributed": True,
                    "trace_id": self.traces(e1, self.lead_1).id,
                    "record_step_id": self.record_step(e1, self.lead_1).id,
                    "configuration_step_id": e1.id,
                    "res_model": "crm.lead",
                    "res_id": self.lead_1.id,
                }
            ],
        )
        # R14: stop when reached.
        self.assertEqual(self.record_step(e2, self.lead_1).state, "cancel")
        p1 = self.participant(g1, self.lead_1)
        self.assertEqual(p1.state, "done")
        self.assertTrue(p1.goal_reached)
        self.assertEqual(p1.goal_reached_date, T0 + DAY)
        self.assertEqual(self.hits(g1), hit)

        self.run_steps_at(T0 + 3 * DAY)
        self.assertEqual(len(self.emails_to("ana@example.com")), 1)
        for lead in self.lead_2 | self.lead_3:
            self.assertEqual(len(self.emails_to(lead.email_from)), 2)
        self.run_steps_at(T0 + 6 * DAY)
        for lead in self.lead_2 | self.lead_3:
            self.assertEqual(len(self.emails_to(lead.email_from)), 3)

        # L2 won at T0 + 11 days: credited to E3, sent at T0 + 6 days.
        self.set_won(self.lead_2, T0 + 11 * DAY)
        self.run_goal_job(T0 + 11 * DAY + HOUR)
        self.assertRecordValues(
            self.hits(g1, self.lead_2),
            [
                {
                    "goal_date": T0 + 11 * DAY,
                    "amount": 500.0,
                    "attributed": True,
                    "trace_id": self.traces(e3, self.lead_2).id,
                    "configuration_step_id": e3.id,
                }
            ],
        )
        # R15: L3's journey ended at T0 + 6 days, tracking at T0 + 13 days.
        self.set_won(self.lead_3, T0 + 14 * DAY)
        self.run_goal_job(T0 + 14 * DAY + HOUR)
        self.assertFalse(self.hits(g1, self.lead_3))
        self.assertFalse(self.hits(g1, lead_5))
        return g1, e1, e2, e3, lead_5

    # ------------------------------------------------------------
    # Tools
    # ------------------------------------------------------------

    def enrol(self, configuration, moment=T0):
        with self.at(moment):
            configuration.start_automation()
            configuration.run_automation()

    def set_won(self, leads, moment):
        with self.at(moment):
            leads.action_set_won()
        for lead in leads:
            self.assertEqual(lead.won_status, "won")

    def run_goal_job(self, moment):
        """ "Run the goal job" (R16)."""
        with self.at(moment):
            self.env["automation.configuration"]._cron_check_goals()
        self.env.invalidate_all()

    def run_steps_at(self, moment):
        with self.at(moment):
            self.run_steps()
        self.env.invalidate_all()

    def participant(self, configuration, document):
        return self.env["automation.record"].search(
            [
                ("configuration_id", "=", configuration.id),
                ("model", "=", document._name),
                ("res_id", "=", document.id),
                ("is_test", "=", False),
            ]
        )

    def hits(self, configuration, document=None):
        domain = [("configuration_id", "=", configuration.id)]
        if document:
            domain.append(
                ("record_id", "=", self.participant(configuration, document).id)
            )
        return self.env["automation.goal.hit"].search(domain, order="id")

    def emails_to(self, email):
        return [
            mail
            for mail in self._mails
            if any(email in recipient for recipient in mail["email_to"])
        ]
