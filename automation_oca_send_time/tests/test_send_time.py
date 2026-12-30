# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 21 to 28 of specs/automation_oca_phase2.md ("D: sending
windows") and the other requirements of section D (R60 to R67)."""

import base64
import json
from datetime import datetime

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.automation_oca_mass_mailing.tests.common import HOUR, T0
from odoo.addons.mail.tests.common import mail_new_test_user

from .common import WINDOW, SendTimeCase


@tagged("post_install", "-at_install")
class TestSendTime(SendTimeCase):
    # ------------------------------------------------------------
    # Acceptance tests 21 to 28
    # ------------------------------------------------------------

    def test_at21_recipient_time_zones(self):
        """AT-21 (R60, R61): each contact's email is scheduled at 09:00 in its
        own time zone; a contact without one uses the fixed time zone (UTC).
        At T0 only P5's email is sent."""
        s1, q1 = self._create_s1()
        with self.mock_mail_gateway(), self.at(T0):
            self.enrol(s1)
            steps = {
                partner: self.record_step(q1, partner)
                for partner in (self.partner_3, self.partner_4, self.partner_5)
            }
            self.assertEqual(
                steps[self.partner_3].scheduled_date, datetime(2026, 3, 2, 13, 0)
            )
            self.assertEqual(
                steps[self.partner_4].scheduled_date, datetime(2026, 3, 2, 14, 0)
            )
            self.assertEqual(steps[self.partner_5].scheduled_date, T0)
            self.run_steps()
        self.assertEqual(steps[self.partner_5].state, "done")
        self.assertEqual(steps[self.partner_3].state, "scheduled")
        self.assertEqual(steps[self.partner_4].state, "scheduled")
        self.assertEqual(len(self.emails_to("ida@example.com")), 1)
        self.assertFalse(self.emails_to("gil@example.com"))
        self.assertFalse(self.emails_to("hal@example.com"))
        # R61: the moved steps wait for a cron trigger at their new date.
        self.assertTrue(self.step_job_triggers(datetime(2026, 3, 2, 13, 0)))
        self.assertTrue(self.step_job_triggers(datetime(2026, 3, 2, 14, 0)))

    def test_at22_weekend_and_daylight_saving(self):
        """AT-22 (R61): enrolled on Friday 18:00 EST, P4's email moves to
        Monday 09:00 EDT, after the change to daylight saving time."""
        s1, q1 = self._create_s1(emails=["hal@example.com"])
        with self.at(datetime(2026, 3, 6, 23, 0)):
            self.enrol(s1)
        self.assertEqual(
            self.record_step(q1, self.partner_4).scheduled_date,
            datetime(2026, 3, 9, 13, 0),
        )

    def test_at23_at_once_step_moved(self):
        """AT-23 (R61): a step that would run at once (delay -1 hour) is moved
        into the window and gets a cron trigger instead of running."""
        s2, q1 = self._create_s1(
            name="Office hours at once", emails=["gil@example.com"], trigger_interval=-1
        )
        with self.mock_mail_gateway(), self.at(T0):
            self.enrol(s2)
        record_step = self.record_step(q1, self.partner_3)
        self.assertEqual(record_step.state, "scheduled")
        self.assertEqual(record_step.scheduled_date, datetime(2026, 3, 2, 13, 0))
        self.assertFalse(record_step.do_not_wait)
        self.assertTrue(record_step.send_time_moved)
        self.assertTrue(self.step_job_triggers(datetime(2026, 3, 2, 13, 0)))
        self.assertFalse(self.emails_to("gil@example.com"))

    def test_at24_leads_fixed_time_zone(self):
        """AT-24 (R60, R61): leads without a contact use the step's fixed time
        zone, America/Santo_Domingo."""
        s3 = self._create_configuration(
            "Lead office hours", domain=f"[('id', '=', {self.lead_1.id})]"
        )
        q1 = self._create_step(
            s3, "Hello", "mail", **dict(WINDOW, send_tz="America/Santo_Domingo")
        )
        with self.at(T0):
            self.enrol(s3)
        self.assertEqual(
            self.record_step(q1, self.lead_1).scheduled_date,
            datetime(2026, 3, 2, 13, 0),
        )

    def _at25_enrol_p5(self):
        s1, q1 = self._create_s1(
            emails=["ida@example.com"], send_tz_source="fixed", send_tz="UTC"
        )
        with self.at(datetime(2026, 3, 2, 16, 0)):
            self.enrol(s1)
        record_step = self.record_step(q1, self.partner_5)
        self.assertEqual(record_step.scheduled_date, datetime(2026, 3, 2, 16, 0))
        self.assertFalse(record_step.send_time_moved)
        return record_step

    def test_at25_late_step_job(self):
        """AT-25 (R62, R64): at 17:30 the step job does not run the step due
        at 16:00; it moves it to the next morning, with a trigger, and the
        participant form says it was moved."""
        record_step = self._at25_enrol_p5()
        with self.mock_mail_gateway(), self.at(datetime(2026, 3, 2, 17, 30)):
            self.run_steps()
        self.assertEqual(record_step.state, "scheduled")
        self.assertEqual(record_step.scheduled_date, datetime(2026, 3, 3, 9, 0))
        self.assertTrue(record_step.send_time_moved)
        self.assertTrue(self.step_job_triggers(datetime(2026, 3, 3, 9, 0)))
        self.assertFalse(self.emails_to("ida@example.com"))
        self.assertIn(
            "Moved to the sending window",
            [action["name"] for action in record_step.step_actions],
        )

    def test_at25_run_button(self):
        """AT-25 (R62, Q11): the run button sends the email at 17:30 anyway."""
        record_step = self._at25_enrol_p5()
        with self.mock_mail_gateway(), self.at(datetime(2026, 3, 2, 17, 30)):
            record_step.action_run()
            self.process_mail_queue()
        self.assertEqual(record_step.state, "done")
        self.assertEqual(len(self.emails_to("ida@example.com")), 1)
        self.assertFalse(record_step.send_time_moved)

    def test_at26_best_hour(self):
        """AT-26 (R63): P3 opened most at 14:00 local time (3 interactions
        against 1; two opens in the same hour count once), so the email goes
        at 14:00 local. P4 has fewer than 3 interactions: window start."""
        mailing = self.env["mailing.mailing"].create(
            {
                "name": "Newsletter",
                "subject": "Newsletter",
                "mailing_type": "mail",
                "mailing_model_id": self.model_partner.id,
                "state": "done",
            }
        )
        opens = {
            self.partner_3: [
                datetime(2026, 2, 23, 18, 10),
                datetime(2026, 2, 23, 18, 20),
                datetime(2026, 2, 24, 18, 40),
                datetime(2026, 2, 25, 18, 5),
                datetime(2026, 2, 26, 14, 20),
            ],
            self.partner_4: [
                datetime(2026, 2, 24, 15, 0),
                datetime(2026, 2, 25, 16, 0),
            ],
        }
        self.env["mailing.trace"].create(
            [
                {
                    "mass_mailing_id": mailing.id,
                    "trace_type": "mail",
                    "model": "res.partner",
                    "res_id": partner.id,
                    "email": partner.email,
                    "trace_status": "open",
                    "sent_datetime": moment,
                    "open_datetime": moment,
                }
                for partner, moments in opens.items()
                for moment in moments
            ]
        )
        s4, q1 = self._create_s1(
            name="Best hour",
            emails=["gil@example.com", "hal@example.com"],
            send_time_mode="best_hour",
        )
        with self.at(T0):
            self.enrol(s4)
        self.assertEqual(
            self.record_step(q1, self.partner_3).scheduled_date,
            datetime(2026, 3, 2, 18, 0),
        )
        self.assertEqual(
            self.record_step(q1, self.partner_4).scheduled_date,
            datetime(2026, 3, 2, 14, 0),
        )

    def test_at27_any_time_unchanged(self):
        """AT-27 (R2): a step with timing "any time" is scheduled as without
        the module: at T0 + 1 hour, and a negative delay runs at once."""
        s1, q1 = self._create_s1(send_time_mode="any", trigger_interval=1)
        at_once = self._create_step(
            s1,
            "Note",
            "action",
            send_time_mode="any",
            trigger_interval=-1,
            server_action_id=self.env["ir.actions.server"]
            .create(
                {
                    "name": "Note",
                    "state": "code",
                    "model_id": self.model_partner.id,
                    "code": "records.write({'comment': 'noted'})",
                }
            )
            .id,
        )
        with self.mock_mail_gateway(), self.at(T0):
            self.enrol(s1)
        for partner in (self.partner_3, self.partner_4, self.partner_5):
            record_step = self.record_step(q1, partner)
            self.assertEqual(record_step.scheduled_date, T0 + HOUR)
            self.assertFalse(record_step.send_time_moved)
            self.assertEqual(self.record_step(at_once, partner).state, "done")

    def test_at28_export_import(self):
        """AT-28 (R67, R4): an exported automation imports with the same timing
        settings; a file without them imports as "any time"."""
        s1, q1 = self._create_s1(
            send_time_mode="best_hour",
            send_saturday=True,
            send_monday=False,
            send_hour_from=8.5,
            send_hour_to=20.25,
            send_tz_source="fixed",
            send_tz="America/New_York",
        )
        action = s1.export_configuration()
        export = self.env["automation.configuration.export"].browse(action["res_id"])
        data = json.loads(base64.b64decode(export.file_content))
        new = self.env["automation.configuration"]._create_document_from_data(data)
        fields_list = [
            "send_time_mode",
            "send_monday",
            "send_tuesday",
            "send_wednesday",
            "send_thursday",
            "send_friday",
            "send_saturday",
            "send_sunday",
            "send_hour_from",
            "send_hour_to",
            "send_tz_source",
            "send_tz",
        ]
        self.assertEqual(
            new.automation_step_ids.read(fields_list)[0] | {"id": q1.id},
            q1.read(fields_list)[0],
        )
        for step_data in data["steps"]:
            for name in fields_list:
                step_data.pop(name)
        old = self.env["automation.configuration"]._create_document_from_data(data)
        self.assertEqual(old.automation_step_ids.send_time_mode, "any")

    # ------------------------------------------------------------
    # Other requirements of section D
    # ------------------------------------------------------------

    def test_r60_defaults(self):
        """R60: "any time" by default; the window defaults to Monday to
        Friday, 09:00 to 17:00, in the recipient's time zone, with the
        creating user's time zone as fixed one."""
        user = mail_new_test_user(
            self.env,
            login="automation_tz",
            name="Teo Zona",
            email="teo.zona@example.com",
            groups="base.group_user,automation_oca.group_automation_manager",
            tz="America/Santo_Domingo",
        )
        configuration = self._create_configuration(
            "Defaults", model=self.model_partner, user=user
        )
        step = self._create_step(configuration, "Hello", "action")
        self.assertEqual(step.send_time_mode, "any")
        self.assertEqual(
            [
                step[name]
                for name in (
                    "send_monday",
                    "send_tuesday",
                    "send_wednesday",
                    "send_thursday",
                    "send_friday",
                    "send_saturday",
                    "send_sunday",
                )
            ],
            [True] * 5 + [False] * 2,
        )
        self.assertEqual((step.send_hour_from, step.send_hour_to), (9.0, 17.0))
        self.assertEqual(step.send_tz_source, "recipient")
        self.assertEqual(step.send_tz, "America/Santo_Domingo")
        user.tz = False
        self.assertEqual(
            self._create_step(configuration, "Again", "action").send_tz, "UTC"
        )

    def test_r60_window_checks(self):
        """R60: hours in steps of 15 minutes, start before end, within 00:00 to
        24:00, at least one day."""
        configuration = self._create_configuration("Checks", model=self.model_partner)
        step = self._create_step(configuration, "Hello", "action", **WINDOW)
        step.write({"send_hour_from": 0.0, "send_hour_to": 24.0})
        step.write({"send_hour_from": 9.25, "send_hour_to": 17.75})
        for values in (
            {"send_hour_from": 9.1},
            {"send_hour_from": 17.0, "send_hour_to": 9.0},
            {"send_hour_from": 9.0, "send_hour_to": 9.0},
            {"send_hour_to": 24.25},
            {"send_hour_from": -1.0},
            dict.fromkeys(
                (
                    "send_monday",
                    "send_tuesday",
                    "send_wednesday",
                    "send_thursday",
                    "send_friday",
                ),
                False,
            ),
        ):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                with self.env.cr.savepoint():
                    step.write(values)
        # "Any time" does not check the window it does not use.
        step.write({"send_time_mode": "any", "send_hour_from": 18.0})

    def test_r60_document_contact_time_zone(self):
        """R60: on a model with a contact (leads), the contact's time zone is
        the recipient's."""
        self.lead_2.partner_id = self.partner_3
        s3 = self._create_configuration(
            "Lead contacts", domain=f"[('id', '=', {self.lead_2.id})]"
        )
        q1 = self._create_step(s3, "Hello", "mail", **WINDOW)
        with self.at(T0):
            self.enrol(s3)
        self.assertEqual(
            self.record_step(q1, self.lead_2).scheduled_date,
            datetime(2026, 3, 2, 13, 0),
        )

    def test_r60_fixed_time_zone_ignores_recipient(self):
        """R60: a fixed time zone applies to every recipient."""
        s1, q1 = self._create_s1(
            send_tz_source="fixed", send_tz="America/Santo_Domingo"
        )
        with self.at(T0):
            self.enrol(s1)
        for partner in (self.partner_3, self.partner_4, self.partner_5):
            self.assertEqual(
                self.record_step(q1, partner).scheduled_date,
                datetime(2026, 3, 2, 13, 0),
            )

    def test_r61_activation_by_event(self):
        """R61, R64: a waiting step activated by an event outside its window
        gets the next window start and is marked as moved."""
        configuration = self._create_configuration(
            "Calls",
            domain="[('email', '=', 'ida@example.com')]",
            model=self.model_partner,
        )
        call = self._create_step(
            configuration,
            "Call",
            "activity",
            activity_type_id=self.env.ref("mail.mail_activity_data_todo").id,
        )
        follow_up = self._create_step(
            configuration,
            "Follow-up",
            "mail",
            parent=call,
            trigger_type="activity_done",
            mail_template_id=self.mail_template_6.id,
            **WINDOW,
        )
        with self.mock_mail_gateway(), self.at(T0):
            self.enrol(configuration)
            self.run_steps()
        call_step = self.record_step(call, self.partner_5)
        self.assertEqual(call_step.state, "done")
        waiting = self.record_step(follow_up, self.partner_5)
        self.assertFalse(waiting.scheduled_date)
        self.assertFalse(waiting.send_time_moved)
        with self.mock_mail_gateway(), self.at(datetime(2026, 3, 2, 18, 0)):
            call_step._set_activity_done()
        self.assertEqual(waiting.state, "scheduled")
        self.assertEqual(waiting.scheduled_date, datetime(2026, 3, 3, 9, 0))
        self.assertTrue(waiting.send_time_moved)
        self.assertTrue(self.step_job_triggers(datetime(2026, 3, 3, 9, 0)))

    def test_r61_record_date(self):
        """R61: a date taken from the record (expected closing on Saturday
        2026-03-07) moves to the next window start, Monday 09:00."""
        self.lead_1.date_deadline = "2026-03-07"
        s3 = self._create_configuration(
            "Closing reminder", domain=f"[('id', '=', {self.lead_1.id})]"
        )
        q1 = self._create_step(
            s3,
            "Reminder",
            "mail",
            trigger_date_kind="date",
            trigger_date_field_id=self.env["ir.model.fields"]
            ._get("crm.lead", "date_deadline")
            .id,
            **WINDOW,
        )
        with self.at(T0):
            self.enrol(s3)
        record_step = self.record_step(q1, self.lead_1)
        self.assertEqual(record_step.scheduled_date, datetime(2026, 3, 9, 9, 0))
        self.assertTrue(record_step.send_time_moved)

    def _create_partner_traces(self, partner, values_list):
        mailing = self.env["mailing.mailing"].create(
            {
                "name": "Newsletter",
                "subject": "Newsletter",
                "mailing_type": "mail",
                "mailing_model_id": self.model_partner.id,
                "state": "done",
            }
        )
        return self.env["mailing.trace"].create(
            [
                {
                    "mass_mailing_id": mailing.id,
                    "trace_type": "mail",
                    "model": "res.partner",
                    "res_id": partner.id,
                    "email": partner.email,
                    "trace_status": "open",
                    **values,
                }
                for values in values_list
            ]
        )

    def test_r63_clicks_count(self):
        """R63: click times count as interactions: three clicks at 15:00 New
        York time make 15:00 P4's best hour (20:00 UTC on 2026-03-02)."""
        self._create_partner_traces(
            self.partner_4,
            [
                {"links_click_datetime": datetime(2026, 2, day, 20, 30)}
                for day in (10, 11, 12)
            ],
        )
        s4, q1 = self._create_s1(
            name="Best hour", emails=["hal@example.com"], send_time_mode="best_hour"
        )
        with self.at(T0):
            self.enrol(s4)
        self.assertEqual(
            self.record_step(q1, self.partner_4).scheduled_date,
            datetime(2026, 3, 2, 20, 0),
        )

    def test_r63_ninety_days(self):
        """R63: interactions more than 90 days before the date do not count:
        three opens in November 2025 leave P3 at the window start."""
        self._create_partner_traces(
            self.partner_3,
            [
                {"open_datetime": datetime(2025, 11, day, 18, 30)}
                for day in (20, 21, 22)
            ],
        )
        s4, q1 = self._create_s1(
            name="Best hour", emails=["gil@example.com"], send_time_mode="best_hour"
        )
        with self.at(T0):
            self.enrol(s4)
        self.assertEqual(
            self.record_step(q1, self.partner_3).scheduled_date,
            datetime(2026, 3, 2, 13, 0),
        )

    def test_r62_at_once_outside_window(self):
        """R62: a step that runs at once and whose date lies in the window,
        but at a time outside it, is not run: it moves to the next start."""
        s2, q1 = self._create_s1(
            emails=["ida@example.com"], send_tz_source="fixed", trigger_interval=-1
        )
        with self.mock_mail_gateway(), self.at(datetime(2026, 3, 2, 17, 30)):
            self.enrol(s2)
        record_step = self.record_step(q1, self.partner_5)
        self.assertEqual(record_step.state, "scheduled")
        self.assertEqual(record_step.scheduled_date, datetime(2026, 3, 3, 9, 0))
        self.assertTrue(record_step.send_time_moved)
        self.assertFalse(self.emails_to("ida@example.com"))

    def test_r64_summary(self):
        """R64: the step form's one-line summary of the timing settings."""
        s1, q1 = self._create_s1()
        self.assertEqual(
            q1.send_time_summary,
            "Runs Monday to Friday, 09:00 to 17:00, in the recipient's time zone "
            "(fallback UTC)",
        )
        q1.write(
            {
                "send_tz_source": "fixed",
                "send_tz": "America/Santo_Domingo",
                "send_monday": False,
                "send_wednesday": False,
                "send_friday": False,
                "send_hour_to": 24.0,
                "send_hour_from": 8.75,
            }
        )
        self.assertEqual(
            q1.send_time_summary,
            "Runs Tuesday and Thursday, 08:45 to 24:00, in the time zone "
            "America/Santo_Domingo",
        )
        q1.write(
            dict.fromkeys(
                (
                    "send_monday",
                    "send_wednesday",
                    "send_friday",
                    "send_saturday",
                    "send_sunday",
                ),
                True,
            )
        )
        q1.send_time_mode = "best_hour"
        self.assertEqual(
            q1.send_time_summary,
            "Runs at the recipient's most active hour, every day, 08:45 to "
            "24:00, in the time zone America/Santo_Domingo",
        )
        q1.send_time_mode = "any"
        self.assertEqual(q1.send_time_summary, "Runs at any time")
