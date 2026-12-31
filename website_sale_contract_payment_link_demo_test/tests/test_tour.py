# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields
from odoo.tests import HttpCase, tagged

from .common import NO_TOKEN_MESSAGE, ShopContractLinkDemoCommon


@tagged("post_install", "-at_install")
class TestLinkShopTour(ShopContractLinkDemoCommon, HttpCase):
    def setUp(self):
        super().setUp()
        self._use_website()
        self.transfer = self._wire_transfer_provider()
        # The demo provider stays published, so that the tour shows that the
        # customer is not asked to save a payment method even where one could
        # be saved. The shared data's saved card T-ok is put away: a saved
        # card folds the other payment methods away on the payment step.
        self.t_ok.action_archive()

    def test_105_tour(self):
        """R132, R134, R135 (acceptance test 105): as the customer's portal
        user, buy CT1's product and pay by wire transfer without being asked to
        save a payment method. The browser runs at today's date."""
        self.start_tour(
            self.plan_enlace.product_tmpl_id.website_url,
            "website_sale_contract_payment_link_tour",
            login="alfa.portal",
        )
        order = self.env["sale.order"].search(
            [("website_id", "=", self.website.id), ("partner_id", "=", self.alfa.id)]
        )
        self.assertEqual(len(order), 1)
        tx = order.transaction_ids
        self.assertEqual(tx.provider_id, self.transfer)
        self.assertEqual(tx.state, "pending")
        self.assertFalse(tx.tokenize)
        self.assertFalse(self.contracts(order))
        # The business confirms the transfer.
        tx._set_done()
        tx._post_process()
        contract = self.contracts(order)
        self.assertEqual(len(contract), 1)
        self.assertTrue(contract.charge_by_link)
        self.assertFalse(contract.payment_token_id)
        self.assertNotIn(NO_TOKEN_MESSAGE, self.messages(contract))
        invoice = self.contract_invoice(contract)
        today = fields.Date.context_today(self.env["sale.order"])
        self.assertEqual(invoice.invoice_date, today)
        self.assertAlmostEqual(invoice.amount_residual, 0.0)
