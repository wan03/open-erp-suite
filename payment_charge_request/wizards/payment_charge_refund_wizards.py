# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount


class PaymentChargeRefundSelect(models.TransientModel):
    """R81: pick which payment of the charge to refund."""

    _name = "payment.charge.refund.select"
    _description = "Choose the payment to refund"

    charge_id = fields.Many2one("payment.charge.request", required=True, readonly=True)
    allowed_payment_ids = fields.Many2many(
        "account.payment", compute="_compute_allowed_payment_ids"
    )
    payment_id = fields.Many2one(
        "account.payment",
        string="Payment",
        required=True,
        domain="[('id', 'in', allowed_payment_ids)]",
    )

    @api.depends("charge_id")
    def _compute_allowed_payment_ids(self):
        for wizard in self:
            wizard.allowed_payment_ids = wizard.charge_id.refundable_payment_ids

    def action_continue(self):
        self.ensure_one()
        self.charge_id._check_invoicing_user()
        if self.payment_id not in self.charge_id.refundable_payment_ids:
            raise UserError(self.env._("This payment cannot be refunded."))
        return self.charge_id._refund_wizard_action(self.payment_id)


class PaymentChargeRefundRequest(models.TransientModel):
    """R82: a salesperson asks the accounting contact for a refund."""

    _name = "payment.charge.refund.request"
    _description = "Ask for a refund of a charge"

    charge_id = fields.Many2one("payment.charge.request", required=True, readonly=True)
    currency_id = fields.Many2one(related="charge_id.currency_id")
    amount = fields.Monetary(required=True)
    reason = fields.Char(required=True)

    def action_confirm(self):
        self.ensure_one()
        charge = self.charge_id
        charge.check_access("read")
        currency = charge.currency_id
        if currency.compare_amounts(self.amount, 0) <= 0 or (
            currency.compare_amounts(self.amount, charge.amount_net) > 0
        ):
            raise UserError(
                self.env._(
                    "The amount to refund must be above zero and at most %(net)s.",
                    net=format_amount(self.env, charge.amount_net, currency),
                )
            )
        user = charge._get_accounting_user()
        env = self.with_context(lang=user.lang or self.env.lang).env
        charge._schedule_todo(
            user,
            env._(
                "Refund requested: %(amount)s. Reason: %(reason)s",
                amount=format_amount(env, self.amount, currency),
                reason=self.reason,
            ),
        )
        return {"type": "ir.actions.act_window_close"}


class PaymentChargeExternalRefund(models.TransientModel):
    """R83: record a refund made outside the provider."""

    _name = "payment.charge.external.refund"
    _description = "Record an external refund of a charge"

    charge_id = fields.Many2one("payment.charge.request", required=True, readonly=True)
    company_id = fields.Many2one(related="charge_id.company_id")
    currency_id = fields.Many2one(related="charge_id.currency_id")
    commercial_partner_id = fields.Many2one(
        related="charge_id.commercial_partner_id"
    )
    payment_id = fields.Many2one(
        "account.payment",
        string="Outgoing payment",
        required=True,
        domain="[('payment_type', '=', 'outbound'), ('partner_type', '=', 'customer'),"
        " ('state', 'in', ('in_process', 'paid')),"
        " ('company_id', '=', company_id), ('currency_id', '=', currency_id),"
        " ('partner_id.commercial_partner_id', '=', commercial_partner_id)]",
    )
    amount = fields.Monetary(required=True)

    @api.onchange("payment_id")
    def _onchange_payment_id(self):
        if self.payment_id and not self.amount:
            self.amount = min(self.payment_id.amount, self.charge_id.amount_net)

    def action_confirm(self):
        self.ensure_one()
        charge = self.charge_id
        charge._check_invoicing_user()
        payment = self.payment_id.sudo()
        currency = charge.currency_id
        valid_payment = (
            payment.payment_type == "outbound"
            and payment.partner_type == "customer"
            and payment.state not in ("draft", "canceled", "rejected")
            and payment.company_id == charge.company_id
            and payment.currency_id == currency
            and payment.partner_id.commercial_partner_id == charge.commercial_partner_id
        )
        if not valid_payment:
            raise UserError(
                self.env._(
                    "Choose a posted outgoing payment to this customer, in the "
                    "charge's company and currency."
                )
            )
        if (
            currency.compare_amounts(self.amount, 0) <= 0
            or currency.compare_amounts(self.amount, payment.amount) > 0
            or currency.compare_amounts(self.amount, charge.amount_net) > 0
        ):
            raise UserError(
                self.env._(
                    "The refunded amount must be above zero and at most the "
                    "payment's amount and the charge's net."
                )
            )
        self.env["payment.charge.refund"].sudo().create(
            {
                "charge_id": charge.id,
                "payment_id": payment.id,
                "amount": self.amount,
                "user_id": self.env.user.id,
            }
        )
        return {"type": "ir.actions.act_window_close"}
