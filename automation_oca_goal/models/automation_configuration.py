# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
from collections import defaultdict
from datetime import datetime, time, timedelta

from psycopg2.extensions import TransactionRollbackError

from odoo import api, fields, models, modules
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools import SQL, float_round
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)

DATE_TYPES = ("date", "datetime")
AMOUNT_TYPES = ("monetary", "integer", "float")
# R30: a message with one of these statuses did not reach its recipient.
NOT_DELIVERED = ("bounce", "error", "cancel")
MAX_ATTRIBUTION_DAYS = 365
MANAGER_GROUP = "automation_oca.group_automation_manager"


def _rate(numerator, denominator):
    """A percentage with two decimals, 0.00 when there is nothing to divide
    (R33, as phase 1 section D)."""
    if not denominator:
        return 0.0
    return float_round(100.0 * numerator / denominator, precision_digits=2)


def goal_time(value):
    """R12: the goal time of a date or datetime value (UTC), or None.

    A date *d* is taken as *d* 23:59:59, so that a goal dated on the day of
    enrolment counts."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time(23, 59, 59))


def touch_time(trace, basis):
    """R30: the time a trace counts as a touch for the attribution basis, or
    None if it is no touch for that basis."""
    if basis == "sent":
        if trace.trace_status in NOT_DELIVERED:
            return None
        return trace.sent_datetime or None
    if basis == "open" and trace.trace_type != "sms":
        return trace.open_datetime or None
    # "clicked", and "opened" for SMS, which have no open.
    return trace.links_click_datetime or None


class AutomationConfiguration(models.Model):
    _inherit = "automation.configuration"

    # ------------------------------------------------------------
    # Goal settings (R10)
    # ------------------------------------------------------------

    goal_kind = fields.Selection(
        [
            ("none", "No goal"),
            ("document", "The document itself"),
            ("related", "A related record"),
        ],
        string="Goal",
        required=True,
        default="none",
        tracking=True,
        help="What the participants of this automation should do. The document "
        "itself: the participant's own record matches a filter (for example a "
        "lead is won). A related record: a record of another model, linked to "
        "the participant's record or to its contact, matches a filter (for "
        "example a won deal of the contact).",
    )
    goal_domain = fields.Char(
        string="Goal Filter",
        default="[]",
        help="Records of the automation's model that have reached the goal.",
    )
    goal_model_id = fields.Many2one(
        "ir.model",
        ondelete="set null",
        help="Model of the related records that show the goal.",
    )
    goal_model = fields.Char(related="goal_model_id.model", string="Goal Model Name")
    goal_related_domain = fields.Char(
        string="Related Record Filter",
        default="[]",
        help="Records of the goal model that have reached the goal.",
    )
    goal_target_model_id = fields.Many2one(
        "ir.model",
        compute="_compute_goal_target_model_id",
        help="The model whose records reach the goal.",
    )
    goal_link_field_id = fields.Many2one(
        "ir.model.fields",
        string="Link Field",
        ondelete="set null",
        domain="[('model_id', '=', goal_model_id), ('ttype', '=', 'many2one'), "
        "('store', '=', True)]",
        help="Field of the related record that points at the participant's "
        "record, or at its contact.",
    )
    goal_date_field_id = fields.Many2one(
        "ir.model.fields",
        ondelete="set null",
        help="When the record reached the goal. Without it, a record of the "
        "automation's model reaches the goal when the check finds it.",
    )
    goal_amount_field_id = fields.Many2one(
        "ir.model.fields",
        ondelete="set null",
        help="The revenue a goal brings. Amounts in another currency are "
        "converted to the reporting currency at the goal date.",
    )
    goal_stop = fields.Boolean(
        string="Stop When Reached",
        default=True,
        help="Cancel the remaining steps of a participant once it reaches the "
        "goal, and of a participant whose record has already reached it when it "
        "enters the automation.",
    )
    attribution_days = fields.Integer(
        string="Attribution Window (Days)",
        default=7,
        help="A goal reached up to this many days after a message of the "
        "automation counts as a conversion of that message (0 to 365).",
    )
    attribution_basis = fields.Selection(
        [("sent", "Sent"), ("open", "Opened"), ("click", "Clicked")],
        default="sent",
        required=True,
        help="Which messages count for the attribution window: those sent, "
        "those opened (clicked for SMS), or those clicked.",
    )
    reporting_currency_id = fields.Many2one(
        "res.currency",
        compute="_compute_reporting_currency_id",
        compute_sudo=True,
        help="Currency of the automation's company, or of the main company.",
    )

    # ------------------------------------------------------------
    # Figures (R33)
    # ------------------------------------------------------------

    goal_enrolled_count = fields.Integer(
        string="Participants", compute="_compute_goal_counts"
    )
    goal_met_at_entry_count = fields.Integer(
        string="Met at Entry", compute="_compute_goal_counts"
    )
    goal_reached_count = fields.Integer(
        string="Reached", compute="_compute_goal_counts"
    )
    goal_reach_rate = fields.Float(
        string="Reach Rate", compute="_compute_goal_counts", digits=(16, 2)
    )
    goal_attributed_count = fields.Integer(
        string="Conversions", compute="_compute_goal_counts"
    )
    goal_conversion_rate = fields.Float(
        compute="_compute_goal_counts",
        digits=(16, 2),
    )
    goal_revenue = fields.Monetary(
        string="Revenue",
        compute="_compute_goal_revenue",
        currency_field="reporting_currency_id",
        groups=MANAGER_GROUP,
    )
    goal_attributed_revenue = fields.Monetary(
        string="Attributed Revenue",
        compute="_compute_goal_revenue",
        currency_field="reporting_currency_id",
        groups=MANAGER_GROUP,
    )

    @api.depends("goal_kind", "model_id", "goal_model_id")
    def _compute_goal_target_model_id(self):
        for configuration in self:
            configuration.goal_target_model_id = (
                configuration.goal_model_id
                if configuration.goal_kind == "related"
                else configuration.model_id
            )

    @api.depends("company_id.currency_id")
    def _compute_reporting_currency_id(self):
        main_currency = self.env.ref("base.main_company").currency_id
        for configuration in self:
            configuration.reporting_currency_id = (
                configuration.company_id.currency_id or main_currency
            )

    # ------------------------------------------------------------
    # Checks of the settings (R10)
    # ------------------------------------------------------------

    def _goal_link_target(self):
        """R10: what the link field points at: "document" (the participant's
        record), "partner" (the contact of the participant's record), or
        False when the link field cannot be used."""
        self.ensure_one()
        link = self.goal_link_field_id
        if not link or link.ttype != "many2one" or link.model_id != self.goal_model_id:
            return False
        if link.relation == self.model:
            return "document"
        if link.relation == "res.partner" and self.model in self.env:
            partner_field = self.env[self.model]._fields.get("partner_id")
            if (
                partner_field
                and partner_field.type == "many2one"
                and partner_field.comodel_name == "res.partner"
            ):
                return "partner"
        return False

    @api.constrains(
        "goal_kind",
        "model_id",
        "goal_model_id",
        "goal_link_field_id",
        "goal_date_field_id",
        "goal_amount_field_id",
    )
    def _check_goal_fields(self):
        for configuration in self.filtered(lambda c: c.goal_kind != "none"):
            target = configuration.goal_target_model_id
            if configuration.goal_kind == "related":
                if not (
                    configuration.goal_model_id
                    and configuration.goal_link_field_id
                    and configuration.goal_date_field_id
                ):
                    raise ValidationError(
                        self.env._(
                            "A goal on a related record needs its model, a link "
                            "field and a date field."
                        )
                    )
                if not configuration._goal_link_target():
                    raise ValidationError(
                        self.env._(
                            "The link field %(field)s must point at a record of the "
                            "automation's model or, when that model has a contact, "
                            "at a contact.",
                            field=configuration.goal_link_field_id.display_name,
                        )
                    )
            date_field = configuration.goal_date_field_id
            if date_field and (
                date_field.model_id != target or date_field.ttype not in DATE_TYPES
            ):
                raise ValidationError(
                    self.env._(
                        "The goal date field must be a date or date and time field "
                        "of %(model)s.",
                        model=target.display_name,
                    )
                )
            amount_field = configuration.goal_amount_field_id
            if amount_field and (
                amount_field.model_id != target
                or amount_field.ttype not in AMOUNT_TYPES
            ):
                raise ValidationError(
                    self.env._(
                        "The goal amount field must be a number or amount field of "
                        "%(model)s.",
                        model=target.display_name,
                    )
                )

    @api.constrains("goal_kind", "goal_domain", "goal_related_domain", "goal_model_id")
    def _check_goal_domains(self):
        for configuration in self.filtered(lambda c: c.goal_kind != "none"):
            try:
                configuration._goal_filter_domain()
            except Exception as error:
                raise ValidationError(
                    self.env._("The goal filter is not valid: %(error)s", error=error)
                ) from error

    @api.constrains("attribution_days")
    def _check_attribution_days(self):
        for configuration in self:
            if not 0 <= configuration.attribution_days <= MAX_ATTRIBUTION_DAYS:
                raise ValidationError(
                    self.env._(
                        "The attribution window is from 0 to %(days)s days.",
                        days=MAX_ATTRIBUTION_DAYS,
                    )
                )

    # ------------------------------------------------------------
    # Goal records (R11 to R13)
    # ------------------------------------------------------------

    def _goal_filter_domain(self):
        """The goal filter of the goal records' model, evaluated and checked
        against that model."""
        self.ensure_one()
        if self.goal_kind == "related":
            model, text = self.goal_model, self.goal_related_domain
        else:
            model, text = self.model, self.goal_domain
        domain = Domain(safe_eval(text or "[]", self._get_eval_context()))
        # Raises on a field that does not exist.
        self.env[model].sudo()._search(domain)
        return domain

    def _goal_records_model(self):
        """The model of the goal records, archived ones included (R11)."""
        model = self.goal_model if self.goal_kind == "related" else self.model
        return self.env[model].sudo().with_context(active_test=False)

    def _goal_record_fnames(self):
        """Fields to read on the goal records."""
        Model = self._goal_records_model()
        fnames = []
        if self.goal_kind == "related":
            fnames.append(self.goal_link_field_id.name)
        if self.goal_date_field_id:
            fnames.append(self.goal_date_field_id.name)
        amount_field = self.goal_amount_field_id
        if amount_field:
            fnames.append(amount_field.name)
            if amount_field.ttype == "monetary":
                currency_fname = Model._fields[amount_field.name].get_currency_field(
                    Model
                )
                if currency_fname:
                    fnames.append(currency_fname)
        return fnames

    def _goal_amount(self, goal_record, goal_date, rates):
        """R13: the goal record's amount in the reporting currency.

        :param dict rates: conversions already made in this check, by
          (currency, date), so that the rate is read once for each
        """
        currency = self.reporting_currency_id
        amount_field = self.goal_amount_field_id
        if not amount_field:
            return 0.0
        value = goal_record[amount_field.name] or 0.0
        if amount_field.ttype == "monetary":
            currency_fname = goal_record._fields[amount_field.name].get_currency_field(
                goal_record
            )
            record_currency = currency_fname and goal_record[currency_fname]
            if record_currency and record_currency != currency:
                key = (record_currency.id, goal_date.date())
                if key not in rates:
                    rates[key] = record_currency._convert(
                        1.0,
                        currency,
                        self.company_id or self.env.ref("base.main_company"),
                        goal_date.date(),
                        round=False,
                    )
                value *= rates[key]
        return currency.round(value)

    def _goal_participant_rows(self, now, record_ids=None):
        """R15: the tracked participants of the automation, or those of
        ``record_ids`` that are tracked, as (id, res_id, enrolment) tuples.

        A participant is tracked while it runs, then until its latest
        participant step's processing time plus the attribution window. Test
        participants and participants met at entry are left out (R11, R17).
        One query."""
        self.ensure_one()
        if record_ids is not None and not record_ids:
            return []
        self.env["automation.record"].flush_model(
            [
                "configuration_id",
                "model",
                "res_id",
                "is_test",
                "state",
                "goal_met_at_entry",
            ]
        )
        self.env["automation.record.step"].flush_model(["record_id", "processed_on"])
        query = SQL(
            """
            SELECT participant.id, participant.res_id, participant.create_date
              FROM automation_record participant
             WHERE participant.configuration_id = %(configuration)s
               AND participant.model = %(model)s
               AND participant.res_id IS NOT NULL
               AND participant.is_test IS NOT TRUE
               AND participant.goal_met_at_entry IS NOT TRUE
               AND %(subset)s
               AND (participant.state = 'run'
                    OR EXISTS (
                        SELECT 1
                          FROM automation_record_step step
                         WHERE step.record_id = participant.id
                           AND step.processed_on >= %(tracked_since)s))
          ORDER BY participant.id
            """,
            configuration=self.id,
            model=self.model,
            subset=(
                SQL("participant.id IN %s", tuple(record_ids))
                if record_ids is not None
                else SQL("TRUE")
            ),
            tracked_since=now - timedelta(days=self.attribution_days),
        )
        self.env.cr.execute(query)
        return self.env.cr.fetchall()

    def _goal_candidates(self, rows, now, existing):
        """R11, R12: the goal records that give the participants a new hit.

        :param list rows: (participant id, res_id, enrolment) tuples
        :param set existing: (participant id, model, res_id) of the hits
          already recorded
        :return: list of (participant id, goal record, goal time)
        """
        self.ensure_one()
        GoalRecords = self._goal_records_model()
        fnames = self._goal_record_fnames()
        domain = self._goal_filter_domain()
        date_fname = self.goal_date_field_id.name
        candidates = []

        def counts(goal_date, enrolment):
            return goal_date and enrolment <= goal_date <= now

        if self.goal_kind == "document":
            reached = {pid for pid, _model, _res_id in existing}
            res_ids = [res_id for _pid, res_id, _enrolment in rows]
            documents = GoalRecords.search_fetch(
                domain & Domain("id", "in", res_ids), fnames
            )
            by_id = {document.id: document for document in documents}
            for pid, res_id, enrolment in rows:
                document = by_id.get(res_id)
                if pid in reached or not document:
                    continue
                goal_date = goal_time(document[date_fname]) if date_fname else now
                if counts(goal_date, enrolment):
                    candidates.append((pid, document, goal_date))
            return candidates

        # Related goal: the records that point at the participant's record,
        # or at its contact (R10).
        if self._goal_link_target() == "document":
            targets = {pid: res_id for pid, res_id, _enrolment in rows}
        else:
            documents = self.env[self.model].sudo().with_context(active_test=False)
            documents = documents.search_fetch(
                [("id", "in", [res_id for _pid, res_id, _enrolment in rows])],
                ["partner_id"],
            )
            partners = {document.id: document.partner_id.id for document in documents}
            targets = {pid: partners.get(res_id) for pid, res_id, _enrolment in rows}
        link_fname = self.goal_link_field_id.name
        earliest = min(enrolment for _pid, _res_id, enrolment in rows)
        if self.goal_date_field_id.ttype == "date":
            earliest, latest = earliest.date(), now.date()
        else:
            latest = now
        goal_records = GoalRecords.search_fetch(
            domain
            & Domain(
                link_fname, "in", [target for target in targets.values() if target]
            )
            & Domain(date_fname, ">=", earliest)
            & Domain(date_fname, "<=", latest),
            fnames,
            order="id",
        )
        by_target = defaultdict(list)
        for goal_record in goal_records:
            by_target[goal_record[link_fname].id].append(goal_record)
        for pid, _res_id, enrolment in rows:
            for goal_record in by_target.get(targets[pid], []) if targets[pid] else []:
                if (pid, goal_record._name, goal_record.id) in existing:
                    continue
                goal_date = goal_time(goal_record[date_fname])
                if counts(goal_date, enrolment):
                    candidates.append((pid, goal_record, goal_date))
        return candidates

    def _goal_touches(self, record_ids):
        """R30: the touches of the participants, by participant: lists of
        (touch time, trace id, trace). Two queries."""
        self.ensure_one()
        traces = (
            self.env["mailing.trace"]
            .sudo()
            .with_context(active_test=False)
            .search_fetch(
                [
                    ("automation_record_step_id.record_id", "in", list(record_ids)),
                    ("mass_mailing_id.automation_configuration_id", "=", self.id),
                ],
                [
                    "automation_record_step_id",
                    "trace_type",
                    "trace_status",
                    "sent_datetime",
                    "open_datetime",
                    "links_click_datetime",
                ],
            )
        )
        traces.automation_record_step_id.fetch(["record_id", "configuration_step_id"])
        touches = defaultdict(list)
        for trace in traces:
            moment = touch_time(trace, self.attribution_basis)
            if moment:
                touches[trace.automation_record_step_id.record_id.id].append(
                    (moment, trace.id, trace)
                )
        return touches

    def _goal_last_touch(self, touches, goal_date):
        """R30, R31: the touch credited with a goal reached at ``goal_date``:
        the latest touch at most ``attribution_days`` before it (ties: the
        highest trace id), or None."""
        window = timedelta(days=self.attribution_days)
        eligible = [
            touch for touch in touches if touch[0] <= goal_date <= touch[0] + window
        ]
        if not eligible:
            return None
        return max(eligible, key=lambda touch: (touch[0], touch[1]))[2]

    def _goal_find_hits(self, rows, now):
        """Look for new hits of the given participants and record them (R11
        to R14, R30, R31). The number of queries does not depend on the number
        of participants or hits (R6, R16).

        :param list rows: (participant id, res_id, enrolment) tuples of
          tracked participants (``_goal_participant_rows``)
        :return: the new hits
        """
        self.ensure_one()
        Hit = self.env["automation.goal.hit"].sudo()
        if self.goal_kind == "none" or not rows:
            return Hit
        record_ids = [pid for pid, _res_id, _enrolment in rows]
        existing = {
            (hit.record_id.id, hit.res_model, hit.res_id)
            for hit in Hit.search_fetch(
                [("record_id", "in", record_ids)], ["record_id", "res_model", "res_id"]
            )
        }
        candidates = self._goal_candidates(rows, now, existing)
        if not candidates:
            return Hit
        touches = self._goal_touches({pid for pid, _record, _date in candidates})
        currency = self.reporting_currency_id
        rates = {}
        values = []
        for pid, goal_record, goal_date in candidates:
            trace = self._goal_last_touch(touches.get(pid, []), goal_date)
            values.append(
                {
                    "configuration_id": self.id,
                    "record_id": pid,
                    "res_model": goal_record._name,
                    "res_id": goal_record.id,
                    "goal_date": goal_date,
                    "currency_id": currency.id,
                    "amount": self._goal_amount(goal_record, goal_date, rates),
                    "attributed": bool(trace),
                    "trace_id": trace.id if trace else False,
                    "record_step_id": (
                        trace.automation_record_step_id.id if trace else False
                    ),
                    "configuration_step_id": (
                        trace.automation_record_step_id.configuration_step_id.id
                        if trace
                        else False
                    ),
                }
            )
        hits = Hit._create_hits(values)
        if self.goal_stop:
            # R14: the participant's remaining steps are cancelled.
            self.env["automation.record.step"].sudo().search(
                [
                    ("record_id", "in", list({value["record_id"] for value in values})),
                    ("state", "=", "scheduled"),
                ]
            ).cancel()
        return hits

    # ------------------------------------------------------------
    # When goals are checked (R14, R16, R17)
    # ------------------------------------------------------------

    def _goal_documents_matching(self, res_ids):
        """R17: the ids of documents among ``res_ids`` that match the goal
        filter of a document goal."""
        self.ensure_one()
        return set(
            self._goal_records_model()
            .search(self._goal_filter_domain() & Domain("id", "in", list(res_ids)))
            .ids
        )

    def _check_goals(self):
        """R16: look for hits of the automation's tracked participants.

        :return: the number of participants checked
        """
        self.ensure_one()
        configuration = self.sudo()
        if configuration.goal_kind == "none":
            return 0
        now = fields.Datetime.now()
        rows = configuration._goal_participant_rows(now)
        configuration._goal_find_hits(rows, now)
        return len(rows)

    def _goal_check_before_run(self, record_steps):
        """R14: before participant steps of this automation run, look for
        their participants' hits, then cancel the steps of participants that
        have a hit (or were met at entry) when "stop when reached" is on.
        Queries do not depend on the number of steps (R6)."""
        self.ensure_one()
        configuration = self.sudo()
        now = fields.Datetime.now()
        records = record_steps.record_id
        rows = configuration._goal_participant_rows(now, record_ids=records.ids)
        configuration._goal_find_hits(rows, now)
        if not configuration.goal_stop:
            return
        stopped = records.filtered(lambda r: r.goal_reached or r.goal_met_at_entry)
        record_steps.sudo().filtered(
            lambda step: step.record_id in stopped and step.state == "scheduled"
        ).cancel()

    @api.model
    def _cron_check_goals(self):
        """R16: the scheduled action "Automation: check goals". One
        automation at a time, each committed with its progress (outside
        tests)."""
        configurations = self.search(
            [("goal_kind", "!=", "none"), ("state", "!=", "draft")]
        )
        for configuration in configurations:
            processed = 0
            try:
                with self.env.cr.savepoint():
                    processed = configuration._check_goals()
            except TransactionRollbackError:
                raise
            except Exception:
                _logger.warning(
                    "Automation %s: checking its goal failed",
                    configuration.id,
                    exc_info=True,
                )
            if not modules.module.current_test:
                self.env["ir.cron"]._commit_progress(processed=processed)

    def action_check_goals(self):
        """R16: the "Check goals now" button (automation managers)."""
        self.check_access("write")
        for configuration in self:
            configuration._check_goals()
        return True

    # ------------------------------------------------------------
    # Figures (R33, R6)
    # ------------------------------------------------------------

    def _goal_configuration_ids(self):
        return tuple(
            configuration.id
            for configuration in self
            if configuration.id and configuration.goal_kind != "none"
        )

    def _goal_flush(self):
        self.env["automation.record"].flush_model(
            ["configuration_id", "is_test", "goal_met_at_entry"]
        )
        self.env["automation.goal.hit"].flush_model()

    @api.depends()
    def _compute_goal_counts(self):
        """R33: one query for all the automations."""
        counts = {}
        configuration_ids = self._goal_configuration_ids()
        if configuration_ids:
            self._goal_flush()
            self.env.cr.execute(
                SQL(
                    """
                    SELECT participant.configuration_id,
                           COUNT(*),
                           COUNT(*) FILTER (WHERE participant.goal_met_at_entry),
                           COUNT(*) FILTER (WHERE EXISTS (
                               SELECT 1
                                 FROM automation_goal_hit hit
                                WHERE hit.record_id = participant.id)),
                           COUNT(*) FILTER (WHERE EXISTS (
                               SELECT 1
                                 FROM automation_goal_hit hit
                                WHERE hit.record_id = participant.id
                                  AND hit.attributed))
                      FROM automation_record participant
                     WHERE participant.configuration_id IN %s
                       AND participant.is_test IS NOT TRUE
                  GROUP BY participant.configuration_id
                    """,
                    configuration_ids,
                )
            )
            counts = {row[0]: row[1:] for row in self.env.cr.fetchall()}
        for configuration in self:
            enrolled, met, reached, attributed = counts.get(
                configuration.id, (0, 0, 0, 0)
            )
            eligible = enrolled - met
            configuration.goal_enrolled_count = enrolled
            configuration.goal_met_at_entry_count = met
            configuration.goal_reached_count = reached
            configuration.goal_reach_rate = _rate(reached, eligible)
            configuration.goal_attributed_count = attributed
            configuration.goal_conversion_rate = _rate(attributed, eligible)

    @api.model
    def _goal_revenue_sql(self, group_field, ids, attributed):
        """R32: the sum of hit amounts by ``group_field``, where each goal
        record counts once within a group, with the amount of its earliest
        hit (ties: lowest hit id). One query.

        With ``attributed``, the earliest hit is taken among attributed hits
        only. TODO(issue #201, question 1): confirm this reading of "the same
        over attributed hits only"."""
        self.env["automation.goal.hit"].flush_model()
        self.env.cr.execute(
            SQL(
                """
                SELECT grouped.group_id, SUM(grouped.amount)
                  FROM (SELECT DISTINCT ON (hit.%(group)s, hit.res_model, hit.res_id)
                               hit.%(group)s AS group_id, hit.amount
                          FROM automation_goal_hit hit
                         WHERE hit.%(group)s IN %(ids)s
                           AND %(attributed)s
                      ORDER BY hit.%(group)s, hit.res_model, hit.res_id,
                               hit.goal_date, hit.id) grouped
              GROUP BY grouped.group_id
                """,
                group=SQL.identifier(group_field),
                ids=tuple(ids),
                attributed=SQL("hit.attributed") if attributed else SQL("TRUE"),
            )
        )
        return dict(self.env.cr.fetchall())

    @api.depends()
    def _compute_goal_revenue(self):
        """R33, R32: two queries for all the automations."""
        revenue = attributed_revenue = {}
        configuration_ids = self._goal_configuration_ids()
        if configuration_ids:
            revenue = self._goal_revenue_sql(
                "configuration_id", configuration_ids, attributed=False
            )
            attributed_revenue = self._goal_revenue_sql(
                "configuration_id", configuration_ids, attributed=True
            )
        for configuration in self:
            configuration.goal_revenue = revenue.get(configuration.id, 0.0)
            configuration.goal_attributed_revenue = attributed_revenue.get(
                configuration.id, 0.0
            )

    def action_view_goal_participants(self):
        """R33: the participants behind a count (button context
        ``automation_goal_figure``)."""
        self.ensure_one()
        figure = self.env.context.get("automation_goal_figure")
        domain = Domain("configuration_id", "=", self.id) & Domain(
            "is_test", "=", False
        )
        names = {
            "enrolled": self.env._("Participants"),
            "met_at_entry": self.env._("Met at Entry"),
            "reached": self.env._("Reached"),
            "attributed": self.env._("Conversions"),
        }
        if figure == "met_at_entry":
            domain &= Domain("goal_met_at_entry", "=", True)
        elif figure == "reached":
            domain &= Domain("goal_reached", "=", True)
        elif figure == "attributed":
            domain &= Domain("goal_hit_ids.attributed", "=", True)
        else:
            figure = "enrolled"
        return {
            "type": "ir.actions.act_window",
            "name": names[figure],
            "res_model": "automation.record",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": list(domain),
            "context": {"create": False},
        }

    def action_view_goal_hits(self):
        """R33: the hits behind a revenue figure (button context
        ``automation_goal_figure``: ``revenue`` or ``attributed_revenue``)."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "automation_oca_goal.automation_goal_hit_act_window"
        )
        domain = Domain("configuration_id", "=", self.id)
        if self.env.context.get("automation_goal_figure") == "attributed_revenue":
            domain &= Domain("attributed", "=", True)
        action.update(
            domain=list(domain),
            context={"search_default_group_configuration": 1},
        )
        return action

    # ------------------------------------------------------------
    # JSON export and import (R18, R4)
    # ------------------------------------------------------------

    def _export_configuration(self):
        data = super()._export_configuration()
        data["goal"] = {
            "kind": self.goal_kind,
            "domain": self.goal_domain,
            "model_id": self._get_external_xmlid(self.goal_model_id),
            "related_domain": self.goal_related_domain,
            "link_field_id": self._get_external_xmlid(self.goal_link_field_id),
            "date_field_id": self._get_external_xmlid(self.goal_date_field_id),
            "amount_field_id": self._get_external_xmlid(self.goal_amount_field_id),
            "stop": self.goal_stop,
            "attribution_days": self.attribution_days,
            "attribution_basis": self.attribution_basis,
        }
        return data

    def _create_document_from_data_vals(self, data):
        vals = super()._create_document_from_data_vals(data)
        goal = data.get("goal")
        if not goal:
            return vals

        def ref(xmlid):
            record = xmlid and self.env.ref(xmlid, raise_if_not_found=False)
            return record.id if record else False

        vals.update(
            {
                "goal_kind": goal.get("kind") or "none",
                "goal_domain": goal.get("domain") or "[]",
                "goal_model_id": ref(goal.get("model_id")),
                "goal_related_domain": goal.get("related_domain") or "[]",
                "goal_link_field_id": ref(goal.get("link_field_id")),
                "goal_date_field_id": ref(goal.get("date_field_id")),
                "goal_amount_field_id": ref(goal.get("amount_field_id")),
                "goal_stop": goal.get("stop", True),
                "attribution_days": goal.get("attribution_days", 7),
                "attribution_basis": goal.get("attribution_basis") or "sent",
            }
        )
        return vals
