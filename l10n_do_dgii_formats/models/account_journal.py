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

    # Issue #163: Dominican bank and cash payments are booked when they are made
    # (see account.payment.method.line._l10n_do_dgii_needs_outstanding_account).
    # The computes cover journals edited in a form, before they are saved.
    def _compute_inbound_payment_method_line_ids(self):
        res = super()._compute_inbound_payment_method_line_ids()
        self.inbound_payment_method_line_ids._l10n_do_dgii_set_outstanding_account()
        return res

    def _compute_outbound_payment_method_line_ids(self):
        res = super()._compute_outbound_payment_method_line_ids()
        self.outbound_payment_method_line_ids._l10n_do_dgii_set_outstanding_account()
        return res

    @api.model
    def _l10n_do_dgii_set_outstanding_accounts(self, companies):
        """Issue #163: the bank and cash payment method lines of `companies` that
        name no outstanding account get one."""
        journals = self.with_context(active_test=False).search(
            [("company_id", "in", companies.ids), ("type", "in", ("bank", "cash"))]
        )
        (
            journals.inbound_payment_method_line_ids
            | journals.outbound_payment_method_line_ids
        )._l10n_do_dgii_set_outstanding_account()
