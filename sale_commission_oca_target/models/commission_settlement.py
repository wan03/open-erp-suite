# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models


class CommissionSettlement(models.Model):
    _inherit = "commission.settlement"

    settlement_type = fields.Selection(
        selection_add=[("target", "Target plans")],
        ondelete={"target": "set default"},
    )

    def _compute_can_edit(self):
        """R32: settlements of target plans are not edited by hand."""
        targets = self.filtered(lambda s: s.settlement_type == "target")
        targets.update({"can_edit": False})
        return super(CommissionSettlement, self - targets)._compute_can_edit()


class CommissionSettlementLine(models.Model):
    _inherit = "commission.settlement.line"

    target_result_id = fields.Many2one(
        comodel_name="commission.target.result",
        string="Target plan result",
        ondelete="restrict",
        index="btree_not_null",
        readonly=True,
        copy=False,
    )

    @api.depends("target_result_id")
    def _compute_date(self):
        res = super()._compute_date()
        for line in self.filtered("target_result_id"):
            line.date = line.target_result_id.date_end
        return res

    @api.depends("target_result_id")
    def _compute_commission_id(self):
        res = super()._compute_commission_id()
        for line in self.filtered("target_result_id"):
            line.commission_id = line.target_result_id.plan_id.settlement_commission_id
        return res

    @api.depends("target_result_id")
    def _compute_settled_amount(self):
        res = super()._compute_settled_amount()
        for line in self.filtered("target_result_id"):
            line.settled_amount = line.target_result_id.payout_amount
        return res
