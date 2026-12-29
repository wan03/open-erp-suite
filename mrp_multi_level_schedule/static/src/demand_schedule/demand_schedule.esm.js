/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * The demand schedule of specs/mrp_multi_level_schedule.md (R23, R24): a grid of
 * products by period for one MRP area. Every figure comes from
 * mrp.area.schedule_get_data (R27); every change goes through the module's
 * server methods, which check access.
 */
import {Component, onWillStart, useEffect, useRef, useState} from "@odoo/owl";
import {deserializeDateTime, formatDateTime} from "@web/core/l10n/dates";
import {_t} from "@web/core/l10n/translation";
import {formatFloat} from "@web/views/fields/formatters";
import {parseFloat} from "@web/views/fields/parsers";
import {registry} from "@web/core/registry";
import {useService} from "@web/core/utils/hooks";

const FILTERS = [
    {name: "to_release", label: _t("To release")},
    {name: "below_safety", label: _t("Below safety stock")},
    {name: "exceeded", label: _t("Forecast exceeded")},
];

export class DemandSchedule extends Component {
    static template = "mrp_multi_level_schedule.DemandSchedule";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.filterChoices = FILTERS;
        this.periodKinds = [
            ["week", _t("Weeks")],
            ["month", _t("Months")],
            ["quarter", _t("Quarters")],
        ];
        this.state = useState({
            areas: [],
            areaId: false,
            data: null,
            search: "",
            filters: [],
            selected: [],
            editing: null,
        });
        this.root = useRef("root");
        useEffect(
            () => {
                const input =
                    this.root.el && this.root.el.querySelector(".o_schedule_input");
                if (input) {
                    input.focus();
                    input.select();
                }
            },
            () => [
                this.state.editing &&
                    `${this.state.editing.rowId}-${this.state.editing.index}`,
            ]
        );
        onWillStart(async () => {
            const result = await this.orm.call("mrp.area", "schedule_get_areas", []);
            this.state.areas = result.areas;
            const fromUrl = this.props.action?.context?.active_id;
            const known = result.areas.some((area) => area.id === fromUrl);
            this.state.areaId = known ? fromUrl : result.default_id;
            await this.load();
        });
    }

    // Data ---------------------------------------------------------------

    async load() {
        if (!this.state.areaId) {
            this.state.data = null;
            return;
        }
        const data = await this.orm.call(
            "mrp.area",
            "schedule_get_data",
            [[this.state.areaId]],
            {search: this.state.search || null, filters: this.state.filters}
        );
        const rowIds = new Set(data.rows.map((row) => row.product_mrp_area_id));
        this.state.selected = this.state.selected.filter((id) => rowIds.has(id));
        this.state.data = data;
        if (this.props.updateActionState) {
            this.props.updateActionState({active_id: this.state.areaId});
        }
    }

    get area() {
        return this.state.data && this.state.data.area;
    }

    get isStale() {
        return Boolean(this.area && (this.area.needs_run || !this.area.run_at));
    }

    get lastRunText() {
        if (!this.area || !this.area.run_at) {
            return _t("never");
        }
        return formatDateTime(deserializeDateTime(this.area.run_at));
    }

    lineDefs(row) {
        const lines = [
            {name: "opening", label: _t("Opening stock")},
            {name: "forecast", label: _t("- Forecast")},
            {name: "confirmed", label: _t("- Confirmed demand")},
        ];
        if (row.show_component_line) {
            lines.push({name: "component", label: _t("- Component demand")});
        }
        lines.push(
            {name: "incoming", label: _t("+ Incoming")},
            {name: "planned", label: _t("+ Planned orders")},
            {name: "closing", label: _t("= Closing stock")}
        );
        return lines;
    }

    hasTotal(lineName) {
        return !["opening", "closing"].includes(lineName);
    }

    format(value) {
        if (value === null || value === undefined) {
            return "";
        }
        return formatFloat(value, {digits: [16, 2], trailingZeros: false});
    }

    periodTitle(period) {
        return `${period.start} - ${period.end}`;
    }

    plannedStateText(state) {
        if (state === "to_release") {
            return _t("Release now");
        }
        if (state === "planned") {
            return _t("Planned");
        }
        return "";
    }

    showCounted(row, index) {
        const counted = row.lines.forecast_counted[index];
        return (
            counted !== null &&
            Math.abs(counted - row.lines.forecast[index]) > 0.000001
        );
    }

    // Header controls -------------------------------------------------------

    async onAreaChange(ev) {
        this.state.areaId = parseInt(ev.target.value, 10);
        this.state.selected = [];
        this.state.editing = null;
        await this.load();
    }

    async onSearch(ev) {
        this.state.search = ev.target.value;
        await this.load();
    }

    async toggleFilter(name) {
        const filters = this.state.filters;
        this.state.filters = filters.includes(name)
            ? filters.filter((f) => f !== name)
            : [...filters, name];
        await this.load();
    }

    async onPeriodChange(kind, count) {
        await this.orm.call("mrp.area", "schedule_set_period", [
            [this.state.areaId],
            kind,
            parseInt(count, 10),
        ]);
        await this.load();
    }

    toggleRow(row) {
        const id = row.product_mrp_area_id;
        const selected = this.state.selected;
        this.state.selected = selected.includes(id)
            ? selected.filter((s) => s !== id)
            : [...selected, id];
    }

    // Toolbar ------------------------------------------------------------------

    openDialog(resModel, context) {
        return this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: resModel,
                views: [[false, "form"]],
                target: "new",
                context,
            },
            {onClose: () => this.load()}
        );
    }

    onAddProducts() {
        return this.openDialog("mrp.schedule.add.product", {
            default_mrp_area_id: this.state.areaId,
        });
    }

    onSetForecast() {
        return this.openDialog("mrp.schedule.forecast.fill", {
            default_mrp_area_id: this.state.areaId,
            default_product_mrp_area_ids: [...this.state.selected],
        });
    }

    async onOrderDue() {
        const action = await this.orm.call(
            "mrp.area",
            "schedule_action_order_due",
            [[this.state.areaId]],
            {product_mrp_area_ids: [...this.state.selected]}
        );
        return this.action.doAction(action, {onClose: () => this.load()});
    }

    async onRecompute() {
        await this.orm.call("mrp.area", "schedule_recompute", [[this.state.areaId]]);
        this.notification.add(_t("The plan of this area was recomputed."), {
            type: "success",
        });
        await this.load();
    }

    // Row actions ----------------------------------------------------------------

    async rowAction(row, method, args = []) {
        const action = await this.orm.call("product.mrp.area", method, [
            [row.product_mrp_area_id],
            ...args,
        ]);
        return this.action.doAction(action, {onClose: () => this.load()});
    }

    async onRemove(row) {
        await this.orm.call("product.mrp.area", "schedule_remove", [
            [row.product_mrp_area_id],
        ]);
        await this.load();
    }

    onOrderCell(row, period) {
        return this.rowAction(row, "schedule_action_order", [period.start]);
    }

    onOpenEstimates(row, period) {
        return this.rowAction(row, "schedule_action_estimates", [period.start]);
    }

    // Forecast editing (R11, R24) ----------------------------------------------------

    isEditing(row, index) {
        const editing = this.state.editing;
        return (
            editing &&
            editing.rowId === row.product_mrp_area_id &&
            editing.index === index
        );
    }

    startEdit(row, index) {
        if (!row.cells[index].forecast_editable || this.isEditing(row, index)) {
            return;
        }
        this.state.editing = {
            rowId: row.product_mrp_area_id,
            index,
            value: this.format(row.lines.forecast[index]),
            saving: false,
        };
    }

    nextEditableIndex(row, index) {
        for (let next = index + 1; next < row.cells.length; next++) {
            if (row.cells[next].forecast_editable) {
                return next;
            }
        }
        return null;
    }

    async onEditKeydown(ev, row, index) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            await this.save(row, index);
        } else if (ev.key === "Escape") {
            ev.preventDefault();
            ev.stopPropagation();
            this.state.editing = null;
        } else if (ev.key === "Tab" && !ev.shiftKey) {
            ev.preventDefault();
            const next = this.nextEditableIndex(row, index);
            const saved = await this.save(row, index);
            if (saved && next !== null) {
                const fresh = this.state.data.rows.find(
                    (r) => r.product_mrp_area_id === row.product_mrp_area_id
                );
                if (fresh) {
                    this.startEdit(fresh, next);
                }
            }
        }
    }

    async onEditBlur(row, index) {
        if (this.isEditing(row, index)) {
            await this.save(row, index);
        }
    }

    async save(row, index) {
        const editing = this.state.editing;
        if (!editing || editing.saving) {
            return false;
        }
        editing.saving = true;
        let value = editing.value.trim();
        if (value === "") {
            value = 0;
        } else {
            try {
                value = parseFloat(value);
            } catch {
                // The server refuses what is not a number, with its own message.
            }
        }
        this.state.editing = null;
        if (value === row.lines.forecast[index]) {
            return true;
        }
        try {
            await this.orm.call("product.mrp.area", "schedule_set_forecast", [
                [row.product_mrp_area_id],
                this.state.data.periods[index].start,
                value,
            ]);
        } finally {
            await this.load();
        }
        return true;
    }
}

registry
    .category("actions")
    .add("mrp_multi_level_schedule.demand_schedule", DemandSchedule);
