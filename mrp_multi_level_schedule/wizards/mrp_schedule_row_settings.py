# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models

SETTINGS_FIELDS = (
    "mrp_minimum_stock",
    "mrp_minimum_order_qty",
    "mrp_maximum_order_qty",
    "mrp_qty_multiple",
    "mrp_nbr_days",
    "group_estimate_days",
    "schedule_sequence",
)


class MrpScheduleRowSettings(models.TransientModel):
    """R8: edit the OCA planning parameters of a schedule row."""

    _name = "mrp.schedule.row.settings"
    _description = "Demand schedule row settings"

    product_mrp_area_id = fields.Many2one(
        comodel_name="product.mrp.area", string="Row", required=True
    )
    product_id = fields.Many2one(related="product_mrp_area_id.product_id")
    mrp_area_id = fields.Many2one(related="product_mrp_area_id.mrp_area_id")
    mrp_minimum_stock = fields.Float(
        string="Safety Stock",
        compute="_compute_settings",
        store=True,
        readonly=False,
    )
    mrp_minimum_order_qty = fields.Float(
        string="Minimum Order Qty",
        compute="_compute_settings",
        store=True,
        readonly=False,
    )
    mrp_maximum_order_qty = fields.Float(
        string="Maximum Order Qty",
        compute="_compute_settings",
        store=True,
        readonly=False,
    )
    mrp_qty_multiple = fields.Float(
        string="Qty Multiple", compute="_compute_settings", store=True, readonly=False
    )
    mrp_nbr_days = fields.Integer(
        string="Nbr. Days",
        compute="_compute_settings",
        store=True,
        readonly=False,
        help="Number of days the MRP run groups demand over to decide what to order.",
    )
    group_estimate_days = fields.Integer(
        string="Group Days of Estimates",
        compute="_compute_settings",
        store=True,
        readonly=False,
    )
    schedule_sequence = fields.Integer(
        string="Sequence", compute="_compute_settings", store=True, readonly=False
    )
    supply_method = fields.Selection(related="product_mrp_area_id.supply_method")
    main_supplier_id = fields.Many2one(related="product_mrp_area_id.main_supplier_id")
    mrp_lead_time = fields.Float(related="product_mrp_area_id.mrp_lead_time")

    @api.depends("product_mrp_area_id")
    def _compute_settings(self):
        for wizard in self:
            row = wizard.product_mrp_area_id
            for name in SETTINGS_FIELDS:
                wizard[name] = row[name]

    def action_save(self):
        self.ensure_one()
        self.env["mrp.area"]._schedule_check_planner()
        row = self.product_mrp_area_id
        row.write({name: self[name] for name in SETTINGS_FIELDS})
        row._schedule_refresh_supply_method()
        row.mrp_area_id._schedule_mark_needs_run()
        return {"type": "ir.actions.act_window_close"}
