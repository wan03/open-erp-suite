# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Browser tours of specs/payment_charge_request.md where a customer pays
(step 5, acceptance tests 70-73), with Community's demo provider
(`payment_demo`) and wire transfer (`payment_custom`). No test reaches the
network: the demo provider simulates the payment in the database, and a wire
transfer only waits.

The browser runs at today's date, so time is not frozen here.
"""

from odoo import Command
from odoo.tests import tagged

from odoo.addons.payment_charge_request_crm.tests.common import CrmChargeCommon

# Fictional transfer instructions of company A.
TRANSFER_TEXT = "Transfiera a Banco Coral, cuenta 000-0000000-0"


class PayTourCommon(CrmChargeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.demo = cls._copy_provider(
            "payment.payment_provider_demo",
            "payment_demo.payment_method_demo",
            state="test",
        )
        cls.transfer = cls._copy_provider(
            "payment.payment_provider_transfer",
            "payment_custom.payment_method_wire_transfer",
            state="enabled",
            pending_msg=f"<p>{TRANSFER_TEXT}, con la referencia del pago.</p>",
        )
        outstanding = cls.inbound_payment_method_line.payment_account_id
        lines = cls.env["account.payment.method.line"].search(
            [("payment_provider_id", "in", (cls.demo + cls.transfer).ids)]
        )
        lines.payment_account_id = outstanding

    @classmethod
    def _copy_provider(cls, xmlid, method_xmlid, **values):
        """Community's provider, copied into company A with the bank journal
        (`account_payment_base_oca`, when installed, wants one)."""
        method = cls.env.ref(method_xmlid).sudo()
        provider = (
            cls.env.ref(xmlid)
            .sudo()
            .with_company(cls.company)
            .copy(
                {
                    "company_id": cls.company.id,
                    "payment_method_ids": [Command.set(method.ids)],
                }
            )
        )
        provider.write(
            {
                "is_published": True,
                "allow_tokenization": False,
                "capture_manually": False,
                "available_currency_ids": [Command.clear()],
                "available_country_ids": [Command.clear()],
                **values,
            }
        )
        provider.journal_id = cls.bank_journal
        # Community enables a method only once a provider of it is enabled.
        method.active = True
        return provider

    def setUp(self):
        super().setUp()
        # A browser needs time to pass.
        self._stop_freezer()
        self.set_policy("manual")

    def _charge_from_contact_tour(self):
        """Test 70, backend part: Rosa makes the charge from Juan Pérez."""
        self.start_tour(
            f"/odoo/action-base.action_partner_form/{self.juan.id}",
            "payment_charge_request_demo_create_tour",
            login=self.rosa.login,
        )
        charge = self.env["payment.charge.request"].search([])
        self.assertEqual(len(charge), 1)
        self.assertEqual(charge.amount, 5900.0)
        self.assertEqual(charge.state, "sent")
        return charge

    def _pay_tour(self, charge, tour="payment_charge_request_demo_pay_tour"):
        """Test 70, customer part: the link opened signed out."""
        self.start_tour(f"/cobro/{charge.sudo().access_key}", tour, login=None)
        charge.invalidate_recordset()


@tagged("post_install", "-at_install")
class TestPayToursDesktop(PayTourCommon):
    def test_70_contact_charge_paid_with_demo(self):
        """R1, R9, R20, R42, R45 (test 70): Rosa charges Juan Pérez from his
        contact and copies the link; the customer opens it signed out and
        pays with Demo; the charge is paid."""
        charge = self._charge_from_contact_tour()
        self._pay_tour(charge)
        self.assertEqual(charge.state, "paid")
        tx = charge.transaction_ids
        self.assertEqual(len(tx), 1)
        self.assertEqual(tx.provider_id, self.demo)
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.partner_id, self.juan)
        self.assertTrue(tx.payment_id)
        # R47: the signed-out browser's openings were counted (one before
        # paying; the one after paying may land after the tour ends).
        self.assertTrue(charge.first_open_date)
        self.assertGreaterEqual(charge.open_count, 1)

    def test_72_wire_transfer(self):
        """R44 (test 72): paid by wire transfer, the customer sees the
        transfer instructions, then the page says the payment is being
        confirmed."""
        charge = self.create_charge()
        self._pay_tour(charge, "payment_charge_request_demo_transfer_tour")
        tx = charge.transaction_ids
        self.assertEqual(tx.provider_id, self.transfer)
        self.assertEqual(tx.state, "pending")
        self.assertTrue(charge.is_in_progress)
        self.assertEqual(charge.amount_payable, 0.0)
        self.assertIn(charge.state, ("opened", "sent"))

    def test_73_opportunity_charge_paid(self):
        """R1.4, R90 (test 73): a charge from an opportunity, paid with
        Demo; the opportunity's smart button shows 1 and the amount."""
        lead = self.create_lead(partner=self.juan)
        self.start_tour(
            f"/odoo/action-crm.crm_lead_action_pipeline/{lead.id}",
            "payment_charge_request_demo_opportunity_tour",
            login=self.rosa.login,
        )
        charge = self.env["payment.charge.request"].search([("lead_id", "=", lead.id)])
        self.assertEqual(len(charge), 1)
        self._pay_tour(charge)
        self.assertEqual(charge.state, "paid")
        self.assertEqual(lead.charge_amount_collected, 5900.0)
        self.start_tour(
            f"/odoo/action-crm.crm_lead_action_pipeline/{lead.id}",
            "payment_charge_request_demo_opportunity_button_tour",
            login=self.rosa.login,
        )


@tagged("post_install", "-at_install")
class TestPayToursPhone(PayTourCommon):
    browser_size = "375x667"
    touch_enabled = True

    def test_71_contact_charge_paid_on_phone(self):
        """R2, R42, Screens (test 71): the journey of test 70 at 375 x 667;
        the page is never wider than the screen."""
        charge = self._charge_from_contact_tour()
        self._pay_tour(charge)
        self.assertEqual(charge.state, "paid")
