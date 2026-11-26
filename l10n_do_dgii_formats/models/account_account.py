from odoo import fields, models

from ..const import EXPENSE_TYPES


class AccountAccount(models.Model):
    _inherit = "account.account"

    # R23
    l10n_do_dgii_expense_type = fields.Selection(
        EXPENSE_TYPES,
        string="DGII expense type",
        help="Default 606 expense type of bill lines on this account.",
    )
