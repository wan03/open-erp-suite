# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models

from .crypto_tools import format_quantity, quantity_to_decimal

TERMS = [("short", "Short term"), ("long", "Long term")]


class AccountCryptoLot(models.Model):
    """A quantity of one coin acquired at one time at one place (spec R17).
    Lots are written only by movements."""

    _name = "account.crypto.lot"
    _description = "Crypto asset lot"
    _order = "acquired_at, id"
    _check_company_auto = True

    name = fields.Char(required=True, readonly=True, default="/", copy=False)
    company_id = fields.Many2one("res.company", required=True, readonly=True)
    currency_id = fields.Many2one(related="company_id.currency_id")
    place_id = fields.Many2one(
        "account.crypto.place", required=True, readonly=True, index=True
    )
    coin_id = fields.Many2one("account.crypto.coin", required=True, readonly=True)
    acquired_at = fields.Datetime(required=True, readonly=True)
    quantity_atomic = fields.Char(string="Original quantity (atomic)", readonly=True)
    remaining_atomic = fields.Char(string="Remaining quantity (atomic)", readonly=True)
    quantity = fields.Float(
        string="Original quantity",
        digits=(36, 18),
        compute="_compute_mirrors",
        store=True,
    )
    remaining_quantity = fields.Float(
        digits=(36, 18), compute="_compute_mirrors", store=True
    )
    remaining_display = fields.Char(
        string="Remaining", compute="_compute_mirrors", store=True
    )
    cost = fields.Monetary(readonly=True)
    remaining_cost = fields.Monetary(readonly=True)
    remaining_adjustment = fields.Monetary(
        string="Remaining carrying adjustment", readonly=True
    )
    remaining_surplus = fields.Monetary(
        string="Remaining revaluation surplus", readonly=True
    )
    tax_basis = fields.Monetary(readonly=True)
    remaining_tax_basis = fields.Monetary(readonly=True)
    carrying_amount = fields.Monetary(compute="_compute_carrying_amount")
    origin_movement_id = fields.Many2one(
        "account.crypto.movement", readonly=True, index=True
    )
    parent_id = fields.Many2one(
        "account.crypto.lot", string="Parent lot", readonly=True
    )
    state = fields.Selection(
        [("open", "Open"), ("closed", "Closed")],
        required=True,
        default="open",
        readonly=True,
    )
    allocation_ids = fields.One2many("account.crypto.lot.allocation", "lot_id")

    @api.depends("quantity_atomic", "remaining_atomic", "coin_id.decimals")
    def _compute_mirrors(self):
        for lot in self:
            decimals = lot.coin_id.decimals
            lot.quantity = float(quantity_to_decimal(lot.quantity_atomic, decimals))
            lot.remaining_quantity = float(
                quantity_to_decimal(lot.remaining_atomic, decimals)
            )
            lot.remaining_display = format_quantity(lot.remaining_atomic or 0, decimals)

    @api.depends("remaining_cost", "remaining_adjustment")
    def _compute_carrying_amount(self):
        for lot in self:
            lot.carrying_amount = lot.remaining_cost + lot.remaining_adjustment

    @api.model_create_multi
    def create(self, vals_list):
        sequence = self.env["ir.sequence"].sudo()
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = (
                    sequence.next_by_code(
                        "account.crypto.lot",
                        sequence_date=fields.Date.to_date(vals.get("acquired_at")),
                    )
                    or "/"
                )
        return super().create(vals_list)
