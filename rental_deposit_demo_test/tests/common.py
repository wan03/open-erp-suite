# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data of acceptance test 23 of specs/rental_deposit_late_fee.md: the
data of rental_deposit's tests (company C1, products GEN and AND, customer P1,
the deposit account 21059000, its "Banco" journal) with Community's demo
provider (`payment_demo`) for C1, paid into "Banco".

All names and emails are fictional. No test reaches the network: the demo
provider answers at once and has no gateway.
"""

from urllib.parse import urlsplit

from lxml import etree

from odoo import Command
from odoo.tests import HttpCase

from odoo.addons.rental_deposit.tests.common import RentalDepositCommon


class RentalDepositDemoCommon(RentalDepositCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.demo_method = cls.env.ref("payment_demo.payment_method_demo")
        cls.provider = (
            cls.env.ref("payment.payment_provider_demo")
            .sudo()
            .copy({"company_id": cls.company.id})
        )
        cls.provider.write(
            {
                "name": "Demo C1",
                "state": "test",
                "is_published": True,
                "allow_tokenization": False,
                "capture_manually": False,
                "available_currency_ids": [Command.clear()],
                "payment_method_ids": [Command.set(cls.demo_method.ids)],
            }
        )
        cls.provider.journal_id = cls.bank

    # ------------------------------------------------------------------
    # Pay as the customer does
    # ------------------------------------------------------------------

    def _payment_page(self, url):
        """Open the payment page of ``url`` (the deposit's link) and return
        the data of its payment form and the demo provider's option."""
        parts = urlsplit(url)
        response = self.url_open(f"{parts.path}?{parts.query}")
        self.assertEqual(response.status_code, 200)
        tree = etree.fromstring(response.content, etree.HTMLParser())
        forms = tree.xpath("//form[@id='o_payment_form']")
        self.assertEqual(len(forms), 1)
        values = {
            key[5:].replace("-", "_"): value
            for key, value in forms[0].items()
            if key.startswith("data-")
        }
        values["provider_ids"] = {
            int(option.get("data-provider-id"))
            for option in tree.xpath("//input[@name='o_payment_radio']")
            if option.get("data-provider-id")
        }
        return values, response

    def _pay_online(self, deposit, amount, state="done", access_token=None):
        """The payment form's call to the deposit's transaction route, as
        the public user who opened the link, then the demo provider's
        answer and Community's post-processing."""
        result = self.make_jsonrpc_request(
            f"/rental/deposit/transaction/{deposit.id}",
            {
                "provider_id": self.provider.id,
                "payment_method_id": self.demo_method.id,
                "token_id": None,
                "amount": amount,
                "flow": "direct",
                "tokenization_requested": False,
                "landing_route": deposit.order_id.get_portal_url(),
                "is_validation": False,
                "access_token": access_token or deposit.access_token,
            },
        )
        tx = (
            self.env["payment.transaction"]
            .sudo()
            .search([("reference", "=", result["reference"])])
        )
        self.assertEqual(len(tx), 1)
        tx._process("demo", {"reference": tx.reference, "simulated_state": state})
        if tx.state == "done":
            tx._post_process()
        deposit.invalidate_recordset()
        return tx
