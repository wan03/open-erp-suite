# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
import json

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import T0, AutomationMassMailingCase


@tagged("post_install", "-at_install")
class TestSmsSteps(AutomationMassMailingCase):
    def _create_a2(self, domain):
        """A2: one root SMS step and one ``after_step`` server action child."""
        a2 = self._create_configuration("SMS reminder", domain=domain)
        sms_step = self._create_step(a2, "Reminder", "sms")
        action_step = self._create_step(
            a2,
            "Mark hot after SMS",
            "action",
            parent=sms_step,
            server_action_id=self.action_mark_hot.id,
        )
        return a2, sms_step, action_step

    def test_at02_sms_triggers_and_start(self):
        """AT-2 (R16, R17, R18): SMS triggers fit only under SMS steps, email
        triggers not under them; no expiry for "not clicked"; no start while
        an SMS step has no template."""
        a1, s1, s2, s3, _s4, s5 = self._create_a1()
        self.assertEqual(s2.step_icon, "fa fa-commenting-o")
        self.assertTrue(s2.sms_allow_unsubscribe)
        self.assertIn("sms_click", s2.trigger_child_types)
        self.assertNotIn("mail_open", s2.trigger_child_types)
        self.assertNotIn("sms_click", s1.trigger_child_types)
        with self.assertRaises(ValidationError):
            self._create_step(a1, "Bad", "action", parent=s1, trigger_type="sms_click")
        with self.assertRaises(ValidationError):
            self._create_step(a1, "Bad", "action", parent=s2, trigger_type="mail_open")
        for trigger in ("sms_not_clicked", "sms_bounce"):
            with self.assertRaises(ValidationError):
                self._create_step(
                    a1,
                    "Bad",
                    "action",
                    parent=s1,
                    trigger_type=trigger,
                    server_action_id=self.action_mark_hot.id,
                )
        # An SMS step is a valid root step and child of any kind.
        self._create_step(a1, "Root SMS", "sms")
        self._create_step(a1, "SMS after action", "sms", parent=s3)

        s5.write({"expiry": True, "expiry_interval": 1})
        self.assertFalse(s5.allow_expiry)
        self.assertFalse(s5.expiry)
        s3.write({"expiry": True, "expiry_interval": 1})
        self.assertTrue(s3.allow_expiry)
        self.assertTrue(s3.expiry)

        s2.sms_template_id = False
        with self.assertRaises(UserError) as error:
            a1.start_automation()
        self.assertIn("Text nudge", str(error.exception))
        self.assertEqual(a1.state, "draft")
        s2.sms_template_id = self.sms_template
        a1.start_automation()
        self.assertEqual(a1.state, "ondemand")

    def _create_us_leads(self, names_and_phones):
        return self.env["crm.lead"].create(
            [
                {
                    "name": name,
                    "type": "lead",
                    "country_id": self.country_us.id,
                    "phone": phone,
                }
                for name, phone in names_and_phones
            ]
        )

    def test_at11_exclusions(self):
        """AT-11 (R20, R29): numbers are compared in Community's normalised
        form, so a blocklisted number is blocked however it is written; a
        badly formatted or missing number cancels the SMS; the participant
        steps are done and their children run. A blocklisted address cancels
        the email trace."""
        lead_6, lead_7, lead_8, lead_9 = self._create_us_leads(
            [
                ("Gus Vidal", "+12015550103"),
                ("Hana Rios", "(201) 555-0103"),
                ("Ivan Sosa", "(201) 555-01"),
                ("Jade Ruiz", False),
            ]
        )
        blocked = self.env["phone.blacklist"].create({"number": "+1 201 555 0103"})
        self.assertEqual(blocked.number, "+12015550103")
        self.env["mail.blacklist"].sudo()._add("cleo@example.com")
        leads = self.lead_3 | lead_6 | lead_7 | lead_8 | lead_9
        a2, sms_step, action_step = self._create_a2(f"[('id', 'in', {leads.ids})]")
        with self.mock_mail_gateway(), self.mockSMSGateway(), self.at(T0):
            a2.start_automation()
            a2.run_automation()
            self.run_steps()
            self.assertFalse(self._new_sms, "no SMS is created")
            for lead, failure_type in (
                (self.lead_3, "sms_blacklist"),
                (lead_6, "sms_blacklist"),
                (lead_7, "sms_blacklist"),
                (lead_8, "sms_number_format"),
                (lead_9, "sms_number_missing"),
            ):
                trace = self.traces(sms_step, lead)
                self.assertEqual(
                    (trace.trace_status, trace.failure_type),
                    ("cancel", failure_type),
                    f"{lead.name} ({lead.phone})",
                )
                self.assertEqual(self.record_step(sms_step, lead).state, "done")
                self.assertEqual(self.record_step(action_step, lead).state, "scheduled")
            self.run_steps()
            for lead in leads:
                self.assertEqual(self.record_step(action_step, lead).state, "done")
                self.assertEqual(lead.priority, "3")
            self.send_sms_queue()
        self.assertFalse(self._sms, "no SMS is sent")

        a3 = self._create_configuration(
            "Email only", domain=f"[('id', '=', {self.lead_3.id})]"
        )
        email_step = self._create_step(a3, "Welcome", "mail")
        with self.mock_mail_gateway(), self.at(T0):
            a3.start_automation()
            a3.run_automation()
            self.run_steps()
        trace = self.traces(email_step, self.lead_3)
        self.assertEqual(trace.trace_type, "mail")
        self.assertEqual(trace.trace_status, "cancel")
        self.assertEqual(trace.failure_type, "mail_bl")
        self.assertFalse(self._mails, "no email is sent")

    def test_at11_impossible_number(self):
        """R20: a number that is impossible for its country ("12345" in the
        United States) is badly formatted: no SMS is queued for it."""
        lead = self._create_us_leads([("Kai Mora", "12345")])
        a2, sms_step, _action_step = self._create_a2(f"[('id', '=', {lead.id})]")
        with self.mockSMSGateway(), self.at(T0):
            a2.start_automation()
            a2.run_automation()
            self.run_steps()
            self.assertFalse(self._new_sms, "no SMS is queued")
        trace = self.traces(sms_step, lead)
        self.assertEqual(
            (trace.trace_status, trace.failure_type), ("cancel", "sms_number_format")
        )
        self.assertEqual(self.record_step(sms_step, lead).state, "done")

    def test_at11_missing_number(self):
        """R20: a missing number gives a cancelled trace ``sms_number_missing``
        and the participant step is still done."""
        nophone = self.env["crm.lead"].create(
            {"name": "Gil Soto", "type": "lead", "email_from": "gil@example.com"}
        )
        a2, sms_step, action_step = self._create_a2(f"[('id', '=', {nophone.id})]")
        with self.mockSMSGateway(), self.at(T0):
            a2.start_automation()
            a2.run_automation()
            self.run_steps()
        trace = self.traces(sms_step, nophone)
        self.assertEqual(trace.trace_status, "cancel")
        self.assertEqual(trace.failure_type, "sms_number_missing")
        self.assertEqual(self.record_step(sms_step, nophone).state, "done")
        self.assertTrue(self.record_step(action_step, nophone))

    def test_at12_no_duplicate_check(self):
        """AT-12 (R21): two documents with the same number both get their SMS,
        and a retried participant step sends again."""
        lead_4 = self.env["crm.lead"].create(
            {
                "name": "Dana Peña",
                "type": "lead",
                "email_from": "dana@example.com",
                "phone": self.lead_1.phone,
            }
        )
        a2, sms_step, _action_step = self._create_a2(
            f"[('id', 'in', {[self.lead_1.id, lead_4.id]})]"
        )
        with self.mockSMSGateway(), self.at(T0):
            a2.start_automation()
            a2.run_automation()
            self.run_steps()
            self.assertEqual(len(self._new_sms), 2)
            traces = self.traces(sms_step)
            self.assertEqual(len(traces), 2)
            self.assertNotIn("cancel", traces.mapped("trace_status"))

            record_step = self.record_step(sms_step, self.lead_1)
            record_step.write({"state": "error"})
            record_step.retry()
            self.run_steps()
            self.assertEqual(len(self._new_sms), 3)
        traces_l1 = self.traces(sms_step, self.lead_1)
        self.assertEqual(len(traces_l1), 2)
        self.assertEqual(traces_l1.automation_record_step_id, record_step)
        self.assertNotIn("cancel", traces_l1.mapped("trace_status"))

    def test_at13_test_participant(self):
        """AT-13 (R22): a test participant sends no SMS and has no trace."""
        a2, sms_step, action_step = self._create_a2("[]")
        wizard = self.env["automation.configuration.test"].create(
            {
                "configuration_id": a2.id,
                "resource_ref": f"crm.lead,{self.lead_1.id}",
            }
        )
        with self.mockSMSGateway(), self.at(T0):
            wizard.test_record()
            self.run_steps()
        self.assertFalse(self._new_sms)
        self.assertFalse(self.traces(sms_step))
        record_step = self.record_step(sms_step, self.lead_1)
        self.assertTrue(record_step.is_test)
        self.assertEqual(record_step.state, "done")
        self.assertTrue(self.record_step(action_step, self.lead_1))

    def test_at13_test_participant_not_clicked(self):
        """R22, R23: under a test participant, "no click" children still run."""
        a2 = self._create_configuration("SMS test", domain="[]")
        sms_step = self._create_step(a2, "Reminder", "sms")
        not_clicked = self._create_step(
            a2,
            "Flag cold",
            "action",
            parent=sms_step,
            trigger_type="sms_not_clicked",
            server_action_id=self.action_flag_cold.id,
        )
        wizard = self.env["automation.configuration.test"].create(
            {"configuration_id": a2.id, "resource_ref": f"crm.lead,{self.lead_1.id}"}
        )
        with self.mockSMSGateway(), self.at(T0):
            wizard.test_record()
            self.run_steps()
            self.run_steps()
        self.assertEqual(self.record_step(not_clicked, self.lead_1).state, "done")

    def test_at22_export_import(self):
        """AT-22 (R27): JSON export and import carry SMS steps and recreate a
        missing SMS template."""
        a1, *_steps = self._create_a1()
        action = a1.export_configuration()
        export = self.env["automation.configuration.export"].browse(action["res_id"])
        data = json.loads(base64.b64decode(export.file_content))
        body = self.sms_template.body
        self.sms_template.unlink()
        new = self.env["automation.configuration"]._create_document_from_data(data)
        sms_step = new.automation_step_ids.filtered(lambda s: s.step_type == "sms")
        self.assertEqual(sms_step.name, "Text nudge")
        self.assertTrue(sms_step.sms_template_id)
        self.assertEqual(sms_step.sms_template_id.body, body)
        self.assertEqual(sms_step.sms_template_id.model, "crm.lead")
        self.assertTrue(sms_step.sms_allow_unsubscribe)
        self.assertEqual(sms_step.mailing_id.mailing_type, "sms")
        self.assertEqual(
            sorted(new.automation_step_ids.mapped("trigger_type")),
            sorted(a1.automation_step_ids.mapped("trigger_type")),
        )
        self.assertNotEqual(new.campaign_id, a1.campaign_id)

        # A second import reuses the template of the same external id.
        again = self.env["automation.configuration"]._create_document_from_data(data)
        self.assertEqual(
            again.automation_step_ids.filtered(
                lambda s: s.step_type == "sms"
            ).sms_template_id,
            sms_step.sms_template_id,
        )

    @mute_logger("odoo.addons.mail.models.mail_mail")
    def test_at14_outgoing_server_failure(self):
        """AT-14 (R30): the step job queues the email; the outgoing server
        then refuses it, and the trace is in error with a failure type."""
        a3 = self._create_configuration(
            "Email only", domain=f"[('id', '=', {self.lead_2.id})]"
        )
        email_step = self._create_step(a3, "Welcome", "mail")
        with self.mock_mail_gateway(), self.at(T0):
            a3.start_automation()
            a3.run_automation()
            self.run_step_job()
        trace = self.traces(email_step, self.lead_2)
        mail = self.env["mail.mail"].search(
            [("model", "=", "crm.lead"), ("res_id", "=", self.lead_2.id)]
        )
        self.assertEqual(mail.state, "outgoing")
        self.assertEqual(trace.trace_status, "outgoing")
        with (
            self.mock_mail_gateway(),
            self.mock_send_email_delivery_exception(
                ['"ben@example.com" <ben@example.com>'], error="Mailbox unavailable"
            ),
            self.at(T0),
        ):
            self.process_mail_queue()
        self.assertEqual(trace.trace_status, "error")
        self.assertTrue(trace.failure_type)
        self.assertFalse(trace.sent_datetime)
