# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class RentalDepositApplication(models.Model):
    """R101, R105: an amount of a deposit applied to a customer document."""

    _name = "rental.deposit.application"
    _description = "Deposit applied to a document"
    _order = "id"
    _check_company_auto = True

    deposit_id = fields.Many2one(
        "rental.deposit", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(
        related="deposit_id.company_id", store=True, index=True
    )
    currency_id = fields.Many2one(related="deposit_id.currency_id", store=True)
    move_id = fields.Many2one(
        "account.move", string="Document", required=True, check_company=True
    )
    move_type = fields.Selection(related="move_id.move_type", string="Kind")
    is_charge_invoice = fields.Boolean(
        string="Charge invoice", compute="_compute_is_charge_invoice"
    )
    amount = fields.Monetary(string="Amount applied")
    date = fields.Date()
    entry_id = fields.Many2one(
        "account.move",
        string="Application entry",
        help="The entry (or credit note) that applies the deposit.",
    )
    reconciled = fields.Boolean(readonly=True)

    def _compute_is_charge_invoice(self):
        for application in self:
            application.is_charge_invoice = bool(
                application.move_id.sudo().rental_charge_order_id
            )
