# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of quotations (I6): the salesperson sends from the order form
(test 63), and the customer signs the generated signature page, which confirms
the order (test 66)."""

from odoo.tests import freeze_time, tagged

from odoo.addons.sign_oca_workflow.tests.common import SEND_AT
from odoo.addons.sign_oca_workflow.tests.test_tours import journey

from .common import SaleSignCommon


@tagged("post_install", "-at_install")
# The clock ticks: the browser's shutdown waits on real time.
@freeze_time(SEND_AT, tick=True)
class TestSaleJourneys(SaleSignCommon):
    browser_size = "1366x768"

    def test_63_send_from_the_quotation(self):
        """R116, R122, R125, R128 (test 63, back end): U3 sends SO1 from its form;
        the request waits for P1 and the quotation is sent."""
        so1 = self.make_so1()
        with self.mock_mail_gateway():
            self.start_tour(
                f"/odoo/action-sale.action_quotations_with_onboarding/{so1.id}",
                "sale_sign_oca_workflow_send",
                login=self.u3.login,
                timeout=180,
            )
        request = self.env["sign.oca.request"].search(
            [("record_ref", "=", f"sale.order,{so1.id}")]
        )
        self.assertEqual(len(request), 1)
        self.assertEqual(request.state, "0_sent")
        self.assertEqual(request.name, f"Presupuesto {so1.name}")
        self.assertEqual(self.signer(request, self.p1).workflow_state, "invited")
        so1.invalidate_recordset()
        self.assertEqual(so1.state, "sent")

    def test_66_customer_signs_the_quotation(self):
        """R117, R126, R127 (test 66, signer's page): P1 accepts, verifies the
        code, draws a signature on the generated signature page and signs; the
        quotation is signed and confirmed."""
        so1 = self.make_so1()
        request = self.send_order(so1)
        p1 = self.signer(request, self.p1)
        steps = [
            {
                "selector": ".o_sign_workflow_identity",
                "contains": "Esta solicitud es para Cliente Ficticio SRL",
            },
            {"selector": "#o_sign_workflow_consent_check", "click": True},
            {"selector": ".o_sign_workflow_accept", "click": True},
            {"selector": ".o_sign_workflow_send_code", "click": True},
            {"selector": ".o_sign_workflow_message", "contains": "Le enviamos"},
            {"selector": "#o_sign_workflow_code_input", "type": "482913"},
            {"selector": ".o_sign_workflow_verify", "click": True},
            {"selector": ".o_sign_workflow_message", "contains": "verificado"},
            {
                "selector": ".o_sign_oca_field:not(:has(input)) > div",
                "frame": True,
                "click": True,
            },
            {"selector": ".modal .modal-footer .btn-primary", "click": True},
            {"selector": "#sign_oca_button", "unload": True},
        ]
        with self.patch_codes(), self.mock_mail_gateway():
            self.browser_js(self.page_url(p1), journey(steps), timeout=180)
        request.invalidate_recordset()
        so1.invalidate_recordset()
        self.assertEqual(request.state, "2_signed")
        self.assertEqual(so1.signed_by, "Cliente Ficticio SRL")
        self.assertTrue(so1.signature)
        self.assertEqual(so1.state, "sale")
