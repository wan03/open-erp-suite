# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_compare


class CommissionTargetPlanLineMixin(models.AbstractModel):
    """Configuration lines of a plan: locked with the plan (R8)."""

    _name = "commission.target.plan.line.mixin"
    _description = "Configuration line of a commission target plan"

    plan_id = fields.Many2one(
        comodel_name="commission.target.plan",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="plan_id.company_id", store=True)

    @api.model_create_multi
    def create(self, vals_list):
        plan_ids = {vals.get("plan_id") for vals in vals_list if vals.get("plan_id")}
        self.env["commission.target.plan"].browse(plan_ids)._check_editable()
        return super().create(vals_list)

    def write(self, vals):
        self.plan_id._check_editable()
        if vals.get("plan_id"):
            self.plan_id.browse(vals["plan_id"])._check_editable()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_plan_editable(self):
        self.plan_id.exists()._check_editable()


class CommissionTargetPlanPeriod(models.Model):
    _name = "commission.target.plan.period"
    _inherit = "commission.target.plan.line.mixin"
    _description = "Period of a commission target plan"
    _order = "plan_id, date_start"

    name = fields.Char(string="Period", required=True)
    date_start = fields.Date(string="Start date", required=True)
    date_end = fields.Date(string="End date", required=True)
    target = fields.Float(digits="Account")

    @api.constrains("target")
    def _check_target(self):
        if any(period.target < 0 for period in self):
            raise ValidationError(self.env._("A target cannot be negative."))


class CommissionTargetPlanMeasure(models.Model):
    _name = "commission.target.plan.measure"
    _inherit = "commission.target.plan.line.mixin"
    _description = "Measure of a commission target plan"
    _order = "plan_id, sequence, id"

    sequence = fields.Integer(default=10)
    kind = fields.Selection(
        selection=[
            ("invoiced_amount", "Untaxed amount invoiced"),
            ("invoiced_qty", "Quantity invoiced"),
            ("invoiced_margin", "Margin invoiced"),
            ("ordered_amount", "Untaxed amount ordered"),
            ("ordered_qty", "Quantity ordered"),
        ],
        required=True,
    )
    factor = fields.Float(default=1.0, digits=(16, 4))
    product_ids = fields.Many2many(
        comodel_name="product.product",
        string="Products",
        help="Count only these products (or the categories below). Empty: no filter.",
    )
    categ_ids = fields.Many2many(
        comodel_name="product.category",
        string="Product categories",
        help="Count only products of these categories or of their "
        "subcategories (or the products above). Empty: no filter.",
    )

    def _is_invoice_measure(self):
        return self.kind.startswith("invoiced_")

    def _get_line_filter(self):
        """Return a function telling whether a product passes the filters (R15)."""
        self.ensure_one()
        if not self.product_ids and not self.categ_ids:
            return lambda product: True
        products = set(self.product_ids.ids)
        categories = set()
        if self.categ_ids:
            categories = set(
                self.env["product.category"]
                .sudo()
                .search([("id", "child_of", self.categ_ids.ids)])
                .ids
            )
        return lambda product: (
            product.id in products or product.categ_id.id in categories
        )


class CommissionTargetPlanLevel(models.Model):
    _name = "commission.target.plan.level"
    _inherit = "commission.target.plan.line.mixin"
    _description = "Payout curve point of a commission target plan"
    _order = "plan_id, completion"

    completion = fields.Float(
        string="Completion (%)", digits=(16, 2), help="Share of the target reached."
    )
    payout_rate = fields.Float(
        string="Payout (%)", digits=(16, 2), help="Share of the full payout paid."
    )

    @api.constrains("completion", "payout_rate", "plan_id")
    def _check_values(self):
        """R20: no negative value, one point per completion on a plan."""
        for level in self:
            if level.completion < 0 or level.payout_rate < 0:
                raise ValidationError(
                    self.env._(
                        "The completion and payout of a curve point cannot be negative."
                    )
                )
            same = level.plan_id.level_ids.filtered(
                lambda other, level=level: other != level
                and float_compare(other.completion, level.completion, 2) == 0
            )
            if same:
                raise ValidationError(
                    self.env._(
                        "The payout curve of %(plan)s has two points at "
                        "%(completion)s %%.",
                        plan=level.plan_id.name,
                        completion=level.completion,
                    )
                )


class CommissionTargetPlanParticipant(models.Model):
    _name = "commission.target.plan.participant"
    _inherit = "commission.target.plan.line.mixin"
    _description = "Participant of a commission target plan"
    _order = "plan_id, id"

    participant_kind = fields.Selection(related="plan_id.participant_kind")
    agent_id = fields.Many2one(
        comodel_name="res.partner",
        domain=[("agent", "=", True)],
        ondelete="restrict",
        index=True,
    )
    team_id = fields.Many2one(
        comodel_name="crm.team",
        string="Sales team",
        ondelete="restrict",
        index=True,
    )
    payee_id = fields.Many2one(
        comodel_name="res.partner",
        domain=[("agent", "=", True)],
        compute="_compute_payee_id",
        store=True,
        readonly=False,
        ondelete="restrict",
        help="Agent who is paid the payout of this participant.",
    )
    currency_id = fields.Many2one(related="plan_id.currency_id")
    full_payout = fields.Monetary(
        string="Full payout override",
        currency_field="currency_id",
        help="Leave empty to use the plan's full payout.",
    )
    date_start = fields.Date(string="Start date", help="Empty: from the start.")
    date_end = fields.Date(string="End date", help="Empty: to the end.")

    _unique_agent = models.Constraint(
        "UNIQUE(plan_id, agent_id)",
        "An agent can be only once on a plan.",
    )
    _unique_team = models.Constraint(
        "UNIQUE(plan_id, team_id)",
        "A sales team can be only once on a plan.",
    )

    @api.depends("agent_id", "team_id", "plan_id.participant_kind")
    def _compute_payee_id(self):
        """R18: the agent itself, or the team leader's contact when an agent."""
        for participant in self:
            if participant.plan_id.participant_kind == "team":
                leader = participant.team_id.user_id.partner_id
                participant.payee_id = leader if leader.agent else False
            else:
                participant.payee_id = participant.agent_id

    @api.depends("agent_id", "team_id")
    def _compute_display_name(self):
        for participant in self:
            participant.display_name = (
                participant.team_id.display_name
                if participant.team_id
                else participant.agent_id.display_name
            ) or ""

    @api.constrains("date_start", "date_end")
    def _check_dates(self):
        for participant in self:
            if (
                participant.date_start
                and participant.date_end
                and participant.date_end < participant.date_start
            ):
                raise ValidationError(
                    self.env._(
                        "%(name)s: the end date must be on or after the start date.",
                        name=participant.display_name,
                    )
                )

    def _get_users(self):
        """Internal users whose contact is the participant's agent (R6, R14)."""
        self.ensure_one()
        if not self.agent_id:
            return self.env["res.users"]
        return (
            self.env["res.users"]
            .sudo()
            .search([("partner_id", "=", self.agent_id.id), ("share", "=", False)])
        )

    def _is_active_in(self, period):
        """R19: the period overlaps the participant's dates."""
        self.ensure_one()
        return (not self.date_start or self.date_start <= period.date_end) and (
            not self.date_end or self.date_end >= period.date_start
        )

    def _get_full_payout(self):
        self.ensure_one()
        return self.full_payout or self.plan_id.full_payout
