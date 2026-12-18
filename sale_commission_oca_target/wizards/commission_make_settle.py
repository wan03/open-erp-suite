# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class CommissionMakeSettle(models.TransientModel):
    _inherit = "commission.make.settle"

    settlement_type = fields.Selection(
        selection_add=[("target", "Target plans")],
        ondelete={"target": "cascade"},
    )

    def _get_target_results(self):
        """R33: results to settle of the selected agents (all agents if none),
        on confirmed or closed plans, whose period ended before the date."""
        self.ensure_one()
        domain = [
            ("state", "=", "to_settle"),
            ("plan_id.state", "in", ("confirmed", "closed")),
            ("date_end", "<", self.date_to),
        ]
        if self.agent_ids:
            domain.append(("payee_id", "in", self.agent_ids.ids))
        else:
            domain.append(("payee_id.agent", "=", True))
        return self.env["commission.target.result"].search(domain)

    def action_settle(self):
        """Target results are settled by the period of their plan, not by the
        agent's settlement frequency (R33, R34)."""
        if self.settlement_type != "target":
            return super().action_settle()
        self.ensure_one()
        results = self._get_target_results()
        settlements = results._settle(self.date_to)
        return results._settlements_action(settlements)
