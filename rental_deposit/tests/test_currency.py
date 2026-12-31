# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R107: a deposit in the order's currency, other than the company's."""

from odoo.tests import tagged

from .common import RentalDepositCommon


@tagged("post_install", "-at_install")
class TestCurrency(RentalDepositCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # A currency other than the company's (rental_return's test company
        # is created with DOP, but a chart may change it, so this does not
        # rely on it).
        cls.foreign = cls.env.ref("base.EUR")
        if cls.foreign == cls.company.currency_id:
            cls.foreign = cls.env.ref("base.USD")
        cls.foreign.active = True
        # Fictional rates: 60.00 of the company's currency per unit when the
        # order is confirmed, 62.00 when the deposit is settled.
        cls.env["res.currency.rate"].create(
            [
                {
                    "name": "2027-01-01",
                    "currency_id": cls.foreign.id,
                    "company_id": cls.company.id,
                    "inverse_company_rate": 60.0,
                },
                {
                    "name": "2027-03-05",
                    "currency_id": cls.foreign.id,
                    "company_id": cls.company.id,
                    "inverse_company_rate": 62.0,
                },
            ]
        )
        cls.pricelist_foreign = cls.env["product.pricelist"].create(
            {
                "name": "Tarifa en otra moneda",
                "currency_id": cls.foreign.id,
                "company_id": cls.company.id,
            }
        )

    def test_r107_deposit_in_order_currency(self):
        """R107, R8: an order in another currency asks for GEN's 5,000.00
        (company's currency) per item in the order's currency at the order's
        date; payment, application and refund are in that currency; the
        deposit account holds that amount and, once settled, nothing,
        Community booking the exchange difference."""
        order = self._so_a(pricelist_id=self.pricelist_foreign.id)
        self.assertEqual(order.currency_id, self.foreign)
        deposit = order.rental_deposit_id
        self.assertEqual(deposit.currency_id, self.foreign)
        # 2 x 5,000.00 at 60.00 per unit
        self.assertEqual(deposit.amount_required, 166.67)
        payment = self._register(deposit)
        self.assertEqual(payment.currency_id, self.foreign)
        self.assertEqual(payment.amount, 166.67)
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(deposit.amount_held, 166.67)
        self.assertEqual(self._deposit_account_balance(deposit), 166.67)
        self.assertEqual(
            self._deposit_account_balance(deposit, company_currency=True), 10000.2
        )
        self._deliver(order, "2027-03-01 09:00")
        self._return_all(order)
        __, invoice = self._charge_invoice(order, 30.0)
        self.assertEqual(invoice.currency_id, self.foreign)
        wizard = self._settle_wizard(deposit)
        self.assertEqual(wizard.amount_held, 166.67)
        self.assertEqual(wizard.line_ids.amount_apply, 30.0)
        self.assertEqual(wizard.amount_refund, 136.67)
        self._settle(deposit, journal=self.bank)
        deposit.invalidate_recordset()
        self.assertEqual(deposit.state, "settled")
        self.assertEqual(deposit.amount_applied, 30.0)
        self.assertEqual(deposit.amount_refunded, 136.67)
        self.assertEqual(deposit.amount_held, 0.0)
        self.assertEqual(invoice.amount_residual, 0.0)
        refund = deposit.payment_ids.filtered(lambda p: p.payment_type == "outbound")
        self.assertEqual(refund.currency_id, self.foreign)
        self.assertEqual(refund.amount, 136.67)
        self.assertEqual(self._deposit_account_balance(deposit), 0.0)
        lines = self.env["account.move.line"].search(
            [
                ("rental_deposit_id", "=", deposit.id),
                ("account_id", "=", self.deposit_account.id),
            ]
        )
        self.assertTrue(all(lines.mapped("reconciled")))
        self.assertEqual(self._deposit_account_balance(), 0.0)
