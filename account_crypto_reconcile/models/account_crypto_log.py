# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class AccountCryptoLog(models.Model):
    _inherit = "account.crypto.log"

    kind = fields.Selection(
        selection_add=[("reconciliation", "Reconciliation with a source")],
        ondelete={"reconciliation": "cascade"},
    )
