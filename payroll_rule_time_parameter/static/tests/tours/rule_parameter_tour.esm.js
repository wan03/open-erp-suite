/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * Issue #239, part 1 (specs/hr-payroll-survey.md §6 H2, §2.10): a payroll
 * manager opens Payroll > Configuration > Rule Parameters, adds a figure with a
 * date from which it is valid, and saves it. The Python side
 * (tests/test_tour.py) checks the saved parameter.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const VERSIONS = ".o_field_widget[name=version_ids]";

registry.category("web_tour.tours").add("payroll_rule_time_parameter_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Open Payroll"),
        {
            content: "Open the Configuration menu",
            trigger:
                ".o_menu_sections button[data-menu-xmlid='payroll.payroll_menu_configuration']",
            run: "click",
        },
        {
            content: "Open Rule Parameters",
            trigger:
                ".o-dropdown-item[data-menu-xmlid='payroll_rule_time_parameter.menu_action_base_time_parameter']",
            run: "click",
        },
        {
            content: "The Rule Parameters list is open",
            trigger: ".o_control_panel .o_breadcrumb:contains(Rule Parameters)",
        },
        {
            content: "Create a parameter",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "The model is not shown: it is the payslip",
            trigger: ".o_form_view:not(:has(.o_field_widget[name=model_id]))",
        },
        {
            content: "Name it",
            trigger: ".o_form_view .o_field_widget[name=name] input",
            run: "edit Tope de recorrido",
        },
        {
            content: "Give it a code",
            trigger: ".o_form_view .o_field_widget[name=code] input",
            run: "edit TOUR_CAP",
        },
        {
            content: "Add a version",
            trigger: `${VERSIONS} .o_field_x2many_list_row_add a`,
            run: "click",
        },
        {
            content: "Valid from",
            trigger: `${VERSIONS} .o_selected_row .o_field_widget[name=date_from] input`,
            run: "edit 02/01/2026",
        },
        {
            content: "Its value",
            trigger: `${VERSIONS} .o_selected_row .o_field_widget[name=value] input`,
            run: "edit 23223.00",
        },
        ...stepUtils.saveForm(),
    ],
});
