/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journeys of specs/l10n_do_payroll.md, in Spanish. The Python side
 * (tests/test_tours.py) prepares the data and checks what the journeys saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const CONFIGURATION =
    ".o_menu_sections [data-menu-xmlid='payroll.payroll_menu_configuration']";

function openConfiguration(menu, content) {
    return [
        {
            content: "Abrir Configuración",
            trigger: CONFIGURATION,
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
            run: `edit ${value} && press Escape`,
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

/* Acceptance test 43 (R3, R14, R20): the payroll manager sets the company up,
 * answers D1 and adds a version of DO_SMN, every step in Spanish. */
registry.category("web_tour.tours").add("l10n_do_payroll_setup_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        ...openConfiguration(
            "l10n_do_payroll.menu_setup",
            "Abrir Ajustes de nómina dominicana"
        ),
        {
            content: "La página está en español",
            trigger: ".o_form_view label:contains(Tamaño de la empresa (CNS))",
        },
        {
            content: "Muestra lo que falta",
            trigger: ".o_form_view .alert-warning:contains(Todavía vacío)",
        },
        ...editDate(
            ".o_form_view .o_field_widget[name=date_from]",
            "01/01/2026",
            "Fecha desde la que aplica"
        ),
        ...choose(".o_field_widget[name=size]", "Mediana", "Tamaño mediana"),
        {
            content: "Tasa SRL",
            trigger: ".o_field_widget[name=srl_rate] input",
            run: "edit 1.10",
        },
        {
            content: "Guardar",
            trigger: ".o_form_view button[name=action_apply]",
            run: "click",
        },
        {
            content: "Guardado",
            trigger: ".o_notification:contains(Ajustes de nómina guardados)",
        },
        {
            content: "Ir a las decisiones legales",
            trigger: ".o_form_view button[name=action_decisions]",
            run: "click",
        },
        {
            content: "Responder D1",
            trigger: ".o_list_view .o_data_row:contains(D1) button[name=action_answer]",
            run: "click",
        },
        {
            content: "Ninguna opción está elegida",
            trigger: ".modal .o_field_widget[name=option_id]:not(:has(input:checked))",
        },
        {
            content: "Elegir «horas»",
            trigger:
                ".modal .o_field_widget[name=option_id] .o_radio_item:contains(Por horas) input",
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
            content: "D1 tiene una respuesta",
            trigger: "body:not(:has(.modal))",
        },
        ...openConfiguration("l10n_do_payroll.menu_figures", "Abrir Cifras legales"),
        {
            content: "Abrir el salario mínimo nacional",
            trigger:
                ".o_list_view .o_data_row td:contains(Salario mínimo nacional (TSS))",
            run: "click",
        },
        {
            content: "Agregar una versión",
            trigger: ".o_field_widget[name=version_ids] .o_field_x2many_list_row_add a",
            run: "click",
        },
        ...editDate(".modal .o_field_widget[name=date_from]", "01/02/2027", "Inicio"),
        ...choose(
            ".modal .o_field_widget[name=l10n_do_state]",
            "Provisional",
            "Estado provisional"
        ),
        {
            content: "Valor",
            trigger: ".modal .o_field_widget[name=value] input",
            run: "edit 25000",
        },
        {
            content: "Fuente",
            trigger: ".modal .o_field_widget[name=l10n_do_source] input",
            run: "edit Aviso de prueba",
        },
        {
            content: "Guardar la versión",
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "La versión está en la lista",
            trigger: ".o_field_widget[name=version_ids] td:contains(Aviso de prueba)",
        },
        ...stepUtils.saveForm(),
    ],
});

/* R33, R40, R74 (I3 and I4): a payroll officer adds Darío's dependant on his
 * employee form, then computes his March 2026 payslip and reads its lines and
 * checks. */
registry.category("web_tour.tours").add("l10n_do_payroll_payslip_tour", {
    steps: () => [
        {
            content: "La pestaña de nómina dominicana",
            trigger: ".o_notebook .nav-link:contains(Nómina dominicana)",
            run: "click",
        },
        {
            content: "Cotiza a la Seguridad Social",
            trigger: ".o_form_view label:contains(Cotiza a la Seguridad Social)",
        },
        {
            content: "Agregar un dependiente",
            trigger:
                ".o_field_widget[name=l10n_do_dependant_ids] .o_field_x2many_list_row_add a",
            run: "click",
        },
        {
            content: "Nombre",
            trigger:
                ".o_field_widget[name=l10n_do_dependant_ids] .o_data_row td[name=name] input",
            run: "edit Madre de Darío",
        },
        ...choose(
            ".o_field_widget[name=l10n_do_dependant_ids] .o_data_row td[name=relationship]",
            "Padre o madre",
            "Parentesco"
        ),
        ...editDate(
            ".o_field_widget[name=l10n_do_dependant_ids] .o_data_row td[name=date_start]",
            "01/12/2025",
            "Desde"
        ),
        ...stepUtils.saveForm(),
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        {
            content: "Abrir las nóminas",
            trigger: ".o_menu_sections [data-menu-xmlid='payroll.hr_payslip_menu']",
            run: "click",
        },
        {
            content: "Crear una nómina",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Abrir el inicio del período",
            trigger: ".o_field_widget[name=date_from] button[data-field=date_from]",
            run: "click",
        },
        {
            content: "Inicio del período",
            trigger: ".o_field_widget[name=date_from] input[data-field=date_from]",
            run: "edit 01/03/2026",
        },
        {
            content: "Abrir el fin del período",
            trigger: ".o_field_widget[name=date_from] button[data-field=date_to]",
            run: "click",
        },
        {
            content: "Fin del período",
            trigger: ".o_field_widget[name=date_from] input[data-field=date_to]",
            run: "edit 31/03/2026",
        },
        {
            content: "Empleado",
            trigger: ".o_field_widget[name=employee_id] input",
            run: "edit Darío Muestra",
        },
        {
            content: "Elegir a Darío",
            trigger: ".o-autocomplete--dropdown-item a:contains(Darío Muestra Peña)",
            run: "click",
        },
        {
            content: "La estructura mensual",
            trigger:
                ".o_field_widget[name=struct_id]:contains(Nómina mensual RD), " +
                ".o_field_widget[name=struct_id] input:value(Nómina mensual RD)",
        },
        ...stepUtils.saveForm(),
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
            content: "Las líneas",
            trigger: ".o_notebook .nav-link[name=computation]",
            run: "click",
        },
        {
            content: "El neto a pagar",
            trigger: ".o_notebook .tab-pane.active td:contains(Neto a pagar)",
        },
        {
            content: "Los dependientes adicionales",
            trigger:
                ".o_notebook .tab-pane.active td:contains(Dependientes adicionales)",
        },
        {
            content: "Las comprobaciones",
            trigger: ".o_notebook .nav-link[name=l10n_do_checks]",
            run: "click",
        },
        {
            content: "La pestaña de comprobaciones está abierta",
            trigger: ".o_field_widget[name=l10n_do_check_ids]",
        },
    ],
});

/* R71: the version of an employee paid below the minimum shows a warning on
 * the employee's payroll page. */
registry.category("web_tour.tours").add("l10n_do_payroll_minimum_tour", {
    steps: () => [
        {
            content: "La pestaña de nómina",
            trigger: ".o_notebook .nav-link[name=payroll_information]",
            run: "click",
        },
        {
            content: "El aviso del salario mínimo",
            trigger:
                ".o_notebook .alert-warning:contains(es inferior al mínimo de 27,489.60)",
        },
    ],
});

/* R75 (journey of acceptance test 44): the payroll user sees the payslips of
 * the run with errors, confirms the run, and is shown those left. */
registry.category("web_tour.tours").add("l10n_do_payroll_run_tour", {
    steps: () => [
        {
            content: "El lote avisa de las comprobaciones",
            trigger: ".o_form_view .alert-warning:contains(nóminas con errores)",
        },
        {
            content: "Una nómina con errores",
            trigger:
                ".o_form_view .alert-warning .o_field_widget[name=l10n_do_error_count]:contains(1)",
        },
        {
            content: "Confirmar las nóminas del lote",
            trigger: ".o_form_view button[name=action_l10n_do_confirm]",
            run: "click",
        },
        {
            content: "La lista de las nóminas no confirmadas",
            trigger: ".o_breadcrumb:contains(Nóminas no confirmadas por errores)",
        },
        {
            content: "Solo la de Carla",
            trigger: ".o_list_view .o_data_row:contains(Carla Ejemplo Díaz)",
        },
        {
            content: "Abrir la nómina de Carla",
            trigger: ".o_list_view .o_data_row td:contains(Carla Ejemplo Díaz)",
            run: "click",
        },
        {
            content: "Las comprobaciones",
            trigger: ".o_notebook .nav-link[name=l10n_do_checks]",
            run: "click",
        },
        {
            content: "El neto negativo",
            trigger: ".o_field_widget[name=l10n_do_check_ids] td:contains(D-C7)",
        },
    ],
});

/* R79 (journey of acceptance test 44): the payroll manager reverses a
 * confirmed payslip with a reason and creates the corrected payslip. */
registry.category("web_tour.tours").add("l10n_do_payroll_reverse_tour", {
    steps: () => [
        {
            content: "Reversar",
            trigger:
                ".o_form_view .o_form_statusbar button[name=action_l10n_do_reverse]",
            run: "click",
        },
        {
            content: "El motivo",
            trigger: ".modal .o_field_widget[name=reason] textarea",
            run: "edit Salario incorrecto",
        },
        {
            content: "Confirmar el reverso",
            trigger: ".modal button[name=action_reverse]",
            run: "click",
        },
        {
            content: "La nómina queda reversada",
            trigger: ".o_form_view .ribbon:contains(Reversada)",
        },
        {
            content: "Crear la nómina corregida",
            trigger:
                ".o_form_view .o_form_statusbar button[name=action_l10n_do_create_correction]",
            run: "click",
        },
        {
            content: "La nómina corregida enlaza la reversada",
            trigger: ".o_form_view .o_field_widget[name=l10n_do_corrects_id] a",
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
    ],
});

/* R56, R57 (I7): the payroll officer creates Ana's second fortnight of March
 * 2026; the fortnightly structure comes from her version, and the payslip pays
 * the rest of the month. */
registry.category("web_tour.tours").add("l10n_do_payroll_fortnight_tour", {
    steps: () => [
        {
            content: "Crear una nómina",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Abrir el inicio del período",
            trigger: ".o_field_widget[name=date_from] button[data-field=date_from]",
            run: "click",
        },
        {
            content: "Inicio de la segunda quincena",
            trigger: ".o_field_widget[name=date_from] input[data-field=date_from]",
            run: "edit 16/03/2026",
        },
        {
            content: "Abrir el fin del período",
            trigger: ".o_field_widget[name=date_from] button[data-field=date_to]",
            run: "click",
        },
        {
            content: "Fin de la segunda quincena",
            trigger: ".o_field_widget[name=date_from] input[data-field=date_to]",
            run: "edit 31/03/2026",
        },
        {
            content: "Empleada",
            trigger: ".o_field_widget[name=employee_id] input",
            run: "edit Ana Ficticia",
        },
        {
            content: "Elegir a Ana",
            trigger: ".o-autocomplete--dropdown-item a:contains(Ana Ficticia Pérez)",
            run: "click",
        },
        {
            content: "La estructura quincenal",
            trigger:
                ".o_field_widget[name=struct_id]:contains(Nómina quincenal RD), " +
                ".o_field_widget[name=struct_id] input:value(Nómina quincenal RD)",
        },
        ...stepUtils.saveForm(),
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
            content: "Las líneas",
            trigger: ".o_notebook .nav-link[name=computation]",
            run: "click",
        },
        {
            content: "El neto a pagar",
            trigger: ".o_notebook .tab-pane.active td:contains(Neto a pagar)",
        },
    ],
});
