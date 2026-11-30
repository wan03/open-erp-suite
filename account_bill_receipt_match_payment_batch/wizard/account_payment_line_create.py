# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.fields import Domain


class AccountPaymentLineCreate(models.TransientModel):
    _inherit = "account.payment.line.create"

    def _prepare_move_line_domain(self):
        """R47: do not propose the journal items of bills on receipt hold."""
        domain = super()._prepare_move_line_domain()
        return domain & Domain("move_id.receipt_check_state", "!=", "hold")
