# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Data of the acceptance tests of section F (specs/automation_oca_phase2.md).

The WhatsApp spec's common data (section 10.1: G1, P1, P2, T1, T2, K1, the
fake Meta and the webhook helpers M and S) comes from
``mail_gateway_whatsapp_document``. All data is fictional.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo.tests import freeze_time, new_test_user
from odoo.tools import html2plaintext

from odoo.addons.mail_gateway_whatsapp_document.tests.common import WhatsAppCommon

NOON = datetime(2026, 12, 1, 12, 0, 0)
MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
SEND_JOB = "automation_oca_whatsapp.ir_cron_automation_whatsapp_send"
STEP_JOB = "automation_oca.cron_step_execute"


def timestamp(moment):
    """Meta's webhook timestamp (seconds since the epoch, UTC) of a moment."""
    return str(int((moment - datetime(1970, 1, 1)).total_seconds()))


class AutomationWhatsAppCase(WhatsAppCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["automation.configuration"].search([]).action_archive()
        cls.manager = new_test_user(
            cls.env,
            login="wa_automation_manager",
            name="Mara Manager",
            email="mara.manager@example.com",
            # automation_oca checks write access to the documents it enrols
            groups="base.group_user,base.group_partner_manager,"
            "automation_oca.group_automation_manager",
            company_id=cls.c1.id,
            company_ids=[(6, 0, cls.c1.ids)],
        )
        cls.model_partner = cls.env["ir.model"]._get("res.partner")
        cls.model_lead = cls.env["ir.model"]._get("crm.lead")
        cls.action_read = cls._comment_action("Read", "read")
        cls.action_no_reply = cls._comment_action("No reply", "no reply")
        cls.action_failed = cls._comment_action("Failed", "failed")

    @classmethod
    def _comment_action(cls, name, text):
        return cls.env["ir.actions.server"].create(
            {
                "name": name,
                "state": "code",
                "model_id": cls.model_partner.id,
                "code": f"records.write({{'comment': {text!r}}})",
            }
        )

    # ------------------------------------------------------------
    # Builders
    # ------------------------------------------------------------

    def create_configuration(self, name, records, model=None, env=None):
        env = env or self.env
        return env["automation.configuration"].create(
            {
                "name": name,
                "model_id": (model or self.model_partner).id,
                "editable_domain": repr([("id", "in", records.ids)]),
                "is_periodic": False,
            }
        )

    def create_step(self, configuration, name, step_type, parent=None, **values):
        values.setdefault("trigger_type", "after_step" if parent else "start")
        values.setdefault("trigger_interval", 0)
        values.setdefault("trigger_interval_type", "hours")
        return (
            self.env["automation.configuration.step"]
            .with_env(configuration.env)
            .create(
                {
                    "name": name,
                    "configuration_id": configuration.id,
                    "step_type": step_type,
                    "parent_id": parent.id if parent else False,
                    **values,
                }
            )
        )

    def create_w1(self, records=None, name="Order notice", template=None, env=None):
        """Automation W1 "Order notice" (section F data): WS1 WhatsApp "Order
        ready" with WS2 (read), WS3 (no reply, 1 day) and WS4 (failed)."""
        records = self.p1 | self.p2 if records is None else records
        w1 = self.create_configuration(name, records, env=env)
        ws1 = self.create_step(
            w1,
            "Order ready",
            "whatsapp",
            whatsapp_gateway_id=self.g1.id,
            whatsapp_template_id=(template or self.t1).id,
        )
        ws2 = self.create_step(
            w1,
            "Read",
            "action",
            parent=ws1,
            trigger_type="whatsapp_read",
            server_action_id=self.action_read.id,
        )
        ws3 = self.create_step(
            w1,
            "No reply",
            "action",
            parent=ws1,
            trigger_type="whatsapp_not_replied",
            trigger_interval=1,
            trigger_interval_type="days",
            server_action_id=self.action_no_reply.id,
        )
        ws4 = self.create_step(
            w1,
            "Failed",
            "action",
            parent=ws1,
            trigger_type="whatsapp_failed",
            server_action_id=self.action_failed.id,
        )
        return w1, ws1, ws2, ws3, ws4

    def create_contacts(self, count=5):
        """Contacts W01 to W05, "WA Uno" to "WA Cinco", each with an opt-in
        consent of C1 (test 42)."""
        names = ["WA Uno", "WA Dos", "WA Tres", "WA Cuatro", "WA Cinco"][:count]
        contacts = self.env["res.partner"].create(
            [
                {
                    "name": name,
                    "phone": f"+1 809 555 01{11 + index}",
                    "country_id": self.env.ref("base.do").id,
                }
                for index, name in enumerate(names)
            ]
        )
        self.env["mail.whatsapp.consent"].create(
            [
                {
                    "company_id": self.c1.id,
                    "phone_sanitized": f"+1809555{111 + index:04}",
                    "state": "opt_in",
                    "source": "web_form",
                }
                for index in range(count)
            ]
        )
        return contacts

    # ------------------------------------------------------------
    # Clock and jobs
    # ------------------------------------------------------------

    @contextmanager
    def at(self, moment):
        """Freeze the clock (and the cursor's clock) at the given moment."""
        with freeze_time(moment), patch.object(self.env.cr, "now", lambda: moment):
            yield

    def enrol(self, configuration):
        configuration.start_automation()
        configuration.run_automation()

    def run_step_job(self):
        """ "Run the step job" (phase 1): the step job's method."""
        self.env["automation.record.step"]._cron_automation_steps()
        self.env.invalidate_all()

    def run_send_job(self):
        """ "Run the WhatsApp send job": its method, called once."""
        self.env["mail.notification"]._cron_automation_whatsapp_send()
        self.env.invalidate_all()

    def webhook(self, payload):
        self.env.flush_all()
        response = self.post_webhook(payload)
        self.assertEqual(response.status_code, 200)
        return response

    # ------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------

    def record_step(self, configuration_step, record):
        return self.env["automation.record.step"].search(
            [
                ("configuration_step_id", "=", configuration_step.id),
                ("record_id.res_id", "=", record.id),
                ("record_id.model", "=", record._name),
                ("record_id.is_test", "=", False),
            ]
        )

    def traces(self, configuration_step, record=None):
        domain = [("mass_mailing_id", "=", configuration_step.mailing_id.id)]
        if record:
            domain += [("model", "=", record._name), ("res_id", "=", record.id)]
        return self.env["mailing.trace"].search(domain, order="id")

    def whatsapp_messages(self, record):
        return self.comments(record).filtered(lambda m: m.gateway_type == "whatsapp")

    def notification_pair(self, message):
        """(document notification, conversation notification) of a document
        message."""
        document = self.gateway_notifications(message)
        conversation = message.gateway_message_ids.notification_ids.filtered(
            lambda n: n.notification_type == "gateway"
        )
        return document, conversation

    def send_job_triggers(self, call_at=None):
        domain = [("cron_id", "=", self.env.ref(SEND_JOB).id)]
        if call_at:
            domain.append(("call_at", "=", call_at))
        return self.env["ir.cron.trigger"].sudo().search(domain)

    @staticmethod
    def text(html):
        return html2plaintext(html or "").strip()
