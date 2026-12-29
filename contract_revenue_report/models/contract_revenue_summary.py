# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models, tools
from odoo.exceptions import AccessError
from odoo.tools import SQL


class ContractRevenueSummary(models.Model):
    """Month summary (R9): the revenue rows of one company and month added up,
    with counts and rates. A read-only database view."""

    _name = "contract.revenue.summary"
    _description = "Recurring revenue by month"
    _auto = False
    _order = "month desc, company_id"
    _rec_name = "month"

    month = fields.Date(readonly=True)
    month_label = fields.Char(string="Period", readonly=True)
    month_status = fields.Selection(
        selection=[("closed", "Closed"), ("in_progress", "In progress")],
        string="Status",
        readonly=True,
    )
    in_progress = fields.Boolean(readonly=True)
    company_id = fields.Many2one(comodel_name="res.company", readonly=True)
    currency_id = fields.Many2one(comodel_name="res.currency", readonly=True)
    opening_mrr = fields.Monetary(string="Opening MRR", readonly=True)
    new_mrr = fields.Monetary(string="New", readonly=True)
    expansion_mrr = fields.Monetary(string="Expansion", readonly=True)
    reactivation_mrr = fields.Monetary(string="Reactivation", readonly=True)
    contraction_mrr = fields.Monetary(string="Contraction", readonly=True)
    churn_mrr = fields.Monetary(string="Churn", readonly=True)
    currency_effect = fields.Monetary(readonly=True)
    closing_mrr = fields.Monetary(string="Closing MRR", readonly=True)
    arr = fields.Monetary(string="ARR", readonly=True)
    active_opening_count = fields.Integer(
        string="Contracts active at opening", readonly=True
    )
    new_count = fields.Integer(string="New contracts", readonly=True)
    reactivated_count = fields.Integer(string="Reactivated contracts", readonly=True)
    churned_count = fields.Integer(string="Churned contracts", readonly=True)
    active_closing_count = fields.Integer(
        string="Contracts active at close", readonly=True
    )
    # R9, R17: rates cannot be added across months or companies, and are left
    # empty (rates_available false) when the opening MRR is 0.
    rates_available = fields.Boolean(readonly=True)
    gross_mrr_churn_rate = fields.Float(
        string="Gross MRR churn %", digits=(16, 2), readonly=True, aggregator=None
    )
    contract_churn_rate = fields.Float(
        string="Contract churn %", digits=(16, 2), readonly=True, aggregator=None
    )
    net_retention_rate = fields.Float(
        string="Net revenue retention %",
        digits=(16, 2),
        readonly=True,
        aggregator=None,
    )
    computed_at = fields.Datetime(
        string="Last computed",
        related="company_id.contract_revenue_computed_at",
    )

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            SQL(
                """
CREATE OR REPLACE VIEW %(table)s AS (
    SELECT
        s.*,
        CASE WHEN s.in_progress THEN 'in_progress' ELSE 'closed' END
            AS month_status,
        s.opening_mrr > 0 AS rates_available,
        CASE WHEN s.opening_mrr > 0 THEN ROUND(
            -(s.churn_mrr + s.contraction_mrr) * 100 / s.opening_mrr, 2
        ) END AS gross_mrr_churn_rate,
        CASE WHEN s.opening_mrr > 0 AND s.active_opening_count > 0 THEN ROUND(
            s.churned_count * 100.0 / s.active_opening_count, 2
        ) END AS contract_churn_rate,
        CASE WHEN s.opening_mrr > 0 THEN ROUND(
            (s.opening_mrr + s.expansion_mrr + s.contraction_mrr + s.churn_mrr)
            * 100 / s.opening_mrr, 2
        ) END AS net_retention_rate
    FROM (
        SELECT
            MIN(r.id) AS id,
            r.company_id,
            r.month,
            TO_CHAR(r.month, 'YYYY-MM') AS month_label,
            MIN(r.company_currency_id) AS currency_id,
            BOOL_OR(r.in_progress) AS in_progress,
            SUM(r.opening_mrr_company) AS opening_mrr,
            COALESCE(SUM(r.movement_company) FILTER (WHERE r.kind = 'new'), 0)
                AS new_mrr,
            COALESCE(SUM(r.movement_company) FILTER (WHERE r.kind = 'expansion'), 0)
                AS expansion_mrr,
            COALESCE(SUM(r.movement_company) FILTER (WHERE r.kind = 'reactivation'), 0)
                AS reactivation_mrr,
            COALESCE(SUM(r.movement_company) FILTER (WHERE r.kind = 'contraction'), 0)
                AS contraction_mrr,
            COALESCE(SUM(r.movement_company) FILTER (WHERE r.kind = 'churn'), 0)
                AS churn_mrr,
            SUM(r.currency_effect) AS currency_effect,
            SUM(r.closing_mrr_company) AS closing_mrr,
            12 * SUM(r.closing_mrr_company) AS arr,
            COUNT(*) FILTER (WHERE r.opening_mrr > 0) AS active_opening_count,
            COUNT(*) FILTER (WHERE r.kind = 'new') AS new_count,
            COUNT(*) FILTER (WHERE r.kind = 'reactivation') AS reactivated_count,
            COUNT(*) FILTER (WHERE r.kind = 'churn') AS churned_count,
            COUNT(*) FILTER (WHERE r.closing_mrr > 0) AS active_closing_count
        FROM contract_revenue_month r
        GROUP BY r.company_id, r.month
    ) s
)
""",
                table=SQL.identifier(self._table),
            )
        )

    def action_open_summary(self):
        """R14: open the month summary, grouped by company when the user works
        in more than one company."""
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "contract_revenue_report.contract_revenue_summary_action"
        )
        context = {}
        if len(self.env.companies) > 1:
            context["group_by"] = ["company_id"]
        action["context"] = context
        return action

    def action_recompute(self):
        """R10, R49: recompute the user's companies as of today. Account managers
        only."""
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._(
                    "Only accounting administrators can recompute recurring revenue."
                )
            )
        self.env.companies._contract_revenue_compute()
        return {"type": "ir.actions.client", "tag": "soft_reload"}
