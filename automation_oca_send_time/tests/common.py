# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixture FS of specs/automation_oca_phase2.md, "D: sending windows".

Built on phase 1's fixtures (F1, the gateway mocks, ``run_steps``). All data
is fictional: example.com addresses. T0 is 2026-03-02 09:00:00 UTC, a
Monday.
"""

from odoo.addons.automation_oca_mass_mailing.tests.common import (
    AutomationMassMailingCase,
)

STEP_JOB_CRON = "automation_oca.cron_step_execute"
FS_EMAILS = ["gil@example.com", "hal@example.com", "ida@example.com"]
WINDOW = {
    "send_time_mode": "window",
    "send_monday": True,
    "send_tuesday": True,
    "send_wednesday": True,
    "send_thursday": True,
    "send_friday": True,
    "send_saturday": False,
    "send_sunday": False,
    "send_hour_from": 9.0,
    "send_hour_to": 17.0,
    "send_tz_source": "recipient",
    "send_tz": "UTC",
}


class SendTimeCase(AutomationMassMailingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.model_partner = cls.env["ir.model"]._get("res.partner")
        # Fixture FS
        cls.partner_3, cls.partner_4, cls.partner_5 = cls.env["res.partner"].create(
            [
                {
                    "name": "Gil Peña",
                    "email": "gil@example.com",
                    "tz": "America/Santo_Domingo",
                },
                {
                    "name": "Hal Rey",
                    "email": "hal@example.com",
                    "tz": "America/New_York",
                },
                {"name": "Ida Paz", "email": "ida@example.com", "tz": False},
            ]
        )
        cls.mail_template_6 = cls.env["mail.template"].create(
            {
                "name": "MT6",
                "model_id": cls.model_partner.id,
                "subject": "Hello",
                "body_html": cls.mail_template.body_html,
            }
        )

    def _create_s1(self, name="Office hours", emails=None, **step_values):
        """Automation S1 "Office hours" on contacts, on demand, with its email
        step Q1 "Hello" within a sending window (R60)."""
        configuration = self._create_configuration(
            name,
            domain=repr([("email", "in", emails or FS_EMAILS)]),
            model=self.model_partner,
        )
        values = dict(WINDOW, mail_template_id=self.mail_template_6.id)
        values.update(step_values)
        step = self._create_step(configuration, "Hello", "mail", **values)
        return configuration, step

    def enrol(self, configuration):
        configuration.start_automation()
        configuration.run_automation()

    def step_job_triggers(self, call_at=None):
        domain = [("cron_id", "=", self.env.ref(STEP_JOB_CRON).id)]
        if call_at:
            domain.append(("call_at", "=", call_at))
        return self.env["ir.cron.trigger"].sudo().search(domain)

    def emails_to(self, email):
        return [
            mail
            for mail in self._mails
            if any(email in recipient for recipient in mail["email_to"])
        ]
