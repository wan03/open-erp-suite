# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.tools import float_compare


class RentalDepositRegisterWizard(models.TransientModel):
    """R91: a deposit received by staff, by any method of a bank or cash
    journal."""

    _name = "rental.deposit.register.wizard"
    _description = "Register a security deposit"
    _check_company_auto = True

    deposit_id = fields.Many2one("rental.deposit", required=True, readonly=True)
    company_id = fields.Many2one(related="deposit_id.company_id")
    currency_id = fields.Many2one(related="deposit_id.currency_id")
    amount_outstanding = fields.Monetary(related="deposit_id.amount_outstanding")
    journal_id = fields.Many2one(
        "account.journal",
        required=True,
        check_company=True,
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        compute="_compute_journal_id",
        store=True,
        readonly=False,
        precompute=True,
    )
    payment_method_line_id = fields.Many2one(
        "account.payment.method.line",
        string="Payment method",
        required=True,
        compute="_compute_payment_method_line_id",
        store=True,
        readonly=False,
        precompute=True,
        domain="[('journal_id', '=', journal_id), ('payment_type', '=', 'inbound')]",
    )
    amount = fields.Monetary(
        compute="_compute_amount",
        store=True,
        readonly=False,
        required=True,
        precompute=True,
    )
    date = fields.Date(required=True, default=fields.Date.context_today)
    memo = fields.Char(
        compute="_compute_memo", store=True, readonly=False, precompute=True
    )
    warning = fields.Char(compute="_compute_warning")

    @api.depends("deposit_id")
    def _compute_journal_id(self):
        for wizard in self:
            wizard.journal_id = self.env["account.journal"].search(
                [
                    ("company_id", "=", wizard.company_id.id),
                    ("type", "in", ("bank", "cash")),
                ],
                order="type desc, sequence, id",
                limit=1,
            )

    @api.depends("journal_id")
    def _compute_payment_method_line_id(self):
        for wizard in self:
            wizard.payment_method_line_id = (
                wizard.journal_id.inbound_payment_method_line_ids[:1]
            )

    @api.depends("deposit_id")
    def _compute_amount(self):
        for wizard in self:
            wizard.amount = wizard.deposit_id.amount_outstanding

    @api.depends("deposit_id")
    def _compute_memo(self):
        for wizard in self:
            deposit = wizard.deposit_id
            wizard.memo = self.env._(
                "Deposit %(deposit)s — %(order)s",
                deposit=deposit.name,
                order=deposit.order_id.name,
            )

    @api.depends("amount", "amount_outstanding")
    def _compute_warning(self):
        for wizard in self:
            over = (
                wizard.currency_id
                and float_compare(
                    wizard.amount,
                    wizard.amount_outstanding,
                    precision_rounding=wizard.currency_id.rounding,
                )
                > 0
            )
            wizard.warning = (
                self.env._("The amount is above the required deposit")
                if over
                else False
            )

    def action_confirm(self):
        self.ensure_one()
        self.deposit_id._rental_deposit_register_payment(
            self.journal_id,
            self.payment_method_line_id,
            self.amount,
            self.date,
            self.memo,
        )
        return {"type": "ir.actions.act_window_close"}
