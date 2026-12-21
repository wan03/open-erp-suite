# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo import api, fields, models

from ..const import CHANNELS, FILE_METHOD_CODES


class AccountPaymentMethodLine(models.Model):
    _inherit = "account.payment.method.line"

    l10n_do_transaction_type = fields.Selection(
        selection=[("PP", "Supplier payment (PP)"), ("PN", "Payroll (PN)")],
        string="File Transaction Type",
        default="PP",
        help="Kind of batch declared in the header of the bank file.",
    )
    l10n_do_channel = fields.Selection(
        selection=CHANNELS,
        string="Default Interbank Channel",
        default="ach",
        help="How payments to accounts at other banks travel by default: ACH "
        "batches or instant payments (LBTR). Each payment order can change it.",
    )

    @api.depends("payment_method_id")
    def _compute_default_date_prefered(self):
        """R19: a bank file has a single execution date."""
        res = super()._compute_default_date_prefered()
        for line in self:
            if line.payment_method_id.code in FILE_METHOD_CODES:
                line.default_date_prefered = "fixed"
        return res
