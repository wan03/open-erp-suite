# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.account_crypto_ledger.models.account_crypto_place import NETWORKS


class PaymentProviderCryptoPlace(models.Model):
    """Where a provider's coin payments are held: "<coin>:<network>" to a
    place of the provider's company (spec R41)."""

    _name = "payment.provider.crypto.place"
    _description = "Crypto asset place of a payment provider"
    _order = "provider_id, place_key"
    _check_company_auto = True

    provider_id = fields.Many2one(
        "payment.provider", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="provider_id.company_id", store=True)
    coin_id = fields.Many2one(
        "account.crypto.coin", string="Crypto asset", required=True
    )
    network = fields.Selection(NETWORKS, required=True)
    place_key = fields.Char(
        string="Key",
        compute="_compute_place_key",
        store=True,
        help="The key a provider module gives with each payment: the crypto "
        "asset's code and the network, as in BTC:lightning.",
    )
    place_id = fields.Many2one(
        "account.crypto.place",
        string="Place",
        required=True,
        check_company=True,
        domain="[('coin_id', '=', coin_id)]",
    )

    _provider_key_unique = models.Constraint(
        "UNIQUE(provider_id, place_key)",
        "A provider has one place per crypto asset and network.",
    )

    @api.depends("coin_id.code", "network")
    def _compute_place_key(self):
        for row in self:
            row.place_key = (
                f"{row.coin_id.code}:{row.network}"
                if row.coin_id and row.network
                else False
            )

    @api.constrains("coin_id", "place_id")
    def _check_place_coin(self):
        for row in self:
            if row.place_id.coin_id != row.coin_id:
                raise ValidationError(
                    self.env._("The place must hold the row's crypto asset.")
                )
