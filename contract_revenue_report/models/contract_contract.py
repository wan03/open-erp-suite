# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ContractContract(models.Model):
    _inherit = "contract.contract"

    revenue_month_count = fields.Integer(
        string="Revenue history",
        compute="_compute_revenue_month_count",
        groups="account.group_account_invoice",
    )

    def _compute_revenue_month_count(self):
        counts = dict(
            self.env["contract.revenue.month"]._read_group(
                [("contract_id", "in", self.ids)], ["contract_id"], ["__count"]
            )
        )
        for contract in self:
            contract.revenue_month_count = counts.get(contract, 0)

    def action_view_revenue_months(self):
        """R16: the contract's revenue rows, in the list view."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "contract_revenue_report.contract_revenue_month_action"
        )
        list_view = self.env.ref("contract_revenue_report.contract_revenue_month_list")
        action.update(
            name=self.env._("Revenue history of %(contract)s", contract=self.name),
            domain=[("contract_id", "=", self.id)],
            views=[(list_view.id, "list")],
            view_mode="list",
            context={},
        )
        return action
