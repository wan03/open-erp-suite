# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from .common import VoipCrmCommon


class TestCrmIdentification(VoipCrmCommon):
    def _incoming(self, user, number):
        return self._call(user, {"phone_number": number, "type_call": "incoming"})

    def _lead_ids(self, data):
        return [lead["id"] for lead in data["identification"]["leads"]]

    def test_r33_lead_source(self):
        """R33: the lead source is registered at sequence 20."""
        sources = self.env["voip.call"]._call_identification_sources()
        self.assertEqual(
            [(s["model"], s["sequence"]) for s in sources],
            [("res.partner", 10), ("crm.lead", 20)],
        )

    def test_at03_partner_and_their_lead(self):
        """AT-3 (R9, R10, R11): Ana's number finds Ana and her open lead,
        which becomes the linked record."""
        call, data = self._incoming(self.sam, "18095550100")
        self.assertEqual(call.partner_id, self.ana)
        self.assertEqual(
            [p["id"] for p in data["identification"]["partners"]], [self.ana.id]
        )
        self.assertEqual(self._lead_ids(data), [self.l2.id])
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", self.l2.id))
        self.assertEqual(call.lead_id, self.l2)
        self.assertEqual(call.phone_e164, "+18095550100")
        self.assertEqual(data["linkedRecord"]["name"], "Mesa de reuniones")

    def test_at04_lead_without_partner(self):
        """AT-4 (R9, R11): a lead's own number; lost leads are not listed."""
        call, data = self._incoming(self.sam, "8095550101")
        self.assertFalse(call.partner_id)
        self.assertEqual(self._lead_ids(data), [self.l1.id])
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", self.l1.id))

    def test_at04_won_leads_not_listed(self):
        """R9: only leads still pending are searched."""
        self.l1.action_set_won()
        call, data = self._incoming(self.sam, "8095550101")
        self.assertFalse(self._lead_ids(data))
        self.assertFalse(call.res_model)

    def test_at05_suffix(self):
        """AT-5 (R9): the suffix match gives the same result as AT-3."""
        call, data = self._incoming(self.sam, "018095550100")
        self.assertEqual(call.partner_id, self.ana)
        self.assertEqual(self._lead_ids(data), [self.l2.id])
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", self.l2.id))
        self.c1.call_match_digits = 0
        call, data = self._incoming(self.sam, "018095550100")
        self.assertFalse(call.partner_id)
        self.assertFalse(self._lead_ids(data))
        self.assertFalse(call.res_model)

    def test_at07_unreadable_lead(self):
        """AT-7 (R9, R25): Otto cannot read Sam's lead: nothing is listed or
        named."""
        call, data = self._incoming(self.otto, "8095550101")
        self.assertFalse(self._lead_ids(data))
        self.assertFalse(call.res_model)
        self.assertNotIn("20 sillas", str(data))

    def test_r10_one_lead_once(self):
        """R10: a lead matched by its number and through its partner is
        listed once; with two open leads none is linked."""
        call, data = self._incoming(self.sam, "8095550100")
        self.assertEqual(self._lead_ids(data), [self.l2.id])
        l4 = (
            self.env["crm.lead"]
            .with_company(self.c1)
            .create(
                {
                    "name": "Otra mesa",
                    "partner_id": self.ana.id,
                    "user_id": self.sam.id,
                    "company_id": self.c1.id,
                }
            )
        )
        call, data = self._incoming(self.sam, "8095550100")
        self.assertEqual(set(self._lead_ids(data)), {self.l2.id, l4.id})
        self.assertEqual((call.res_model, call.res_id), ("res.partner", self.ana.id))
        self.assertEqual(call.partner_id, self.ana)

    def test_r34_lead_details(self):
        """R34: each listed lead comes with name, stage, salesperson and
        expected revenue."""
        self.l1.expected_revenue = 1500
        _call, data = self._incoming(self.sam, "8095550101")
        lead = data["identification"]["leads"][0]
        self.assertEqual(lead["name"], "20 sillas de oficina")
        self.assertEqual(lead["stage"], self.stage_new.name)
        self.assertEqual(lead["user"], "Sam Seller")
        self.assertIn("1,500", lead["expected_revenue"])

    def test_r11_pick_partner_links_lead(self):
        """R23, R11: picking a partner with one open lead links the lead."""
        self.bruno.parent_id = False
        lead = (
            self.env["crm.lead"]
            .with_company(self.c1)
            .create(
                {
                    "name": "Sillas Bruno",
                    "partner_id": self.bruno.id,
                    "user_id": self.sam.id,
                    "company_id": self.c1.id,
                }
            )
        )
        call, data = self._incoming(self.sam, "8295550102")
        self.assertFalse(call.partner_id)
        call.with_user(self.sam).set_linked_record("res.partner", self.bruno.id)
        self.assertEqual(call.partner_id, self.bruno)
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", lead.id))

    def test_r9_lead_without_country(self):
        """R9 (issue #112): a website-style lead with no country and a local
        number, stored while a company without a country was the current one,
        has no `phone_sanitized`; an incoming call from that number still finds
        it, exactly and by suffix."""
        nowhere = self.env["res.company"].create({"name": "Compañía Sin País"})
        env = self.env(
            context=dict(self.env.context, allowed_company_ids=[nowhere.id, self.c1.id])
        )
        lead = env["crm.lead"].create(
            {
                "name": "Formulario web: sillas",
                "contact_name": "Eva Sin País",
                "phone": "809-555-0171",
                "user_id": self.sam.id,
                "team_id": self.team.id,
                "stage_id": self.stage_new.id,
                "company_id": self.c1.id,
            }
        )
        env.flush_all()
        self.assertFalse(lead.country_id)
        self.assertFalse(lead.phone_sanitized)
        for number in ("809-555-0171", "018095550171"):
            call, data = self._incoming(self.sam, number)
            self.assertEqual(self._lead_ids(data), [lead.id], number)
            self.assertEqual((call.res_model, call.res_id), ("crm.lead", lead.id))
            self.assertEqual(call.lead_id, lead)
