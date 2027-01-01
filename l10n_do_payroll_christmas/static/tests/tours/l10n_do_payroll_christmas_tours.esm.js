/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journeys of section B of specs/l10n_do_payroll_statutory_pay.md, in
 * Spanish. The Python side (tests/test_tours.py) prepares the data and checks
 * what the journeys saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

function openMenu(section, menu, content) {
    return [
        {
            content: `${content}: abrir el menú`,
            trigger: `.o_menu_sections [data-menu-xmlid='${section}']`,
            run: "click",
        },
        {
            content,
            trigger: `.dropdown-item[data-menu-xmlid='${menu}']`,
            run: "click",
        },
    ];
}

/* Odoo 19 shows a date with a value as a button; focusing it shows the input. */
function editDate(field, value, content) {
    return [
        {
            content: `${content}: abrir`,
            trigger: `${field} button, ${field} input`,
            run: "click",
        },
        {
            content,
            trigger: `${field} input`,
            run: `edit ${value} && press Enter`,
        },
    ];
}

/* Test F1, first part (R23, R91): the payroll manager answers D11 with the
 * company's minimum wage, then finds the company default of R24 on the payroll
 * settings. */
registry.category("web_tour.tours").add("l10n_do_payroll_christmas_d11_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        ...openMenu(
            "payroll.payroll_menu_configuration",
            "l10n_do_payroll.menu_decisions",
            "Abrir Decisiones legales"
        ),
        {
            content: "La pregunta de D11 está en español",
            trigger:
                ".o_list_view .o_data_row:contains(D11):contains(Qué salario mínimo limita el salario de Navidad)",
        },
        {
            content: "Responder D11",
            trigger: ".o_list_view .o_data_row:contains(D11) button[name=action_answer]",
            run: "click",
        },
        {
            content: "Ninguna opción está elegida",
            trigger: ".modal .o_field_widget[name=option_id]:not(:has(input:checked))",
        },
        {
            content: "Elegir el salario mínimo de la empresa",
            trigger:
                ".modal .o_field_widget[name=option_id] .o_radio_item:contains(tamaño o del sector de la empresa) input",
            run: "click",
        },
        ...editDate(".modal .o_field_widget[name=date_from]", "01/01/2026", "Desde"),
        {
            content: "Asesora",
            trigger: ".modal .o_field_widget[name=adviser_name] input",
            run: "edit Contadora de prueba",
        },
        {
            content: "Guardar la respuesta",
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "D11 tiene una respuesta",
            trigger: "body:not(:has(.modal))",
        },
        ...openMenu(
            "payroll.payroll_menu_configuration",
            "l10n_do_payroll.menu_setup",
            "Abrir Ajustes de nómina dominicana"
        ),
        {
            content: "La opción de la empresa para la Navidad",
            trigger:
                ".o_form_view label:contains(Salario de Navidad: pagar la doceava parte sin tope)",
        },
    ],
});

/* Test F1, second part (R26, R91): the payroll officer creates "Navidad 2026"
 * for 18/12/2026, adds the employees, reads Ana's and Gerardo's amounts and
 * confirms the run. */
registry.category("web_tour.tours").add("l10n_do_payroll_christmas_run_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        ...openMenu(
            "l10n_do_payroll_christmas.menu_christmas",
            "l10n_do_payroll_christmas.menu_christmas_runs",
            "Abrir Nómina de Navidad"
        ),
        {
            content: "La lista de nóminas de Navidad está abierta",
            trigger: ".o_control_panel .o_breadcrumb:contains(Nómina de Navidad)",
        },
        {
            content: "Nueva nómina de Navidad",
            trigger: ".o_control_panel .o_list_button_add",
            run: "click",
        },
        {
            content: "Nombre",
            trigger: ".o_field_widget[name=name] input",
            run: "edit Navidad 2026",
        },
        {
            content: "Año",
            trigger: ".o_field_widget[name=l10n_do_christmas_year] input",
            run: "edit 2026",
        },
        ...editDate(
            ".o_field_widget[name=l10n_do_pay_date]",
            "18/12/2026",
            "Fecha de pago"
        ),
        {
            content: "La opción de pagar sin tope está en español",
            trigger: ".o_form_view label:contains(Pagar la doceava parte sin tope)",
        },
        ...stepUtils.saveForm(),
        {
            content: "Agregar empleados",
            trigger: ".o_form_view button[name=action_l10n_do_christmas_add]",
            run: "click",
        },
        {
            content: "Ana, 60,000.00",
            trigger:
                ".o_field_widget[name=slip_ids] .o_data_row:contains(Ana Ficticia Pérez):contains(60,000.00)",
        },
        {
            content: "Gerardo, 137,448.00",
            trigger:
                ".o_field_widget[name=slip_ids] .o_data_row:contains(Gerardo Gerente Mota):contains(137,448.00)",
        },
        {
            content: "Confirmar las nóminas",
            trigger: ".o_form_view button[name=action_l10n_do_confirm]",
            run: "click",
        },
        {
            content: "Confirmadas",
            trigger: ".o_notification:contains(2 nóminas confirmadas)",
        },
    ],
});

/* R30: the payroll officer reads Ana's difference after December and creates
 * the complement. */
registry.category("web_tour.tours").add(
    "l10n_do_payroll_christmas_differences_tour",
    {
        steps: () => [
            ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
            ...openMenu(
                "l10n_do_payroll_christmas.menu_christmas",
                "l10n_do_payroll_christmas.menu_christmas_differences",
                "Abrir Diferencias"
            ),
            {
                content: "La diferencia de Ana, con la advertencia",
                trigger:
                    ".o_list_view .o_data_row:contains(Ana Ficticia Pérez):contains(500.00):contains(con la nómina de diciembre resulta 60,500.00)",
            },
            {
                content: "Crear complemento",
                trigger:
                    ".o_list_view .o_data_row:contains(Ana Ficticia Pérez) button[name=action_create_complement]:contains(Crear complemento)",
                run: "click",
            },
            {
                content: "La pestaña del salario de Navidad",
                trigger: ".o_notebook .nav-link:contains(Salario de Navidad)",
                run: "click",
            },
            {
                content: "Es un complemento de 500.00",
                trigger:
                    ".o_form_view .o_field_widget[name=l10n_do_christmas_amount]:contains(500.00)",
            },
        ],
    }
);
