# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The charge wizard on quotations and orders (R1.3, R3, R5.2, R7.1, R8)."""

from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.payment_charge_request.models.payment_charge_request import (
    OPEN_STATES,
)


class PaymentChargeRequestWizard(models.TransientModel):
    _inherit = "payment.charge.request.wizard"

    sale_order_id = fields.Many2one("sale.order", string="Order", readonly=True)

    # ------------------------------------------------------------------ R3

    @api.model
    def _get_source_defaults(self, source):
        defaults = super()._get_source_defaults(source)
        if source._name == "sale.order":
            defaults.update(self._get_order_defaults(source))
        return defaults

    @api.model
    def _get_order_defaults(self, order):
        """R3, R5.2: the defaults of an order source. Step 3 uses them for
        the order chosen on an opportunity (R4)."""
        if not order.can_charge:
            raise UserError(
                self.env._(
                    "Only quotations and orders with a balance to pay can be charged."
                )
            )
        company = order.company_id
        values = {
            "sale_order_id": order.id,
            "partner_id": order.partner_invoice_id.id,
            "company_id": company.id,
            "currency_id": order.currency_id.id,
            "description": order._charge_document_label(),
            "expiry_date": False,
        }
        days = company.charge_default_validity_days
        if days > 0:
            values["expiry_date"] = fields.Datetime.now().replace(
                microsecond=0
            ) + timedelta(days=days)
        balance = self._get_document_balance_for(values)
        values["amount"] = max(self._order_default_amount(order, balance), 0.0)
        return values

    @api.model
    def _order_remaining_prepayment(self, order):
        """What a quotation that requires online payment still needs to be
        confirmed (Community's prepayment - amount paid), or None."""
        if order.state not in ("draft", "sent") or not order.require_payment:
            return None
        return order.currency_id.round(
            order._get_prepayment_required_amount() - order.amount_paid
        )

    @api.model
    def _order_default_amount(self, order, balance):
        """R5.2: the remaining prepayment of a quotation that requires
        payment, if above 0; otherwise the maximum."""
        remaining = self._order_remaining_prepayment(order)
        if (
            remaining is not None
            and order.currency_id.compare_amounts(remaining, 0) > 0
        ):
            return remaining
        return balance or 0.0

    # ------------------------------------------------------------------ R5

    @api.model
    def _get_document_balance_for(self, values):
        """R5.2: total - Community's amount paid - reserved."""
        if values.get("sale_order_id") and not values.get("invoice_id"):
            order = self.env["sale.order"].browse(values["sale_order_id"])
            reserved = self._reserved_amount([("sale_order_id", "=", order.id)])
            return order.currency_id.round(
                order.amount_total - order.amount_paid - reserved
            )
        return super()._get_document_balance_for(values)

    def _get_document_balance(self):
        self.ensure_one()
        return self._get_document_balance_for(
            {
                "invoice_id": self.invoice_id.id,
                "sale_order_id": self.sale_order_id.id,
                "source_model": self.source_model,
            }
        )

    def _get_document_name(self):
        self.ensure_one()
        if self.sale_order_id and not self.invoice_id:
            return self.sale_order_id.name
        return super()._get_document_name()

    def _get_document_label(self):
        self.ensure_one()
        if self.sale_order_id and not self.invoice_id:
            return self.sale_order_id._charge_document_label()
        return super()._get_document_label()

    def _is_document_source(self):
        return bool(self.sale_order_id) or super()._is_document_source()

    @api.depends("sale_order_id")
    def _compute_max_amount(self):
        return super()._compute_max_amount()

    @api.depends("sale_order_id")
    def _compute_readonly_flags(self):
        return super()._compute_readonly_flags()

    @api.depends("sale_order_id")
    def _compute_messages(self):
        return super()._compute_messages()

    @api.depends("sale_order_id")
    def _compute_preview(self):
        return super()._compute_preview()

    # ------------------------------------------------------------------ R7, R8

    def _get_blocking_messages(self):
        messages = super()._get_blocking_messages()
        order = self.sale_order_id
        if order and order.is_expired:
            messages.insert(0, self.env._("The quotation has expired."))
        return messages

    def _get_info_messages(self):
        infos, open_charges = super()._get_info_messages()
        order = self.sale_order_id
        currency = self.currency_id
        if order and currency and currency.compare_amounts(self.amount, 0) > 0:
            remaining = self._order_remaining_prepayment(order)
            if remaining is not None:
                if currency.compare_amounts(self.amount, remaining) >= 0:
                    text = self.env._("This payment will confirm the quotation.")
                else:
                    text = self.env._(
                        "This payment does not reach the required prepayment; the "
                        "quotation will not be confirmed."
                    )
                infos.insert(0, text)
        return infos, open_charges

    def _get_open_charges_domain(self):
        """R8: open charges of the same order or customer."""
        if not self.sale_order_id or self.invoice_id:
            return super()._get_open_charges_domain()
        return [
            ("company_id", "=", self.company_id.id),
            ("state", "in", OPEN_STATES),
            "|",
            ("sale_order_id", "=", self.sale_order_id.id),
            ("commercial_partner_id", "=", self.partner_id.commercial_partner_id.id),
        ]

    # ------------------------------------------------------------------ R10

    def _prepare_charge_values(self):
        values = super()._prepare_charge_values()
        values["sale_order_id"] = self.sale_order_id.id
        return values
