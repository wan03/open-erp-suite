/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * Issue #239, part 1 (specs/hr-payroll-survey.md §6 H2): a manager of time
 * parameters opens the Time Parameters list, adds a parameter with two dated
 * versions and saves it. The Python side (tests/test_tour.py) checks it.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const VERSIONS = ".o_field_widget[name=version_ids]";

function addVersion(day, value) {
    return [
        {
            content: `Add the version of ${day}`,
            trigger: `${VERSIONS} .o_field_x2many_list_row_add a`,
            run: "click",
        },
        {
            content: `Valid from ${day}`,
            trigger: `${VERSIONS} .o_selected_row .o_field_widget[name=date_from] input`,
            run: `edit ${day}`,
        },
        {
            content: `Value ${value}`,
            trigger: `${VERSIONS} .o_selected_row .o_field_widget[name=value] input`,
            run: `edit ${value}`,
        },
    ];
}

registry.category("web_tour.tours").add("base_time_parameter_tour", {
    steps: () => [
        {
            content: "Create a parameter",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Name it",
            trigger: ".o_form_view .o_field_widget[name=name] input",
            run: "edit Tasa de recorrido",
        },
        {
            content: "Give it a code",
            trigger: ".o_form_view .o_field_widget[name=code] input",
            run: "edit TOUR_RATE",
        },
        ...addVersion("01/01/2026", "1.10"),
        ...addVersion("07/01/2026", "1.20"),
        ...stepUtils.saveForm(),
        {
            content: "Back to the list",
            trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb a:first",
            run: "click",
        },
        {
            content: "The parameter is listed",
            trigger: ".o_list_view .o_data_row td[name=code]:contains(TOUR_RATE)",
        },
    ],
});
