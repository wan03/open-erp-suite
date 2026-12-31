# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Section L of specs/payment_charge_request.md: acceptance test 90, and the
multi-company rules of R100c."""

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .common import ChargeCommon


@tagged("post_install", "-at_install")
class TestRights(ChargeCommon):
    def test_90_own_charges(self):
        """R100a, R100b (test 90)."""
        r1 = self.create_charge(user=self.rosa)
        l1 = self.create_charge(user=self.luis, amount=200.0)
        charges = self.env["payment.charge.request"]
        self.assertEqual(charges.with_user(self.luis).search([]), l1)
        with self.assertRaises(AccessError):
            r1.with_user(self.luis).read(["name"])
        self.assertEqual(charges.with_user(self.marta).search([]), r1 + l1)
        self.assertEqual(charges.with_user(self.carlos).search([]), r1 + l1)
        with self.assertRaises(AccessError):
            r1.with_user(self.luis).action_cancel("No")
        r1.with_user(self.rosa).action_cancel("No")
        self.assertEqual(r1.state, "cancelled")
        for method in (
            "action_refund",
            "action_external_refund",
            "action_create_invoice",
        ):
            with self.subTest(method=method), self.assertRaises(AccessError):
                getattr(r1.with_user(self.rosa), method)()
        for user in (self.rosa, self.marta, self.carlos, self.ana):
            with self.subTest(user=user.name), self.assertRaises(UserError):
                l1.with_user(user).unlink()
        # Rosa sees refund lines of her own charges only, and cannot make one.
        self.assertFalse(
            self.env["payment.charge.refund"].with_user(self.rosa).has_access("create")
        )

    def test_91_companies(self):
        """R100c: charges of other companies are invisible, and nobody
        creates one in a company they are not allowed in."""
        b_charge = self.env["payment.charge.request"].create(
            {
                "company_id": self.company_b.id,
                "partner_id": self.client_inc.id,
                "description": "Export",
                "amount": 1000.0,
                "currency_id": self.usd.id,
            }
        )
        self.assertFalse(
            self.env["payment.charge.request"].with_user(self.rosa).search(
                [("id", "=", b_charge.id)]
            )
        )
        wizard = self.wizard(self.juan)
        wizard.write(
            {"company_id": self.company_b.id, "amount": 10.0, "description": "X"}
        )
        self.set_policy("manual")
        with self.assertRaises(AccessError):
            wizard.action_preview()
        # A company A charge never offers company B's provider.
        charge = self.create_charge()
        self.assertNotIn(self.p_b, charge.sudo()._get_offered_providers())

    def test_92_sequence_and_page_of_company_b(self):
        """R100c, R42: company B's charge has its own sequence, branding and
        providers."""
        b_charge = (
            self.env["payment.charge.request"]
            .with_company(self.company_b)
            .create(
                {
                    "company_id": self.company_b.id,
                    "partner_id": self.client_inc.id,
                    "description": "Export",
                    "amount": 1000.0,
                    "currency_id": self.usd.id,
                }
            )
        )
        self.assertEqual(b_charge.name, "COB/2027/00001")
        html = self.page(b_charge.access_key).text
        self.assertIn("Coral Export LLC", html)
        self.assertIn(f'data-provider-id="{self.p_b.id}"', html)
        self.assertNotIn(f'data-provider-id="{self.p_tarjeta.id}"', html)
