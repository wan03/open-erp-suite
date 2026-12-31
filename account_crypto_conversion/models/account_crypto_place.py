# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AccountCryptoPlace(models.Model):
    """The places of an exchange account (R52), a protected setting (R62)."""

    _name = "account.crypto.place"
    _inherit = ["account.crypto.place", "account.crypto.protected.mixin"]

    exchange_account_id = fields.Many2one(
        "account.crypto.exchange.account",
        string="Exchange account",
        check_company=True,
        index="btree_not_null",
        ondelete="restrict",
    )

    def _crypto_protected_fields(self):
        return ["exchange_account_id"]

    @api.constrains("exchange_account_id", "coin_id", "kind")
    def _check_exchange_account(self):
        for place in self.filtered("exchange_account_id"):
            if place.kind not in ("exchange", "swap"):
                raise ValidationError(
                    self.env._(
                        "Only a place of kind exchange account or swap service "
                        "belongs to an exchange account."
                    )
                )
            same = place.exchange_account_id.place_ids.filtered(
                lambda other, place=place: other.coin_id == place.coin_id
            )
            if len(same) > 1:
                raise ValidationError(
                    self.env._(
                        "An exchange account has one place per crypto asset (%s).",
                        place.coin_id.code,
                    )
                )

    def write(self, vals):
        if len(self) > 1 and "exchange_account_id" in vals:
            for place in self:
                place.write(vals)
            return True
        if len(self) == 1:
            vals = self._crypto_guarded_write(vals)
            if not vals:
                return True
        return super().write(vals)
