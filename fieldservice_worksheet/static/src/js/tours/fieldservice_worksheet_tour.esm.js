/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Spec specs/fieldservice_worksheet.md, tour 60 (R4-R9, R18; journey "design a
 * template and answer it"): the field service manager creates the template
 * «Revisión de bomba de agua» with a required yes/no question and a number in
 * «m», activates it, gives it to a new order through «Plantilla de hoja de
 * trabajo», answers both questions on the order's «Hoja de trabajo» tab and
 * completes the order. */
import {registry} from "@web/core/registry";

const LINES = "div[name='worksheet_line_ids']";

function addQuestion(kind, label, extraSteps = []) {
    return [
        {
            content: "Add a question",
            trigger: "div[name='question_ids'] .o_field_x2many_list_row_add a",
            run: "click",
        },
        {
            content: `Kind ${kind}`,
            trigger: `.modal .o_field_widget[name='kind'] input[data-value='${kind}']`,
            run: "click",
        },
        {
            content: "Question",
            trigger: ".modal .o_field_widget[name='label'] input",
            run: `edit ${label}`,
        },
        ...extraSteps,
        {
            content: "Save the question",
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "The question is listed",
            trigger: `div[name='question_ids'] .o_data_row:contains('${label}')`,
        },
    ];
}

registry.category("web_tour.tours").add("fieldservice_worksheet_tour", {
    steps: () => [
        {
            content: "New template",
            trigger: ".o_control_panel .o_list_button_add",
            run: "click",
        },
        {
            content: "Name",
            trigger: ".o_field_widget[name='name'] input",
            run: "edit Revisión de bomba de agua",
        },
        ...addQuestion("yes_no", "¿La bomba arranca?", [
            {
                content: "Required",
                trigger: ".modal .o_field_widget[name='required'] input",
                run: "click",
            },
        ]),
        ...addQuestion("number", "Altura de bombeo", [
            {
                content: "Unit",
                trigger: ".modal .o_field_widget[name='unit'] input",
                run: "edit m",
            },
        ]),
        {
            content: "Activate the template",
            trigger: ".o_field_widget[name='active'] input",
            run: "click",
        },
        {
            content: "Save the template",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "The template is saved",
            trigger: ".o_form_view .o_form_saved",
        },
        {
            content: "Open a new service order",
            trigger: "body",
            run: "goToUrl /odoo/action-fieldservice.action_fsm_operation_order/new",
            expectUnloadPage: true,
        },
        {
            content: "Location",
            trigger: ".o_field_widget[name='location_id'] input",
            run: "edit Bombas del Norte",
        },
        {
            content: "Pick the location",
            trigger: ".o-autocomplete--dropdown-item a:contains('Bombas del Norte')",
            run: "click",
        },
        {
            content: "Worksheet template",
            trigger: ".o_field_widget[name='worksheet_template_id'] input",
            run: "edit Revisión de bomba",
        },
        {
            content: "Pick the template",
            trigger:
                ".o-autocomplete--dropdown-item a:contains('Revisión de bomba de agua')",
            run: "click",
        },
        {
            content: "Save the order",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Open the worksheet tab",
            trigger: ".o_notebook a.nav-link:contains('Hoja de trabajo')",
            run: "click",
        },
        {
            content: "Progress before answering",
            trigger:
                ".o_fsm_worksheet_progress:contains('0 de 1 obligatorias respondidas')",
        },
        {
            content: "The required mark",
            trigger: `${LINES} .o_data_row:contains('¿La bomba arranca?') .o_fsm_worksheet_required:contains('Obligatoria')`,
        },
        {
            content: "Edit the yes/no answer",
            trigger: `${LINES} .o_data_row:contains('¿La bomba arranca?') td[name='value_yes_no']`,
            run: "click",
        },
        {
            content: "Open the yes/no choices",
            trigger: `${LINES} .o_data_row:contains('¿La bomba arranca?') td[name='value_yes_no'] .o_select_menu_toggler`,
            run: "click",
        },
        {
            content: "Answer Sí",
            trigger: ".o_select_menu_menu .o_select_menu_item:contains('Sí')",
            run: "click",
        },
        {
            content: "Edit the number answer",
            trigger: `${LINES} .o_data_row:contains('Altura de bombeo') td[name='number_input']`,
            run: "click",
        },
        {
            content: "Answer 12",
            trigger: `${LINES} .o_data_row:contains('Altura de bombeo') td[name='number_input'] input`,
            run: "edit 12",
        },
        {
            content: "Save the answers",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Progress after answering",
            trigger:
                ".o_fsm_worksheet_progress:contains('1 de 1 obligatorias respondidas')",
        },
        {
            content: "Complete the order",
            trigger: ".o_form_view button[name='action_complete']",
            run: "click",
        },
        {
            content: "The order is completed",
            trigger: ".o_form_view:not(:has(button[name='action_complete']))",
        },
    ],
});
