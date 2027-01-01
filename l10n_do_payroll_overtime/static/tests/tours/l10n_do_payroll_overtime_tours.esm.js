/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journey F2 of specs/l10n_do_payroll_statutory_pay.md, in Spanish. The
 * Python side (tests/test_tours.py) prepares the data and checks what the
 * journey saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

/* Dates in a Spanish list read as "15 mar de 2026". */
const SUNDAY =
    ".o_field_widget[name=line_ids] .o_data_row:has(td[name=date]:contains(15 mar))";

/* R40, R46: the payroll officer records the worker's choice for the Sunday
 * row, approves the sheet and computes the March payslip. */
registry.category("web_tour.tours").add("l10n_do_payroll_overtime_sheet_tour", {
    steps: () => [
        {
            content: "Abrir la hoja de Eva",
            trigger: ".o_list_view .o_data_row td:contains(Eva Turnos Rosario)",
            run: "click",
        },
        {
            content: "La hoja está en borrador",
            trigger: ".o_statusbar_status .o_arrow_button_current:contains(Borrador)",
        },
        {
            content: "La fila del domingo",
            trigger: `${SUNDAY} td[name=rest_choice]`,
            run: "click",
        },
        {
            content: "Elección del trabajador: abrir",
            trigger: `${SUNDAY} td[name=rest_choice] .o_select_menu_toggler`,
            run: "click",
        },
        {
            content: "Pago",
            trigger: ".o_select_menu_menu .o_select_menu_item:contains(Pago)",
            run: "click",
        },
        ...stepUtils.saveForm(),
        {
            content: "Aprobar",
            trigger: ".o_form_view button[name=action_approve]:contains(Aprobar)",
            run: "click",
        },
        {
            content: "Aprobada",
            trigger: ".o_statusbar_status .o_arrow_button_current:contains(Aprobada)",
        },
        {
            content: "Abrir las nóminas",
            trigger: ".o_menu_sections [data-menu-xmlid='payroll.hr_payslip_menu']",
            run: "click",
        },
        {
            content: "La nómina de marzo de Eva",
            trigger: ".o_list_view .o_data_row td:contains(Eva Turnos Rosario)",
            run: "click",
        },
        {
            content: "Calcular",
            trigger: ".o_form_view button[name=compute_sheet]",
            run: "click",
        },
        {
            content: "Calculada",
            trigger:
                ".o_statusbar_status .o_arrow_button_current:not(:contains(Borrador))",
        },
        {
            content: "Las horas pagadas",
            trigger: ".o_notebook .nav-link[name=l10n_do_hours]:contains(Horas)",
            run: "click",
        },
        {
            content: "El trabajo en el descanso semanal",
            trigger: ".o_notebook .tab-pane.active td:contains(DO_DESCANSO)",
        },
        {
            content: "Las líneas",
            trigger: ".o_notebook .nav-link[name=computation]",
            run: "click",
        },
        {
            content: "La línea del descanso semanal",
            trigger:
                ".o_notebook .tab-pane.active td:contains(Trabajo en el descanso semanal)",
        },
    ],
});
