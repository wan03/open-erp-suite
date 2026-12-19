# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import HttpCase, tagged

from .common import VoipCrmCommon


@tagged("post_install", "-at_install")
class TestCrmTours(HttpCase, VoipCrmCommon):
    """Tours 28-30 of specs/voip_oca_crm.md, in a real browser, with the fake
    SIP agent in place of SIP.js (no socket is opened)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Tours run P1 in production mode so that the softphone connects.
        cls.p1.mode = "prod"

    def _sam_calls(self):
        return self.env["voip.call"].search([("user_id", "=", self.sam.id)])

    def test_at28_click_to_call_and_wrap_up(self):
        """AT-28 (R5, R10, R17, R18, R19)."""
        self.start_tour(
            # Open the lead through the pipeline window action: "/odoo/crm" is a
            # server action, which Community now confirms in a dialog when it is
            # loaded from a URL.
            f"/odoo/action-crm.crm_lead_action_pipeline/{self.l1.id}",
            "voip_oca_crm_tour_click_to_call",
            login="sam",
        )
        call = self._sam_calls()
        self.assertEqual(len(call), 1)
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", self.l1.id))
        self.assertEqual(call.state, "terminated")
        self.assertEqual(call.outcome, "answered")
        self.assertEqual(call.note, "Envío cotización")
        self.assertEqual(call.dial_string, "18095550101")
        self.assertIn(
            "Outgoing call to +1 809-555-0101 by Sam Seller", call.message_id.body
        )
        self.assertIn("Envío cotización", call.message_id.body)

    def test_at29_incoming_call_and_lead(self):
        """AT-29 (R23, R34)."""
        self.start_tour("/odoo", "voip_oca_crm_tour_incoming_lead", login="sam")
        call = self._sam_calls()
        self.assertEqual(len(call), 1)
        self.assertEqual(call.type_call, "incoming")
        self.assertEqual(call.partner_id, self.ana)
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", self.l2.id))
        self.assertEqual(call.state, "terminated")
        self.assertTrue(call.sip_call_id)

    def test_at30_unknown_caller_new_lead(self):
        """AT-30 (R36)."""
        self.start_tour("/odoo", "voip_oca_crm_tour_unknown_caller", login="sam")
        call = self._sam_calls()
        self.assertEqual(len(call), 1)
        lead = self.env["crm.lead"].search([("name", "=", "Lead desde llamada")])
        self.assertEqual(len(lead), 1)
        self.assertEqual((call.res_model, call.res_id), ("crm.lead", lead.id))
        self.assertEqual(lead.user_id, self.sam)
        self.assertEqual(lead.phone, "+1 849-555-0104")
