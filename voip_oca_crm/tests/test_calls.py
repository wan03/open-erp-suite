# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from markupsafe import Markup

from odoo import fields
from odoo.tests import Form, freeze_time

from .common import VoipCrmCommon


class TestCrmCalls(VoipCrmCommon):
    def _outgoing_l1(self, user=None, **extra):
        return self._call(
            user or self.sam,
            dict(
                phone_number="+1 809-555-0101",
                type_call="outgoing",
                state="calling",
                res_model="crm.lead",
                res_id=self.l1.id,
                **extra,
            ),
        )[0]

    def test_r27_sales_manager_sees_all(self):
        """R27 (Q4 default): sales administrators have "Calls: All"."""
        self.assertIn(
            self.env.ref("voip_oca_call_log.group_call_all"), self.mia.all_group_ids
        )
        self.assertNotIn(
            self.env.ref("voip_oca_call_log.group_call_all"), self.sam.all_group_ids
        )

    def test_at09_click_to_call_on_lead(self):
        """AT-9 (R5, R29, R35): a call from a lead links it; Otto cannot read
        it and gets no link; transient models are not linked."""
        call = self._outgoing_l1()
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", self.l1.id))
        self.assertEqual(call.record_name, "20 sillas de oficina")
        self.assertFalse(call.partner_id)
        self.assertEqual(call.lead_id, self.l1)
        self.assertEqual(call.team_id, self.team)

        call = self._call(
            self.sam,
            {
                "phone_number": "+1 809-555-0101",
                "type_call": "outgoing",
                "res_model": "res.partner",
                "res_id": self.ana.id,
            },
        )[0]
        self.assertEqual((call.res_model, call.res_id), ("res.partner", self.ana.id))
        self.assertEqual(call.partner_id, self.ana)
        self.assertFalse(call.lead_id)

        call = self._outgoing_l1(user=self.otto)
        self.assertTrue(call.exists())
        self.assertFalse(call.res_model)
        self.assertFalse(call.lead_id)

        call = self._call(
            self.sam,
            {
                "phone_number": "+1 809-555-0101",
                "type_call": "outgoing",
                "res_model": "res.config.settings",
                "res_id": 1,
            },
        )[0]
        self.assertFalse(call.res_model)

    def test_r35_lead_partner(self):
        """R35: calling from a lead with a partner sets that partner."""
        call = self._call(
            self.sam,
            {
                "phone_number": "809-555-0100",
                "type_call": "outgoing",
                "res_model": "crm.lead",
                "res_id": self.l2.id,
            },
        )[0]
        self.assertEqual(call.partner_id, self.ana)
        self.assertEqual(call.lead_id, self.l2)

    def test_at10_note_on_lead(self):
        """AT-10 (R12, R13, R14, R15, R17)."""
        call = self._outgoing_l1()
        notes_before = self._notes(self.l1)
        with freeze_time("2026-12-01 10:00:00"):
            call.with_user(self.sam).accept_call()
        with freeze_time("2026-12-01 10:02:05"):
            call.with_user(self.sam).terminate_call()
        self.assertEqual(call.company_id, self.c1)
        self.assertEqual(call.state, "terminated")
        self.assertEqual(call.duration, 125)
        self.assertEqual(call.outcome, "answered")
        new = self._notes(self.l1) - notes_before
        self.assertEqual(len(new), 1)
        self.assertEqual(new.author_id, self.sam.partner_id)
        self.assertEqual(
            new.body,
            Markup(
                "<p>Outgoing call to +1 809-555-0101 by Sam Seller, 2:05, Talked.</p>"
            ),
        )
        self.assertEqual(call.message_id, new)

    def _l1_activity(self):
        return (
            self.env["mail.activity"]
            .with_user(self.sam)
            .create(
                {
                    "res_model_id": self.env["ir.model"]._get_id("crm.lead"),
                    "res_id": self.l1.id,
                    "activity_type_id": self.env.ref("mail.mail_activity_data_call").id,
                    "summary": "Llamar a Carla",
                    "user_id": self.sam.id,
                    "date_deadline": fields.Date.today(),
                }
            )
        )

    def _answered_activity_call(self, activity):
        call = self._call(
            self.sam,
            {
                "phone_number": "+1 809-555-0101",
                "type_call": "outgoing",
                "activity_id": activity.id,
            },
        )[0]
        with freeze_time("2026-12-01 10:00:00"):
            call.with_user(self.sam).accept_call()
        with freeze_time("2026-12-01 10:00:40"):
            call.with_user(self.sam).terminate_call()
        return call

    def test_at13_wrap_up(self):
        """AT-13 (R18, R19, R20)."""
        activity = self._l1_activity()
        call = self._answered_activity_call(activity)
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", self.l1.id))
        call.with_user(self.sam).save_wrap_up(
            "answered", "Quiere cotización el lunes", True, False, False
        )
        self.assertEqual(call.outcome, "answered")
        self.assertEqual(call.note, "Quiere cotización el lunes")
        notes = self._notes(self.l1).filtered(lambda m: m == call.message_id)
        self.assertEqual(len(notes), 1)
        self.assertEqual(
            len(self._notes(self.l1).filtered(lambda m: "call to" in m.body)), 1
        )
        self.assertEqual(
            notes.body,
            Markup(
                "<p>Outgoing call to +1 809-555-0101 by Sam Seller, 0:40, Talked.</p>"
                "<p>Quiere cotización el lunes</p>"
            ),
        )
        activity = activity.with_context(active_test=False)
        self.assertTrue(activity.exists())
        self.assertFalse(activity.active)
        self.assertEqual(activity.feedback, "Quiere cotización el lunes")
        self.assertEqual(call.activity_name, "Llamar a Carla")

    def test_at14_follow_up(self):
        """AT-14 (R21)."""
        activity = self._l1_activity()
        call = self._answered_activity_call(activity)
        call.with_user(self.sam).save_wrap_up(
            "no_answer", "", False, "2026-12-03", "Volver a llamar"
        )
        followup = self.l1.activity_ids - activity
        self.assertEqual(len(followup), 1)
        self.assertEqual(
            followup.activity_type_id, self.env.ref("mail.mail_activity_data_call")
        )
        self.assertEqual(followup.user_id, self.sam)
        self.assertEqual(followup.date_deadline, fields.Date.to_date("2026-12-03"))
        self.assertEqual(followup.summary, "Volver a llamar")
        self.assertTrue(activity.active)

        lonely = self._call(
            self.sam, {"phone_number": "+1 849-555-0104", "type_call": "incoming"}
        )[0]
        lonely.with_user(self.sam).miss_call()
        before = self.env["mail.activity"].search_count([])
        lonely.with_user(self.sam).save_wrap_up(
            "missed", "", False, "2026-12-03", "Volver a llamar"
        )
        self.assertEqual(self.env["mail.activity"].search_count([]), before)

    def test_at18_counts_and_team(self):
        """AT-18 (R37, R38): counts per lead and partner follow R27; calls
        group by the lead's sales team."""
        Call = self.env["voip.call"]

        def make(user, record, partner=False):
            return Call.create(
                {
                    "phone_number": "100",
                    "user_id": user.id,
                    "company_id": self.c1.id,
                    "res_model": record._name,
                    "res_id": record.id,
                    "partner_id": partner and partner.id,
                }
            )

        l1_calls = make(self.sam, self.l1) | make(self.sam, self.l1)
        l1_calls |= make(self.otto, self.l1)
        make(self.sam, self.bruno, self.bruno)
        make(self.mia, self.acme, self.acme)
        self.assertEqual(self.l1.with_user(self.mia).call_count, 3)
        self.assertEqual(self.l1.with_user(self.sam).call_count, 2)
        self.assertEqual(self.acme.with_user(self.mia).call_count, 2)
        self.assertEqual(self.acme.with_user(self.sam).call_count, 1)
        self.assertEqual(self.ana.with_user(self.sam).call_count, 0)
        self.assertEqual(l1_calls.lead_id, self.l1)
        groups = (
            self.env["voip.call"]
            .with_user(self.mia)
            .formatted_read_group(
                [("lead_id", "=", self.l1.id)], ["team_id"], ["__count"]
            )
        )
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["team_id"][0], self.team.id)
        self.assertEqual(groups[0]["__count"], 3)
        action = self.l1.with_user(self.sam).action_view_calls()
        self.assertEqual(
            self.env["voip.call"].with_user(self.sam).search(action["domain"]),
            l1_calls.filtered(lambda c: c.user_id == self.sam),
        )

    def test_at21_create_lead_from_call(self):
        """AT-21 (R36): a lead or contact created from the unknown caller's
        pop-up becomes the call's linked record."""
        call, data = self._call(
            self.sam, {"phone_number": "+1 849-555-0104", "type_call": "incoming"}
        )
        self.assertFalse(call.res_model)
        self.assertEqual(data["leadDefaults"]["default_phone"], "+1 849-555-0104")
        context = dict(data["leadDefaults"], voip_link_call_id=call.id)
        with Form(self.env["crm.lead"].with_user(self.sam).with_context(**context)) as f:
            f.name = "Lead desde llamada"
        lead = f.record
        self.assertEqual(lead.phone, "+1 849-555-0104")
        self.assertEqual(lead.user_id, self.sam)
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", lead.id))
        self.assertEqual(call.lead_id, lead)

        call, data = self._call(
            self.sam, {"phone_number": "+1 849-555-0104", "type_call": "incoming"}
        )
        context = dict(data["partnerDefaults"], voip_link_call_id=call.id)
        with Form(
            self.env["res.partner"].with_user(self.sam).with_context(**context)
        ) as f:
            f.name = "Contacto desde llamada"
        partner = f.record
        self.assertEqual(partner.phone, "+1 849-555-0104")
        self.assertEqual((call.res_model, call.res_id), ("res.partner", partner.id))
        self.assertEqual(call.partner_id, partner)

    def test_r36_link_only_own_call(self):
        """R30, R36: the context key cannot link another user's call."""
        call, _data = self._call(
            self.sam, {"phone_number": "+1 849-555-0104", "type_call": "incoming"}
        )
        self.env["crm.lead"].with_user(self.otto).with_context(
            voip_link_call_id=call.id
        ).create({"name": "Intruso"})
        self.assertFalse(call.res_model)

    def test_at40_crm_menu(self):
        """AT-40 (R40): a "Calls" menu under CRM opens the call list, which
        can be grouped by sales team."""
        menu = self.env.ref("voip_oca_crm.menu_crm_calls")
        self.assertEqual(menu.parent_id, self.env.ref("crm.crm_menu_root"))
        self.assertEqual(menu.action.res_model, "voip.call")
        self.assertIn("list", menu.action.view_mode)
        view = self.env.ref("voip_oca_call_log.voip_call_view_search")
        arch = self.env["voip.call"].get_views([(view.id, "search")])["views"][
            "search"
        ]["arch"]
        self.assertIn('name="group_team"', arch)
