# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import float_round

INVOICE_KINDS = ("invoiced_amount", "invoiced_qty", "invoiced_margin")
ORDER_KINDS = ("ordered_amount", "ordered_qty")


class CommissionTargetResult(models.Model):
    _name = "commission.target.result"
    _description = "Result of a commission target plan"
    _order = "plan_id, date_start, participant_id"
    _rec_name = "period_name"

    plan_id = fields.Many2one(
        comodel_name="commission.target.plan",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    participant_id = fields.Many2one(
        comodel_name="commission.target.plan.participant",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    agent_id = fields.Many2one(related="participant_id.agent_id", store=True)
    team_id = fields.Many2one(
        related="participant_id.team_id", store=True, string="Sales team"
    )
    payee_id = fields.Many2one(
        related="participant_id.payee_id", store=True, index=True
    )
    period_id = fields.Many2one(
        comodel_name="commission.target.plan.period",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    date_start = fields.Date(related="period_id.date_start", store=True)
    date_end = fields.Date(related="period_id.date_end", store=True)
    period_name = fields.Char(
        related="period_id.name", store=True, string="Period label"
    )
    target = fields.Float(digits="Account", readonly=True)
    achieved = fields.Float(digits=(16, 2), readonly=True)
    completion = fields.Float(string="Completion (%)", digits=(16, 2), readonly=True)
    payout_rate = fields.Float(string="Payout (%)", digits=(16, 4), readonly=True)
    payout_amount = fields.Monetary(
        string="Payout", currency_field="currency_id", readonly=True
    )
    company_id = fields.Many2one(
        related="plan_id.company_id", store=True, index=True, string="Company"
    )
    currency_id = fields.Many2one(related="company_id.currency_id", store=True)
    settlement_line_ids = fields.One2many(
        comodel_name="commission.settlement.line",
        inverse_name="target_result_id",
        string="Settlement lines",
        readonly=True,
    )
    settled = fields.Boolean(compute="_compute_settled", store=True)
    state = fields.Selection(
        selection=[
            ("in_progress", "In progress"),
            ("to_settle", "To settle"),
            ("nothing_due", "Nothing due"),
            ("settled", "Settled"),
        ],
        compute="_compute_state",
        store=True,
        index=True,
    )

    _unique_participant_period = models.Constraint(
        "UNIQUE(participant_id, period_id)",
        "A participant has one result per period.",
    )

    @api.depends("participant_id", "period_name")
    def _compute_display_name(self):
        for result in self:
            result.display_name = (
                f"{result.participant_id.display_name} - {result.period_name}"
            )

    @api.depends("settlement_line_ids.settlement_id.state")
    def _compute_settled(self):
        """R28: settled while linked to a settlement that is not cancelled."""
        for result in self:
            result.settled = any(
                line.settlement_id.state != "cancel"
                for line in result.settlement_line_ids
            )

    @api.depends("settled", "payout_amount", "date_end")
    def _compute_state(self):
        """R27."""
        today = fields.Date.context_today(self)
        for result in self:
            if result.settled:
                result.state = "settled"
            elif not result.date_end or result.date_end >= today:
                result.state = "in_progress"
            elif result.currency_id.is_zero(result.payout_amount):
                result.state = "nothing_due"
            else:
                result.state = "to_settle"

    def _update_state(self):
        """States depend on today: recompute them on each run (R25, R27)."""
        self._compute_state()

    # ------------------------------------------------------------------
    # Counted documents (R14, R15, R16, R19)
    # ------------------------------------------------------------------
    def _get_document_dates(self):
        """Dates within both the period and the participant's dates (R19)."""
        self.ensure_one()
        participant = self.participant_id
        start = max(filter(None, (self.date_start, participant.date_start)))
        end = min(filter(None, (self.date_end, participant.date_end)))
        return start, end

    def _get_salesperson_users(self):
        return (
            self.env["res.users"]
            .sudo()
            .with_context(active_test=False)
            .search([("partner_id", "=", self.participant_id.agent_id.id)])
        )

    def _get_invoice_line_domain(self):
        self.ensure_one()
        plan = self.plan_id
        participant = self.participant_id
        start, end = self._get_document_dates()
        domain = Domain(
            [
                ("company_id", "=", plan.company_id.id),
                ("display_type", "=", "product"),
                ("product_id", "!=", False),
                ("parent_state", "=", "posted"),
                ("move_id.move_type", "in", ("out_invoice", "out_refund")),
                ("move_id.invoice_date", ">=", start),
                ("move_id.invoice_date", "<=", end),
            ]
        )
        if plan.participant_kind == "team":
            credit = Domain("move_id.team_id", "=", participant.team_id.id)
        elif plan.credit_rule == "salesperson":
            credit = Domain(
                "move_id.invoice_user_id", "in", self._get_salesperson_users().ids
            )
        else:
            credit = Domain("agent_ids.agent_id", "=", participant.agent_id.id)
        return domain & credit

    def _get_order_line_domain(self):
        self.ensure_one()
        plan = self.plan_id
        participant = self.participant_id
        start, end = self._get_document_dates()
        # R16: order dates are read in the time zone of the company.
        tz = pytz.timezone(plan.company_id.partner_id.tz or "UTC")

        def to_utc(day):
            local = tz.localize(datetime.combine(day, time.min))
            return local.astimezone(pytz.utc).replace(tzinfo=None)

        domain = Domain(
            [
                ("company_id", "=", plan.company_id.id),
                ("display_type", "=", False),
                ("product_id", "!=", False),
                ("order_id.state", "=", "sale"),
                ("order_id.date_order", ">=", to_utc(start)),
                ("order_id.date_order", "<", to_utc(end + timedelta(days=1))),
            ]
        )
        if plan.participant_kind == "team":
            credit = Domain("order_id.team_id", "=", participant.team_id.id)
        elif plan.credit_rule == "salesperson":
            credit = Domain("order_id.user_id", "in", self._get_salesperson_users().ids)
        else:
            credit = Domain("agent_ids.agent_id", "=", participant.agent_id.id)
        return domain & credit

    def _get_invoice_lines(self):
        self.ensure_one()
        if not set(self.plan_id.measure_ids.mapped("kind")) & set(INVOICE_KINDS):
            return self.env["account.move.line"]
        return (
            self.env["account.move.line"].sudo().search(self._get_invoice_line_domain())
        )

    def _get_order_lines(self):
        self.ensure_one()
        if not set(self.plan_id.measure_ids.mapped("kind")) & set(ORDER_KINDS):
            return self.env["sale.order.line"]
        return self.env["sale.order.line"].sudo().search(self._get_order_line_domain())

    # ------------------------------------------------------------------
    # Values (R15, R17)
    # ------------------------------------------------------------------
    @api.model
    def _get_invoice_line_value(self, kind, line, company):
        sign = -1.0 if line.move_id.move_type == "out_refund" else 1.0
        amount = -line.balance
        if kind == "invoiced_amount":
            return amount
        qty = sign * line.product_uom_id._compute_quantity(
            line.quantity, line.product_id.uom_id, round=False
        )
        if kind == "invoiced_qty":
            return qty
        cost = line.product_id.with_company(company).standard_price
        return amount - cost * qty

    @api.model
    def _get_order_line_value(self, kind, line):
        if kind == "ordered_amount":
            return line.price_subtotal / (line.order_id.currency_rate or 1.0)
        return line.product_uom_id._compute_quantity(
            line.product_uom_qty, line.product_id.uom_id, round=False
        )

    def _get_counted_lines(self):
        """Return {measure: lines} of the lines that count for each measure."""
        self.ensure_one()
        invoice_lines = self._get_invoice_lines()
        order_lines = self._get_order_lines()
        counted = {}
        for measure in self.plan_id.measure_ids:
            lines = invoice_lines if measure.kind in INVOICE_KINDS else order_lines
            passes = measure._get_line_filter()
            counted[measure] = lines.filtered(lambda line, p=passes: p(line.product_id))
        return counted

    def _get_achieved(self):
        """R17: sum over measures of factor x the values of their lines."""
        self.ensure_one()
        company = self.plan_id.company_id
        achieved = 0.0
        for measure, lines in self._get_counted_lines().items():
            if measure.kind in INVOICE_KINDS:
                values = [
                    self._get_invoice_line_value(measure.kind, line, company)
                    for line in lines
                ]
            else:
                values = [
                    self._get_order_line_value(measure.kind, line) for line in lines
                ]
            achieved += measure.factor * sum(values)
        return float_round(achieved, precision_digits=2)

    # ------------------------------------------------------------------
    # Payout curve (R21, R22, R23)
    # ------------------------------------------------------------------
    @api.model
    def _interpolate_payout_rate(self, points, completion):
        """R21: straight lines between points, 0 before the first, flat after
        the last. ``points`` is a list of (completion, payout) pairs."""
        points = sorted(points)
        if not points or completion < points[0][0]:
            return 0.0
        if completion >= points[-1][0]:
            return points[-1][1]
        for (c1, p1), (c2, p2) in zip(points, points[1:], strict=False):
            if c1 <= completion < c2:
                return p1 + (completion - c1) * (p2 - p1) / (c2 - c1)
        return 0.0  # pragma: no cover (unreachable with sorted points)

    def _get_figures(self):
        self.ensure_one()
        plan = self.plan_id
        target = self.period_id.target
        achieved = self._get_achieved()
        completion = achieved / target * 100.0 if target else 0.0
        points = [(lvl.completion, lvl.payout_rate) for lvl in plan.level_ids]
        payout_rate = self._interpolate_payout_rate(points, completion)
        full_payout = self.participant_id._get_full_payout()
        payout = self.currency_id.round(full_payout * payout_rate / 100.0)
        return {
            "target": target,
            "achieved": achieved,
            "completion": completion,
            "payout_rate": payout_rate,
            "payout_amount": payout,
        }

    def _compute_figures(self):
        """R24: set target, achieved, completion, payout rate and amount.
        Settled results are never recomputed (R26)."""
        for result in self.filtered(lambda r: not r.settled):
            result.write(result._get_figures())
        self._update_state()

    # ------------------------------------------------------------------
    # Settlement (R33, R34)
    # ------------------------------------------------------------------
    def _settle(self, date_to):
        """Settle the results "to settle" whose period ended before date_to.
        Return the settlements used."""
        Settlement = self.env["commission.settlement"]
        results = self.filtered(
            lambda r: r.state == "to_settle"
            and r.plan_id.state in ("confirmed", "closed")
            and r.date_end < date_to
        )
        groups = defaultdict(lambda: self.browse())
        for result in results.sorted(lambda r: (r.date_start, r.id)):
            key = (
                result.payee_id,
                result.company_id,
                result.currency_id,
                result.date_start,
                result.date_end,
            )
            groups[key] |= result
        settlements = Settlement.browse()
        line_vals = []
        for (payee, company, currency, start, end), group in groups.items():
            settlement = Settlement.search(
                [
                    ("agent_id", "=", payee.id),
                    ("date_from", "=", start),
                    ("date_to", "=", end),
                    ("company_id", "=", company.id),
                    ("currency_id", "=", currency.id),
                    ("state", "=", "settled"),
                    ("settlement_type", "=", "target"),
                ],
                limit=1,
            )
            if not settlement:
                settlement = Settlement.create(
                    {
                        "agent_id": payee.id,
                        "date_from": start,
                        "date_to": end,
                        "company_id": company.id,
                        "currency_id": currency.id,
                        "settlement_type": "target",
                    }
                )
            settlements |= settlement
            for result in group:
                line_vals.append(
                    {
                        "settlement_id": settlement.id,
                        "target_result_id": result.id,
                        "date": result.date_end,
                        "commission_id": result.plan_id.settlement_commission_id.id,
                        "settled_amount": result.payout_amount,
                    }
                )
        self.env["commission.settlement.line"].create(line_vals)
        return settlements

    @api.model
    def _settlements_action(self, settlements):
        if not settlements:
            return False
        return {
            "name": self.env._("Settlements"),
            "type": "ir.actions.act_window",
            "views": [[False, "list"], [False, "form"]],
            "res_model": "commission.settlement",
            "domain": [["id", "in", settlements.ids]],
        }

    # ------------------------------------------------------------------
    # Show documents (R29)
    # ------------------------------------------------------------------
    def _get_counted_documents(self):
        counted = self._get_counted_lines()
        invoice_lines = self.env["account.move.line"]
        order_lines = self.env["sale.order.line"]
        for measure, lines in counted.items():
            if measure.kind in INVOICE_KINDS:
                invoice_lines |= lines
            else:
                order_lines |= lines
        return invoice_lines, order_lines

    def action_show_invoice_lines(self):
        self.ensure_one()
        invoice_lines = self._get_counted_documents()[0]
        return {
            "name": self.env._("Counted invoice lines: %s", self.display_name),
            "type": "ir.actions.act_window",
            "res_model": "account.move.line",
            "views": [
                [self.env.ref("account.view_move_line_tree").id, "list"],
                [False, "form"],
            ],
            "domain": [("id", "in", invoice_lines.ids)],
            "context": {"create": False},
        }

    def action_show_order_lines(self):
        self.ensure_one()
        order_lines = self._get_counted_documents()[1]
        return {
            "name": self.env._("Counted order lines: %s", self.display_name),
            "type": "ir.actions.act_window",
            "res_model": "sale.order.line",
            "views": [[False, "list"], [False, "form"]],
            "domain": [("id", "in", order_lines.ids)],
            "context": {"create": False},
        }
