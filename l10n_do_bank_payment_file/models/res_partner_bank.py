# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import api, fields, models

# R12: the bank's own one-letter codes, used in the file.
ACCOUNT_TYPE_CODES = {"savings": "S", "current": "C"}


class ResPartnerBank(models.Model):
    _inherit = "res.partner.bank"

    l10n_do_account_type = fields.Selection(
        selection=[("savings", "Savings"), ("current", "Current")],
        string="Dominican Account Type",
        help="Kind of account at a Dominican bank, which bank payment files must "
        "state.",
    )
    l10n_do_show_account_type = fields.Boolean(
        compute="_compute_l10n_do_show_account_type"
    )

    @api.depends("bank_id.country", "company_id.country_id")
    @api.depends_context("company")
    def _compute_l10n_do_show_account_type(self):
        """R13: for accounts at a Dominican bank, or of a Dominican company."""
        for account in self:
            company = account.company_id or self.env.company
            account.l10n_do_show_account_type = (
                account.bank_id.country.code == "DO" or company.country_id.code == "DO"
            )

    def _l10n_do_account_type_code(self):
        self.ensure_one()
        return ACCOUNT_TYPE_CODES.get(self.l10n_do_account_type, "")
