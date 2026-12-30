# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import api, fields, models


class AutomationRecord(models.Model):
    _inherit = "automation.record"

    goal_kind = fields.Selection(related="configuration_id.goal_kind")
    goal_hit_ids = fields.One2many(
        "automation.goal.hit", "record_id", string="Goal Hits", readonly=True
    )
    goal_reached = fields.Boolean(
        compute="_compute_goal_reached",
        search="_search_goal_reached",
        help="The participant has reached the automation's goal at least once.",
    )
    goal_reached_date = fields.Datetime(
        string="First Goal Time",
        compute="_compute_goal_reached",
    )
    goal_met_at_entry = fields.Boolean(
        string="Met at Entry",
        readonly=True,
        copy=False,
        help="The participant's record had already reached the goal when it "
        "entered the automation; it is counted apart and gets no hit.",
    )

    @api.depends("goal_hit_ids.goal_date")
    def _compute_goal_reached(self):
        for record in self:
            dates = [date for date in record.goal_hit_ids.mapped("goal_date") if date]
            record.goal_reached = bool(record.goal_hit_ids)
            record.goal_reached_date = min(dates) if dates else False

    def _search_goal_reached(self, operator, value):
        if operator in ("=", "!="):
            wanted = {bool(value)}
        elif operator in ("in", "not in"):
            wanted = {bool(item) for item in value}
        else:
            return NotImplemented
        if operator in ("!=", "not in"):
            wanted = {True, False} - wanted
        if wanted == {True}:
            return [("goal_hit_ids", "!=", False)]
        if wanted == {False}:
            return [("goal_hit_ids", "=", False)]
        return [(1, "=", 1)] if wanted else [(0, "=", 1)]

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._goal_check_entry()
        return records

    def _goal_check_entry(self):
        """R17: a participant whose document already matches the filter of a
        document goal is met at entry; with "stop when reached", its steps are
        cancelled before any of them runs."""
        by_configuration = defaultdict(lambda: self.browse())
        for record in self:
            configuration = record.configuration_id
            if (
                record.is_test
                or not record.res_id
                or configuration.goal_kind != "document"
                or record.model != configuration.model
            ):
                continue
            by_configuration[configuration] |= record
        for configuration, records in by_configuration.items():
            matching = configuration.sudo()._goal_documents_matching(
                records.mapped("res_id")
            )
            met = records.filtered(lambda r, ids=matching: r.res_id in ids).sudo()
            if not met:
                continue
            met.write({"goal_met_at_entry": True})
            if configuration.goal_stop:
                met.automation_step_ids.cancel()
