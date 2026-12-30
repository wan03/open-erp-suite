# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/automation_oca_phase2.md, acceptance tests "C: A/B
tests".

All data is fictional: example.com addresses and made-up names. T0 is
2026-03-02 09:00:00 UTC, as in phase 1. Fixture FAB holds 100 leads "AB 001"
to "AB 100"; automation AB1 "Subject test" tests MT1 against MT5 on its email
step X1.
"""

from odoo import Command

from odoo.addons.automation_oca_goal.tests.common import DAY, HOUR, T0, GoalCase

__all__ = ["DAY", "HOUR", "T0", "ABTestCase", "HELD"]

# The group of a participant step that is held (R45).
HELD = "held"


class ABTestCase(GoalCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Fixture FAB: created in one call, in this order, so their ids
        # increase.
        cls.fab_leads = cls.env["crm.lead"].create(
            [
                {
                    "name": f"AB {index:03d}",
                    "email_from": f"ab{index:03d}@example.com",
                    "type": "lead",
                    "country_id": cls.country_us.id,
                }
                for index in range(1, 101)
            ]
        )
        cls.mt5 = cls.env["mail.template"].create(
            {
                "name": "MT5",
                "model_id": cls.model_lead.id,
                "subject": "Welcome, take two",
                "body_html": cls.mail_template.body_html,
            }
        )
        cls.st2 = cls.env["sms.template"].create(
            {
                "name": "ST2",
                "model_id": cls.model_lead.id,
                "body": "Hi again, see https://example.com/sms-offer-2",
            }
        )
        cls.action_mark = cls.env["ir.actions.server"].create(
            {
                "name": "Mark",
                "state": "code",
                "model_id": cls.model_lead.id,
                "code": "records.write({'priority': '2'})",
            }
        )

    # ------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------

    def lead(self, number):
        """Lead "AB <number>" of fixture FAB."""
        return self.fab_leads[number - 1]

    def _ab_values(self, **values):
        """The A/B settings of X1 in AB1."""
        result = {
            "ab_enabled": True,
            "ab_mode": "winner",
            "ab_test_share": 20,
            "ab_decision": "auto",
            "ab_period": 24,
            "ab_period_type": "hours",
            "ab_metric": "open_rate",
            "ab_variant_ids": [Command.create({"mail_template_id": self.mt5.id})],
        }
        result.update(values)
        return result

    def _create_ab1(
        self,
        name="Subject test",
        domain="[('name', '=like', 'AB %')]",
        goal=None,
        **ab_values,
    ):
        """Automation AB1 "Subject test": X1 email "Welcome" (MT1, A/B on,
        variant B with MT5), and its child X2 "Mark" one day later.

        :return: AB1, X1, X2
        """
        ab1 = self._create_configuration(name, domain=domain)
        if goal:
            ab1.write(goal)
        x1 = self._create_step(ab1, "Welcome", "mail", **self._ab_values(**ab_values))
        x2 = self._create_step(
            ab1,
            "Mark",
            "action",
            parent=x1,
            trigger_interval=1,
            trigger_interval_type="days",
            server_action_id=self.action_mark.id,
        )
        return ab1, x1, x2

    # ------------------------------------------------------------
    # Tools
    # ------------------------------------------------------------

    def record_step(self, configuration_step, record):
        """The participant step of a real (not test) participant."""
        return (
            super()
            .record_step(configuration_step, record)
            .filtered(lambda record_step: not record_step.is_test)
        )

    def variant(self, step, code):
        variant = step.ab_variant_ids.filtered(lambda v: v.code == code)
        self.assertEqual(len(variant), 1, f"one variant {code} expected")
        return variant

    def group_of(self, record_step):
        """The variant code a participant step got, ``HELD``, or None."""
        if record_step.ab_held:
            return HELD
        return record_step.ab_variant_id.code or None

    def groups_in_lead_order(self, step, leads):
        return [self.group_of(self.record_step(step, lead)) for lead in leads]

    def group_counts(self, step):
        counts = {}
        for record_step in self.env["automation.record.step"].search(
            [("configuration_step_id", "=", step.id), ("is_test", "=", False)]
        ):
            group = self.group_of(record_step)
            counts[group] = counts.get(group, 0) + 1
        return counts

    def mailing_traces(self, mailing, **conditions):
        domain = [("mass_mailing_id", "=", mailing.id)]
        domain += [(key, "=", value) for key, value in conditions.items()]
        return self.env["mailing.trace"].search(domain, order="id")

    def subjects_of(self, leads):
        """Subjects of the emails handed to the mail server, by lead."""
        result = {}
        for lead in leads:
            result[lead] = [mail["subject"] for mail in self.emails_to(lead.email_from)]
        return result

    def open_pixel(self, step, lead, moment):
        """ "Open the pixel" of the lead's email of the step at ``moment``."""
        record_step = self.record_step(step, lead)
        pixel_url = record_step._get_mail_tracking_url()
        with self.at(moment):
            response = self._http_request(self.url_open, self.url_path(pixel_url))
        self.assertEqual(response.status_code, 200)

    def step_job_triggers(self, call_at=None):
        domain = [("cron_id", "=", self.env.ref("automation_oca.cron_step_execute").id)]
        if call_at:
            domain.append(("call_at", "=", call_at))
        return self.env["ir.cron.trigger"].sudo().search(domain)
