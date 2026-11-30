# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError, UserError, ValidationError

from .common import VoipCallLogCommon


class TestAccess(VoipCallLogCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Call = cls.env["voip.call"]

        def make(user, company, number):
            return Call.create(
                {
                    "phone_number": number,
                    "user_id": user.id,
                    "company_id": company.id,
                    "type_call": "outgoing",
                    "state": "terminated",
                    "outcome": "answered",
                }
            )

        cls.sam_calls = (
            make(cls.sam, cls.c1, "100")
            | make(cls.sam, cls.c1, "101")
            | make(cls.sam, cls.c1, "102")
        )
        cls.otto_calls = make(cls.otto, cls.c1, "200") | make(cls.otto, cls.c1, "201")
        cls.mia_call = make(cls.mia, cls.c2, "300")
        cls.fixture_calls = cls.sam_calls | cls.otto_calls | cls.mia_call

    def _visible(self, user, companies=None):
        Call = self.env["voip.call"].with_user(user)
        if companies:
            Call = Call.with_context(allowed_company_ids=companies.ids)
        return Call.search([("id", "in", self.fixture_calls.ids)])

    def test_r27_groups(self):
        """R27: every internal user has "Calls: Own"; administrators have
        "Calls: All"."""
        own = self.env.ref("voip_oca_call_log.group_call_own")
        everything = self.env.ref("voip_oca_call_log.group_call_all")
        self.assertIn(own, self.sam.all_group_ids)
        self.assertNotIn(everything, self.sam.all_group_ids)
        self.assertIn(everything, self.env.ref("base.user_admin").all_group_ids)
        self.assertIn(own, everything.all_implied_ids)

    def test_at16_visibility(self):
        """AT-16 (R27, R28): own calls only for salespeople; every call of the
        allowed companies for "Calls: All"."""
        self.assertEqual(self._visible(self.sam), self.sam_calls)
        self.assertEqual(self._visible(self.otto), self.otto_calls)
        self.assertEqual(
            len(self._visible(self.mia, self.c1 | self.c2)), 6, "C1 and C2 active"
        )
        self.assertEqual(
            self._visible(self.mia, self.c1), self.sam_calls | self.otto_calls
        )
        all_sam = self.env["voip.call"].with_user(self.sam).search([])
        self.assertEqual(all_sam.user_id, self.sam)

    def test_at16_unlink_and_create(self):
        """AT-16 (R27): salespeople cannot delete calls or create calls for
        someone else; "Calls: All" may delete."""
        with self.assertRaises(AccessError):
            self.sam_calls[0].with_user(self.sam).unlink()
        with self.assertRaises(AccessError):
            self.env["voip.call"].with_user(self.sam).create(
                {"phone_number": "100", "user_id": self.otto.id}
            )
        self.sam_calls[0].with_user(self.mia).unlink()
        self.assertFalse(self.sam_calls[0].exists())

    def test_at15_editable_fields(self):
        """AT-15 (R16, R22): outcome and note are editable by the owner;
        facts are not."""
        call = self.sam_calls[0].with_user(self.sam)
        call.write({"outcome": "voicemail", "note": "Dejé mensaje"})
        self.assertEqual(call.outcome, "voicemail")
        call.write({"partner_id": self.ana.id})
        self.assertEqual(call.partner_id, self.ana)
        for values in (
            {"duration": 12},
            {"phone_number": "999"},
            {"start_date": "2026-12-01 10:00:00"},
            {"user_id": self.otto.id},
            {"state": "ongoing"},
            {"company_id": self.c2.id},
            {"sip_status_code": 486},
        ):
            with self.subTest(values=values), self.assertRaises(
                (AccessError, UserError)
            ):
                call.write(values)

    def test_at15_other_users_call(self):
        """AT-15 (R30): softphone methods on another user's call raise an
        access error and change nothing."""
        call = self.sam_calls[0]
        state, end = call.state, call.end_date
        for method, args in (
            ("terminate_call", ()),
            ("accept_call", ()),
            ("reject_call", ()),
            ("miss_call", ()),
            ("fail_call", (486,)),
            ("save_wrap_up", ("busy", "x", False, False, False)),
        ):
            with self.subTest(method=method), self.assertRaises(AccessError):
                getattr(call.with_user(self.otto), method)(*args)
        # Even "Calls: All" may not drive someone else's softphone.
        with self.assertRaises(AccessError):
            call.with_user(self.mia).terminate_call()
        self.assertEqual((call.state, call.end_date), (state, end))
        self.assertEqual(call.outcome, "answered")

    def test_r16_manager_edits(self):
        """R16: a "Calls: All" member may change the editable fields of any
        call they can read, and nothing else."""
        call = self.sam_calls[0].with_user(self.mia)
        call.write({"outcome": "busy", "note": "Corregido"})
        self.assertEqual(call.outcome, "busy")
        with self.assertRaises((AccessError, UserError)):
            call.write({"phone_number": "123"})

    def test_r29_link_through_write(self):
        """R29: linking through the form needs read access to the record and
        stores its name."""
        call = self.sam_calls[0].with_user(self.sam)
        call.write({"res_model": "res.partner", "res_id": self.ana.id})
        self.assertEqual(call.record_name, "Ana Pérez")
        call.write({"res_model": "res.partner", "res_id": self.diego.id})
        self.assertFalse(call.res_model)
        self.assertFalse(call.record_name)

    def test_at17_pbx_company(self):
        """AT-17 (R31): a user's PBX must have no company or one of the
        user's companies."""
        pbx_c2 = self.env["voip.pbx"].create(
            {"name": "PBX C2", "company_id": self.c2.id}
        )
        with self.assertRaises(ValidationError):
            self.sam.voip_pbx_id = pbx_c2
        pbx_free = self.env["voip.pbx"].create({"name": "PBX sin empresa"})
        self.sam.voip_pbx_id = pbx_free
        self.assertEqual(self.sam.voip_pbx_id, pbx_free)
        self.mia.voip_pbx_id = pbx_c2
        # Removing C2 from Mia's companies with a C2 PBX is refused too.
        with self.assertRaises(ValidationError):
            self.mia.write({"company_ids": [(3, self.c2.id)]})

    def test_r37_partner_call_count(self):
        """R37 (contacts): the partner count respects R27."""
        self.sam_calls[0].partner_id = self.acme
        self.sam_calls[1].partner_id = self.bruno
        self.otto_calls[0].partner_id = self.acme
        self.assertEqual(self.acme.with_user(self.mia).call_count, 3)
        self.assertEqual(self.acme.with_user(self.sam).call_count, 2)
        self.assertEqual(self.bruno.with_user(self.sam).call_count, 1)
        self.assertEqual(self.ana.with_user(self.sam).call_count, 0)
        action = self.acme.with_user(self.sam).action_view_calls()
        self.assertEqual(
            self.env["voip.call"].with_user(self.sam).search(action["domain"]),
            self.sam_calls[:2],
        )
