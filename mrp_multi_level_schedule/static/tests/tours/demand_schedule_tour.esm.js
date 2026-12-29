/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/mrp_multi_level_schedule.md, acceptance tests 34 (R23, R24, R11, R18,
 * R19, R20) and 35 (R24, R25). The browser cannot run at a frozen date, so the
 * planner journey uses week periods and figures that do not depend on the day
 * it runs (see tests/test_tour.py).
 */
import {registry} from "@web/core/registry";

const TOP = "[data-product*='FT-TOP']";
const TOP_FORECAST_P2 = `tr.o_schedule_line_forecast${TOP} td.o_schedule_forecast[data-period='2']`;
const TOP_PLANNED_P2 = `tr.o_schedule_line_planned${TOP} td.o_schedule_planned[data-period='2']`;

function openSchedule() {
    return [
        {
            content: "Open the apps menu",
            trigger: ".o_navbar_apps_menu button",
            run: "click",
        },
        {
            content: "Open Manufacturing",
            trigger: ".o-dropdown-item[data-menu-xmlid='mrp.menu_mrp_root']",
            run: "click",
        },
        {
            content: "Open the Planning menu",
            trigger:
                ".o_menu_sections button[data-menu-xmlid='mrp.mrp_planning_menu_root']",
            run: "click",
        },
        {
            content: "Open the demand schedule",
            trigger:
                ".o-dropdown-item[data-menu-xmlid='mrp_multi_level_schedule.menu_demand_schedule']",
            run: "click",
        },
        {
            content: "The schedule shows Top",
            trigger: `.o_mrp_schedule tr.o_schedule_line_forecast${TOP}`,
        },
    ];
}

registry.category("web_tour.tours").add("mrp_multi_level_schedule_planner_tour", {
    steps: () => [
        ...openSchedule(),
        {
            content: "The plan was never computed: the notice is shown",
            trigger: ".o_mrp_schedule .o_schedule_stale",
        },
        {
            content: "Click Top's forecast for the second period",
            trigger: `${TOP_FORECAST_P2}.o_schedule_editable`,
            run: "click",
        },
        {
            content: "Type the forecast",
            trigger: `${TOP_FORECAST_P2} input.o_schedule_input`,
            run: "edit 280",
        },
        {
            content: "Save with Enter",
            trigger: `${TOP_FORECAST_P2} input.o_schedule_input`,
            run: "press Enter",
        },
        {
            content: "The cell shows the forecast",
            trigger: `${TOP_FORECAST_P2}:not(:has(input)) .o_schedule_value:contains(280)`,
        },
        {
            content: "The plan is stale",
            trigger: ".o_mrp_schedule .o_schedule_stale",
        },
        {
            content: "Recompute the plan",
            trigger: ".o_mrp_schedule button.o_schedule_recompute",
            run: "click",
        },
        {
            content: "The notice is gone and the planned orders are shown",
            trigger: `.o_mrp_schedule:not(:has(.o_schedule_stale)) ${TOP_PLANNED_P2} .o_schedule_value:contains(180)`,
        },
        {
            content: "Order the planned orders of the cell",
            trigger: `${TOP_PLANNED_P2} button.o_schedule_order`,
            run: "click",
        },
        {
            content: "The procurement wizard lists the five planned orders",
            trigger:
                ".modal .o_field_widget[name=item_ids] .o_data_row:nth-child(5):not(:has(~ .o_data_row))",
        },
        {
            content: "Execute",
            trigger: ".modal button[name=make_procurement]",
            run: "click",
        },
        {
            content: "The wizard closes and the notice is back",
            trigger: "body:not(:has(.modal)) .o_mrp_schedule .o_schedule_stale",
        },
        {
            content: "Filter the rows with orders to release",
            trigger: ".o_mrp_schedule button.o_schedule_filter_to_release",
            run: "click",
        },
        {
            content: "Top has nothing to release and is hidden",
            trigger: `.o_mrp_schedule button.o_schedule_filter_to_release.active`,
        },
        {
            content: "Top is not listed",
            trigger: `.o_mrp_schedule:not(:has(tr${TOP}))`,
        },
    ],
});

registry.category("web_tour.tours").add("mrp_multi_level_schedule_user_tour", {
    steps: () => [
        ...openSchedule(),
        {
            content: "Forecast cells are read-only",
            trigger: `.o_mrp_schedule:not(:has(.o_schedule_editable)) ${TOP_FORECAST_P2}.o_schedule_readonly`,
        },
        {
            content: "Click a forecast cell: no input opens",
            trigger: TOP_FORECAST_P2,
            run: "click",
        },
        {
            content: "No Recompute, no Add products, no input",
            trigger:
                ".o_mrp_schedule:not(:has(.o_schedule_recompute)):not(:has(.o_schedule_add_products)):not(:has(.o_schedule_input)) .o_schedule_order_due",
        },
    ],
});
