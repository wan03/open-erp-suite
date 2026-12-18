# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/automation_oca_mass_mailing.md, Part 2 acceptance tests.

All data is fictional: example.com addresses and US numbers in the 555-01xx
range kept for fiction. T0 is 2026-03-02 09:00:00 UTC.
"""

import re
from contextlib import contextmanager
from datetime import datetime, timedelta

from odoo import fields
from odoo.tools import mail as mail_tools

from odoo.addons.mail.tests.common import mail_new_test_user
from odoo.addons.mass_mailing_sms.tests.common import MassSMSCommon

T0 = datetime(2026, 3, 2, 9, 0, 0)
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
MAIL_QUEUE_CRON = "mail.ir_cron_mail_scheduler_action"
STEP_JOB_CRON = "automation_oca.cron_step_execute"

REPLY_TEMPLATE = """Return-Path: <{email_from}>
To: {to}
From: {email_from}
Subject: {subject}
Message-ID: {msg_id}
References: {references}
Date: Mon, 02 Mar 2026 12:00:00 +0000
MIME-Version: 1.0
Content-Type: text/plain; charset="utf-8"

Thanks, I would like to know more about the offer.
"""


class AutomationMassMailingCase(MassSMSCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["automation.configuration"].search([]).action_archive()
        cls.user_automation = mail_new_test_user(
            cls.env,
            login="automation_manager",
            name="Alma Automation",
            email="alma.automation@example.com",
            groups="base.group_user,automation_oca.group_automation_manager",
        )
        cls.model_lead = cls.env["ir.model"]._get("crm.lead")
        cls.country_us = cls.env.ref("base.us")
        # Fixture F1
        cls.lead_1, cls.lead_2, cls.lead_3 = cls.env["crm.lead"].create(
            [
                {
                    "name": "Ana Ruiz",
                    "type": "lead",
                    "email_from": "ana@example.com",
                    "phone": "+1 201 555 0101",
                    "country_id": cls.country_us.id,
                },
                {
                    "name": "Ben Ortiz",
                    "type": "lead",
                    "email_from": "ben@example.com",
                    "phone": "+1 201 555 0102",
                    "country_id": cls.country_us.id,
                },
                {
                    "name": "Cleo Marte",
                    "type": "lead",
                    "email_from": "cleo@example.com",
                    "phone": "+1 201 555 0103",
                    "country_id": cls.country_us.id,
                },
            ]
        )
        cls.leads = cls.lead_1 | cls.lead_2 | cls.lead_3
        cls.mail_template = cls.env["mail.template"].create(
            {
                "name": "MT1",
                "model_id": cls.model_lead.id,
                "subject": "Welcome",
                "body_html": '<p>Hi <a href="https://example.com/offer">'
                "see the offer</a></p>",
            }
        )
        cls.sms_template = cls.env["sms.template"].create(
            {
                "name": "ST1",
                "model_id": cls.model_lead.id,
                "body": "Hello, see https://example.com/sms-offer",
            }
        )
        cls.action_mark_hot = cls.env["ir.actions.server"].create(
            {
                "name": "Mark hot",
                "state": "code",
                "model_id": cls.model_lead.id,
                "code": "records.write({'priority': '3'})",
            }
        )
        cls.action_flag_cold = cls.env["ir.actions.server"].create(
            {
                "name": "Flag cold",
                "state": "code",
                "model_id": cls.model_lead.id,
                "code": "records.write({'priority': '1'})",
            }
        )

    # ------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------

    def _create_configuration(self, name, domain="[]", user=None, model=None):
        env = self.env(user=user) if user else self.env
        return env["automation.configuration"].create(
            {
                "name": name,
                "model_id": (model or self.model_lead).id,
                "editable_domain": domain,
                "is_periodic": False,
            }
        )

    def _create_step(self, configuration, name, step_type, parent=None, **values):
        trigger = "after_step" if parent else "start"
        step_values = {
            "name": name,
            "configuration_id": configuration.id,
            "step_type": step_type,
            "parent_id": parent.id if parent else False,
            "trigger_type": values.pop("trigger_type", trigger),
            "trigger_interval": values.pop("trigger_interval", 0),
            "trigger_interval_type": values.pop("trigger_interval_type", "hours"),
        }
        if step_type == "mail":
            step_values["mail_template_id"] = self.mail_template.id
        elif step_type == "sms":
            step_values["sms_template_id"] = self.sms_template.id
        step_values.update(values)
        return (
            self.env["automation.configuration.step"]
            .with_env(configuration.env)
            .create(step_values)
        )

    def _create_a1(self, user=None):
        """Automation A1 "Spring follow-up" with steps S1 to S5."""
        a1 = self._create_configuration(
            "Spring follow-up", domain="[('type', '=', 'lead')]", user=user
        )
        s1 = self._create_step(a1, "Welcome", "mail")
        s2 = self._create_step(
            a1,
            "Text nudge",
            "sms",
            parent=s1,
            trigger_interval=1,
            trigger_interval_type="days",
            sms_allow_unsubscribe=True,
        )
        s3 = self._create_step(
            a1,
            "Mark hot",
            "action",
            parent=s2,
            trigger_type="sms_click",
            server_action_id=self.action_mark_hot.id,
        )
        s4 = self._create_step(
            a1,
            "We could not reach you",
            "mail",
            parent=s2,
            trigger_type="sms_bounce",
        )
        s5 = self._create_step(
            a1,
            "Flag cold",
            "action",
            parent=s2,
            trigger_type="sms_not_clicked",
            trigger_interval=2,
            trigger_interval_type="days",
            server_action_id=self.action_flag_cold.id,
        )
        return a1, s1, s2, s3, s4, s5

    # ------------------------------------------------------------
    # Tools
    # ------------------------------------------------------------

    @contextmanager
    def at(self, moment):
        """Freeze the clock (and the cursor's clock) at the given moment."""
        with self.mock_datetime_and_now(moment):
            yield

    def _http_request(self, method, *args, **kwargs):
        """Let the test server see pending writes, then reload what it did."""
        self.env.flush_all()
        response = method(*args, **kwargs)
        self.env.invalidate_all()
        return response

    def run_step_job(self):
        """ "Run the step job": automation_oca's scheduled action."""
        self.env["automation.record.step"]._cron_automation_steps()

    def run_steps(self):
        """ "Run the steps": the step job, then the mail queue (revised for
        #34: emails are queued, R30, R47)."""
        self.run_step_job()
        self.process_mail_queue()

    def process_mail_queue(self):
        """Community's mail queue (``mail.mail.process_email_queue``), called
        until no ``outgoing`` email is due."""
        Mail = self.env["mail.mail"].sudo()
        due = [
            ("state", "=", "outgoing"),
            "|",
            ("scheduled_date", "=", False),
            ("scheduled_date", "<=", fields.Datetime.now()),
        ]
        for _call in range(100):
            if not Mail.search_count(due, limit=1):
                break
            Mail.process_email_queue()
            self.env.invalidate_all()

    def mail_queue_triggers(self, call_at=None):
        """The cron triggers of Community's mail queue job."""
        domain = [("cron_id", "=", self.env.ref(MAIL_QUEUE_CRON).id)]
        if call_at:
            domain.append(("call_at", "=", call_at))
        return self.env["ir.cron.trigger"].sudo().search(domain)

    def send_sms_queue(self):
        """Community's SMS queue (``sms.sms._process_queue``), run as its cron."""
        self.env.ref("sms.ir_cron_sms_scheduler_action").sudo().method_direct_trigger()

    def record_step(self, configuration_step, record):
        return self.env["automation.record.step"].search(
            [
                ("configuration_step_id", "=", configuration_step.id),
                ("record_id.res_id", "=", record.id),
                ("record_id.model", "=", record._name),
            ]
        )

    def traces(self, configuration_step, record=None, trace_type=None):
        domain = [("mass_mailing_id", "=", configuration_step.mailing_id.id)]
        if record:
            domain += [("model", "=", record._name), ("res_id", "=", record.id)]
        if trace_type:
            domain.append(("trace_type", "=", trace_type))
        return self.env["mailing.trace"].search(domain, order="id")

    def sent_email(self, email_to):
        """The email captured by the mail gateway mock for this address."""
        found = [
            mail
            for mail in self._mails
            if any(email_to in recipient for recipient in mail["email_to"])
        ]
        self.assertEqual(len(found), 1, f"one email expected for {email_to}")
        return found[0]

    def links(self, body):
        return [
            url
            for _href, url, _dummy, _label in re.findall(
                mail_tools.HTML_TAG_URL_REGEX, body
            )
        ]

    def url_path(self, url):
        """Keep only the path: the test server has its own base URL."""
        return re.sub(r"^https?://[^/]+", "", url)
