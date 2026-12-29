# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models

# R17.2: changes to these fields can change what a run plans.
SCHEDULE_TRIGGER_FIELDS = {
    "active",
    "product_id",
    "location_id",
    "product_uom",
    "product_uom_qty",
    "manual_date_from",
    "manual_date_to",
    "manual_duration",
    # stock_demand_estimate_matrix sets the dates through a date range.
    "date_range_id",
}


class StockDemandEstimate(models.Model):
    _inherit = "stock.demand.estimate"

    def _schedule_mark_areas(self):
        """R17.2: flag every area whose location holds these estimates."""
        locations = self.sudo().with_context(active_test=False).location_id
        if not locations:
            return
        areas = (
            self.env["mrp.area"]
            .sudo()
            .with_context(active_test=False)
            .search([("location_id", "parent_of", locations.ids)])
        )
        areas._schedule_mark_needs_run()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._schedule_mark_areas()
        return records

    def write(self, vals):
        trigger = bool(SCHEDULE_TRIGGER_FIELDS.intersection(vals))
        if trigger:
            self._schedule_mark_areas()
        res = super().write(vals)
        if trigger:
            self._schedule_mark_areas()
        return res

    def unlink(self):
        self._schedule_mark_areas()
        return super().unlink()
