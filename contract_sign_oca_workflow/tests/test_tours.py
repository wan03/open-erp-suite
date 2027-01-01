# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journey of contracts (I7, test 69, back end): the responsible sends
the contract from its form."""

from odoo.tests import freeze_time, tagged

from odoo.addons.sign_oca_workflow.tests.common import SEND_AT

from .common import ContractSignCommon


@tagged("post_install", "-at_install")
# The clock ticks: the browser's shutdown waits on real time.
@freeze_time(SEND_AT, tick=True)
class TestContractJourneys(ContractSignCommon):
    browser_size = "1366x768"

    def test_69_send_from_the_contract(self):
        """R116, R129, R132 (test 69, back end): U1 opens K1, presses «Enviar a
        firmar», finds the customer and the company proposed, sends, and finds
        the request on the contract's smart button."""
        k1 = self.make_k1()
        with self.mock_mail_gateway():
            self.start_tour(
                f"/odoo/action-contract.action_customer_contract/{k1.id}",
                "contract_sign_oca_workflow_send",
                login=self.u1.login,
                timeout=180,
            )
        request = self.env["sign.oca.request"].search(
            [("record_ref", "=", f"contract.contract,{k1.id}")]
        )
        self.assertEqual(len(request), 1)
        self.assertEqual(request.state, "0_sent")
        self.assertEqual(request.name, "Contrato Mantenimiento anual")
        self.assertEqual(self.signer(request, self.p1).workflow_state, "invited")
        self.assertEqual(
            self.signer(request, self.u1.partner_id).workflow_state, "waiting"
        )
