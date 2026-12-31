# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    crypto_movement_id = fields.Many2one(
        "account.crypto.movement",
        string="Crypto movement",
        index="btree_not_null",
        readonly=True,
        copy=True,
        help="The crypto movement whose holding or adjustment amount this item "
        "books (spec R6, R22).",
    )
