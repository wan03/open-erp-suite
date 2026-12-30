# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.tools import SQL

from .automation_configuration import MANAGER_GROUP


class AutomationConfigurationStep(models.Model):
    _inherit = "automation.configuration.step"

    goal_kind = fields.Selection(related="configuration_id.goal_kind")
    goal_currency_id = fields.Many2one(
        "res.currency", related="configuration_id.reporting_currency_id"
    )
    # R34
    goal_conversion_count = fields.Integer(
        string="Conversions", compute="_compute_goal_conversion_count"
    )
    goal_revenue = fields.Monetary(
        string="Attributed Revenue",
        compute="_compute_goal_revenue",
        currency_field="goal_currency_id",
        groups=MANAGER_GROUP,
    )

    def _goal_step_ids(self):
        return tuple(
            step.id for step in self if step.id and step.goal_kind != "none"
        )

    @api.depends()
    def _compute_goal_conversion_count(self):
        """R34: participants with an attributed hit credited to the step.
        One query for all the steps."""
        counts = {}
        step_ids = self._goal_step_ids()
        if step_ids:
            self.env["automation.goal.hit"].flush_model()
            self.env.cr.execute(
                SQL(
                    """
                    SELECT configuration_step_id, COUNT(DISTINCT record_id)
                      FROM automation_goal_hit
                     WHERE configuration_step_id IN %s
                       AND attributed
                  GROUP BY configuration_step_id
                    """,
                    step_ids,
                )
            )
            counts = dict(self.env.cr.fetchall())
        for step in self:
            step.goal_conversion_count = counts.get(step.id, 0)

    @api.depends()
    def _compute_goal_revenue(self):
        """R34, R32: attributed revenue credited to the step, each goal
        record counted once within the step. One query."""
        revenue = {}
        step_ids = self._goal_step_ids()
        if step_ids:
            revenue = self.env["automation.configuration"]._goal_revenue_sql(
                "configuration_step_id", step_ids, attributed=True
            )
        for step in self:
            step.goal_revenue = revenue.get(step.id, 0.0)
