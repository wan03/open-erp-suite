from odoo import api, fields, models

from ..const import JOURNAL_METHOD_DEFAULTS, JOURNAL_METHODS


class AccountJournal(models.Model):
    _inherit = "account.journal"

    # R41
    l10n_do_dgii_payment_method = fields.Selection(
        JOURNAL_METHODS,
        string="DGII payment method",
        compute="_compute_l10n_do_dgii_payment_method",
        store=True,
        readonly=False,
        help="How payments through this journal are reported in DGII's 606 and 607.",
    )

    @api.depends("type")
    def _compute_l10n_do_dgii_payment_method(self):
        for journal in self:
            if journal.l10n_do_dgii_payment_method:
                continue
            journal.l10n_do_dgii_payment_method = JOURNAL_METHOD_DEFAULTS.get(
                journal.type, False
            )
