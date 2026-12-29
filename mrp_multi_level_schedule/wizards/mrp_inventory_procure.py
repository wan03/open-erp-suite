# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class MrpInventoryProcure(models.TransientModel):
    _inherit = "mrp.inventory.procure"

    def make_procurement(self):
        """R22: releasing planned orders makes their areas need a run."""
        areas = self.sudo().item_ids.planned_order_id.mrp_area_id
        res = super().make_procurement()
        areas._schedule_mark_needs_run()
        return res
