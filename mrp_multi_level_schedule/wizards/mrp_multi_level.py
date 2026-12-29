# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class MultiLevelMrp(models.TransientModel):
    _inherit = "mrp.multi.level"

    def run_mrp_multi_level(self):
        res = super().run_mrp_multi_level()
        self._schedule_snapshot(self.mrp_area_ids)
        return res

    def _schedule_snapshot(self, mrp_areas):
        """R16, R17: after a run, store what each row started from and clear the
        areas' "needs a run" flag. An empty set of areas means all of them, as
        for the run itself."""
        Area = self.env["mrp.area"].sudo()
        # No areas means every active area, as in the OCA run.
        areas = mrp_areas.sudo() if mrp_areas else Area.search([("active", "=", True)])
        if not areas:
            return
        now = fields.Datetime.now()
        rows = (
            self.env["product.mrp.area"]
            .sudo()
            .search([("mrp_area_id", "in", areas.ids)])
        )
        for row in rows:
            opening = 0.0 if row.supply_method == "phantom" else row.qty_available
            row.write(
                {
                    "schedule_opening_qty": opening,
                    "schedule_snapshot_at": now,
                    "schedule_supply_method": row.supply_method,
                }
            )
        areas.write({"schedule_run_at": now, "schedule_needs_run": False})
