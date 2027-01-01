# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Sections D, F and G of specs/payment_charge_request.md: R49, R52, R53 and R70,
which no numbered acceptance test covers on its own."""

from unittest.mock import patch

from lxml import etree

from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.payment_charge_request.models.payment_charge_request import (
    PaymentChargeRequest,
)

from .common import ChargeCommon

LOGGER = "odoo.addons.payment_charge_request.models.payment_charge_request"


@tagged("post_install", "-at_install")
class TestTracking(ChargeCommon):
    def test_49_failure_after_payment(self):
        """R49: an error after Community's post-processing never undoes the
        payment; it is logged and becomes a task for the accounting contact."""
        self.set_settings(charge_accounting_user_id=self.carlos.id)
        charge = self.create_charge()

        def broken(charge, tx):
            raise ValueError("Disco lleno")

        with (
            patch.object(PaymentChargeRequest, "_after_payment_done", broken),
            self.assertLogs(LOGGER, "ERROR") as logs,
        ):
            tx = self.pay(charge)
        self.assertIn(f"Charge {charge.name}: processing of", logs.output[0])
        self.assertEqual(tx.state, "done")
        self.assertTrue(tx.payment_id)
        self.assertEqual(charge.amount_collected, 5900.0)
        self.assertEqual(charge.state, "paid")
        self.assertIn(
            f"Falló el procesamiento del pago {tx.reference} del cobro "
            f"{charge.name}: Disco lleno",
            self.activity_summaries(charge, self.carlos),
        )

    def test_52_dates(self):
        """R52: first payment, paid in full, cancelled with user and reason."""
        charge = self.create_charge(
            amount=3000.0, allow_partial=True, min_partial_amount=1000.0
        )
        self.move_to("2027-01-05 10:00:00")
        self.pay(charge, amount=1000.0)
        self.assertEqual(charge.first_payment_date, self.utc("2027-01-05 10:00:00"))
        self.assertFalse(charge.paid_date)
        self.move_to("2027-01-06 11:00:00")
        self.pay(charge, amount=2000.0)
        self.assertEqual(charge.first_payment_date, self.utc("2027-01-05 10:00:00"))
        self.assertEqual(charge.paid_date, self.utc("2027-01-06 11:00:00"))
        other = self.create_charge(amount=100.0)
        other.with_user(self.rosa).action_cancel("Cliente desistió")
        self.assertEqual(other.cancel_date, self.utc("2027-01-06 11:00:00"))
        self.assertEqual(other.cancel_user_id, self.rosa)
        self.assertEqual(other.cancel_reason, "Cliente desistió")

    def test_53_lists(self):
        """R53: the filters, group-bys and the menu under Invoicing ›
        Customers."""
        self.set_policy("manual")
        issued = self.create_charge(amount=100.0)
        paid = self.create_charge(amount=200.0)
        self.pay(paid)
        pending = self.create_charge(amount=300.0)
        self.pay(pending, self.p_transfer, state="pending")
        expired = self.create_charge(amount=400.0, expiry_date="2027-01-05 10:00:00")
        overpaid = self.create_charge(amount=500.0)
        first = self.start_payment(overpaid, self.p_tarjeta)
        second = self.start_payment(overpaid, self.p_transfer)
        self.set_tx_state(first, "done")
        self.set_tx_state(second, "done")
        mine = self.create_charge(amount=600.0, user=self.luis)
        self.move_to("2027-01-05 11:00:00")
        self.env["payment.charge.request"]._cron_expire_and_remind()
        all_charges = issued + paid + pending + expired + overpaid + mine

        views = self.env["payment.charge.request"].get_views([(False, "search")])
        arch = views["views"]["search"]["arch"]
        filters = {
            node.get("name"): node for node in etree.fromstring(arch).iter("filter")
        }

        def search(name, user=None):
            domain = safe_eval(
                filters[name].get("domain"), {"uid": (user or self.env.user).id}
            )
            charges = self.env["payment.charge.request"]
            return charges.search(domain + [("id", "in", all_charges.ids)])

        self.assertEqual(search("my_charges", self.luis), mine)
        self.assertEqual(search("open"), issued + pending + mine)
        self.assertEqual(search("paid"), paid + overpaid)
        self.assertEqual(search("expired"), expired)
        self.assertEqual(search("in_progress"), pending)
        self.assertEqual(search("uninvoiced"), paid + overpaid)
        self.assertEqual(search("overpaid"), overpaid)
        group_bys = {
            safe_eval(node.get("context"))["group_by"]
            for node in filters.values()
            if node.get("context")
        }
        self.assertEqual(
            group_bys, {"state", "user_id", "partner_id", "create_date:month"}
        )
        menu = self.env.ref(
            "payment_charge_request.menu_payment_charge_request_invoicing"
        )
        customers = self.env.ref("account.menu_finance_receivables")
        self.assertEqual(menu.parent_id, customers)
        self.assertEqual(menu.with_context(lang="es_DO").name, "Cobros")

    def test_70_followers(self):
        """R70: the salesperson follows the charge, a new salesperson too; the
        customer never does."""
        charge = self.create_charge()
        self.assertIn(self.rosa.partner_id, charge.message_partner_ids)
        charge.with_user(self.rosa).user_id = self.luis
        self.assertIn(self.luis.partner_id, charge.message_partner_ids)
        charge.with_user(self.rosa).action_link_copied()
        self.pay(charge)
        self.assertNotIn(self.juan, charge.message_partner_ids)

    def test_unsaved_records_have_no_charges(self):
        """Invoices and contacts that are not saved yet have no charges, and
        opening their form does not search with an unsaved record."""
        charge = self.create_charge()
        with self.assertNoLogs("odoo.domains", "WARNING"):
            self.assertEqual(self.env["account.move"].new().charge_request_count, 0)
            self.assertEqual(self.env["res.partner"].new().charge_request_count, 0)
            # A saved contact open in a form keeps its count
            partner = charge.partner_id
            self.assertGreaterEqual(partner.charge_request_count, 1)
            self.assertEqual(
                self.env["res.partner"].new(origin=partner).charge_request_count,
                partner.charge_request_count,
            )
