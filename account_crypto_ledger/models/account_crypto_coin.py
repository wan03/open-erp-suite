# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .crypto_tools import format_quantity, parse_quantity

CODE_RE = re.compile(r"^[A-Z0-9]{1,10}$")


class AccountCryptoCoin(models.Model):
    """A crypto asset the business can hold (spec R6, R8)."""

    _name = "account.crypto.coin"
    _description = "Crypto asset"
    _order = "code"
    _rec_name = "code"

    code = fields.Char(required=True)
    name = fields.Char(required=True, translate=True)
    decimals = fields.Integer(
        required=True,
        default=8,
        help="Decimals of the smallest unit: 8 for BTC, 6 for USDT, 12 for XMR.",
    )
    active = fields.Boolean(default=True)

    _code_unique = models.Constraint(
        "UNIQUE(code)", "A crypto asset with this code already exists."
    )

    @api.constrains("code", "decimals")
    def _check_code_decimals(self):
        for coin in self:
            if not CODE_RE.match(coin.code or ""):
                raise ValidationError(
                    self.env._(
                        "The code of a crypto asset has 1 to 10 upper-case letters "
                        "or digits."
                    )
                )
            if not 0 <= coin.decimals <= 18:
                raise ValidationError(
                    self.env._("A crypto asset has 0 to 18 decimals.")
                )

    @api.depends("code", "name")
    def _compute_display_name(self):
        for coin in self:
            coin.display_name = coin.code or ""

    def _crypto_parse(self, text):
        """Atomic units from a quantity typed in coin units."""
        self.ensure_one()
        try:
            return parse_quantity(text, self.decimals)
        except ValueError as error:
            raise ValidationError(
                self.env._(
                    "%(qty)s is not a valid quantity of %(coin)s (at most %(dec)s "
                    "decimals).",
                    qty=text,
                    coin=self.code,
                    dec=self.decimals,
                )
            ) from error

    def _crypto_format(self, atomic):
        self.ensure_one()
        return format_quantity(atomic, self.decimals)


class AccountCryptoCoinSetting(models.Model):
    """What the company does with what it receives of a coin (R45)."""

    _name = "account.crypto.coin.setting"
    _description = "Crypto asset setting of a company"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    coin_id = fields.Many2one("account.crypto.coin", required=True)
    on_receipt = fields.Selection(
        [("hold", "Hold")],
        string="On receipt",
        required=True,
        default="hold",
    )

    _company_coin_unique = models.Constraint(
        "UNIQUE(company_id, coin_id)",
        "A company has one setting per crypto asset.",
    )
