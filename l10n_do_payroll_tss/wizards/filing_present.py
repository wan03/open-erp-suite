# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R8, "Mark as presented": the date the document was presented and its
reference."""

from odoo import fields, models


class FilingPresent(models.TransientModel):
    _name = "l10n_do.payroll.filing.present"
    _description = "Mark a filed document as presented"

    filing_id = fields.Many2one(
        "l10n_do.payroll.filing", required=True, readonly=True, ondelete="cascade"
    )
    date = fields.Date(
        string="Date presented",
        required=True,
        default=lambda self: fields.Date.context_today(self),
    )
    reference = fields.Char(
        help="For example the number SUIR or the Ministry's portal showed."
    )

    def action_confirm(self):
        self.ensure_one()
        self.filing_id._l10n_do_mark_presented(self.date, self.reference)
        return {"type": "ir.actions.act_window_close"}
