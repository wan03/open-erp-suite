# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class FsmOrder(models.Model):
    _inherit = "fsm.order"

    worksheet_ids = fields.One2many("fsm.worksheet", "order_id", string="Worksheets")
    worksheet_id = fields.Many2one("fsm.worksheet", compute="_compute_worksheet_id")
    worksheet_template_id = fields.Many2one(
        "fsm.worksheet.template",
        string="Worksheet Template",
        compute="_compute_worksheet_id",
        domain="[('company_id', '=', company_id)]",
    )
    worksheet_line_ids = fields.One2many(
        "fsm.worksheet.line",
        "order_id",
        string="Worksheet",
        domain=[("visible", "=", True)],
    )
    worksheet_log_ids = fields.One2many(
        "fsm.worksheet.answer.log", "order_id", string="Answer History"
    )
    fsm_blocker_count = fields.Integer(string="Pending to complete")

    def _compute_worksheet_id(self):
        for order in self:
            order.worksheet_id = order.worksheet_ids[:1]
            order.worksheet_template_id = order.worksheet_ids[:1].template_id

    def _fsm_completion_blockers(self):
        self.ensure_one()
        return []
