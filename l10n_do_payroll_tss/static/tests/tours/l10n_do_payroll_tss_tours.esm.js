/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journey of specs/l10n_do_payroll_filings.md, acceptance test 48, in
 * Spanish. The Python side (tests/test_tours.py) prepares the payslips and
 * decisions and checks what the journey saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const FILINGS = ".o_menu_sections [data-menu-xmlid='l10n_do_payroll_tss.menu_filings']";
const TSS_FILES =
    ".dropdown-item[data-menu-xmlid='l10n_do_payroll_tss.menu_tss_files']";

function openTssFiles() {
    return [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        {content: "Abrir Presentaciones", trigger: FILINGS, run: "click"},
        {content: "Abrir Archivos TSS", trigger: TSS_FILES, run: "click"},
    ];
}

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

/* Acceptance test 48 (R5, R8), first part: the payroll officer creates the AM
 * of March 2026, checks it, generates it and downloads it. */
registry.category("web_tour.tours").add("l10n_do_payroll_tss_am_tour", {
    steps: () => [
        ...openTssFiles(),
        {
            content: "La lista está en español",
            trigger: ".o_breadcrumb:contains(Archivos TSS)",
        },
        {content: "Nuevo documento", trigger: ".o_list_button_add", run: "click"},
        ...choose(".o_field_widget[name=period_month]", "Marzo", "Mes: marzo"),
        {
            content: "Año: 2026",
            trigger: ".o_field_widget[name=period_year] input",
            run: "edit 2026",
        },
        {
            content: "Para marzo de 2026 se propone la retroactiva",
            trigger:
                ".o_field_widget[name=kind] input:value('AR: autodeterminación retroactiva')",
        },
        ...choose(
            ".o_field_widget[name=kind]",
            "AM: autodeterminación mensual",
            "Tipo: AM"
        ),
        button("action_compute", "Calcular"),
        {
            content: "Cuatro líneas calculadas",
            trigger:
                ".o_field_widget[name=line_ids] .o_data_row:nth-child(4):contains(Frank Extranjero Lima)",
        },
        button("action_check", "Comprobar"),
        {
            content: "Sin errores: solo advertencias",
            trigger:
                ".o_form_sheet:not(:has(.alert-danger)) .alert-warning:contains(advertencias)",
        },
        button("action_generate", "Generar archivo"),
        {
            content: "El archivo está hecho",
            trigger:
                ".o_field_widget[name=file_name]:contains(AM_199000013_032026.txt)",
        },
        {
            content: "Estado: Generado",
            trigger: ".o_statusbar_status .o_arrow_button_current:contains(Generado)",
        },
        button("action_download", "Descargar"),
        {
            content: "Volver a la lista",
            trigger: ".o_breadcrumb a:contains(Archivos TSS)",
            run: "click",
        },
        {
            content: "Abrir de nuevo la AM",
            trigger: ".o_data_row:contains(AM 032026) td[name=name]",
            run: "click",
        },
        {
            content: "La descarga queda anotada",
            trigger: ".o-mail-Message:contains(AM_199000013_032026.txt)",
        },
    ],
});

/* Acceptance test 48, second part: the payroll manager marks it presented. */
registry.category("web_tour.tours").add("l10n_do_payroll_tss_present_tour", {
    steps: () => [
        ...openTssFiles(),
        {
            content: "Abrir la AM de marzo de 2026",
            trigger: ".o_data_row:contains(AM 032026) td[name=name]",
            run: "click",
        },
        button("action_mark_presented", "Marcar como presentado"),
        {
            content: "Referencia de SUIR",
            trigger: ".modal .o_field_widget[name=reference] input",
            run: "edit SUIR-0001",
        },
        {
            content: "Confirmar",
            trigger:
                ".modal footer button[name=action_confirm]:contains(Marcar como presentado)",
            run: "click",
        },
        {
            content: "Estado: Presentado",
            trigger: ".o_statusbar_status .o_arrow_button_current:contains(Presentado)",
        },
    ],
});

/* R35-R40 (step F4): the payroll officer creates the NV of April 2026,
 * computes it, leaves Bruno's exit out of the file and generates it. */
registry.category("web_tour.tours").add("l10n_do_payroll_tss_nv_tour", {
    steps: () => [
        ...openTssFiles(),
        {
            content: "En la lista de archivos TSS",
            trigger: ".o_breadcrumb:contains(Archivos TSS)",
        },
        {content: "Nuevo documento", trigger: ".o_list_button_add", run: "click"},
        ...choose(".o_field_widget[name=kind]", "NV: novedades", "Tipo: NV"),
        ...choose(".o_field_widget[name=period_month]", "Abril", "Mes: abril"),
        {
            content: "Año: 2026",
            trigger: ".o_field_widget[name=period_year] input",
            run: "edit 2026",
        },
        button("action_compute", "Calcular"),
        {
            content: "Pestaña Novedades",
            trigger: ".o_notebook .nav-link:contains(Novedades)",
            run: "click",
        },
        {
            content: "Tres novedades propuestas",
            trigger:
                ".o_field_widget[name=change_line_ids] .o_data_row:nth-child(3):contains(Bruno Inventado Gómez)",
        },
        {
            content: "Excluir la salida de Bruno",
            trigger:
                ".o_field_widget[name=change_line_ids] .o_data_row:contains(Bruno Inventado Gómez) .o_field_widget[name=excluded] input",
            run: "click",
        },
        {
            content: "Guardar",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Guardado",
            trigger: ".o_form_saved",
        },
        button("action_generate", "Generar archivo"),
        {
            content: "El archivo está hecho",
            trigger:
                ".o_field_widget[name=file_name]:contains(NV_199000013_042026.txt)",
        },
    ],
});
