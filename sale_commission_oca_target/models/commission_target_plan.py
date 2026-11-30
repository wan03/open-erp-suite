# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

FREQUENCY_MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}
# Safety net for half-typed dates in the form (100 years of months).
MAX_PERIODS = 1200

# Fields that cannot change while a plan is confirmed or closed (R8).
LOCKED_FIELDS = {
    "company_id",
    "participant_kind",
    "credit_rule",
    "date_start",
    "date_end",
    "frequency",
    "full_payout",
    "settlement_commission_id",
    "period_ids",
    "measure_ids",
    "level_ids",
    "participant_ids",
}
LOCKED_STATES = ("confirmed", "closed")


def _period_start(day, frequency):
    """First day of the calendar period of ``frequency`` that contains ``day``."""
    months = FREQUENCY_MONTHS[frequency]
    month = (day.month - 1) // months * months + 1
    return date(day.year, month, 1)


def _period_end(start, frequency):
    return start + relativedelta(months=FREQUENCY_MONTHS[frequency], days=-1)


def _period_label(start, frequency):
    if frequency == "monthly":
        return f"{start.year}-{start.month:02d}"
    if frequency == "quarterly":
        return f"{start.year} Q{(start.month - 1) // 3 + 1}"
    return str(start.year)


class CommissionTargetPlan(models.Model):
    _name = "commission.target.plan"
    _description = "Commission target plan"
    _inherit = ["mail.thread"]
    _order = "date_start desc, id desc"

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        default=lambda self: self.env.company,
        tracking=True,
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    participant_kind = fields.Selection(
        selection=[("agent", "Agents"), ("team", "Sales teams")],
        string="Participants",
        required=True,
        default="agent",
        tracking=True,
    )
    credit_rule = fields.Selection(
        selection=[
            ("agent_line", "Commission agents of the lines"),
            ("salesperson", "Salesperson of the document"),
        ],
        string="Credit",
        required=True,
        default="agent_line",
        tracking=True,
        help="Which documents count for an agent: the lines where the agent is "
        "one of the commission agents, or the documents whose salesperson is a "
        "user of the agent's contact.",
    )
    date_start = fields.Date(string="Start date", required=True, tracking=True)
    date_end = fields.Date(string="End date", required=True, tracking=True)
    frequency = fields.Selection(
        selection=[
            ("monthly", "Monthly"),
            ("quarterly", "Quarterly"),
            ("yearly", "Yearly"),
        ],
        required=True,
        default="quarterly",
        tracking=True,
    )
    full_payout = fields.Monetary(
        currency_field="currency_id",
        tracking=True,
        help="Amount paid at a payout rate of 100 %.",
    )
    settlement_commission_id = fields.Many2one(
        comodel_name="commission",
        string="Settlement label",
        required=True,
        default=lambda self: self._default_settlement_commission(),
        help="Commission type written on the settlement lines of this plan. "
        "Its percentage is not used.",
    )
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
            ("closed", "Closed"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        default="draft",
        readonly=True,
        copy=False,
        tracking=True,
    )
    period_ids = fields.One2many(
        comodel_name="commission.target.plan.period",
        inverse_name="plan_id",
        string="Periods",
        compute="_compute_period_ids",
        store=True,
        readonly=False,
        copy=True,
    )
    measure_ids = fields.One2many(
        comodel_name="commission.target.plan.measure",
        inverse_name="plan_id",
        string="Measures",
        copy=True,
    )
    level_ids = fields.One2many(
        comodel_name="commission.target.plan.level",
        inverse_name="plan_id",
        string="Payout curve",
        copy=True,
        default=lambda self: self._default_level_ids(),
    )
    participant_ids = fields.One2many(
        comodel_name="commission.target.plan.participant",
        inverse_name="plan_id",
        string="Participants list",
        copy=True,
    )
    result_ids = fields.One2many(
        comodel_name="commission.target.result",
        inverse_name="plan_id",
        string="Results",
        copy=False,
    )
    result_count = fields.Integer(compute="_compute_result_count")
    to_settle_count = fields.Integer(compute="_compute_result_count")

    @api.model
    def _default_settlement_commission(self):
        return self.env.ref(
            "sale_commission_oca_target.commission_target_plan_payout",
            raise_if_not_found=False,
        )

    @api.model
    def _default_level_ids(self):
        """R5: a new plan pays nothing at 0 % and the full payout at 100 %."""
        return [
            Command.create({"completion": 0.0, "payout_rate": 0.0}),
            Command.create({"completion": 100.0, "payout_rate": 100.0}),
        ]

    # ------------------------------------------------------------------
    # Periods (R2, R3)
    # ------------------------------------------------------------------
    def _get_period_ranges(self):
        """Return [(start, end, label)] of the calendar periods of the plan."""
        self.ensure_one()
        if not (self.date_start and self.date_end and self.frequency):
            return []
        ranges = []
        start = _period_start(self.date_start, self.frequency)
        while start <= self.date_end and len(ranges) < MAX_PERIODS:
            end = _period_end(start, self.frequency)
            ranges.append((start, end, _period_label(start, self.frequency)))
            start = end + relativedelta(days=1)
        return ranges

    @api.depends("date_start", "date_end", "frequency")
    def _compute_period_ids(self):
        """R3: one period per calendar period; same dates keep their target."""
        for plan in self:
            kept = plan.period_ids.browse()
            commands = []
            old = {(p.date_start, p.date_end): p for p in plan.period_ids}
            for start, end, label in plan._get_period_ranges():
                period = old.pop((start, end), None)
                if period:
                    kept |= period
                else:
                    commands.append(
                        Command.create(
                            {
                                "date_start": start,
                                "date_end": end,
                                "name": label,
                                "target": 0.0,
                            }
                        )
                    )
            commands = [Command.unlink(p.id) for p in old.values()] + commands
            if commands:
                plan.period_ids = commands

    @api.constrains("date_start", "date_end", "frequency")
    def _check_dates(self):
        """R2: the dates are the bounds of calendar periods of the frequency."""
        for plan in self:
            if plan.date_end < plan.date_start:
                raise ValidationError(
                    self.env._(
                        "Plan %(plan)s: the end date must be on or after the start "
                        "date.",
                        plan=plan.name,
                    )
                )
            if plan.date_start != _period_start(plan.date_start, plan.frequency):
                raise ValidationError(
                    self.env._(
                        "Plan %(plan)s: the start date must be the first day of a "
                        "calendar %(period)s.",
                        plan=plan.name,
                        period=plan._period_word(),
                    )
                )
            end_start = _period_start(plan.date_end, plan.frequency)
            if plan.date_end != _period_end(end_start, plan.frequency):
                raise ValidationError(
                    self.env._(
                        "Plan %(plan)s: the end date must be the last day of a "
                        "calendar %(period)s.",
                        plan=plan.name,
                        period=plan._period_word(),
                    )
                )

    def _period_word(self):
        return {
            "monthly": self.env._("month"),
            "quarterly": self.env._("quarter"),
            "yearly": self.env._("year"),
        }[self.frequency]

    # ------------------------------------------------------------------
    # Counters
    # ------------------------------------------------------------------
    @api.depends("result_ids.state")
    def _compute_result_count(self):
        for plan in self:
            plan.result_count = len(plan.result_ids)
            plan.to_settle_count = len(
                plan.result_ids.filtered(lambda r: r.state == "to_settle")
            )

    # ------------------------------------------------------------------
    # Lock (R8)
    # ------------------------------------------------------------------
    def _check_editable(self):
        locked = self.filtered(lambda p: p.state in LOCKED_STATES)
        if locked:
            raise ValidationError(
                self.env._(
                    "The plan %(plans)s is confirmed or closed: set it back to draft "
                    "before changing its configuration.",
                    plans=", ".join(locked.mapped("name")),
                )
            )

    def write(self, vals):
        if LOCKED_FIELDS.intersection(vals):
            self._check_editable()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_if_draft(self):
        if any(plan.state not in ("draft", "cancelled") for plan in self):
            raise UserError(self.env._("Only draft or cancelled plans can be deleted."))

    def copy_data(self, default=None):
        """R12: the copy is a new draft named "<name> (copy)"."""
        vals_list = super().copy_data(default=default)
        if "name" not in (default or {}):
            for plan, vals in zip(self, vals_list, strict=True):
                vals["name"] = self.env._("%s (copy)", plan.name)
        return vals_list

    # ------------------------------------------------------------------
    # Life cycle (R6, R7, R9, R10, R11)
    # ------------------------------------------------------------------
    def _get_confirm_problems(self):
        """Return the list of reasons why the plan cannot be confirmed (R6)."""
        self.ensure_one()
        problems = []
        if not self.measure_ids:
            problems.append(self.env._("Add at least one measure."))
        if not self.level_ids:
            problems.append(self.env._("Add at least one point to the payout curve."))
        if not self.participant_ids:
            problems.append(self.env._("Add at least one participant."))
        if not self.period_ids:
            problems.append(self.env._("The plan has no period."))
        for period in self.period_ids.sorted("date_start"):
            if period.target <= 0:
                problems.append(
                    self.env._(
                        "Period %(period)s: the target must be greater than 0.",
                        period=period.name,
                    )
                )
        if self.full_payout <= 0:
            problems.append(self.env._("The full payout must be greater than 0."))
        for participant in self.participant_ids:
            name = participant.display_name
            if participant.full_payout < 0:
                problems.append(
                    self.env._(
                        "Participant %(name)s: the full payout override must be "
                        "greater than 0 (or empty).",
                        name=name,
                    )
                )
            if self.participant_kind == "team":
                if not participant.team_id:
                    problems.append(
                        self.env._("Every participant line needs a sales team.")
                    )
                if not participant.payee_id:
                    problems.append(
                        self.env._(
                            "Participant %(name)s: set the payee agent.", name=name
                        )
                    )
            else:
                if not participant.agent_id:
                    problems.append(
                        self.env._("Every participant line needs an agent.")
                    )
                elif self.credit_rule == "salesperson" and not participant._get_users():
                    problems.append(
                        self.env._(
                            "Participant %(name)s: no internal user has this contact, "
                            "so no document has them as salesperson.",
                            name=name,
                        )
                    )
        return problems

    def action_confirm(self):
        for plan in self:
            if plan.state != "draft":
                raise UserError(
                    self.env._("Only draft plans can be confirmed (%s).", plan.name)
                )
            problems = plan._get_confirm_problems()
            if problems:
                raise UserError(
                    self.env._(
                        "The plan %(plan)s cannot be confirmed:\n%(problems)s",
                        plan=plan.name,
                        problems="\n".join(f"- {p}" for p in problems),
                    )
                )
        self.write({"state": "confirmed"})
        self._create_results()
        self._update_results()
        return True

    def _create_results(self):
        """R7: one result per participant and period where it is active."""
        vals_list = []
        for plan in self:
            for participant in plan.participant_ids:
                for period in plan.period_ids:
                    if participant._is_active_in(period):
                        vals_list.append(
                            {
                                "plan_id": plan.id,
                                "participant_id": participant.id,
                                "period_id": period.id,
                                "target": period.target,
                            }
                        )
        return self.env["commission.target.result"].create(vals_list)

    def _update_results(self):
        """R25: compute results that are not settled and whose period started."""
        today = fields.Date.context_today(self)
        results = self.result_ids.filtered(
            lambda r: not r.settled and r.date_start <= today
        )
        results._compute_figures()
        # Results of periods to come keep 0 but still get their state.
        (self.result_ids - results).filtered(lambda r: not r.settled)._update_state()
        return True

    def action_update_results(self):
        for plan in self:
            if plan.state != "confirmed":
                raise UserError(
                    self.env._("Only confirmed plans can be updated (%s).", plan.name)
                )
        return self._update_results()

    @api.model
    def _cron_update_results(self):
        """R25 (c): daily update of every confirmed plan."""
        plans = self.search([("state", "=", "confirmed")])
        for plan in plans:
            plan.with_company(plan.company_id)._update_results()
        return True

    def _check_no_settled_result(self):
        settled = self.result_ids.filtered("settled")
        if settled:
            raise UserError(
                self.env._(
                    "The plan %(plans)s has settled results, which cannot be "
                    "rewritten. Close it and duplicate it to make changes.",
                    plans=", ".join(settled.plan_id.mapped("name")),
                )
            )

    def _unlink_results(self):
        self._check_no_settled_result()
        results = self.result_ids
        # Lines of cancelled settlements keep their figures but lose the link.
        results.settlement_line_ids.write({"target_result_id": False})
        results.unlink()

    def action_draft(self):
        """R9 and R11: back to draft from confirmed or cancelled."""
        for plan in self:
            if plan.state not in ("confirmed", "cancelled"):
                raise UserError(
                    self.env._(
                        "Only confirmed or cancelled plans can be set back to draft "
                        "(%s).",
                        plan.name,
                    )
                )
        self._unlink_results()
        self.write({"state": "draft"})
        return True

    def action_close(self):
        """R10: close a confirmed plan that has ended and has nothing to settle."""
        today = fields.Date.context_today(self)
        for plan in self:
            if plan.state != "confirmed":
                raise UserError(
                    self.env._("Only confirmed plans can be closed (%s).", plan.name)
                )
            if plan.date_end >= today:
                raise UserError(
                    self.env._(
                        "The plan %(plan)s can be closed only after its end date "
                        "(%(date)s).",
                        plan=plan.name,
                        date=plan.date_end,
                    )
                )
            if plan.result_ids.filtered(lambda r: r.state == "to_settle"):
                raise UserError(
                    self.env._(
                        "The plan %(plan)s still has results to settle.",
                        plan=plan.name,
                    )
                )
        self.write({"state": "closed"})
        return True

    def action_cancel(self):
        """R11: cancel a draft or confirmed plan without settled results."""
        for plan in self:
            if plan.state not in ("draft", "confirmed"):
                raise UserError(
                    self.env._(
                        "Only draft or confirmed plans can be cancelled (%s).",
                        plan.name,
                    )
                )
        self._unlink_results()
        self.write({"state": "cancelled"})
        return True

    # ------------------------------------------------------------------
    # Settlement (R35) and navigation (R30)
    # ------------------------------------------------------------------
    def action_settle(self):
        """R35: settle every result "to settle" of the plan, up to today."""
        results = self.result_ids.filtered(lambda r: r.state == "to_settle")
        if not results:
            raise UserError(self.env._("There is nothing to settle."))
        settlements = results._settle(fields.Date.context_today(self))
        return results._settlements_action(settlements)

    def action_view_results(self):
        self.ensure_one()
        action = self.env["ir.actions.actions"]._for_xml_id(
            "sale_commission_oca_target.action_commission_target_result"
        )
        action["domain"] = [("plan_id", "=", self.id)]
        action["context"] = {"default_plan_id": self.id}
        return action
