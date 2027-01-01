# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountCryptoKrakenMarket(models.Model):
    """What "Actualizar mercados" read from Kraken for one place and one
    target (spec R72)."""

    _name = "account.crypto.kraken.market"
    _description = "Kraken market"
    _order = "exchange_account_id, place_id, target"

    exchange_account_id = fields.Many2one(
        "account.crypto.exchange.account",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        related="exchange_account_id.company_id", store=True, index=True
    )
    place_id = fields.Many2one("account.crypto.place", ondelete="cascade")
    coin_id = fields.Many2one(related="place_id.coin_id", string="Crypto asset")
    kraken_asset = fields.Char(string="Kraken asset")
    target = fields.Char()
    market = fields.Char()
    min_quantity = fields.Char(string="Minimum quantity")
    cost_min = fields.Char(string="Minimum amount")
    status = fields.Selection(
        [("online", "Online"), ("limited", "Limited"), ("offline", "Offline")],
        required=True,
        default="offline",
    )
