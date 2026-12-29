# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 40 and 41 of specs/contract_recurring_revenue.md (R21, R37)."""

from odoo import http
from odoo.tests import HttpCase, new_test_user, tagged

from .common import ContractChargeCommon


@tagged("post_install", "-at_install")
class TestChargePortal(ContractChargeCommon, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.portal_alfa = new_test_user(
            cls.env,
            login="alfa.portal",
            password="alfa.portal",
            groups="base.group_portal",
            partner_id=cls.alfa.id,
        )
        cls.portal_beta = new_test_user(
            cls.env,
            login="beta.portal",
            password="beta.portal",
            groups="base.group_portal",
            partner_id=cls.beta.id,
        )
        cls.ca.message_subscribe(partner_ids=cls.alfa.ids)
        cls.t_pedro = cls._token(cls.pedro, "7777", "done")
        cls.t_beta = cls._token(cls.beta, "1111", "done")

    def _save(self, token_id):
        return self.url_open(
            f"/my/contracts/{self.ca.id}/payment_method",
            data={
                "token_id": str(token_id),
                "csrf_token": http.Request.csrf_token(self),
            },
        )

    def test_40_portal_payment_method(self):
        """Test 40 (R37): the section, the choice, saving, a crafted request and
        another customer's access."""
        self.authenticate("alfa.portal", "alfa.portal")
        page = self.url_open(f"/my/contracts/{self.ca.id}")
        self.assertEqual(page.status_code, 200)
        html = page.text
        self.assertIn('id="contract_payment_method"', html)
        self.assertIn("4242", html)
        self.assertIn(f'value="{self.t_ok.id}"', html)
        self.assertIn(f'value="{self.t_pedro.id}"', html)
        self.assertNotIn(f'value="{self.t_beta.id}"', html)
        self.assertIn("/my/payment_method", html)

        response = self._save(self.t_pedro.id)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.ca.payment_token_id, self.t_pedro)
        self.assertIn("changed the payment method", self.messages())

        response = self._save(self.t_beta.id)
        self.assertEqual(response.status_code, 400)
        self.ca.invalidate_recordset()
        self.assertEqual(self.ca.payment_token_id, self.t_pedro)

        self.authenticate("beta.portal", "beta.portal")
        page = self.url_open(f"/my/contracts/{self.ca.id}", allow_redirects=False)
        self.assertIn(page.status_code, (302, 303))
        response = self._save(self.t_beta.id)
        self.ca.invalidate_recordset()
        self.assertEqual(self.ca.payment_token_id, self.t_pedro)

    def test_40b_section_only_with_automatic_charging(self):
        """R37: the section is shown only when Charge automatically is on."""
        self.ca.charge_automatically = False
        self.authenticate("alfa.portal", "alfa.portal")
        page = self.url_open(f"/my/contracts/{self.ca.id}")
        self.assertNotIn('id="contract_payment_method"', page.text)

    def test_41_delete_dialog_lists_contract(self):
        """Test 41 (R21): the data of the delete dialog at /my/payment_method
        names CA with a link to its portal page."""
        self.authenticate("alfa.portal", "alfa.portal")
        result = self.make_jsonrpc_request(
            "/web/dataset/call_kw/payment.token/get_linked_records_info",
            {
                "model": "payment.token",
                "method": "get_linked_records_info",
                "args": [[self.t_ok.id]],
                "kwargs": {},
            },
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["name"], "CA")
        self.assertEqual(result[0]["url"], f"/my/contracts/{self.ca.id}")
