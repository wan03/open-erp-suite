# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from datetime import datetime, time, timedelta

import pytz
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

AVERAGE_DAYS = {"avg_30": 30, "avg_90": 90, "avg_365": 365}


class MrpScheduleForecastFill(models.TransientModel):
    """R12, R13: set the forecast of many cells at once."""

    _name = "mrp.schedule.forecast.fill"
    _description = "Set demand schedule forecasts in bulk"

    mrp_area_id = fields.Many2one(
        comodel_name="mrp.area", string="MRP Area", required=True
    )
    product_mrp_area_ids = fields.Many2many(
        comodel_name="product.mrp.area",
        string="Rows",
        domain="[('mrp_area_id', '=', mrp_area_id), ('schedule_active', '=', True)]",
        help="Leave empty to fill every row of the schedule.",
    )
    period_from = fields.Integer(
        string="From Period",
        compute="_compute_period_range",
        store=True,
        readonly=False,
        help="Number of the first period to fill; 1 is the current period.",
    )
    period_to = fields.Integer(
        string="To Period",
        compute="_compute_period_range",
        store=True,
        readonly=False,
        help="Number of the last period to fill.",
    )
    period_range_label = fields.Char(
        string="Periods", compute="_compute_period_range_label"
    )
    basis = fields.Selection(
        selection=[
            ("fixed", "Fixed quantity"),
            ("last_year", "Same period last year"),
            ("avg_30", "Average of the last 30 days"),
            ("avg_90", "Average of the last 90 days"),
            ("avg_365", "Average of the last 365 days"),
        ],
        required=True,
        default="fixed",
    )
    quantity = fields.Float(digits="Product Unit")
    percentage = fields.Float(default=100.0)
    written_count = fields.Integer(readonly=True)
    skipped_count = fields.Integer(readonly=True)

    @api.depends("mrp_area_id")
    def _compute_period_range(self):
        for wizard in self:
            wizard.period_from = 1
            wizard.period_to = wizard.mrp_area_id.schedule_period_count or 1

    @api.depends("mrp_area_id", "period_from", "period_to")
    def _compute_period_range_label(self):
        for wizard in self:
            label = ""
            area = wizard.mrp_area_id
            if area and 1 <= wizard.period_from <= wizard.period_to:
                periods = area._schedule_periods()
                if wizard.period_to <= len(periods):
                    first = periods[wizard.period_from - 1]
                    last = periods[wizard.period_to - 1]
                    label = (
                        first["label"]
                        if first is last
                        else f"{first['label']} - {last['label']}"
                    )
            wizard.period_range_label = label

    # History (R13) ---------------------------------------------------------

    def _area_tz(self):
        area = self.mrp_area_id
        return pytz.timezone(area.calendar_id.tz or self.env.user.tz or "UTC")

    def _utc_bounds(self, first_day, last_day):
        """UTC datetimes of the area-local days [first_day, last_day]."""
        tz = self._area_tz()

        def to_utc(day):
            local = tz.localize(datetime.combine(day, time.min))
            return local.astimezone(pytz.utc).replace(tzinfo=None)

        return to_utc(first_day), to_utc(last_day + timedelta(days=1))

    def _net_deliveries(self, products, first_day, last_day):
        """R13: per product, done deliveries to customers from the area's
        warehouse minus the returns from customers, over local days."""
        view_location = self.mrp_area_id.warehouse_id.view_location_id
        start, stop = self._utc_bounds(first_day, last_day)
        Move = self.env["stock.move"]
        common = [
            ("product_id", "in", products.ids),
            ("state", "=", "done"),
            ("date", ">=", start),
            ("date", "<", stop),
        ]
        out = Move._read_group(
            common
            + [
                ("location_id", "child_of", view_location.id),
                ("location_dest_id.usage", "=", "customer"),
            ],
            groupby=["product_id"],
            aggregates=["product_qty:sum"],
        )
        back = Move._read_group(
            common
            + [
                ("location_id.usage", "=", "customer"),
                ("location_dest_id", "child_of", view_location.id),
            ],
            groupby=["product_id"],
            aggregates=["product_qty:sum"],
        )
        result = dict.fromkeys(products.ids, 0.0)
        for product, qty in out:
            result[product.id] += qty
        for product, qty in back:
            result[product.id] -= qty
        return result

    def _basis_quantities(self, rows, period):
        """Per row id, the basis quantity of a period before the percentage."""
        products = rows.product_id
        if self.basis == "fixed":
            return dict.fromkeys(rows.ids, self.quantity)
        if self.basis == "last_year":
            history = self._net_deliveries(
                products,
                period["start"] - relativedelta(years=1),
                period["end"] - relativedelta(years=1),
            )
            return {row.id: history[row.product_id.id] for row in rows}
        days = AVERAGE_DAYS[self.basis]
        today = self.mrp_area_id._schedule_today()
        history = self._net_deliveries(
            products, today - timedelta(days=days), today - timedelta(days=1)
        )
        period_days = (period["end"] - period["start"]).days + 1
        return {
            row.id: history[row.product_id.id] / days * period_days for row in rows
        }

    # Apply ----------------------------------------------------------------

    def _apply(self):
        self.ensure_one()
        area = self.mrp_area_id
        area._schedule_check_planner()
        periods = area._schedule_periods()
        if not 1 <= self.period_from <= self.period_to <= len(periods):
            raise UserError(
                self.env._(
                    "Choose periods between 1 and %(count)s, the first not after "
                    "the last.",
                    count=len(periods),
                )
            )
        rows = self.product_mrp_area_ids.filtered(
            lambda r: r.mrp_area_id == area and r.schedule_active
        )
        if not self.product_mrp_area_ids:
            rows = area._schedule_rows()
        written = skipped = 0
        for period in periods[self.period_from - 1 : self.period_to]:
            basis = self._basis_quantities(rows, period)
            for row in rows:
                value = area._schedule_round(basis[row.id] * self.percentage / 100.0)
                value = max(value, 0.0)
                if row._schedule_save_forecast(period, value):
                    written += 1
                else:
                    skipped += 1
        self.write({"written_count": written, "skipped_count": skipped})
        return written, skipped

    def action_apply(self):
        written, skipped = self._apply()
        return self.env["mrp.area"]._schedule_notification(
            self.env._(
                "%(written)s forecast cell(s) written, %(skipped)s skipped because "
                "their estimates do not match the period.",
                written=written,
                skipped=skipped,
            ),
            kind="success",
        )
