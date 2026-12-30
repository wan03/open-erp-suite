# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import SQL

from odoo.addons.automation_oca_goal.models.automation_configuration import (
    MANAGER_GROUP,
)
from odoo.addons.automation_oca_mass_mailing.models.automation_configuration import (
    _rate,
)

# R40: variant A is the step itself; B to E are its other versions.
VARIANT_CODES = ("A", "B", "C", "D", "E")
# Phase 1 section D figures shown per variant (R53).
MAILING_FIGURE_FIELDS = (
    "mail_sent_count",
    "mail_opened_count",
    "mail_clicked_count",
    "mail_replied_count",
    "mail_bounced_count",
    "mail_opened_rate",
    "mail_clicked_rate",
    "mail_replied_rate",
    "mail_bounced_rate",
    "sms_sent_count",
    "sms_clicked_count",
    "sms_bounced_count",
    "sms_clicked_rate",
    "sms_bounced_rate",
)


class AutomationStepVariant(models.Model):
    """One version of an A/B-tested email or SMS step (R40). Variant A stands
    for the step itself: its template and step mailing are the step's own."""

    _name = "automation.step.variant"
    _description = "Automation Step A/B Test Version"
    _order = "step_id, sequence, id"

    step_id = fields.Many2one(
        "automation.configuration.step",
        string="Step",
        required=True,
        index=True,
        ondelete="cascade",
    )
    configuration_id = fields.Many2one(related="step_id.configuration_id")
    step_type = fields.Selection(related="step_id.step_type")
    ab_mode = fields.Selection(related="step_id.ab_mode")
    step_winner_id = fields.Many2one(
        related="step_id.ab_winner_id", string="Winner of the Step"
    )
    model = fields.Char(related="step_id.model")
    code = fields.Selection(
        [(code, code) for code in VARIANT_CODES],
        string="Version",
        readonly=True,
    )
    sequence = fields.Integer(compute="_compute_sequence", store=True)
    share = fields.Integer(
        help="Percentage of the participants that get this version when the "
        "test shares participants at fixed percentages.",
    )
    variant_mail_template_id = fields.Many2one(
        "mail.template",
        string="Own Email Template",
        domain="[('model', '=', model)]",
        ondelete="restrict",
    )
    variant_sms_template_id = fields.Many2one(
        "sms.template",
        string="Own SMS Template",
        domain="[('model', '=', model)]",
        ondelete="restrict",
    )
    variant_mailing_id = fields.Many2one(
        "mailing.mailing",
        string="Own Step Mailing",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    # Variant A: the step's own fields; other variants: their own (R40).
    mail_template_id = fields.Many2one(
        "mail.template",
        string="Email Template",
        compute="_compute_mail_template_id",
        inverse="_inverse_mail_template_id",
        domain="[('model', '=', model)]",
    )
    sms_template_id = fields.Many2one(
        "sms.template",
        string="SMS Template",
        compute="_compute_sms_template_id",
        inverse="_inverse_sms_template_id",
        domain="[('model', '=', model)]",
    )
    mailing_id = fields.Many2one(
        "mailing.mailing", string="Step Mailing", compute="_compute_mailing_id"
    )
    # R43: participant steps assigned to the variant by the test's shares.
    ab_test_count = fields.Integer(
        string="Assigned During the Test", readonly=True, copy=False
    )
    # R46: the metric values used at the decision.
    metric_values = fields.Json(readonly=True, copy=False)
    decision_value = fields.Float(
        string="Value at Decision",
        compute="_compute_decision_value",
        digits=(16, 2),
    )
    # R53: figures.
    assigned_count = fields.Integer(
        string="Participants", compute="_compute_assigned_count"
    )
    mail_sent_count = fields.Integer(string="Sent", compute="_compute_mailing_figures")
    mail_opened_count = fields.Integer(
        string="Opened", compute="_compute_mailing_figures"
    )
    mail_clicked_count = fields.Integer(
        string="Clicked", compute="_compute_mailing_figures"
    )
    mail_replied_count = fields.Integer(
        string="Replied", compute="_compute_mailing_figures"
    )
    mail_bounced_count = fields.Integer(
        string="Bounced", compute="_compute_mailing_figures"
    )
    mail_opened_rate = fields.Float(
        string="Open Rate", compute="_compute_mailing_figures", digits=(16, 2)
    )
    mail_clicked_rate = fields.Float(
        string="Click Rate", compute="_compute_mailing_figures", digits=(16, 2)
    )
    mail_replied_rate = fields.Float(
        string="Reply Rate", compute="_compute_mailing_figures", digits=(16, 2)
    )
    mail_bounced_rate = fields.Float(
        string="Bounce Rate", compute="_compute_mailing_figures", digits=(16, 2)
    )
    sms_sent_count = fields.Integer(
        string="SMS Sent", compute="_compute_mailing_figures"
    )
    sms_clicked_count = fields.Integer(
        string="SMS Clicked", compute="_compute_mailing_figures"
    )
    sms_bounced_count = fields.Integer(
        string="SMS Bounced", compute="_compute_mailing_figures"
    )
    sms_clicked_rate = fields.Float(
        string="SMS Click Rate", compute="_compute_mailing_figures", digits=(16, 2)
    )
    sms_bounced_rate = fields.Float(
        string="SMS Bounce Rate", compute="_compute_mailing_figures", digits=(16, 2)
    )
    goal_kind = fields.Selection(related="step_id.configuration_id.goal_kind")
    goal_currency_id = fields.Many2one(
        "res.currency", related="step_id.configuration_id.reporting_currency_id"
    )
    goal_conversion_count = fields.Integer(
        string="Conversions", compute="_compute_goal_figures"
    )
    goal_conversion_rate = fields.Float(
        string="Conversion Rate", compute="_compute_goal_figures", digits=(16, 2)
    )
    goal_revenue = fields.Monetary(
        string="Attributed Revenue",
        compute="_compute_goal_revenue",
        currency_field="goal_currency_id",
        groups=MANAGER_GROUP,
    )
    metric_value = fields.Float(
        string="Current Value", compute="_compute_metric_value", digits=(16, 2)
    )
    is_leading = fields.Boolean(string="Leading", compute="_compute_metric_value")
    is_winner = fields.Boolean(string="Winner", compute="_compute_is_winner")

    _code_unique = models.Constraint(
        "UNIQUE(step_id, code)",
        "Each version of a step has its own letter.",
    )

    # ------------------------------------------------------------
    # Variant A is the step itself (R40)
    # ------------------------------------------------------------

    @api.depends("code")
    def _compute_sequence(self):
        for variant in self:
            variant.sequence = (
                VARIANT_CODES.index(variant.code)
                if variant.code
                else len(VARIANT_CODES)
            )

    @api.depends("code", "step_id.mail_template_id", "variant_mail_template_id")
    def _compute_mail_template_id(self):
        for variant in self:
            variant.mail_template_id = (
                variant.step_id.mail_template_id
                if variant.code == "A"
                else variant.variant_mail_template_id
            )

    def _inverse_mail_template_id(self):
        for variant in self:
            if variant.code == "A":
                if variant.step_id.mail_template_id != variant.mail_template_id:
                    variant.step_id.mail_template_id = variant.mail_template_id
            elif variant.variant_mail_template_id != variant.mail_template_id:
                variant.variant_mail_template_id = variant.mail_template_id

    @api.depends("code", "step_id.sms_template_id", "variant_sms_template_id")
    def _compute_sms_template_id(self):
        for variant in self:
            variant.sms_template_id = (
                variant.step_id.sms_template_id
                if variant.code == "A"
                else variant.variant_sms_template_id
            )

    def _inverse_sms_template_id(self):
        for variant in self:
            if variant.code == "A":
                if variant.step_id.sms_template_id != variant.sms_template_id:
                    variant.step_id.sms_template_id = variant.sms_template_id
            elif variant.variant_sms_template_id != variant.sms_template_id:
                variant.variant_sms_template_id = variant.sms_template_id

    @api.depends("code", "step_id.mailing_id", "variant_mailing_id")
    def _compute_mailing_id(self):
        for variant in self:
            if variant.code == "A":
                variant.mailing_id = variant.step_id.sudo().mailing_id
            else:
                variant.mailing_id = variant.sudo().variant_mailing_id

    @api.depends("step_id.name", "code")
    def _compute_display_name(self):
        for variant in self:
            name = variant.step_id.name or ""
            variant.display_name = f"{name} [{variant.code or ''}]"

    def _get_template(self):
        """The template of the variant for its step's kind."""
        self.ensure_one()
        if self.step_type == "sms":
            return self.sms_template_id
        return self.mail_template_id

    # ------------------------------------------------------------
    # CRUD: codes, shares, step mailings, locks (R40, R41, R48)
    # ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        steps = self.env["automation.configuration.step"].browse(
            {vals["step_id"] for vals in vals_list if vals.get("step_id")}
        )
        steps._ab_check_not_started()
        used = {step.id: set(step.ab_variant_ids.mapped("code")) for step in steps}
        for vals in vals_list:
            if vals.get("code") or not vals.get("step_id"):
                used.setdefault(vals.get("step_id"), set()).add(vals.get("code"))
                continue
            taken = used.setdefault(vals["step_id"], set())
            free = [code for code in VARIANT_CODES[1:] if code not in taken]
            if not free:
                raise ValidationError(
                    self.env._("A step has at most five versions, A to E.")
                )
            vals["code"] = free[0]
            taken.add(free[0])
        variants = super().create(vals_list)
        variants._ab_create_mailings()
        variants.step_id._ab_balance_shares()
        return variants

    def write(self, vals):
        locked = {
            "code",
            "share",
            "step_id",
            "mail_template_id",
            "sms_template_id",
            "variant_mail_template_id",
            "variant_sms_template_id",
        }
        if locked & set(vals):
            changing = self.filtered(
                lambda variant: any(
                    variant._ab_value_changes(fname, vals[fname])
                    for fname in locked & set(vals)
                )
            )
            changing.step_id._ab_check_not_started()
        return super().write(vals)

    def _ab_value_changes(self, fname, value):
        field = self._fields[fname]
        current = self[fname]
        if field.type == "many2one":
            return current.id != (value or False)
        return current != value

    def unlink(self):
        steps = self.step_id
        steps._ab_check_not_started()
        self._ab_retire_mailings()
        result = super().unlink()
        steps.exists()._ab_balance_shares()
        return result

    def _prepare_mailing_values(self):
        """R40: the variant's step mailing, created as phase 1 R12 creates a
        step mailing, named and titled "<step name> [<code>]"."""
        self.ensure_one()
        step = self.step_id
        values = step._prepare_step_mailing_values()
        name = f"{step.name} [{self.code}]"
        values.update(name=name, subject=name, automation_variant_id=self.id)
        return values

    def _ab_create_mailings(self):
        """Create the step mailings of variants B to E that have none, or
        whose kind no longer matches their step's, as superuser."""
        todo = self.sudo().filtered(
            lambda variant: variant.code != "A"
            and variant.step_type in ("mail", "sms")
            and (
                not variant.variant_mailing_id
                or variant.variant_mailing_id.mailing_type != variant.step_type
            )
        )
        if not todo:
            return
        todo.filtered("variant_mailing_id")._ab_retire_mailings()
        mailings = (
            self.env["mailing.mailing"]
            .sudo()
            .with_context(tracking_disable=True, mail_create_nolog=True)
            .create([variant._prepare_mailing_values() for variant in todo])
        )
        for variant, mailing in zip(todo, mailings, strict=True):
            variant.variant_mailing_id = mailing

    def _ab_retire_mailings(self):
        """As phase 1 does for step mailings: delete the variants' step
        mailings that have no trace, archive and detach the others."""
        mailings = self.sudo().variant_mailing_id
        if not mailings:
            return
        self.sudo().variant_mailing_id = False
        traced = (
            self.env["mailing.trace"]
            .sudo()
            ._read_group([("mass_mailing_id", "in", mailings.ids)], ["mass_mailing_id"])
        )
        traced = self.env["mailing.mailing"].sudo().browse(m.id for (m,) in traced)
        (mailings - traced).unlink()
        traced.write(
            {
                "active": False,
                "automation_step_id": False,
                "automation_variant_id": False,
            }
        )

    def _ab_rename_mailings(self):
        for variant in self.sudo().filtered("variant_mailing_id"):
            name = f"{variant.step_id.name} [{variant.code}]"
            variant.variant_mailing_id.subject = name

    # ------------------------------------------------------------
    # Figures (R50, R53)
    # ------------------------------------------------------------

    @api.depends("step_id")
    def _compute_assigned_count(self):
        """R53: participants (not test ones) assigned to each variant. One
        grouped read."""
        counts = {}
        variants = self.filtered("id")
        if variants:
            counts = dict(
                self.env["automation.record.step"]
                .sudo()
                ._read_group(
                    [("ab_variant_id", "in", variants.ids), ("is_test", "=", False)],
                    ["ab_variant_id"],
                    ["__count"],
                )
            )
        for variant in self:
            variant.assigned_count = counts.get(variant._origin, 0)

    @api.depends("variant_mailing_id", "step_id.mailing_id")
    def _compute_mailing_figures(self):
        figures = self.env["automation.configuration"]._get_mailing_figures(
            {variant: variant.mailing_id for variant in self}
        )
        for variant in self:
            variant.update(
                {fname: figures[variant][fname] for fname in MAILING_FIGURE_FIELDS}
            )

    def _ab_reached(self):
        """Sent − Bounced of the variant (phase 1 section D)."""
        self.ensure_one()
        if self.step_type == "sms":
            return self.sms_sent_count - self.sms_bounced_count
        return self.mail_sent_count - self.mail_bounced_count

    def _ab_goal_counts(self):
        """R50: participants with an attributed hit credited to a trace of
        each variant's step mailing. One query.

        :return: {mailing id: count}
        """
        mailings = self.mailing_id
        if not mailings:
            return {}
        self.env["automation.goal.hit"].flush_model()
        self.env["mailing.trace"].flush_model(["mass_mailing_id"])
        self.env.cr.execute(
            SQL(
                """
                SELECT trace.mass_mailing_id, COUNT(DISTINCT hit.record_id)
                  FROM automation_goal_hit hit
                  JOIN mailing_trace trace ON trace.id = hit.trace_id
                 WHERE trace.mass_mailing_id IN %s
                   AND hit.attributed
              GROUP BY trace.mass_mailing_id
                """,
                tuple(mailings.ids),
            )
        )
        return dict(self.env.cr.fetchall())

    def _ab_goal_revenue(self):
        """R50, R32: attributed revenue credited to traces of each variant's
        step mailing, each goal record counted once within the variant, with
        the amount of its earliest hit. One query.

        :return: {mailing id: amount}
        """
        mailings = self.mailing_id
        if not mailings:
            return {}
        self.env["automation.goal.hit"].flush_model()
        self.env["mailing.trace"].flush_model(["mass_mailing_id"])
        self.env.cr.execute(
            SQL(
                """
                SELECT grouped.mailing_id, SUM(grouped.amount)
                  FROM (SELECT DISTINCT ON (trace.mass_mailing_id, hit.res_model,
                                            hit.res_id)
                               trace.mass_mailing_id AS mailing_id, hit.amount
                          FROM automation_goal_hit hit
                          JOIN mailing_trace trace ON trace.id = hit.trace_id
                         WHERE trace.mass_mailing_id IN %s
                           AND hit.attributed
                      ORDER BY trace.mass_mailing_id, hit.res_model, hit.res_id,
                               hit.goal_date, hit.id) grouped
              GROUP BY grouped.mailing_id
                """,
                tuple(mailings.ids),
            )
        )
        return dict(self.env.cr.fetchall())

    @api.depends("variant_mailing_id", "step_id.mailing_id")
    def _compute_goal_figures(self):
        with_goal = self.filtered(lambda v: v.goal_kind and v.goal_kind != "none")
        counts = with_goal.sudo()._ab_goal_counts()
        for variant in self:
            count = counts.get(variant.mailing_id.id, 0)
            variant.goal_conversion_count = count
            variant.goal_conversion_rate = _rate(count, variant._ab_reached())

    @api.depends("variant_mailing_id", "step_id.mailing_id")
    def _compute_goal_revenue(self):
        with_goal = self.filtered(lambda v: v.goal_kind and v.goal_kind != "none")
        revenue = with_goal.sudo()._ab_goal_revenue()
        for variant in self:
            variant.goal_revenue = revenue.get(variant.mailing_id.id, 0.0)

    def _ab_metric_values(self, metric):
        """R50: the value of ``metric`` for each variant, over the traces of
        its step mailing.

        :return: {variant: value}
        """
        if metric in ("conversion_rate", "revenue"):
            if metric == "conversion_rate":
                counts = self.sudo()._ab_goal_counts()
                return {
                    variant: _rate(
                        counts.get(variant.mailing_id.id, 0), variant._ab_reached()
                    )
                    for variant in self
                }
            revenue = self.sudo()._ab_goal_revenue()
            return {
                variant: round(revenue.get(variant.mailing_id.id, 0.0), 2)
                for variant in self
            }
        result = {}
        for variant in self:
            prefix = "sms" if variant.step_type == "sms" else "mail"
            fname = {
                "open_rate": "mail_opened_rate",
                "click_rate": f"{prefix}_clicked_rate",
                "reply_rate": "mail_replied_rate",
            }.get(metric)
            result[variant] = variant[fname] if fname else 0.0
        return result

    @api.depends("variant_mailing_id", "step_id.mailing_id", "step_id.ab_metric")
    def _compute_metric_value(self):
        """R53: the current value of the step's metric, and which variant
        leads on it (ties: the earlier variant; no variant leads while no
        message reached its recipient)."""
        values = {}
        leaders = self.browse()
        for step in self.step_id._origin:
            variants = step.ab_variant_ids
            step_values = variants._ab_metric_values(step.ab_metric)
            values.update(step_values)
            if any(variant._ab_reached() for variant in variants):
                leaders |= step._ab_best_variant(step_values)
        for variant in self:
            variant.metric_value = values.get(variant._origin, 0.0)
            variant.is_leading = bool(variant._origin) and variant._origin in leaders

    @api.depends("metric_values")
    def _compute_decision_value(self):
        for variant in self:
            variant.decision_value = (variant.metric_values or {}).get("value", 0.0)

    @api.depends("step_id.ab_winner_id")
    def _compute_is_winner(self):
        for variant in self:
            variant.is_winner = variant.step_id.ab_winner_id == variant._origin

    # ------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------

    def action_ab_use_variant(self):
        """R47: "Use this version": the variant becomes the winner."""
        self.ensure_one()
        self.step_id.check_access("write")
        self.step_id._ab_pick_winner(self, "manual")
        return True

    def action_view_traces(self):
        """R53: the traces of one figure of the variant (button context)."""
        self.ensure_one()
        return self.env["automation.configuration"]._action_view_traces(
            self.sudo().mailing_id, self.env.context.get("automation_figure")
        )
