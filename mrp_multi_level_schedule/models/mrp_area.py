# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from collections import defaultdict
from datetime import date, datetime, timedelta

from babel.dates import format_date
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.tools import float_compare, float_round
from odoo.tools.misc import babel_locale_parse, get_lang

MANAGER_GROUP = "mrp.group_mrp_manager"
RUN_GROUP = "mrp_multi_level.group_mrp_multi_level_run"
FIGURE_LINES = (
    "opening",
    "forecast_counted",
    "confirmed",
    "component",
    "incoming",
    "planned",
    "closing",
)
TOTAL_LINES = (
    "forecast",
    "forecast_counted",
    "confirmed",
    "component",
    "incoming",
    "planned",
)
ROW_FILTERS = {
    "to_release": lambda cell: cell["planned_state"] == "to_release",
    "below_safety": lambda cell: cell["below_safety"],
    "exceeded": lambda cell: cell["exceeded"],
}


class MrpArea(models.Model):
    _inherit = "mrp.area"

    schedule_period = fields.Selection(
        selection=[("week", "Week"), ("month", "Month"), ("quarter", "Quarter")],
        default="month",
        required=True,
        help="Length of each column of the demand schedule.",
    )
    schedule_period_count = fields.Integer(
        string="Schedule Periods",
        default=12,
        required=True,
        help="Number of columns of the demand schedule, from 1 to 104.",
    )
    schedule_needs_run = fields.Boolean(
        string="Needs an MRP Run",
        default=True,
        copy=False,
        help="Set when forecasts, schedule rows or released orders changed after "
        "the last MRP run of this area.",
    )
    schedule_run_at = fields.Datetime(
        string="Last MRP Run",
        copy=False,
        readonly=True,
    )

    @api.constrains("schedule_period_count")
    def _check_schedule_period_count(self):
        for area in self:
            if not 1 <= area.schedule_period_count <= 104:
                raise ValidationError(
                    self.env._(
                        "The demand schedule of %(area)s must have between 1 and "
                        "104 periods.",
                        area=area.display_name,
                    )
                )

    # Access helpers -------------------------------------------------------

    @api.model
    def _schedule_check_planner(self):
        """R25: only Manufacturing administrators change the schedule."""
        if not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(
                self.env._(
                    "Only Manufacturing administrators can change the demand schedule."
                )
            )

    def _schedule_mark_needs_run(self):
        """R17: flag the areas (any user may cause it, hence sudo)."""
        areas = self.sudo().filtered(lambda a: not a.schedule_needs_run)
        if areas:
            areas.write({"schedule_needs_run": True})

    @api.model
    def _schedule_precision(self):
        return self.env["decimal.precision"].precision_get("Product Unit")

    @api.model
    def _schedule_round(self, value):
        return float_round(
            value,
            precision_digits=self._schedule_precision(),
            rounding_method="HALF-UP",
        )

    # Periods (R1, R2) ----------------------------------------------------

    def _schedule_today(self):
        self.ensure_one()
        return self._datetime_to_date_tz()

    @api.model
    def _schedule_period_bounds(self, kind, day):
        """Return the first and last day of the period of ``kind`` holding day."""
        if kind == "week":
            start = day - timedelta(days=day.weekday())
            return start, start + timedelta(days=6)
        if kind == "quarter":
            start = date(day.year, 3 * ((day.month - 1) // 3) + 1, 1)
            return start, start + relativedelta(months=3, days=-1)
        start = day.replace(day=1)
        return start, start + relativedelta(months=1, days=-1)

    def _schedule_period_label(self, start, locale):
        self.ensure_one()
        if self.schedule_period == "week":
            iso_year, iso_week, _weekday = start.isocalendar()
            return f"W{iso_week} {iso_year}"
        if self.schedule_period == "quarter":
            return f"Q{(start.month - 1) // 3 + 1} {start.year}"
        return format_date(start, format="MMM y", locale=locale)

    def _schedule_periods(self):
        """R2: the horizon, period 1 being the one that holds today."""
        self.ensure_one()
        locale = babel_locale_parse(get_lang(self.env).code)
        start, end = self._schedule_period_bounds(
            self.schedule_period, self._schedule_today()
        )
        periods = []
        for index in range(1, self.schedule_period_count + 1):
            periods.append(
                {
                    "index": index,
                    "start": start,
                    "end": end,
                    "label": self._schedule_period_label(start, locale),
                }
            )
            start, end = self._schedule_period_bounds(
                self.schedule_period, end + timedelta(days=1)
            )
        return periods

    @api.model
    def _schedule_period_index(self, periods, day):
        """Index (0-based) of the period holding ``day``; days before the
        horizon go to period 1, days after it give None (R14)."""
        if isinstance(day, datetime):
            day = day.date()
        if day <= periods[0]["end"]:
            return 0
        for index, period in enumerate(periods):
            if period["start"] <= day <= period["end"]:
                return index
        return None

    # Rows (R4) -----------------------------------------------------------

    def _schedule_rows(self, search=None):
        self.ensure_one()
        domain = [("mrp_area_id", "=", self.id), ("schedule_active", "=", True)]
        if search:
            domain += [
                "|",
                ("product_id.name", "ilike", search),
                ("product_id.default_code", "ilike", search),
            ]
        rows = self.env["product.mrp.area"].search(domain)
        return rows.sorted(
            lambda r: (
                r.schedule_sequence,
                not r.product_id.default_code,
                r.product_id.default_code or "",
                r.product_id.name or "",
                r.id,
            )
        )

    # Forecast cells (R9, R10) -------------------------------------------

    def _schedule_estimates(self, products, date_from, date_to):
        """Active estimates of the products in this area's location tree and
        company overlapping [date_from, date_to]."""
        self.ensure_one()
        return self.env["stock.demand.estimate"].search(
            [
                ("product_id", "in", products.ids),
                ("location_id", "child_of", self.location_id.id),
                ("company_id", "=", self.company_id.id),
                ("date_from", "<=", date_to),
                ("date_to", ">=", date_from),
            ]
        )

    def _schedule_cell_estimates(self, estimates, product, start, end):
        return estimates.filtered(
            lambda e: e.product_id == product
            and e.date_from <= end
            and e.date_to >= start
        )

    def _schedule_matching_estimate(self, estimates, product, start, end):
        """R10: return (mixed, matching estimate or empty recordset)."""
        self.ensure_one()
        if not estimates:
            return False, estimates
        if (
            len(estimates) == 1
            and estimates.date_from == start
            and estimates.date_to == end
            and estimates.location_id == self.location_id
            and estimates.product_uom
            in (product.uom_id, estimates.product_uom.browse())
        ):
            return False, estimates
        return True, estimates.browse()

    def _schedule_forecast_qty(self, estimates, start, end):
        """R9: prorated quantity of the estimates over [start, end]."""
        return self._schedule_round(
            sum(e.get_quantity_by_date_range(start, end) for e in estimates)
        )

    # Data (R27) ---------------------------------------------------------

    def _schedule_area_data(self):
        self.ensure_one()
        user = self.env.user
        strategy_field = self._fields["estimate_demand_and_other_sources_strat"]
        strategies = dict(strategy_field._description_selection(self.env))
        return {
            "id": self.id,
            "name": self.display_name,
            "company": self.company_id.display_name,
            "location": self.location_id.display_name,
            "period_kind": self.schedule_period,
            "period_count": self.schedule_period_count,
            "needs_run": self.schedule_needs_run,
            "run_at": self.schedule_run_at,
            "strategy": self.estimate_demand_and_other_sources_strat,
            "strategy_label": strategies.get(
                self.estimate_demand_and_other_sources_strat, ""
            ),
            "may_edit": user.has_group(MANAGER_GROUP),
            "may_recompute": user.has_group(RUN_GROUP),
        }

    def _schedule_move_figures(self, rows, periods):
        """Sums of the rows' MRP lines per row, period and grid line."""
        figures = defaultdict(lambda: defaultdict(lambda: [0.0] * len(periods)))
        if not rows:
            return figures
        groups = self.env["mrp.move"]._read_group(
            [
                ("product_mrp_area_id", "in", rows.ids),
                ("mrp_date", "<=", periods[-1]["end"]),
            ],
            groupby=["product_mrp_area_id", "mrp_date:day", "mrp_type", "mrp_origin"],
            aggregates=["mrp_qty:sum"],
        )
        for pma, day, mrp_type, origin, qty in groups:
            index = self._schedule_period_index(periods, day)
            if index is None:
                continue
            if mrp_type == "s":
                line = "incoming"
                value = qty
            elif origin == "fc":
                line, value = "forecast_counted", -qty
            elif origin in ("mo", "mrp"):
                line, value = "component", -qty
            else:
                line, value = "confirmed", -qty
            figures[pma.id][line][index] += value
        return figures

    def _schedule_planned_orders(self, rows, periods, today):
        """Per row, the remaining planned quantity and release state per period."""
        planned = defaultdict(lambda: [0.0] * len(periods))
        states = defaultdict(lambda: ["none"] * len(periods))
        if not rows:
            return planned, states
        precision = self._schedule_precision()
        orders = self.env["mrp.planned.order"].search_read(
            [
                ("product_mrp_area_id", "in", rows.ids),
                ("due_date", "<=", periods[-1]["end"]),
            ],
            ["product_mrp_area_id", "due_date", "order_release_date", "mrp_qty"]
            + ["qty_released"],
            load=None,
        )
        for order in orders:
            index = self._schedule_period_index(periods, order["due_date"])
            if index is None:
                continue
            remaining = order["mrp_qty"] - order["qty_released"]
            row_id = order["product_mrp_area_id"]
            planned[row_id][index] += remaining
            if float_compare(remaining, 0, precision_digits=precision) <= 0:
                continue
            if order["order_release_date"] <= today:
                states[row_id][index] = "to_release"
            elif states[row_id][index] == "none":
                states[row_id][index] = "planned"
        return planned, states

    def _schedule_is_computed(self, row):
        """R16: the row has a snapshot no older than the area's last run."""
        if not row.schedule_snapshot_at:
            return False
        return not (
            self.schedule_run_at and row.schedule_snapshot_at < self.schedule_run_at
        )

    def schedule_get_data(self, search=None, filters=None):
        """R27: everything the demand schedule shows, for one area."""
        self.ensure_one()
        self.check_access("read")
        precision = self._schedule_precision()
        rnd = self._schedule_round
        area_data = self._schedule_area_data()
        may_edit = area_data["may_edit"]
        periods = self._schedule_periods()
        today = self._schedule_today()
        rows = self._schedule_rows(search=search)
        products = rows.product_id
        estimates = self._schedule_estimates(
            products, periods[0]["start"], periods[-1]["end"]
        )
        figures = self._schedule_move_figures(rows, periods)
        planned, states = self._schedule_planned_orders(rows, periods, today)
        supply_labels = dict(
            self.env["product.mrp.area"]
            ._fields["schedule_supply_method"]
            ._description_selection(self.env)
        )
        none_list = [None] * len(periods)
        result_rows = []
        for row in rows:
            product = row.product_id
            safety = row.mrp_minimum_stock
            computed = self._schedule_is_computed(row)
            row_estimates = estimates.filtered(lambda e, p=product: e.product_id == p)
            forecast = []
            cells = []
            for period in periods:
                cell_estimates = self._schedule_cell_estimates(
                    row_estimates, product, period["start"], period["end"]
                )
                mixed, _match = self._schedule_matching_estimate(
                    cell_estimates, product, period["start"], period["end"]
                )
                forecast.append(
                    self._schedule_forecast_qty(
                        cell_estimates, period["start"], period["end"]
                    )
                )
                cells.append(
                    {
                        "forecast_editable": may_edit and not mixed,
                        "forecast_mixed": mixed,
                        "exceeded": False,
                        "below_safety": False,
                        "planned_state": "none",
                    }
                )
            lines = {"forecast": forecast}
            totals = {"forecast": rnd(sum(forecast))}
            if computed:
                row_figures = figures[row.id]
                for name in ("forecast_counted", "confirmed", "component", "incoming"):
                    lines[name] = [rnd(v) for v in row_figures[name]]
                lines["planned"] = [rnd(v) for v in planned[row.id]]
                opening, closing = [], []
                current = rnd(row.schedule_opening_qty)
                for index in range(len(periods)):
                    opening.append(current)
                    current = rnd(
                        current
                        - lines["forecast_counted"][index]
                        - lines["confirmed"][index]
                        - lines["component"][index]
                        + lines["incoming"][index]
                        + lines["planned"][index]
                    )
                    closing.append(current)
                lines["opening"] = opening
                lines["closing"] = closing
                for index, cell in enumerate(cells):
                    cell["below_safety"] = (
                        float_compare(
                            closing[index], safety, precision_digits=precision
                        )
                        < 0
                    )
                    cell["exceeded"] = (
                        float_compare(
                            lines["confirmed"][index],
                            forecast[index],
                            precision_digits=precision,
                        )
                        > 0
                    )
                    cell["planned_state"] = states[row.id][index]
                for name in TOTAL_LINES[1:]:
                    totals[name] = rnd(sum(lines[name]))
                has_component = any(lines["component"])
            else:
                for name in FIGURE_LINES:
                    lines[name] = list(none_list)
                for name in TOTAL_LINES[1:]:
                    totals[name] = None
                has_component = False
            if filters and not all(
                any(ROW_FILTERS[f](cell) for cell in cells)
                for f in filters
                if f in ROW_FILTERS
            ):
                continue
            result_rows.append(
                {
                    "product_mrp_area_id": row.id,
                    "product_id": product.id,
                    "name": product.display_name,
                    "uom": product.uom_id.name,
                    "safety_stock": safety,
                    "supply_method": row.schedule_supply_method,
                    "supply_method_label": supply_labels.get(
                        row.schedule_supply_method, ""
                    ),
                    "excluded": row.mrp_exclude,
                    "computed": computed,
                    "show_component_line": product.llc > 0 or has_component,
                    "lines": {
                        name: lines[name]
                        for name in ("opening", "forecast") + FIGURE_LINES[1:]
                    },
                    "totals": totals,
                    "cells": cells,
                }
            )
        return {"area": area_data, "periods": periods, "rows": result_rows}

    # Screen helpers --------------------------------------------------------

    @api.model
    def schedule_get_areas(self):
        """R24: areas the user may open, and the default one."""
        areas = self.search(
            [("company_id", "in", self.env.companies.ids)], order="name, id"
        )
        default = areas.filtered(lambda a: a.company_id == self.env.company)[:1]
        return {
            "areas": [{"id": a.id, "name": a.display_name} for a in areas],
            "default_id": (default or areas[:1]).id or False,
        }

    def schedule_set_period(self, kind, count):
        """R1, R24: the period control (planners only)."""
        self.ensure_one()
        self._schedule_check_planner()
        self.write({"schedule_period": kind, "schedule_period_count": int(count)})
        return True

    def schedule_recompute(self):
        """R18: run the OCA planning for this area only."""
        self.ensure_one()
        if not self.env.user.has_group(RUN_GROUP):
            raise AccessError(
                self.env._("Only users allowed to run the MRP can recompute it.")
            )
        self.check_access("read")
        # The OCA run rewrites the low level code of every product and the MRP
        # records of the area, which needs more rights than planning users
        # usually hold; the run group is the gate, as for the scheduled run
        # (which runs as superuser). sudo() keeps the user, hence its time zone.
        self.env["mrp.multi.level"].sudo().create(
            {"mrp_area_ids": [fields.Command.set(self.ids)]}
        ).run_mrp_multi_level()
        return True

    @api.model
    def _schedule_procure_action(self, orders):
        """R20, R21: the OCA procurement wizard for planned orders."""
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Order planned supply"),
            "res_model": "mrp.inventory.procure",
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
            "context": {
                "active_model": "mrp.planned.order",
                "active_ids": orders.ids,
                "active_id": orders[:1].id,
            },
        }

    @api.model
    def _schedule_notification(self, message, kind="info", title=None):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title or self.env._("Demand schedule"),
                "message": message,
                "type": kind,
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def schedule_action_order_due(self, product_mrp_area_ids=None):
        """R21: every planned order of the rows that should be released now."""
        self.ensure_one()
        self.check_access("read")
        if product_mrp_area_ids:
            rows = self.env["product.mrp.area"].search(
                [
                    ("id", "in", list(product_mrp_area_ids)),
                    ("mrp_area_id", "=", self.id),
                ]
            )
        else:
            rows = self._schedule_rows()
        today = self._schedule_today()
        precision = self._schedule_precision()
        orders = self.env["mrp.planned.order"].search(
            [
                ("product_mrp_area_id", "in", rows.ids),
                ("order_release_date", "<=", today),
            ]
        )
        orders = orders.filtered(
            lambda o: float_compare(
                o.mrp_qty - o.qty_released, 0, precision_digits=precision
            )
            > 0
        )
        if not orders:
            return self._schedule_notification(
                self.env._("No planned order is due for release."), kind="warning"
            )
        return self._schedule_procure_action(orders)
