# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PaymentChargeRefund(models.Model):
    """R83: a refund made outside the provider, recorded on a charge."""

    _name = "payment.charge.refund"
    _description = "External refund of a charge"
    _order = "date desc, id desc"
    _check_company_auto = True

    charge_id = fields.Many2one(
        "payment.charge.request",
        string="Charge",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    company_id = fields.Many2one(related="charge_id.company_id", store=True)
    currency_id = fields.Many2one(related="charge_id.currency_id", store=True)
    payment_id = fields.Many2one(
        "account.payment",
        string="Outgoing payment",
        required=True,
        readonly=True,
        index=True,
        check_company=True,
        ondelete="restrict",
    )
    amount = fields.Monetary(required=True, readonly=True)
    date = fields.Date(
        required=True, readonly=True, default=fields.Date.context_today
    )
    user_id = fields.Many2one(
        "res.users",
        string="Recorded by",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )

    _amount_positive = models.Constraint(
        "CHECK(amount > 0)", "The refunded amount must be above zero."
    )

    @api.constrains("payment_id", "amount")
    def _check_payment_not_used_up(self):
        """R83: a payment's refund lines cannot exceed its amount."""
        for line in self:
            payment = line.payment_id
            lines = self.sudo().search([("payment_id", "=", payment.id)])
            total = sum(lines.mapped("amount"))
            if payment.currency_id.compare_amounts(total, payment.amount) > 0:
                raise ValidationError(
                    self.env._(
                        "The payment %(payment)s is already used up by other refunds.",
                        payment=payment.display_name,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines:
            line.charge_id._after_external_refund(line)
        return lines
