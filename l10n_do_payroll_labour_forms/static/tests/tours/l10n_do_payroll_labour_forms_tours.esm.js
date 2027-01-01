/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journey of specs/l10n_do_payroll_filings.md, acceptance test 51, in
 * Spanish. The Python side (tests/test_tours.py) prepares the employees and
 * checks what the journey saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const FILINGS = ".o_menu_sections [data-menu-xmlid='l10n_do_payroll_tss.menu_filings']";
const LISTS =
    ".dropdown-item[data-menu-xmlid='l10n_do_payroll_labour_forms.menu_dgt_lists']";
const ROWS = ".o_field_widget[name=dgt_line_ids]";

/* Odoo 19 renders a selection field as a drop-down menu. */
function choose(field, label, content) {
    return [
        {
            content: `${content}: abrir`,
            trigger: `${field} .o_select_menu_toggler`,
            run: "click",
        },
        {
            content,
            trigger: `.o_select_menu_menu .o_select_menu_item:contains(${label})`,
            run: "click",
        },
    ];
}

function button(name, label) {
    return {
        content: `Pulsar «${label}»`,
        trigger: `.o_form_view .o_form_statusbar button[name=${name}]:contains(${label})`,
        run: "click",
    };
}

/* Test 51 (R83, R85): the payroll officer creates the DGT-4 of April 2026,
 * leaves a row out and generates the list. */
registry.category("web_tour.tours").add("l10n_do_payroll_labour_forms_dgt4_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        {content: "Abrir Presentaciones", trigger: FILINGS, run: "click"},
        {
            content: "Abrir Formularios del Ministerio de Trabajo",
            trigger: LISTS,
            run: "click",
        },
        {
            content: "En la lista de formularios",
            trigger: ".o_breadcrumb:contains(Formularios del Ministerio de Trabajo)",
        },
        {content: "Nuevo formulario", trigger: ".o_list_button_add", run: "click"},
        ...choose(
            ".o_field_widget[name=kind]",
            "DGT-4: cambios en la planilla de personal fijo",
            "Tipo: DGT-4"
        ),
        ...choose(".o_field_widget[name=period_month]", "Abril", "Mes: abril"),
        {
            content: "Año: 2026",
            trigger: ".o_field_widget[name=period_year] input",
            run: "edit 2026",
        },
        button("action_compute", "Calcular"),
        {
            content: "Pestaña Filas",
            trigger: ".o_notebook .nav-link:contains(Filas)",
            run: "click",
        },
        {
            content: "Tres movimientos propuestos",
            trigger: `${ROWS} .o_data_row:nth-child(3):contains(Bruno Inventado Gómez)`,
        },
        {
            content: "Excluir la salida de Bruno",
            trigger: `${ROWS} .o_data_row:contains(Bruno Inventado Gómez) .o_field_widget[name=excluded] input`,
            run: "click",
        },
        {content: "Guardar", trigger: ".o_form_button_save", run: "click"},
        {content: "Guardado", trigger: ".o_form_saved"},
        button("action_generate", "Generar archivo"),
        {
            content: "La planilla está hecha",
            trigger:
                ".o_field_widget[name=file_name]:contains(DGT4_199000013_042026.xlsx)",
        },
        {
            content: "Pestaña Archivos",
            trigger: ".o_notebook .nav-link:contains(Archivos)",
            run: "click",
        },
        {
            content: "El PDF también",
            trigger:
                ".o_field_widget[name=output_ids] .o_data_row:contains(DGT4_199000013_042026.pdf)",
        },
    ],
});
