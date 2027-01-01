# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class PaymentProvider(models.Model):
    _inherit = "payment.provider"

    crypto_place_ids = fields.One2many(
        "payment.provider.crypto.place",
        "provider_id",
        string="Crypto assets",
        help="Where the crypto assets received through this provider are held, "
        "per crypto asset and network.",
    )

    def _crypto_place_for(self, place_key):
        """The place mapped to a "<coin>:<network>" key (R41), or an empty
        recordset."""
        self.ensure_one()
        return (
            self.crypto_place_ids.filtered(lambda row: row.place_key == place_key)[
                :1
            ].place_id
            or self.env["account.crypto.place"]
        )
