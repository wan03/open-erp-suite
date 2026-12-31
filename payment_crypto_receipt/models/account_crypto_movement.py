# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class AccountCryptoMovement(models.Model):
    _inherit = "account.crypto.movement"

    payment_transaction_id = fields.Many2one(
        "payment.transaction",
        string="Payment transaction",
        index="btree_not_null",
        readonly=True,
        copy=False,
    )
    crypto_provider_id = fields.Many2one(
        "payment.provider", string="Payment provider", readonly=True, copy=False
    )
    crypto_payment_ref = fields.Char(
        string="Provider payment reference",
        readonly=True,
        copy=False,
        help="The provider's reference of the payment this movement records; a "
        "provider payment is recorded only once.",
    )

    _crypto_payment_unique = models.UniqueIndex(
        "(crypto_provider_id, crypto_payment_ref) "
        "WHERE crypto_payment_ref IS NOT NULL AND state != 'cancelled'",
        "This provider payment is already recorded.",
    )

    @api.model
    def _selection_document_models(self):
        return super()._selection_document_models() + [
            ("payment.transaction", self.env._("Payment transaction"))
        ]
