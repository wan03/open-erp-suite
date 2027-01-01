# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    @api.ondelete(at_uninstall=False)
    def _unlink_except_retained_worksheet_photo(self):
        """R30: a worksheet's photos are kept as long as the worksheet."""
        if self.env.su:
            return
        line_ids = [
            attachment.res_id
            for attachment in self.sudo()
            if attachment.res_model == "fsm.worksheet.line" and attachment.res_id
        ]
        if line_ids:
            lines = self.env["fsm.worksheet.line"].sudo().browse(line_ids).exists()
            lines.order_id.with_env(self.env)._fsm_check_worksheet_retention()
