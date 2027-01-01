/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journey of specs/l10n_do_payroll_filings.md, acceptance test 49, in
 * Spanish. The Python side (tests/test_tours.py) prepares the people and the
 * decisions and checks what the journey saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const FILINGS = ".o_menu_sections [data-menu-xmlid='l10n_do_payroll_tss.menu_filings']";
const PROFIT_SHARING =
    ".dropdown-item[data-menu-xmlid='l10n_do_payroll_profit_sharing.menu_profit_sharing']";

function type(field, value, content) {
    return {
        content,
        trigger: `.o_form_view .o_field_widget[name=${field}] input`,
        run: `edit ${value}`,
    };
}

/* Odoo 19 shows a date with a value as a button; a click opens its input. */
function typeDate(field, value, content) {
    return [
        {
            content: `${content}: abrir`,
            trigger: `.o_form_view .o_field_widget[name=${field}] button`,
            run: "click",
        },
        {...type(field, value, content), run: `edit ${value} && press Enter`},
    ];
}

function button(name, label) {
    return {
        content: `Pulsar «${label}»`,
        trigger: `.o_form_view .o_form_statusbar button[name=${name}]:contains(${label})`,
        run: "click",
    };
}

function state(label) {
    return {
        content: `Estado: ${label}`,
        trigger: `.o_statusbar_status .o_arrow_button_current:contains(${label})`,
    };
}

/* Acceptance test 49 (R63-R66): the payroll manager creates the 2026 run,
 * types the profit and its source, computes, confirms and creates the
 * payments. */
registry.category("web_tour.tours").add("l10n_do_payroll_profit_sharing_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        {content: "Abrir Presentaciones", trigger: FILINGS, run: "click"},
        {
            content: "Abrir Participación en los beneficios",
            trigger: PROFIT_SHARING,
            run: "click",
        },
        {
            content: "La lista está en español",
            trigger: ".o_breadcrumb:contains(Participación en los beneficios)",
        },
        {content: "Nuevo cálculo", trigger: ".o_list_button_add", run: "click"},
        ...typeDate("date_from", "01/01/2026", "Inicio del ejercicio: 1/1/2026"),
        ...typeDate("date_to", "31/12/2026", "Fin del ejercicio: 31/12/2026"),
        ...typeDate("payment_date", "15/04/2027", "Fecha de pago: 15/4/2027"),
        type("profit", "5000000", "Beneficio neto: 5,000,000.00"),
        type("profit_source", "IR-2 2026", "Fuente: IR-2 2026"),
        button("action_compute", "Calcular"),
        state("Calculado"),
        {
            content: "Ana y Gabriela participan",
            trigger:
                ".o_field_widget[name=line_ids] .o_data_row:nth-child(2):contains(Gabriela Prueba Soto)",
        },
        {
            content: "Monto a repartir: 500,000.00",
            trigger: ".o_field_widget[name=amount_to_share]:contains(500,000.00)",
        },
        button("action_confirm", "Confirmar"),
        state("Confirmado"),
        button("action_create_payments", "Crear pagos"),
        {
            content: "Las nóminas del pago",
            trigger: ".o_notebook .nav-link:contains(Nóminas)",
            run: "click",
        },
        {
            content: "Dos nóminas en borrador: las de Gabriela y Ana",
            trigger:
                ".o_field_widget[name=payslip_ids] .o_data_row:nth-child(2):contains(Ana Ficticia Pérez)",
        },
    ],
});
