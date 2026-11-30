# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import datetime

from markupsafe import Markup

from odoo import fields
from odoo.tests import freeze_time

from .common import VoipCallLogCommon


class TestCallFlow(VoipCallLogCommon):
    def _outgoing(self, number="+1 809-555-0100", **extra):
        return self._call(
            self.sam,
            dict(phone_number=number, type_call="outgoing", state="calling", **extra),
        )[0]

    def _incoming_call(self, number="+1 809-555-0100", **extra):
        return self._call(
            self.sam,
            dict(phone_number=number, type_call="incoming", state="calling", **extra),
        )[0]

    def test_r12_duration_display(self):
        """R12: durations are shown as m:ss under one hour, h:mm:ss above."""
        Call = self.env["voip.call"]
        self.assertEqual(Call._call_duration_display(125), "2:05")
        self.assertEqual(Call._call_duration_display(3723), "1:02:03")
        self.assertEqual(Call._call_duration_display(0), "0:00")
        self.assertEqual(Call._call_duration_display(3600), "1:00:00")

    def test_r12_duration_stored(self):
        """R12: the duration is end minus start, 0 without both."""
        call = self.env["voip.call"].create(
            {
                "phone_number": "100",
                "start_date": "2026-12-01 10:00:00",
                "end_date": "2026-12-01 10:02:05",
            }
        )
        self.assertEqual(call.duration, 125)
        call.end_date = False
        self.assertEqual(call.duration, 0)

    def test_at09_link_partner_and_transient(self):
        """AT-9 (R5, R29): click-to-call on a contact links it and sets it as
        partner; transient models and unknown models are never linked."""
        call = self._outgoing(res_model="res.partner", res_id=self.ana.id)
        self.assertEqual((call.res_model, call.res_id), ("res.partner", self.ana.id))
        self.assertEqual(call.partner_id, self.ana)
        self.assertEqual(call.record_name, "Ana Pérez")
        call = self._outgoing(res_model="res.config.settings", res_id=1)
        self.assertFalse(call.res_model)
        self.assertFalse(call.res_id)
        call = self._outgoing(res_model="no.such.model", res_id=1)
        self.assertFalse(call.res_model)
        call = self._outgoing(res_model="res.partner", res_id=999999999)
        self.assertFalse(call.res_model)

    def test_at09_unreadable_record_dropped(self):
        """R29: a record the user cannot read is not linked; the call is
        still created."""
        call = self._outgoing(
            "+34 600 00 01 02", res_model="res.partner", res_id=self.diego.id
        )
        self.assertTrue(call.exists())
        self.assertFalse(call.res_model)
        self.assertFalse(call.record_name)
        self.assertFalse(call.partner_id)

    def test_r15_company(self):
        """R15: a call belongs to the user's current company."""
        call = self._outgoing()
        self.assertEqual(call.company_id, self.c1)
        call, _data = self._call(
            self.mia, {"phone_number": "100"}, companies=self.c2 | self.c1
        )
        self.assertEqual(call.company_id, self.c2)

    def test_at11_final_states(self):
        """AT-11 (R13, R14): final states and default outcomes of calls that
        were never answered."""
        cases = [
            (486, "busy"),
            (600, "busy"),
            (404, "wrong_number"),
            (484, "wrong_number"),
            (480, "no_answer"),
            (487, "no_answer"),
            (603, "no_answer"),
            (503, "failed"),
            (0, "failed"),
        ]
        for code, outcome in cases:
            with self.subTest(code=code):
                call = self._outgoing()
                call.with_user(self.sam).fail_call(code)
                self.assertEqual(call.state, "rejected")
                self.assertEqual(call.outcome, outcome)
                self.assertEqual(call.sip_status_code, code)
                self.assertTrue(call.end_date)
                self.assertFalse(call.start_date)
        call = self._outgoing()
        call.with_user(self.sam).terminate_call()
        self.assertEqual(
            (call.state, call.outcome, call.duration), ("aborted", "no_answer", 0)
        )
        self.assertTrue(call.end_date)
        self.assertFalse(call.start_date)
        call = self._incoming_call()
        call.with_user(self.sam).miss_call()
        self.assertEqual((call.state, call.outcome), ("missed", "missed"))
        self.assertTrue(call.end_date)
        self.assertFalse(call.start_date)
        call = self._incoming_call()
        call.with_user(self.sam).reject_call()
        self.assertEqual((call.state, call.outcome), ("rejected", "missed"))
        self.assertTrue(call.end_date)
        self.assertFalse(call.start_date)

    def test_r13_answered_and_declined(self):
        """R13, R14: answered calls end as talked; an incoming call hung up
        before answer by the user is declined."""
        for direction in ("incoming", "outgoing"):
            call = self._call(
                self.sam, {"phone_number": "100", "type_call": direction}
            )[0]
            call.with_user(self.sam).accept_call()
            self.assertEqual(call.state, "ongoing")
            call.with_user(self.sam).terminate_call()
            self.assertEqual((call.state, call.outcome), ("terminated", "answered"))
        call = self._incoming_call()
        call.with_user(self.sam).terminate_call()
        self.assertEqual((call.state, call.outcome), ("rejected", "missed"))

    def test_r13_final_state_is_final(self):
        """R13: once final, softphone methods change nothing more."""
        call = self._outgoing()
        call.with_user(self.sam).fail_call(486)
        end = call.end_date
        call.with_user(self.sam).terminate_call()
        call.with_user(self.sam).accept_call()
        self.assertEqual((call.state, call.outcome), ("rejected", "busy"))
        self.assertEqual(call.end_date, end)
        self.assertFalse(call.start_date)

    def test_r24_created_missed(self):
        """R24: a call created directly as missed (busy) is final at once."""
        call = self._call(
            self.sam,
            {
                "phone_number": "+1 809-555-0100",
                "type_call": "incoming",
                "state": "missed",
                "res_model": "res.partner",
                "res_id": self.ana.id,
            },
        )[0]
        self.assertEqual((call.state, call.outcome), ("missed", "missed"))
        self.assertTrue(call.end_date)
        self.assertEqual(len(self._notes(self.ana)), 1)

    def test_at10_note_on_answered_call(self):
        """AT-10 (R12, R13, R14, R17), on a contact: one internal note by the
        user, with number, user, duration and outcome."""
        with freeze_time("2026-12-01 09:59:50"):
            call = self._outgoing(res_model="res.partner", res_id=self.ana.id)
        with freeze_time("2026-12-01 10:00:00"):
            call.with_user(self.sam).accept_call()
        with freeze_time("2026-12-01 10:02:05"):
            call.with_user(self.sam).terminate_call()
        self.assertEqual(call.start_date, datetime(2026, 12, 1, 10, 0, 0))
        self.assertEqual(call.duration, 125)
        self.assertEqual(call.outcome, "answered")
        notes = self._notes(self.ana)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes.author_id, self.sam.partner_id)
        self.assertEqual(
            notes.body,
            Markup(
                "<p>Outgoing call to +1 809-555-0100 by Sam Seller, 2:05, Talked.</p>"
            ),
        )
        self.assertEqual(call.message_id, notes)

    def test_at12_note_on_missed_call(self):
        """AT-12 (R17): the incoming wording; no note without a linked
        record."""
        call = self._incoming_call(res_model="res.partner", res_id=self.ana.id)
        call.with_user(self.sam).miss_call()
        self.assertEqual(
            self._notes(self.ana).body,
            Markup(
                "<p>Incoming call from +1 809-555-0100 to Sam Seller, 0:00, Missed.</p>"
            ),
        )
        before = self.env["mail.message"].search_count([])
        call = self._incoming_call("+1 849-555-0104")
        self.assertFalse(call.res_model)
        call.with_user(self.sam).miss_call()
        self.assertFalse(call.message_id)
        self.assertEqual(self.env["mail.message"].search_count([]), before)

    def test_r17_note_logged_once(self):
        """R17: the note is logged once per call."""
        call = self._incoming_call(res_model="res.partner", res_id=self.ana.id)
        call.with_user(self.sam).miss_call()
        call.with_user(self.sam).terminate_call()
        call._call_log_note()
        self.assertEqual(len(self._notes(self.ana)), 1)

    def _activity(self, record, summary="Llamar a Ana"):
        return self.env["mail.activity"].create(
            {
                "res_model_id": self.env["ir.model"]._get_id(record._name),
                "res_id": record.id,
                "activity_type_id": self.env.ref("mail.mail_activity_data_call").id,
                "summary": summary,
                "user_id": self.sam.id,
                "date_deadline": fields.Date.today(),
            }
        )

    def test_r07_call_from_activity(self):
        """R7: a call from an activity is linked to the activity's record and
        to the activity, and keeps its summary."""
        activity = self._activity(self.ana)
        call = self._outgoing(activity_id=activity.id)
        self.assertEqual((call.res_model, call.res_id), ("res.partner", self.ana.id))
        self.assertEqual(call.activity_id, activity)
        self.assertEqual(call.activity_name, "Llamar a Ana")
        self.assertEqual(call.partner_id, self.ana)

    def test_at13_wrap_up_on_contact(self):
        """AT-13 (R18, R19, R20), on a contact: saving replaces the note's
        body and marks the activity done with the note as feedback."""
        activity = self._activity(self.ana)
        call = self._outgoing(activity_id=activity.id)
        with freeze_time("2026-12-01 10:00:00"):
            call.with_user(self.sam).accept_call()
        with freeze_time("2026-12-01 10:00:40"):
            data = call.with_user(self.sam).terminate_call()
        self.assertTrue(data["wrapUp"]["activityActive"])
        call.with_user(self.sam).save_wrap_up(
            "answered", "Quiere cotización el lunes", True, False, False
        )
        self.assertEqual(call.outcome, "answered")
        self.assertEqual(call.note, "Quiere cotización el lunes")
        notes = self._notes(self.ana)
        self.assertEqual(len(notes), 1)
        self.assertEqual(
            self._note_body(notes),
            "<p>Outgoing call to +1 809-555-0100 by Sam Seller, 0:40, Talked.</p>"
            "<p>Quiere cotización el lunes</p>",
        )
        activity = activity.with_context(active_test=False).exists()
        self.assertTrue(activity, "Community 19.0 archives done activities")
        self.assertFalse(activity.active)
        self.assertEqual(activity.feedback, "Quiere cotización el lunes")
        self.assertEqual(call.activity_id, activity)
        self.assertEqual(call.activity_name, "Llamar a Ana")

    def test_r20_feedback_defaults_to_outcome(self):
        """R20: without a note the feedback is the outcome's label."""
        activity = self._activity(self.ana)
        call = self._outgoing(activity_id=activity.id)
        call.with_user(self.sam).terminate_call()
        call.with_user(self.sam).save_wrap_up("no_answer", "", True, False, False)
        activity = activity.with_context(active_test=False)
        self.assertFalse(activity.active)
        self.assertEqual(activity.feedback, "No answer")

    def test_at14_follow_up_on_contact(self):
        """AT-14 (R21): a follow-up call activity on the linked record; none
        without a linked record."""
        activity = self._activity(self.ana)
        call = self._outgoing(activity_id=activity.id)
        call.with_user(self.sam).terminate_call()
        call.with_user(self.sam).save_wrap_up(
            "no_answer", "", False, "2026-12-03", "Volver a llamar"
        )
        followup = self.ana.activity_ids - activity
        self.assertEqual(len(followup), 1)
        self.assertEqual(
            followup.activity_type_id, self.env.ref("mail.mail_activity_data_call")
        )
        self.assertEqual(followup.user_id, self.sam)
        self.assertEqual(followup.date_deadline, fields.Date.to_date("2026-12-03"))
        self.assertEqual(followup.summary, "Volver a llamar")
        self.assertTrue(activity.active)
        self.assertEqual(call.outcome, "no_answer")

        call = self._incoming_call("+1 849-555-0104")
        call.with_user(self.sam).miss_call()
        before = self.env["mail.activity"].search_count([])
        call.with_user(self.sam).save_wrap_up(
            "missed", "", False, "2026-12-03", "Volver a llamar"
        )
        self.assertEqual(self.env["mail.activity"].search_count([]), before)

    def test_r18_wrap_up_defaults(self):
        """R18: the wrap-up data offers the outcomes, the follow-up default
        date (today plus the Call type's delay) and summary."""
        call = self._outgoing(res_model="res.partner", res_id=self.ana.id)
        call_type = self.env.ref("mail.mail_activity_data_call")
        with freeze_time("2026-12-01 10:00:00"):
            data = call.with_user(self.sam).terminate_call()
            expected = fields.Date.to_string(call_type._get_date_deadline())
        wrap = data["wrapUp"]
        self.assertEqual(wrap["outcome"], "no_answer")
        self.assertIn(["voicemail", "Left a voicemail"], wrap["outcomes"])
        self.assertEqual(wrap["followupDate"], expected)
        self.assertEqual(wrap["followupSummary"], "Follow-up call")
        self.assertTrue(wrap["followupAllowed"])
        self.assertFalse(wrap["activityActive"])
        self.assertEqual(data["linkedRecord"]["name"], "Ana Pérez")

    def test_r22_later_edit_updates_note(self):
        """R22: changing outcome or note later updates the chatter note."""
        call = self._outgoing(res_model="res.partner", res_id=self.ana.id)
        call.with_user(self.sam).terminate_call()
        call.with_user(self.sam).write({"outcome": "voicemail", "note": "Dejé mensaje"})
        self.assertEqual(
            self._note_body(self._notes(self.ana)),
            "<p>Outgoing call to +1 809-555-0100 by Sam Seller, 0:00, "
            "Left a voicemail.</p><p>Dejé mensaje</p>",
        )

    def test_r29_link_after_end_logs_note(self):
        """R29, R17: linking a finished call that had no linked record logs
        its note on the new record."""
        call = self._incoming_call("+1 849-555-0104")
        call.with_user(self.sam).miss_call()
        call.with_user(self.sam).set_linked_record("res.partner", self.ana.id)
        self.assertEqual(len(self._notes(self.ana)), 1)

    def test_format_call_without_partner(self):
        """A call without partner sends False as partner, not voip_oca's empty
        recordset (which reaches the browser as the text "res.partner()")."""
        call, data = self._call(
            self.sam, {"phone_number": "+1 849-555-0104", "type_call": "incoming"}
        )
        self.assertFalse(call.partner_id)
        self.assertIs(data["partner"], False)
        self.assertIs(call.with_user(self.sam).miss_call()["partner"], False)
