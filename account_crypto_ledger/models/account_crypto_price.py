# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .crypto_tools import DECIMAL_RE, to_decimal

PRICE_SOURCES = [
    ("processor", "Payment processor"),
    ("exchange_fill", "Exchange fill"),
    ("exchange_ticker", "Exchange ticker"),
    ("manual", "Manual"),
]


class AccountCryptoPrice(models.Model):
    """A recorded price of a coin (spec R14)."""

    _name = "account.crypto.price"
    _description = "Crypto asset price"
    _order = "time desc, id desc"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    coin_id = fields.Many2one("account.crypto.coin", required=True, index=True)
    quote_currency_id = fields.Many2one(
        "res.currency", string="Quote currency", required=True
    )
    price_text = fields.Char(
        string="Price",
        required=True,
        help="Quote currency per unit of the crypto asset, as an exact decimal.",
    )
    price = fields.Float(
        string="Price (display)",
        digits=(36, 18),
        compute="_compute_price",
        store=True,
        help="Copy of the price for display and search; no computation reads it.",
    )
    time = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    source = fields.Selection(PRICE_SOURCES, required=True, default="manual")
    reference = fields.Char(
        help="Processor invoice, exchange order or the name of the user who typed "
        "the price."
    )

    @api.depends("price_text")
    def _compute_price(self):
        for price in self:
            price.price = (
                float(price.price_text)
                if price.price_text and DECIMAL_RE.match(price.price_text)
                else 0.0
            )

    @api.constrains("price_text")
    def _check_price_text(self):
        for price in self:
            text = (price.price_text or "").strip()
            if not DECIMAL_RE.match(text) or to_decimal(text) <= 0:
                raise ValidationError(
                    self.env._("A price is a positive decimal number, like 50000.00.")
                )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("price_text"):
                vals["price_text"] = str(vals["price_text"]).strip().replace(",", "")
            if vals.get("source", "manual") == "manual" and not vals.get("reference"):
                vals["reference"] = self.env.user.name
        return super().create(vals_list)

    @api.depends("coin_id", "quote_currency_id", "price_text", "time")
    def _compute_display_name(self):
        for price in self:
            price.display_name = (
                f"{price.price_text or ''} {price.quote_currency_id.name or ''}/"
                f"{price.coin_id.code or ''} ({price.time or ''})"
            )

    def _crypto_value(self):
        self.ensure_one()
        return to_decimal(self.price_text)

    @api.model
    def _crypto_latest(self, company, coin, at):
        """The latest price of the coin at or before a UTC time (R75, R29)."""
        return self.search(
            [
                ("company_id", "=", company.id),
                ("coin_id", "=", coin.id),
                ("time", "<=", at),
            ],
            order="time desc, id desc",
            limit=1,
        )
