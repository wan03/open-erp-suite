# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R9, "Discard": a generated document that was not presented, with a
reason."""

from odoo import fields, models


class FilingDiscard(models.TransientModel):
    _name = "l10n_do.payroll.filing.discard"
    _description = "Discard a filed document"

    filing_id = fields.Many2one(
        "l10n_do.payroll.filing", required=True, readonly=True, ondelete="cascade"
    )
    reason = fields.Text(required=True)

    def action_confirm(self):
        self.ensure_one()
        self.filing_id._l10n_do_discard(self.reason)
        return {"type": "ir.actions.act_window_close"}
