# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
from fractions import Fraction

from dateutil.relativedelta import relativedelta
from psycopg2.extensions import TransactionRollbackError

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import SQL

from .automation_step_variant import VARIANT_CODES

_logger = logging.getLogger(__name__)

STEP_JOB_CRON = "automation_oca.cron_step_execute"
AB_STEP_TYPES = ("mail", "sms")
# R50: the metrics each step kind offers; the goal ones need a goal.
METRICS_BY_STEP_TYPE = {
    "mail": ("open_rate", "click_rate", "reply_rate", "conversion_rate", "revenue"),
    "sms": ("click_rate", "conversion_rate", "revenue"),
}
DEFAULT_METRIC = {"mail": "open_rate", "sms": "click_rate"}
GOAL_METRICS = ("conversion_rate", "revenue")
# R48: what the test start locks, and what the decision locks.
LOCKED_AT_START = (
    "ab_enabled",
    "ab_mode",
    "ab_test_share",
    "step_type",
    "mail_template_id",
    "sms_template_id",
)
# TODO(issue #204, question 2): R48 does not say whether the winner choice
# (automatic or manual) may change once the test started; it is treated like
# the period: it can change until the decision and moves the held steps.
LOCKED_AT_DECISION = ("ab_period", "ab_period_type", "ab_metric", "ab_decision")


def default_shares(count):
    """R41: equal shares summing to 100, the remainder to A."""
    if not count:
        return []
    base = 100 // count
    return [100 - base * (count - 1)] + [base] * (count - 1)


class AutomationConfigurationStep(models.Model):
    _inherit = "automation.configuration.step"

    ab_enabled = fields.Boolean(
        string="A/B Test",
        copy=True,
        help="Send different versions of this message to the participants, and "
        "compare how each one does.",
    )
    ab_mode = fields.Selection(
        [("winner", "Pick a winner"), ("split", "Fixed split")],
        string="A/B Mode",
        default="winner",
        required=True,
        help="Pick a winner: a share of the participants tries the versions, the "
        "others wait for the winning version.\n"
        "Fixed split: participants are shared among the versions at fixed "
        "percentages, for as long as the step runs.",
    )
    ab_test_share = fields.Integer(
        string="Test Share (%)",
        default=20,
        help="Percentage of the participants that try the versions while the test "
        "runs. The others wait for the winning version.",
    )
    ab_decision = fields.Selection(
        [("auto", "Automatic, after the test period"), ("manual", "Manual")],
        string="Winner Choice",
        default="auto",
        required=True,
    )
    ab_period = fields.Integer(string="Test Period", default=24)
    ab_period_type = fields.Selection(
        [("hours", "Hour(s)"), ("days", "Day(s)")],
        string="Test Period Unit",
        default="hours",
        required=True,
    )
    ab_metric = fields.Selection(
        [
            ("open_rate", "Open rate"),
            ("click_rate", "Click rate"),
            ("reply_rate", "Reply rate"),
            ("conversion_rate", "Conversion rate"),
            ("revenue", "Revenue"),
        ],
        string="Winner Metric",
        compute="_compute_ab_metric",
        store=True,
        readonly=False,
        precompute=True,
    )
    ab_variant_ids = fields.One2many(
        "automation.step.variant", "step_id", string="Versions", copy=True
    )
    ab_started_on = fields.Datetime(string="Test Started On", readonly=True, copy=False)
    ab_decision_date = fields.Datetime(
        string="Decision Time",
        compute="_compute_ab_decision_date",
        store=True,
        copy=False,
    )
    ab_winner_id = fields.Many2one(
        "automation.step.variant",
        string="Winner",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    ab_decided_on = fields.Datetime(string="Decided On", readonly=True, copy=False)
    ab_decided_by = fields.Selection(
        [
            ("auto", "Automatically"),
            ("manual", "Manually"),
            ("no_results", "No results"),
        ],
        string="Decided",
        readonly=True,
        copy=False,
    )
    # R43: participant steps assigned during the test, held ones included.
    ab_assigned_count = fields.Integer(
        string="Assigned During the Test", readonly=True, copy=False
    )
    ab_held_count = fields.Integer(string="Held", compute="_compute_ab_held_count")

    # ------------------------------------------------------------
    # Computes and constraints (R41, R50)
    # ------------------------------------------------------------

    @api.depends("step_type")
    def _compute_ab_metric(self):
        for step in self:
            allowed = METRICS_BY_STEP_TYPE.get(step.step_type, ())
            if step.ab_metric not in allowed:
                step.ab_metric = DEFAULT_METRIC.get(step.step_type, "open_rate")

    @api.depends(
        "ab_enabled",
        "ab_mode",
        "ab_decision",
        "ab_started_on",
        "ab_period",
        "ab_period_type",
    )
    def _compute_ab_decision_date(self):
        """R42: in automatic mode, the test start plus the test period."""
        for step in self:
            if (
                step.ab_enabled
                and step.ab_mode == "winner"
                and step.ab_decision == "auto"
                and step.ab_started_on
            ):
                step.ab_decision_date = step.ab_started_on + relativedelta(
                    **{step.ab_period_type or "hours": step.ab_period}
                )
            else:
                step.ab_decision_date = False

    @api.depends("ab_enabled")
    def _compute_ab_held_count(self):
        """R53: held steps still waiting. One grouped read."""
        counts = {}
        steps = self.filtered(lambda s: s._origin and s.ab_enabled)._origin
        if steps:
            counts = dict(
                self.env["automation.record.step"]
                .sudo()
                ._read_group(
                    [
                        ("configuration_step_id", "in", steps.ids),
                        ("ab_held", "=", True),
                        ("state", "=", "scheduled"),
                    ],
                    ["configuration_step_id"],
                    ["__count"],
                )
            )
        for step in self:
            step.ab_held_count = counts.get(step._origin, 0)

    @api.constrains(
        "ab_enabled",
        "step_type",
        "ab_mode",
        "ab_test_share",
        "ab_period",
        "ab_metric",
        "ab_variant_ids",
    )
    def _check_ab_settings(self):
        for step in self.filtered("ab_enabled"):
            if step.step_type not in AB_STEP_TYPES:
                raise ValidationError(
                    self.env._(
                        "Only email and SMS steps can have an A/B test (step %s).",
                        step.name,
                    )
                )
            if not 2 <= step.ab_test_share <= 100:
                raise ValidationError(
                    self.env._("The test share must be between 2 and 100 %.")
                )
            if step.ab_period < 1:
                raise ValidationError(
                    self.env._("The test period must be at least one hour or day.")
                )
            if step.ab_metric not in METRICS_BY_STEP_TYPE[step.step_type]:
                raise ValidationError(
                    self.env._(
                        "This winner metric is not available for this kind of step."
                    )
                )
            if (
                step.ab_metric in GOAL_METRICS
                and step.configuration_id.goal_kind == "none"
            ):
                raise ValidationError(
                    self.env._(
                        "The conversion rate and the revenue need a goal on the "
                        "automation."
                    )
                )
            variants = step.ab_variant_ids
            if len(variants) > len(VARIANT_CODES):
                raise ValidationError(
                    self.env._("A step has at most five versions, A to E.")
                )
            if step.ab_mode == "split" and len(variants) >= 2:
                shares = variants.mapped("share")
                if any(not 1 <= share <= 99 for share in shares) or sum(shares) != 100:
                    raise ValidationError(
                        self.env._(
                            "In a fixed split, each version gets 1 to 99 % of the "
                            "participants, and the shares add up to 100 %."
                        )
                    )

    @api.onchange("ab_enabled")
    def _onchange_ab_enabled(self):
        """R40: turning the option on shows versions A and B at once."""
        if self.ab_enabled and not self.ab_variant_ids:
            self.ab_variant_ids = [
                Command.create({"code": "A", "share": 50}),
                Command.create({"code": "B", "share": 50}),
            ]

    # ------------------------------------------------------------
    # CRUD: variants, step mailings and locks (R40, R48)
    # ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        steps = super().create(vals_list)
        steps._ab_ensure_variants()
        return steps

    def write(self, vals):
        self._ab_check_locks(vals)
        turning_off = self.browse()
        if "ab_enabled" in vals and not vals["ab_enabled"]:
            turning_off = self.filtered("ab_enabled")
        moving = self.browse()
        if any(fname in vals for fname in LOCKED_AT_DECISION):
            moving = self.filtered(lambda s: s.ab_enabled and s.ab_started_on)
        result = super().write(vals)
        if turning_off:
            turning_off._ab_disable()
        if vals.get("ab_enabled"):
            self._ab_ensure_variants()
        if "step_type" in vals:
            self.ab_variant_ids._ab_create_mailings()
        if vals.get("name"):
            self.ab_variant_ids._ab_rename_mailings()
        if moving:
            moving._ab_reschedule_held()
        return result

    def unlink(self):
        # Variants are removed by the database cascade, without unlink().
        (self | self._get_descendants()).ab_variant_ids._ab_retire_mailings()
        return super().unlink()

    def _ab_check_locks(self, vals):
        """R48: refuse changes the test start or the decision locks."""
        for step in self.filtered(lambda s: s.ab_enabled):
            changed = [
                fname
                for fname in (*LOCKED_AT_START, *LOCKED_AT_DECISION)
                if fname in vals and step._ab_value_changes(fname, vals[fname])
            ]
            if any(fname in LOCKED_AT_START for fname in changed):
                step._ab_check_not_started()
            if step.ab_winner_id and any(
                fname in LOCKED_AT_DECISION for fname in changed
            ):
                raise UserError(
                    self.env._(
                        "The A/B test of step %s is decided: its settings can no "
                        "longer change.",
                        step.name,
                    )
                )

    def _ab_value_changes(self, fname, value):
        field = self._fields[fname]
        current = self[fname]
        if field.type == "many2one":
            return current.id != (value or False)
        return current != value

    def _ab_check_not_started(self):
        """R48: once the test started, its versions, mode and shares stay."""
        started = self.filtered(lambda s: s.ab_enabled and s.ab_started_on)
        if started:
            raise UserError(
                self.env._(
                    "The A/B test of step %s has started: its versions, their "
                    "templates, the mode and the shares can no longer change. Pick "
                    "a winner instead.",
                    started[0].name,
                )
            )

    def _ab_ensure_variants(self):
        """R40: an A/B step has variant A (the step itself) and at least one
        other variant."""
        Variant = self.env["automation.step.variant"]
        vals_list = []
        for step in self.filtered("ab_enabled"):
            codes = step.ab_variant_ids.mapped("code")
            if "A" not in codes:
                vals_list.append({"step_id": step.id, "code": "A"})
            if not [code for code in codes if code != "A"]:
                vals_list.append({"step_id": step.id})
        if vals_list:
            Variant.create(vals_list)
            self.invalidate_recordset(["ab_variant_ids"])

    def _ab_disable(self):
        """Turning the option off before the test starts removes the
        variants (R40, R48)."""
        self._ab_check_not_started()
        self.ab_variant_ids.unlink()
        self.write(
            {
                "ab_assigned_count": 0,
                "ab_winner_id": False,
                "ab_decided_on": False,
                "ab_decided_by": False,
            }
        )

    def _ab_balance_shares(self):
        """R41: give equal shares to the variants unless they already have
        valid ones."""
        for step in self:
            variants = step.ab_variant_ids.sorted("sequence")
            shares = variants.mapped("share")
            if variants and (any(share <= 0 for share in shares) or sum(shares) != 100):
                for variant, share in zip(
                    variants, default_shares(len(variants)), strict=True
                ):
                    if variant.share != share:
                        variant.share = share

    # ------------------------------------------------------------
    # Assignment (R42, R43, R45)
    # ------------------------------------------------------------

    def _ab_lock(self):
        """R43: hold the step's row until the end of the transaction, so
        that two transactions never assign for the same step at once. A
        concurrent run waits for the lock."""
        self.ensure_one()
        self.env.execute_query(
            SQL(
                "SELECT id FROM automation_configuration_step WHERE id = %s "
                "FOR NO KEY UPDATE",
                self.id,
            )
        )

    def _ab_groups(self):
        """R43: the groups in order (variants A, B, …, then held in "pick a
        winner" mode) with their share and the number already in each.

        :return: list of (variant or False, share as a Fraction, count)
        """
        self.ensure_one()
        variants = self.ab_variant_ids.sorted("sequence")
        if self.ab_mode == "split":
            return [
                (variant, Fraction(variant.share), variant.ab_test_count)
                for variant in variants
            ]
        each = Fraction(self.ab_test_share, len(variants))
        held_count = self.ab_assigned_count - sum(variants.mapped("ab_test_count"))
        return [(variant, each, variant.ab_test_count) for variant in variants] + [
            (False, Fraction(100 - self.ab_test_share), held_count)
        ]

    def _ab_next_group(self):
        """R43: the group of the next participant step: the one with the
        largest n × share ÷ 100 − count, ties to the earlier group. Counts it.

        :return: the variant, or False for "held"
        """
        self.ensure_one()
        groups = self._ab_groups()
        n = self.ab_assigned_count + 1
        best_index = max(
            range(len(groups)),
            key=lambda i: (n * groups[i][1] / 100 - groups[i][2], -i),
        )
        variant = groups[best_index][0]
        values = {"ab_assigned_count": n}
        if not self.ab_started_on:
            values["ab_started_on"] = fields.Datetime.now()
        self.sudo().write(values)
        if variant:
            variant.sudo().ab_test_count += 1
        return variant

    def _ab_held_steps(self):
        return (
            self.env["automation.record.step"]
            .sudo()
            .search(
                [
                    ("configuration_step_id", "in", self.ids),
                    ("ab_held", "=", True),
                    ("state", "=", "scheduled"),
                ]
            )
        )

    def _ab_held_date(self):
        """R45: the date of a held step: the decision time, or none in manual
        mode."""
        self.ensure_one()
        if self.ab_decision == "auto" and self.ab_mode == "winner":
            return self.ab_decision_date
        return False

    def _ab_reschedule_held(self):
        """R48: a new period or decision moves the held steps."""
        for step in self.filtered(lambda s: not s.ab_winner_id):
            date = step._ab_held_date()
            step._ab_held_steps().write({"scheduled_date": date})
            step._ab_trigger_step_job(date)

    def _ab_trigger_step_job(self, date):
        """A cron trigger for the step job at ``date``, unless one exists."""
        if not date:
            return
        cron = self.env.ref(STEP_JOB_CRON).sudo()
        exists = (
            self.env["ir.cron.trigger"]
            .sudo()
            .search_count([("cron_id", "=", cron.id), ("call_at", "=", date)], limit=1)
        )
        if not exists:
            cron._trigger(date)

    # ------------------------------------------------------------
    # Decision (R46, R47)
    # ------------------------------------------------------------

    def _ab_best_variant(self, values):
        """The variant with the highest value, ties to the earlier one."""
        self.ensure_one()
        best = self.env["automation.step.variant"]
        for variant in self.ab_variant_ids.sorted("sequence"):
            if not best or values.get(variant, 0.0) > values.get(best, 0.0):
                best = variant
        return best

    def _ab_decide(self):
        """R46: pick the variant with the best metric over its traces. If no
        variant has a message that reached its recipient, A wins with the
        reason "no results"."""
        self.ensure_one()
        variants = self.ab_variant_ids.sorted("sequence")
        variants.invalidate_recordset()
        values = variants._ab_metric_values(self.ab_metric)
        for variant in variants:
            variant.sudo().metric_values = {
                "metric": self.ab_metric,
                "value": values.get(variant, 0.0),
            }
        if any(variant._ab_reached() for variant in variants):
            self._ab_set_winner(self._ab_best_variant(values), "auto")
        else:
            variant_a = variants.filtered(lambda v: v.code == "A")
            self._ab_set_winner(variant_a, "no_results")

    def _ab_set_winner(self, variant, decided_by):
        now = fields.Datetime.now()
        self.sudo().write(
            {
                "ab_winner_id": variant.id,
                "ab_decided_on": now,
                "ab_decided_by": decided_by,
            }
        )
        held = self._ab_held_steps()
        if held and decided_by == "manual":
            held.write({"scheduled_date": now})
            self._ab_trigger_step_job(now)

    def _ab_pick_winner(self, variant, decided_by):
        """R47: a manager picks a winner, in both modes, before any winner
        exists. The held steps are due at once."""
        self.ensure_one()
        if not self.ab_enabled or variant.step_id != self:
            raise UserError(self.env._("This step has no such A/B test version."))
        self._ab_lock()
        self.invalidate_recordset(["ab_winner_id"])
        if self.ab_winner_id:
            raise UserError(
                self.env._(
                    "A winner was already picked for the A/B test of step %s.",
                    self.name,
                )
            )
        self._ab_set_winner(variant, decided_by)

    def _ab_decide_if_due(self):
        """R46: decide an automatic test whose decision time has passed."""
        self.ensure_one()
        if (
            not self.ab_winner_id
            and self.ab_decision_date
            and self.ab_decision_date <= fields.Datetime.now()
        ):
            self._ab_decide()

    @api.model
    def _ab_decide_due(self):
        """R46: the step job decides every automatic test whose decision time
        has passed, before it runs the due steps."""
        steps = self.sudo().search(
            [
                ("ab_enabled", "=", True),
                ("ab_winner_id", "=", False),
                ("ab_decision_date", "<=", fields.Datetime.now()),
            ]
        )
        for step in steps:
            try:
                with self.env.cr.savepoint():
                    step._ab_lock()
                    step.invalidate_recordset(["ab_winner_id"])
                    step._ab_decide_if_due()
            except TransactionRollbackError:
                raise
            except Exception:
                _logger.exception("Automation step %s: A/B decision failed", step.id)

    # ------------------------------------------------------------
    # Figures (R54)
    # ------------------------------------------------------------

    @api.depends("mailing_id", "ab_variant_ids")
    def _compute_mailing_figures(self):
        """R54: an A/B step counts the traces of all its variants' step
        mailings (phase 1 R36 counts the step mailing alone)."""
        mailings_by_record = {
            step: step.sudo().mailing_id | step.sudo().ab_variant_ids.variant_mailing_id
            for step in self
        }
        figures = self.env["automation.configuration"]._get_mailing_figures(
            mailings_by_record
        )
        for step in self:
            step.update(figures[step])

    def action_view_traces(self):
        """R54: a figure of an A/B step opens the traces of all its
        variants."""
        self.ensure_one()
        if not self.ab_variant_ids:
            return super().action_view_traces()
        return self.env["automation.configuration"]._action_view_traces(
            self.sudo().mailing_id | self.sudo().ab_variant_ids.variant_mailing_id,
            self.env.context.get("automation_figure"),
        )

    # ------------------------------------------------------------
    # JSON export and import (R58)
    # ------------------------------------------------------------

    def _export_step(self, extra_data):
        data = super()._export_step(extra_data)
        if data is None or not self.ab_enabled:
            return data
        configuration = self.configuration_id
        variants = []
        for variant in self.ab_variant_ids.sorted("sequence"):
            own_mail = variant.code != "A" and variant.variant_mail_template_id
            own_sms = variant.code != "A" and variant.variant_sms_template_id
            # automation_oca's helper gives False for no template.
            mail_xmlid = configuration._get_external_xmlid(own_mail)
            if mail_xmlid and mail_xmlid not in extra_data["mail_templates"]:
                extra_data["mail_templates"][mail_xmlid] = (
                    self._export_mail_template_values(own_mail)
                )
            variants.append(
                {
                    "code": variant.code,
                    "share": variant.share,
                    "mail_template_id": mail_xmlid,
                    "sms_template_id": configuration._get_external_xmlid(own_sms),
                }
            )
        data["ab_test"] = {
            "enabled": True,
            "mode": self.ab_mode,
            "test_share": self.ab_test_share,
            "decision": self.ab_decision,
            "period": self.ab_period,
            "period_type": self.ab_period_type,
            "metric": self.ab_metric,
            "variants": variants,
        }
        return data

    @api.model
    def _ab_import_values(self, ab_data):
        """R58: the step values of an exported A/B test, which starts fresh."""
        if not ab_data or not ab_data.get("enabled"):
            return {}

        def ref(xmlid):
            record = xmlid and self.env.ref(xmlid, raise_if_not_found=False)
            return record.id if record else False

        commands = []
        for variant in ab_data.get("variants") or []:
            values = {"code": variant.get("code"), "share": variant.get("share") or 0}
            if variant.get("code") != "A":
                values.update(
                    variant_mail_template_id=ref(variant.get("mail_template_id")),
                    variant_sms_template_id=ref(variant.get("sms_template_id")),
                )
            commands.append(Command.create(values))
        values = {
            "ab_enabled": True,
            "ab_mode": ab_data.get("mode") or "winner",
            "ab_test_share": ab_data.get("test_share") or 20,
            "ab_decision": ab_data.get("decision") or "auto",
            "ab_period": ab_data.get("period") or 24,
            "ab_period_type": ab_data.get("period_type") or "hours",
            "ab_variant_ids": commands,
        }
        if ab_data.get("metric"):
            values["ab_metric"] = ab_data["metric"]
        return values
