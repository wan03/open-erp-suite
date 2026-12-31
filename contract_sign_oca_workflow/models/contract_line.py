# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

# R130: what a line says on the contract, including its dates (a renewal moves
# the end date). Invoicing dates (last invoiced, next invoice) are not part of
# the document sent to sign.
WATCHED_LINE_FIELDS = {
    "product_id",
    "name",
    "quantity",
    "uom_id",
    "automatic_price",
    "specific_price",
    "price_unit",
    "discount",
    "date_start",
    "date_end",
    "recurring_rule_type",
    "recurring_interval",
    "recurring_invoicing_type",
    "display_type",
    "sequence",
    "is_canceled",
}


class ContractLine(models.Model):
    _inherit = "contract.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.contract_id._sign_workflow_lines_changed()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if WATCHED_LINE_FIELDS & set(vals):
            self.contract_id._sign_workflow_lines_changed()
        return result

    def unlink(self):
        contracts = self.contract_id
        result = super().unlink()
        contracts.exists()._sign_workflow_lines_changed()
        return result
