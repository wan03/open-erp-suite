# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from .common import VoipCallLogCommon


class TestIdentification(VoipCallLogCommon):
    def _incoming(self, user, number, **extra):
        return self._call(
            user, dict(phone_number=number, type_call="incoming", **extra)
        )

    def test_at05_suffix_match(self):
        """AT-5 (R9): a number with no normalised form is matched on its last
        N digits, N being the company's "digits to match"."""
        call, data = self._incoming(self.sam, "018095550100")
        self.assertEqual(call.partner_id, self.ana)
        self.assertEqual(data["identification"]["best_partner_id"], self.ana.id)
        self.assertEqual(
            [p["id"] for p in data["identification"]["partners"]], [self.ana.id]
        )
        self.c1.call_match_digits = 0
        call, data = self._incoming(self.sam, "018095550100")
        self.assertFalse(call.partner_id)
        self.assertFalse(data["identification"]["partners"])
        self.c1.call_match_digits = 8
        call, data = self._incoming(self.sam, "5550100")
        self.assertFalse(call.partner_id)
        self.assertFalse(data["identification"]["partners"])

    def test_at05_exact_before_suffix(self):
        """R9: the suffix step runs only when the exact step finds nothing."""
        # Same last 8 digits as Ana, another area code: the exact match on
        # Ana's number must not bring this partner.
        self.env["res.partner"].with_company(self.c1).create(
            {
                "name": "Otra Ana",
                "phone": "829-555-0100",
                "company_id": self.c1.id,
                "country_id": self.country_do.id,
            }
        )
        call, data = self._incoming(self.sam, "8095550100")
        self.assertEqual(
            [p["id"] for p in data["identification"]["partners"]], [self.ana.id]
        )

    def test_at06_best_partner(self):
        """AT-6 (R10, R11): a company and its contact share one commercial
        partner, which is the best partner; without the parent link the call
        is ambiguous and lists both, newest first."""
        call, data = self._incoming(self.sam, "8295550102")
        self.assertEqual(
            {p["id"] for p in data["identification"]["partners"]},
            {self.acme.id, self.bruno.id},
        )
        self.assertEqual(data["identification"]["best_partner_id"], self.acme.id)
        self.assertEqual(call.partner_id, self.acme)
        self.assertEqual((call.res_model, call.res_id), ("res.partner", self.acme.id))
        self.assertEqual(call.record_name, "Acme Muebles SRL")
        self.assertFalse(call.candidate_partner_ids)

        self.bruno.parent_id = False
        call, data = self._incoming(self.sam, "8295550102")
        self.assertFalse(data["identification"]["best_partner_id"])
        self.assertFalse(call.partner_id)
        self.assertFalse(call.res_model)
        self.assertEqual(
            [p["id"] for p in data["identification"]["partners"]],
            [self.bruno.id, self.acme.id],
        )
        self.assertEqual(call.candidate_partner_ids, self.bruno | self.acme)

    def test_at06_pick_candidate(self):
        """R23, R11: picking one of the candidates makes it the partner and
        the linked record, and clears the candidates."""
        self.bruno.parent_id = False
        call, data = self._incoming(self.sam, "8295550102")
        data = call.with_user(self.sam).set_linked_record("res.partner", self.bruno.id)
        self.assertEqual(call.partner_id, self.bruno)
        self.assertEqual((call.res_model, call.res_id), ("res.partner", self.bruno.id))
        self.assertFalse(call.candidate_partner_ids)
        self.assertEqual(data["linkedRecord"]["name"], "Bruno Díaz")

    def test_at08_companies(self):
        """AT-8 (R9, R28): identification only finds records of the user's
        allowed companies."""
        call, data = self._incoming(self.sam, "+34 600 00 01 02")
        self.assertFalse(data["identification"]["partners"])
        self.assertFalse(call.partner_id)
        call, data = self._call(
            self.mia,
            {"phone_number": "+34 600 00 01 02", "type_call": "incoming"},
            companies=self.c1,
        )
        self.assertFalse(data["identification"]["partners"])
        call, data = self._call(
            self.mia,
            {"phone_number": "+34 600 00 01 02", "type_call": "incoming"},
            companies=self.c1 | self.c2,
        )
        self.assertEqual(
            [p["id"] for p in data["identification"]["partners"]], [self.diego.id]
        )
        self.assertEqual(call.partner_id, self.diego)

    def test_r25_unreadable_partner_never_named(self):
        """R9, R25: a partner the user cannot read is neither found nor
        named."""
        private = self.env["res.partner"].create(
            {"name": "Persona Privada", "phone": "+1 849-555-0109"}
        )
        self.env["ir.rule"].create(
            {
                "name": "Test: hide one partner from Sam",
                "model_id": self.env["ir.model"]._get_id("res.partner"),
                "domain_force": f"[('id', '!=', {private.id})]",
                "groups": [(4, self.env.ref("base.group_user").id)],
            }
        )
        call, data = self._incoming(self.sam, "18495550109")
        self.assertFalse(call.partner_id)
        self.assertNotIn("Persona Privada", str(data))

    def test_at22_one_call_per_sip_call_id(self):
        """AT-22 (R26): the same SIP Call-ID gives the same call; another
        Call-ID gives a new one."""
        values = {
            "type_call": "incoming",
            "phone_number": "18095550100",
            "sip_call_id": "a84b4c76e66710@pbx.example.test",
        }
        first, _data = self._call(self.sam, values)
        second, _data = self._call(self.sam, values)
        self.assertEqual(first, second)
        third, _data = self._call(
            self.sam, dict(values, sip_call_id="other-call@pbx.example.test")
        )
        self.assertNotEqual(third, first)
        # Another user receiving the same dialog gets a call of their own.
        other, _data = self._call(self.otto, values)
        self.assertNotEqual(other, first)
        self.assertEqual(other.user_id, self.otto)

    def test_r09_registry(self):
        """R9: the sources registry lists contacts at sequence 10, and other
        modules can add sources."""
        sources = self.env["voip.call"]._call_identification_sources()
        contacts = [s for s in sources if s["model"] == "res.partner"]
        self.assertEqual(len(contacts), 1)
        self.assertEqual(contacts[0]["sequence"], 10)
