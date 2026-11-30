# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "mail.whatsapp.document.mixin"]

    @api.depends("move_type", "state")
    @api.depends_context("uid", "allowed_company_ids")
    def _compute_whatsapp_available(self):
        """R60: customer invoices and credit notes that are not cancelled."""
        result = super()._compute_whatsapp_available()
        for move in self:
            if move.move_type not in ("out_invoice", "out_refund") or (
                move.state == "cancel"
            ):
                move.whatsapp_available = False
        return result
