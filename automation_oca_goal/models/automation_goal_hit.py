# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.tools import SQL

# R36: the hits list sums amounts only in groups of one automation.
AMOUNT_AGGREGATE_PREFIX = "amount:"
# Columns written by ``_create_hits``; the many2one ones store NULL for False.
HIT_COLUMNS = (
    "configuration_id",
    "record_id",
    "res_model",
    "res_id",
    "goal_date",
    "currency_id",
    "amount",
    "attributed",
    "trace_id",
    "record_step_id",
    "configuration_step_id",
)
HIT_MANY2ONE_COLUMNS = (
    "currency_id",
    "trace_id",
    "record_step_id",
    "configuration_step_id",
)


class AutomationGoalHit(models.Model):
    """A participant reached the goal of its automation through one goal
    record (R11). Hits are written by the module as superuser and are never
    edited (R39); they are kept when the goal record changes (Q5)."""

    _name = "automation.goal.hit"
    _description = "Automation Goal Hit"
    _order = "goal_date desc, id desc"
    _rec_name = "goal_record_name"

    configuration_id = fields.Many2one(
        "automation.configuration",
        string="Automation",
        required=True,
        readonly=True,
        index=True,
        ondelete="cascade",
    )
    record_id = fields.Many2one(
        "automation.record",
        string="Participant",
        required=True,
        readonly=True,
        index=True,
        ondelete="cascade",
    )
    res_model = fields.Char(string="Goal Record Model", required=True, readonly=True)
    res_id = fields.Many2oneReference(
        string="Goal Record ID",
        model_field="res_model",
        required=True,
        readonly=True,
    )
    goal_record_name = fields.Char(
        string="Goal Record", compute="_compute_goal_record_name"
    )
    goal_date = fields.Datetime(string="Goal Time", readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    amount = fields.Monetary(
        readonly=True,
        currency_field="currency_id",
        groups="automation_oca.group_automation_manager",
        help="Amount of the goal record when the hit was found, in the "
        "automation's reporting currency.",
    )
    attributed = fields.Boolean(
        readonly=True,
        help="The participant received a message of the automation within the "
        "attribution window before the goal time.",
    )
    trace_id = fields.Many2one(
        "mailing.trace",
        string="Credited Message",
        readonly=True,
        ondelete="set null",
    )
    record_step_id = fields.Many2one(
        "automation.record.step",
        string="Credited Participant Step",
        readonly=True,
        ondelete="set null",
    )
    configuration_step_id = fields.Many2one(
        "automation.configuration.step",
        string="Credited Step",
        readonly=True,
        index="btree_not_null",
        ondelete="set null",
    )

    _record_goal_unique = models.Constraint(
        "UNIQUE(record_id, res_model, res_id)",
        "A goal record gives at most one hit to a participant.",
    )

    @api.depends("res_model", "res_id")
    def _compute_goal_record_name(self):
        """The goal record's name, read with the user's own rights (R39)."""
        by_model = {}
        for hit in self:
            by_model.setdefault(hit.res_model, set()).add(hit.res_id)
        names = {}
        for model, res_ids in by_model.items():
            if model not in self.env:
                continue
            documents = self.env[model].browse(res_ids).exists()
            for document in documents._filtered_access("read"):
                names[(model, document.id)] = document.display_name
        for hit in self:
            hit.goal_record_name = names.get(
                (hit.res_model, hit.res_id),
                f"{hit.res_model},{hit.res_id}" if hit.res_model else False,
            )

    def action_open_goal_record(self):
        """Open the goal record; the user's own rights apply (R39)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self.res_model,
            "res_id": self.res_id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    @api.model
    def _create_hits(self, values_list):
        """Record hits with one INSERT, whatever their number (R6, R16).

        The ORM's ``create`` inserts rows in batches of 100, so the goal
        job's number of queries would grow with the number of hits. Hits have
        no stored computed field and no default to apply; the values are
        complete (see ``automation.configuration._goal_find_hits``).

        A hit already recorded is left as it is. When a concurrent transaction
        (the goal job and the step job) has just recorded the same hit,
        PostgreSQL raises a serialization error instead of a duplicate key
        error: the job is then retried, and no step is put in error.

        :return: the new hits
        """
        if not values_list:
            return self.browse()
        now = self.env.cr.now()
        columns = (*HIT_COLUMNS, "create_uid", "create_date", "write_uid", "write_date")
        rows = []
        for values in values_list:
            row = [
                (values.get(column) or None)
                if column in HIT_MANY2ONE_COLUMNS
                else values.get(column)
                for column in HIT_COLUMNS
            ]
            row += [self.env.uid, now, self.env.uid, now]
            rows.append(SQL("(%s)", SQL(", ".join(["%s"] * len(row)), *row)))
        self.env.cr.execute(
            SQL(
                "INSERT INTO automation_goal_hit (%s) VALUES %s "
                "ON CONFLICT (record_id, res_model, res_id) DO NOTHING "
                "RETURNING id",
                SQL(", ").join(SQL.identifier(column) for column in columns),
                SQL(", ").join(rows),
            )
        )
        hits = self.browse(row[0] for row in self.env.cr.fetchall())
        self.env["automation.record"].invalidate_model(
            ["goal_hit_ids", "goal_reached", "goal_reached_date"]
        )
        return hits

    @api.model
    def web_read_group(self, domain, groupby, aggregates=(), *args, **kwargs):
        """R36: amounts are summed only when the list is grouped by
        automation first, since automations may report in different
        currencies."""
        if not groupby or groupby[0].split(":")[0] != "configuration_id":
            aggregates = [
                spec
                for spec in aggregates
                if not spec.startswith(AMOUNT_AGGREGATE_PREFIX)
            ]
        return super().web_read_group(domain, groupby, aggregates, *args, **kwargs)
