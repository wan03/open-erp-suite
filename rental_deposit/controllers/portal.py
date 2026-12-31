# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.http import request, route
from odoo.tools import consteq, float_compare

from odoo.addons.account_payment.controllers import payment as account_payment
from odoo.addons.payment import utils as payment_utils


class RentalDepositPaymentPortal(account_payment.PaymentPortal):
    """R94: pay a security deposit online, with every provider and saved
    payment method enabled for the company."""

    @staticmethod
    def _rental_deposit_check(deposit_id, access_token):
        deposit_id = RentalDepositPaymentPortal._cast_as_int(deposit_id)
        deposit = request.env["rental.deposit"].sudo().browse(deposit_id).exists()
        if (
            not deposit
            or not deposit.access_token
            or not access_token
            or not consteq(deposit.access_token, access_token)
        ):
            raise ValidationError(request.env._("The provided parameters are invalid."))
        return deposit

    @route()
    def payment_pay(
        self,
        *args,
        amount=None,
        rental_deposit_id=None,
        access_token=None,
        **kwargs,
    ):
        if not rental_deposit_id:
            return super().payment_pay(
                *args, amount=amount, access_token=access_token, **kwargs
            )
        deposit = self._rental_deposit_check(rental_deposit_id, access_token)
        amount = self._cast_as_float(amount) or deposit.amount_outstanding
        if (
            float_compare(
                amount,
                deposit.amount_outstanding,
                precision_rounding=deposit.currency_id.rounding,
            )
            > 0
        ):
            amount = deposit.amount_outstanding
        if deposit.state in ("draft", "settled", "cancel"):
            amount = 0.0
        partner_id = deposit.partner_id.id
        currency_id = deposit.currency_id.id
        kwargs.update(
            {
                "reference": deposit.name,
                "currency_id": currency_id,
                "partner_id": partner_id,
                "company_id": deposit.company_id.id,
                "rental_deposit_id": deposit.id,
                "rental_deposit_token": access_token,
            }
        )
        return super().payment_pay(
            *args,
            amount=amount,
            access_token=payment_utils.generate_access_token(
                partner_id, amount, currency_id
            ),
            **kwargs,
        )

    def _get_extra_payment_form_values(
        self, rental_deposit_id=None, rental_deposit_token=None, **kwargs
    ):
        form_values = super()._get_extra_payment_form_values(**kwargs)
        if rental_deposit_id:
            deposit = self._rental_deposit_check(
                rental_deposit_id, rental_deposit_token
            )
            order = deposit.order_id
            form_values.update(
                {
                    "transaction_route": f"/rental/deposit/transaction/{deposit.id}",
                    "landing_route": f"{order.get_portal_url()}",
                    "access_token": deposit.access_token,
                }
            )
        return form_values

    @route(
        "/rental/deposit/transaction/<int:deposit_id>", type="jsonrpc", auth="public"
    )
    def rental_deposit_transaction(self, deposit_id, access_token, **kwargs):
        """R94, R96: a draft transaction for the deposit, never linked to the
        order."""
        deposit = self._rental_deposit_check(deposit_id, access_token)
        self._validate_transaction_kwargs(kwargs)
        amount = self._cast_as_float(kwargs.get("amount"))
        if (
            not amount
            or amount <= 0
            or float_compare(
                amount,
                deposit.amount_outstanding,
                precision_rounding=deposit.currency_id.rounding,
            )
            > 0
            or deposit.state in ("draft", "settled", "cancel")
        ):
            raise ValidationError(request.env._("The amount to pay is not valid."))
        logged_in = not request.env.user._is_public()
        # As Community's invoice payments, a signed-in user pays as their
        # own partner (confirmed by the maintainer on #269).
        partner = request.env.user.partner_id if logged_in else deposit.partner_id
        kwargs.update(
            {
                "currency_id": deposit.currency_id.id,
                "partner_id": partner.id,
                "reference_prefix": deposit.name,
            }
        )
        custom_create_values = {"rental_deposit_id": deposit.id}
        if deposit.tax_treatment == "fiscal_document":
            custom_create_values["invoice_ids"] = [
                Command.set(deposit._rental_deposit_open_invoices().ids)
            ]
        tx_sudo = self._create_transaction(
            custom_create_values=custom_create_values, **kwargs
        )
        return tx_sudo._get_processing_values()
