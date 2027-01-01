# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare
from odoo.tools.misc import formatLang


class RentalDepositSettleWizard(models.TransientModel):
    """R101: settle a deposit: apply it to open documents, return the
    rest."""

    _name = "rental.deposit.settle.wizard"
    _description = "Settle a security deposit"
    _check_company_auto = True

    deposit_id = fields.Many2one("rental.deposit", required=True, readonly=True)
    company_id = fields.Many2one(related="deposit_id.company_id")
    currency_id = fields.Many2one(related="deposit_id.currency_id")
    amount_held = fields.Monetary(related="deposit_id.amount_held")
    date = fields.Date(required=True, default=fields.Date.context_today)
    line_ids = fields.One2many(
        "rental.deposit.settle.wizard.line",
        "wizard_id",
        compute="_compute_line_ids",
        store=True,
        readonly=False,
    )
    amount_applied = fields.Monetary(
        string="Total applied", compute="_compute_amount_refund"
    )
    amount_refund = fields.Monetary(string="Refund", compute="_compute_amount_refund")
    journal_id = fields.Many2one(
        "account.journal",
        string="Refund journal",
        check_company=True,
        domain="[('type', 'in', ('bank', 'cash')), ('company_id', '=', company_id)]",
        compute="_compute_journal_id",
        store=True,
        readonly=False,
    )
    payment_method_line_id = fields.Many2one(
        "account.payment.method.line",
        string="Refund method",
        compute="_compute_payment_method_line_id",
        store=True,
        readonly=False,
        domain="[('journal_id', '=', journal_id), ('payment_type', '=', 'outbound')]",
    )
    provider_refund_available = fields.Boolean(
        compute="_compute_provider_refund_available"
    )
    refund_via_provider = fields.Boolean(string="Refund through the provider")
    note = fields.Text()
    charges_warning = fields.Char(compute="_compute_messages")
    difference_message = fields.Char(compute="_compute_messages")

    @api.model_create_multi
    def create(self, vals_list):
        """R100, R101: the wizard opens only on a deposit that can be
        settled."""
        wizards = super().create(vals_list)
        for wizard in wizards:
            wizard.deposit_id._rental_deposit_check_settle()
        return wizards

    @api.depends("deposit_id")
    def _compute_line_ids(self):
        """R101: the open documents, the amount held applied oldest first."""
        for wizard in self:
            deposit = wizard.deposit_id
            remaining = deposit.amount_held
            commands = [Command.clear()]
            for move in deposit._rental_deposit_open_documents():
                apply = min(move.amount_residual, max(remaining, 0.0))
                remaining -= apply
                commands.append(
                    Command.create(
                        {
                            "move_id": move.id,
                            "amount_residual": move.amount_residual,
                            "amount_apply": apply,
                        }
                    )
                )
            wizard.line_ids = commands

    @api.depends("line_ids.amount_apply", "amount_held")
    def _compute_amount_refund(self):
        for wizard in self:
            applied = sum(wizard.line_ids.mapped("amount_apply"))
            wizard.amount_applied = applied
            wizard.amount_refund = wizard.amount_held - applied

    @api.depends("deposit_id")
    def _compute_journal_id(self):
        """R101: by default, the journal of the first deposit payment."""
        for wizard in self:
            payment = wizard.deposit_id.payment_ids.filtered(
                lambda p: p.payment_type == "inbound"
            ).sorted("id")[:1]
            wizard.journal_id = payment.journal_id or self.env[
                "account.journal"
            ].search(
                [
                    ("company_id", "=", wizard.company_id.id),
                    ("type", "in", ("bank", "cash")),
                ],
                limit=1,
            )

    @api.depends("journal_id")
    def _compute_payment_method_line_id(self):
        for wizard in self:
            wizard.payment_method_line_id = (
                wizard.journal_id.outbound_payment_method_line_ids[:1]
            )

    @api.depends("deposit_id", "amount_refund")
    def _compute_provider_refund_available(self):
        """R101, R104, Q8: offered when the deposit was paid through a
        provider that refunds, for at most that payment."""
        for wizard in self:
            tx = wizard.deposit_id._rental_deposit_refund_transaction()
            available = bool(tx) and wizard.amount_refund > 0
            if available:
                compare = float_compare(
                    wizard.amount_refund,
                    tx.amount,
                    precision_rounding=wizard.currency_id.rounding,
                )
                available = compare <= 0 and (
                    tx.provider_id.support_refund == "partial" or compare == 0
                )
            wizard.provider_refund_available = available

    @api.depends("deposit_id", "date")
    def _compute_messages(self):
        for wizard in self:
            deposit = wizard.deposit_id
            wizard.charges_warning = (
                self.env._(
                    "There are confirmed charges not invoiced yet: invoice the "
                    "charges before applying the deposit."
                )
                if deposit and deposit._rental_deposit_uninvoiced_charges()
                else False
            )
            difference = (
                deposit._rental_deposit_settlement_difference(wizard.date)
                if deposit and wizard.date
                else 0.0
            )
            wizard.difference_message = (
                self.env._(
                    "Difference borne by the company: %(amount)s",
                    amount=formatLang(
                        self.env, difference, currency_obj=deposit.currency_id
                    ),
                )
                if difference > 0
                else False
            )

    def action_confirm(self):
        self.ensure_one()
        if self.refund_via_provider and not self.provider_refund_available:
            raise UserError(
                self.env._("The refund cannot be made through the provider.")
            )
        self.deposit_id._rental_deposit_settle(
            self.date,
            [(line.move_id, line.amount_apply) for line in self.line_ids],
            journal=self.journal_id,
            method_line=self.payment_method_line_id,
            note=self.note,
            via_provider=self.refund_via_provider,
        )
        return {"type": "ir.actions.act_window_close"}


class RentalDepositSettleWizardLine(models.TransientModel):
    _name = "rental.deposit.settle.wizard.line"
    _description = "Document to apply a deposit to"

    wizard_id = fields.Many2one(
        "rental.deposit.settle.wizard", required=True, ondelete="cascade"
    )
    currency_id = fields.Many2one(related="wizard_id.currency_id")
    move_id = fields.Many2one("account.move", string="Document", required=True)
    move_date = fields.Date(related="move_id.invoice_date", string="Date")
    kind = fields.Char(compute="_compute_kind")
    amount_residual = fields.Monetary(string="Amount due", readonly=True)
    amount_apply = fields.Monetary(string="Amount to apply")

    @api.depends("move_id")
    def _compute_kind(self):
        for line in self:
            line.kind = (
                self.env._("Charge invoice")
                if line.move_id.sudo().rental_charge_order_id
                else self.env._("Order invoice")
            )
