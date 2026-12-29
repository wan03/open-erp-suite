# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare


class ProductMrpArea(models.Model):
    _inherit = "product.mrp.area"

    schedule_active = fields.Boolean(
        string="On Demand Schedule",
        default=False,
        copy=False,
        help="Show this product as a row of its area's demand schedule.",
    )
    schedule_sequence = fields.Integer(string="Schedule Sequence", default=10)
    schedule_opening_qty = fields.Float(
        string="Schedule Opening Quantity",
        digits="Product Unit",
        copy=False,
        readonly=True,
        help="Quantity on hand the last MRP run started from.",
    )
    schedule_snapshot_at = fields.Datetime(
        string="Schedule Snapshot Time", copy=False, readonly=True
    )
    # The OCA supply method is computed per record with a rule search each, which
    # would make the schedule's load cost grow with its rows (R28). The schedule
    # keeps a copy, refreshed when a row is put on the schedule, when its
    # settings are saved and at each MRP run.
    schedule_supply_method = fields.Selection(
        selection=[
            ("buy", "Buy"),
            ("none", "Undefined"),
            ("manufacture", "Produce"),
            ("phantom", "Kit"),
            ("pull", "Pull From"),
            ("push", "Push To"),
            ("pull_push", "Pull & Push"),
        ],
        string="Schedule Supply Method",
        copy=False,
        readonly=True,
    )

    @api.constrains("schedule_active", "product_id", "mrp_area_id")
    def _check_schedule_active(self):
        """R6: only storable products that are not kits go on the schedule."""
        for rec in self.filtered("schedule_active"):
            reason = rec._schedule_refusal()
            if reason:
                raise ValidationError(reason)

    def _schedule_refusal(self):
        """Why this record cannot be a schedule row (R6), or False."""
        self.ensure_one()
        product = self.product_id
        if not (product.type == "consu" and product.is_storable):
            return self.env._(
                "%(product)s cannot be put on the demand schedule: it is not a "
                "storable product.",
                product=product.display_name,
            )
        if self.supply_method == "phantom":
            return self.env._(
                "%(product)s cannot be put on the demand schedule: it is a kit "
                "in %(area)s.",
                product=product.display_name,
                area=self.mrp_area_id.display_name,
            )
        return False

    def _schedule_refresh_supply_method(self):
        for rec in self:
            if rec.schedule_supply_method != rec.supply_method:
                rec.schedule_supply_method = rec.supply_method

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.filtered("schedule_active")._schedule_refresh_supply_method()
        return records

    def write(self, vals):
        res = super().write(vals)
        if vals.get("schedule_active"):
            self._schedule_refresh_supply_method()
        return res

    # Server entry points of the schedule (R27) -------------------------------

    def _schedule_period_of(self, period_start):
        """The horizon period starting on ``period_start``, else a user error."""
        self.ensure_one()
        area = self.mrp_area_id
        try:
            day = fields.Date.to_date(period_start)
        except (TypeError, ValueError):
            day = None
        for period in area._schedule_periods():
            if period["start"] == day:
                return period
        raise UserError(
            self.env._(
                "%(day)s is not the first day of a period of the demand schedule "
                "of %(area)s.",
                day=period_start,
                area=area.display_name,
            )
        )

    def _schedule_save_forecast(self, period, quantity):
        """R11 steps 2 to 6 for a period known to be in the horizon.

        Return False when the cell is mixed (nothing done), True otherwise.
        """
        self.ensure_one()
        area = self.mrp_area_id
        product = self.product_id
        start, end = period["start"], period["end"]
        estimates = area._schedule_estimates(product, start, end)
        mixed, estimate = area._schedule_matching_estimate(
            estimates, product, start, end
        )
        if mixed:
            return False
        precision = area._schedule_precision()
        positive = float_compare(quantity, 0, precision_digits=precision) > 0
        if not estimate and positive:
            self.env["stock.demand.estimate"].create(
                {
                    "product_id": product.id,
                    "location_id": area.location_id.id,
                    "company_id": area.company_id.id,
                    "manual_date_from": start,
                    "manual_date_to": end,
                    "manual_duration": (end - start).days + 1,
                    "product_uom": product.uom_id.id,
                    "product_uom_qty": quantity,
                }
            )
        elif estimate and positive:
            if (
                float_compare(
                    estimate.product_uom_qty, quantity, precision_digits=precision
                )
                != 0
            ):
                estimate.product_uom_qty = quantity
        elif estimate:
            estimate.unlink()
        else:
            return True
        area._schedule_mark_needs_run()
        return True

    def schedule_set_forecast(self, period_start, quantity):
        """R11: save a forecast typed in a cell of the schedule."""
        self.ensure_one()
        area = self.mrp_area_id
        area._schedule_check_planner()
        if isinstance(quantity, bool):
            quantity = None
        try:
            value = float(quantity)
        except (TypeError, ValueError):
            value = None
        if value is None or value != value or value < 0:
            raise UserError(
                self.env._("The forecast must be a number equal to or above zero.")
            )
        value = area._schedule_round(value)
        period = self._schedule_period_of(period_start)
        if not self._schedule_save_forecast(period, value):
            raise UserError(
                self.env._(
                    "The forecast of %(product)s for %(period)s comes from estimates "
                    "that do not match the period; change them in the estimates "
                    "list.",
                    product=self.product_id.display_name,
                    period=period["label"],
                )
            )
        return True

    def schedule_remove(self):
        """R7: take rows off the schedule; nothing is deleted."""
        self.env["mrp.area"]._schedule_check_planner()
        self.write({"schedule_active": False})
        return True

    def _schedule_cell_orders(self, period):
        self.ensure_one()
        area = self.mrp_area_id
        domain = [
            ("product_mrp_area_id", "=", self.id),
            ("due_date", "<=", period["end"]),
        ]
        if period["index"] > 1:
            domain.append(("due_date", ">=", period["start"]))
        precision = area._schedule_precision()
        orders = self.env["mrp.planned.order"].search(domain)
        return orders.filtered(
            lambda o: float_compare(
                o.mrp_qty - o.qty_released, 0, precision_digits=precision
            )
            > 0
        )

    def schedule_action_order(self, period_start):
        """R20: open the OCA procurement wizard on a planned orders cell."""
        self.ensure_one()
        period = self._schedule_period_of(period_start)
        orders = self._schedule_cell_orders(period)
        area = self.mrp_area_id
        if not orders:
            return area._schedule_notification(
                self.env._("No planned order of this cell is left to order."),
                kind="warning",
            )
        return area._schedule_procure_action(orders)

    def schedule_action_open_planned_orders(self):
        """R24: the planned orders of a row."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "mrp_multi_level.mrp_planned_order_action"
        )
        action["domain"] = [("product_mrp_area_id", "=", self.id)]
        action["context"] = {}
        return action

    def schedule_action_open_projection(self):
        """R24: the OCA time-phased projection (mrp.inventory) of a row."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "mrp_multi_level.mrp_inventory_action"
        )
        action["domain"] = [("product_mrp_area_id", "=", self.id)]
        action["context"] = {}
        return action

    def schedule_action_settings(self):
        """R8: the row settings dialog."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Row settings"),
            "res_model": "mrp.schedule.row.settings",
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
            "context": {"default_product_mrp_area_id": self.id},
        }

    def schedule_action_estimates(self, period_start):
        """R10: the estimates behind a mixed cell."""
        self.ensure_one()
        period = self._schedule_period_of(period_start)
        estimates = self.mrp_area_id._schedule_estimates(
            self.product_id, period["start"], period["end"]
        )
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "stock_demand_estimate.stock_demand_estimate_action"
        )
        action["domain"] = [("id", "in", estimates.ids)]
        action["context"] = {}
        return action
