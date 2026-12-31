# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models

from .account_crypto_lot import TERMS
from .crypto_tools import format_quantity, quantity_to_decimal


class AccountCryptoLotAllocation(models.Model):
    """What one movement took from (or added to) one lot (spec R24-R27,
    R30, R76, R78). Remeasurement rows have quantity 0 and an
    adjustment."""

    _name = "account.crypto.lot.allocation"
    _description = "Crypto lot allocation"
    _order = "movement_time, movement_id, sequence, id"

    sequence = fields.Integer(default=10)
    movement_id = fields.Many2one(
        "account.crypto.movement", required=True, ondelete="cascade", index=True
    )
    lot_id = fields.Many2one("account.crypto.lot", required=True, index=True)
    company_id = fields.Many2one(related="movement_id.company_id", store=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    movement_time = fields.Datetime(related="movement_id.time", store=True)
    date = fields.Date(related="movement_id.date", store=True)
    kind = fields.Selection(related="movement_id.kind", store=True)
    state = fields.Selection(related="movement_id.state", store=True)
    coin_id = fields.Many2one(related="movement_id.coin_id", store=True)
    place_id = fields.Many2one(related="movement_id.place_id", store=True)
    quantity_atomic = fields.Char(string="Quantity (atomic)")
    quantity = fields.Float(digits=(36, 18), compute="_compute_quantity", store=True)
    quantity_display = fields.Char(
        string="Quantity taken", compute="_compute_quantity", store=True
    )
    proceeds = fields.Monetary(string="Proceeds or fair value given")
    cost_released = fields.Monetary()
    adjustment_released = fields.Monetary()
    surplus_released = fields.Monetary()
    carrying_released = fields.Monetary(
        string="Carrying amount released", compute="_compute_carrying", store=True
    )
    tax_basis_released = fields.Monetary()
    book_gain = fields.Monetary(string="Book gain or loss")
    tax_gain = fields.Monetary(string="Tax gain or loss")
    tax_gain_empty = fields.Boolean(
        string="Tax gain to review",
        help="The tax policy gives no tax gain for this disposal (R33).",
    )
    remeasure_amount = fields.Monetary(string="Remeasurement adjustment")
    remeasure_pl = fields.Monetary(string="Remeasurement in profit or loss")
    remeasure_surplus = fields.Monetary(string="Change in revaluation surplus")
    holding_days = fields.Integer()
    term = fields.Selection(TERMS)
    # figures split for the report totals (R76)
    gain_amount = fields.Monetary(
        string="Realised gains", compute="_compute_totals", store=True
    )
    loss_amount = fields.Monetary(
        string="Realised losses", compute="_compute_totals", store=True
    )
    tax_gain_short = fields.Monetary(
        string="Tax gain, short term", compute="_compute_totals", store=True
    )
    tax_gain_long = fields.Monetary(
        string="Tax gain, long term", compute="_compute_totals", store=True
    )

    @api.depends("quantity_atomic", "movement_id.coin_id.decimals")
    def _compute_quantity(self):
        for allocation in self:
            decimals = allocation.movement_id.coin_id.decimals
            allocation.quantity = float(
                quantity_to_decimal(allocation.quantity_atomic, decimals)
            )
            allocation.quantity_display = format_quantity(
                allocation.quantity_atomic or 0, decimals
            )

    @api.depends("cost_released", "adjustment_released")
    def _compute_carrying(self):
        for allocation in self:
            allocation.carrying_released = (
                allocation.cost_released + allocation.adjustment_released
            )

    @api.depends("book_gain", "tax_gain", "term", "tax_gain_empty")
    def _compute_totals(self):
        for allocation in self:
            allocation.gain_amount = max(allocation.book_gain, 0.0)
            allocation.loss_amount = -min(allocation.book_gain, 0.0)
            tax = 0.0 if allocation.tax_gain_empty else allocation.tax_gain
            allocation.tax_gain_short = tax if allocation.term == "short" else 0.0
            allocation.tax_gain_long = tax if allocation.term == "long" else 0.0
