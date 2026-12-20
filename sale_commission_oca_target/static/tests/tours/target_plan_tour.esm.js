/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * specs/sale_commission_oca_target.md, acceptance test 23 (R30, R39, R40): a
 * commission manager creates a quarterly plan from the Commissions menu,
 * sets its targets, a measure and a participant, confirms it, and opens its
 * results in list and pivot views.
 */
import {registry} from "@web/core/registry";

const PERIODS = ".o_field_widget[name=period_ids]";

function setTarget(row) {
    return [
        {
            content: `Edit the target of period ${row}`,
            trigger: `${PERIODS} .o_data_row:nth-child(${row}) td[name=target]`,
            run: "click",
        },
        {
            content: `Type the target of period ${row}`,
            trigger: `${PERIODS} .o_data_row:nth-child(${row}).o_selected_row td[name=target] input`,
            run: "edit 100000",
        },
    ];
}

registry.category("web_tour.tours").add("sale_commission_oca_target_plan_tour", {
    steps: () => [
        {
            content: "Open the apps menu",
            trigger: ".o_navbar_apps_menu button",
            run: "click",
        },
        {
            content: "Open Commissions",
            trigger:
                ".o-dropdown-item[data-menu-xmlid='commission_oca.menu_commission']",
            run: "click",
        },
        {
            content: "Open the Target plans menu",
            trigger:
                ".o_menu_sections button[data-menu-xmlid='sale_commission_oca_target.menu_commission_target']",
            run: "click",
        },
        {
            content: "Open Plans",
            trigger:
                ".o-dropdown-item[data-menu-xmlid='sale_commission_oca_target.menu_commission_target_plan']",
            run: "click",
        },
        {
            content: "Create a plan",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Name the plan",
            trigger: ".o_form_view .o_field_widget[name=name] input",
            run: "edit Tour plan",
        },
        {
            content: "Open the credit rules",
            trigger: ".o_field_widget[name=credit_rule] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Credit the salesperson",
            trigger: ".o_select_menu_item:contains(Salesperson of the document)",
            run: "click",
        },
        {
            content: "The plan is quarterly",
            trigger: ".o_field_widget[name=frequency] input:value(Quarterly)",
        },
        {
            content: "Start date",
            trigger: ".o_field_widget[name=date_start] input",
            run: "edit 01/01/2027 && click .o_form_view .oe_title",
        },
        {
            content: "End date",
            trigger: ".o_field_widget[name=date_end] input",
            run: "edit 12/31/2027 && click .o_form_view .oe_title",
        },
        {
            content: "Full payout",
            trigger: ".o_field_widget[name=full_payout] input",
            run: "edit 10000",
        },
        {
            content: "The four quarters are listed",
            trigger: `${PERIODS} .o_data_row:nth-child(4) td[name=name]:contains(2027 Q4)`,
        },
        ...setTarget(1),
        ...setTarget(2),
        ...setTarget(3),
        ...setTarget(4),
        {
            content: "Open the measures",
            trigger: ".o_notebook .nav-link[name=measures]",
            run: "click",
        },
        {
            content: "Add a measure",
            trigger: ".o_field_widget[name=measure_ids] .o_field_x2many_list_row_add a",
            run: "click",
        },
        {
            content: "Open the kinds of measure",
            trigger:
                ".o_field_widget[name=measure_ids] .o_data_row td[name=kind] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Count the untaxed amount invoiced",
            trigger: ".o_select_menu_item:contains(Untaxed amount invoiced)",
            run: "click",
        },
        {
            content: "Open the participants",
            trigger: ".o_notebook .nav-link[name=participants]",
            run: "click",
        },
        {
            content: "Add a participant",
            trigger:
                ".o_field_widget[name=participant_ids] .o_field_x2many_list_row_add a",
            run: "click",
        },
        {
            content: "Choose Ana",
            trigger:
                ".o_field_widget[name=participant_ids] .o_data_row td[name=agent_id] input",
            run: "edit Ana Pérez",
        },
        {
            content: "Pick Ana",
            trigger: ".o-autocomplete--dropdown-item a:contains(Ana Pérez)",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Confirm",
            trigger: ".o_form_saved .o_statusbar_buttons button[name=action_confirm]",
            run: "click",
        },
        {
            content: "The plan is confirmed",
            trigger:
                ".o_statusbar_status button[aria-checked=true]:contains(Confirmed)",
        },
        {
            content: "The plan has 4 results",
            trigger: "button[name=action_view_results] .o_stat_value:contains(4)",
            run: "click",
        },
        {
            content: "The list shows 4 results",
            trigger:
                ".o_list_view tbody:not(:has(.o_data_row:nth-child(5))) .o_data_row:nth-child(4) td[name=participant_id]:contains(Ana Pérez)",
        },
        {
            content: "Switch to the pivot view",
            trigger: ".o_switch_view.o_pivot",
            run: "click",
        },
        {
            content: "The pivot shows the results by period",
            trigger: ".o_pivot th:contains(2027 Q1)",
        },
        {
            content: "And the last quarter",
            trigger: ".o_pivot th:contains(2027 Q4)",
        },
    ],
});
