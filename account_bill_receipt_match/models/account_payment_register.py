# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    @api.model
    def default_get(self, fields):
        res = super().default_get(fields)
        # R25, R26: whichever way the wizard is opened, the lines to pay must
        # not belong to a bill on receipt hold.
        line_commands = res.get("line_ids") or []
        line_ids = []
        for command in line_commands:
            if isinstance(command, (list, tuple)) and command[0] == 6:
                line_ids += list(command[2])
        if line_ids:
            self.env["account.move.line"].browse(
                line_ids
            ).move_id._receipt_check_payable()
        return res
