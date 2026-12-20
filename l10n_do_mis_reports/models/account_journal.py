# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class AccountJournal(models.Model):
    _inherit = "account.journal"

    # R13: lines of entries in such journals are left out of the income
    # statement, the cash-flow statement and annex B-1.
    l10n_do_year_end_closing = fields.Boolean(
        string="Year-end closing journal",
        default=False,
        help="Entries of this journal close the fiscal year (they empty the income "
        "and expense accounts). The Dominican income statement, cash-flow statement "
        "and IR-2 annex B-1 leave them out; the balance sheet keeps them.",
    )

    @api.constrains("l10n_do_year_end_closing", "type")
    def _check_l10n_do_year_end_closing(self):
        for journal in self:
            if journal.l10n_do_year_end_closing and journal.type != "general":
                raise ValidationError(
                    self.env._(
                        "Only general journals can be year-end closing journals "
                        "(journal %(journal)s).",
                        journal=journal.display_name,
                    )
                )
