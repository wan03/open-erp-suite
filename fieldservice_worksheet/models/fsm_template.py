# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class FsmTemplate(models.Model):
    _inherit = "fsm.template"

    worksheet_template_id = fields.Many2one(
        "fsm.worksheet.template",
        string="Worksheet Template",
        domain="[('company_id', '=?', company_id)]",
        help="R11: the worksheet copied into orders made from this order template.",
    )
