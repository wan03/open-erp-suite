# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of the screens of l10n_do_ecf_rental
(standards/testing.md).

The browser's clock is not frozen: the deposit is dated 45 days before
today."""

from datetime import timedelta

from odoo import Command, fields
from odoo.tests import HttpCase, tagged

from .common import EcfRentalCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestTours(HttpCase, EcfRentalCommon):
    def _day(self, days, hour="10:00"):
        today = fields.Date.context_today(self.env.user)
        return f"{today + timedelta(days=days)} {hour}"

    def test_tour_settle_after_30_days(self):
        """R124, T28 (e): a manager settles a deposit whose invoice is 45
        days old: the wizard warns that the credit note does not return the
        ITBIS, and the company bears the difference."""
        self._choose_legal_settings(self.company, deposit="fiscal_document")
        self.company._rental_deposit_setup()
        self.company.rental_deposit_product_id.taxes_id = [Command.set(self.tax_18.ids)]
        start = fields.Date.context_today(self.env.user) - timedelta(days=43)
        order = self._confirm(
            self._quotation(
                partner=self.constructora,
                start=str(start),
                end=str(start + timedelta(days=2)),
                at=self._day(-45),
            ),
            at=self._day(-45),
        )
        deposit = order.rental_deposit_id
        self._register(deposit, journal=self.bank, at=self._day(-44))
        self._deliver(order, self._day(-43, "09:00"))
        self._return_all(order, at=self._day(-41, "17:00"))
        self.start_tour(
            f"/odoo/rental_deposits/{deposit.id}",
            "l10n_do_ecf_rental_settle_tour",
            login="u_mgr",
        )
        self.assertEqual(deposit.state, "settled")
        credit_note = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "settlement"
        )
        self.assertEqual(credit_note.amount_total, 8474.58)
        self.assertEqual(deposit.amount_difference, 1525.42)
        self.assertEqual(deposit.amount_refunded, 10000.0)

    def test_tour_legal_settings(self):
        """R125: the legal settings of a Dominican company show the
        Dominican sources; nothing is chosen by default."""
        self.company.sudo().rental_tax_treatment_late = False
        self.start_tour(
            "/odoo/rental_legal_settings",
            "l10n_do_ecf_rental_legal_tour",
            login="u_acc",
        )
        self.assertFalse(self.company.rental_tax_treatment_late)
