/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journeys of the payroll reports (specs/l10n_do_payroll_filings.md,
 * section C), in Spanish. The Python side (tests/test_tours.py) prepares the
 * payslips and checks what the journeys saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const REPORTS = ".o_menu_sections [data-menu-xmlid='l10n_do_payroll.menu_reports']";

function openReport(xmlid, title) {
    return [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        {content: "Abrir Informes", trigger: REPORTS, run: "click"},
        {
            content: `Abrir ${title}`,
            trigger: `.dropdown-item[data-menu-xmlid='l10n_do_payroll_reports.${xmlid}']`,
            run: "click",
        },
        {
            content: `En ${title}`,
            trigger: `.o_breadcrumb:contains(${title})`,
        },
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

function year(name, value) {
    return {
        content: `Año ${value}`,
        trigger: `.o_field_widget[name=${name}] input`,
        run: `edit ${value}`,
    };
}

function show() {
    return {
        content: "Pulsar «Mostrar»",
        trigger: ".o_form_statusbar button[name=action_show]:contains(Mostrar)",
        run: "click",
    };
}

function shows(text, content) {
    return {content, trigger: `.o_field_widget[name=html] table:contains(${text})`};
}

/* R73-R76 (step F9): register, year to date, employer cost and headcount of
 * March 2026, as a payroll officer who sees the department Ventas. */
registry.category("web_tour.tours").add("l10n_do_payroll_reports_tour", {
    steps: () => [
        ...openReport("menu_register", "Registro de nómina"),
        ...choose(".o_field_widget[name=month]", "Marzo", "Mes: marzo"),
        year("year", 2026),
        show(),
        shows("Ana Ficticia Pérez", "Ana está en el registro"),
        {
            content: "Bruno, de Administración, no está",
            trigger: ".o_field_widget[name=html] table:not(:contains(Bruno))",
        },
        shows("Total (2 nóminas)", "Total de lo que ve la oficial"),
        {
            content: "Descargar XLSX visible",
            trigger:
                ".o_form_statusbar button[name=action_xlsx]:contains(Descargar XLSX)",
        },
        ...openReport("menu_ytd", "Acumulado anual por empleado"),
        ...choose(".o_field_widget[name=month]", "Marzo", "Hasta marzo"),
        year("year", 2026),
        show(),
        shows("Acumulado del año", "Acumulado de Ana"),
        ...openReport("menu_cost", "Costo patronal por departamento"),
        ...choose(".o_field_widget[name=month_from]", "Marzo", "Desde marzo"),
        year("year_from", 2026),
        ...choose(".o_field_widget[name=month]", "Marzo", "Hasta marzo"),
        year("year", 2026),
        show(),
        shows("Ventas", "Costo de Ventas"),
        ...openReport("menu_headcount", "Plantilla de personal"),
        {
            content: "Abrir la fecha",
            trigger: ".o_field_widget[name=date] button",
            run: "click",
        },
        {
            content: "Fecha 31/03/2026",
            trigger: ".o_field_widget[name=date] input",
            run: "edit 31/03/2026",
        },
        show(),
        {
            content: "La plantilla es la del 31/03/2026",
            trigger: ".o_field_widget[name=html] h3:contains(31/03/2026)",
        },
        shows("Ventas", "Plantilla de Ventas"),
    ],
});

const FRANK =
    ".o_field_widget[name=ir3_line_ids] .o_data_row:contains(Frank Extranjero Lima)";

/* Test 50 (R77, R78): the accountant with payroll officer rights opens the ISR
 * check of March 2026 and types the IR-4 amount of Frank. */
registry.category("web_tour.tours").add("l10n_do_payroll_reports_ir3_tour", {
    steps: () => [
        ...openReport("menu_ir3", "Verificación del ISR (IR-3)"),
        ...choose(".o_field_widget[name=month]", "Marzo", "Mes: marzo"),
        year("year", 2026),
        show(),
        {
            content: "Frank aún no tiene IR-4",
            trigger: `${FRANK} td[name=status]:contains(Sin IR-4)`,
        },
        {
            content: "El total del ISR retenido del mes",
            trigger: ".o_field_widget[name=isr_withheld_total]:contains(4,195.85)",
        },
        {
            content: "Abrir el ISR según IR-4 de Frank",
            trigger: `${FRANK} td[name=ir4_amount]`,
            run: "click",
        },
        {
            content: "Escribir el ISR según IR-4 (DGII)",
            trigger: `${FRANK} td[name=ir4_amount] input`,
            run: "edit 4195.85",
        },
        {
            content: "Salir de la fila",
            trigger: ".o_form_sheet .oe_title h1",
            run: "click",
        },
        {
            content: "Frank cuadra",
            trigger: `${FRANK} td[name=status]:contains(Cuadra)`,
        },
        {
            content: "Guardar",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Guardado",
            trigger:
                ".o_form_status_indicator:not(:has(.o_form_status_indicator_buttons:not(.invisible)))",
        },
        show(),
        {
            content: "Guardado: sigue cuadrando al volver a mostrar",
            trigger: `${FRANK} td[name=status]:contains(Cuadra)`,
        },
        {
            content: "Nada sin guardar",
            trigger:
                ".o_form_status_indicator:not(:has(.o_form_status_indicator_buttons:not(.invisible)))",
        },
    ],
});
