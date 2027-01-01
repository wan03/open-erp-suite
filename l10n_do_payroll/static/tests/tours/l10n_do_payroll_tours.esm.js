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

/* Odoo 19 shows a date with a value as a button; focusing it shows the input.
 * Enter hands the typed date over while the input is still there; Escape only
 * closes the calendar. */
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

/* Acceptance test 44 (R75, R92): the payroll officer creates the run of March
 * 2026 with Ana and Carla, types Carla's advance of test 32, sees the payslip
 * with errors and confirms the run; Carla's payslip is listed as not
 * confirmed, with D-C7. */
registry.category("web_tour.tours").add("l10n_do_payroll_officer_run_tour", {
    steps: () => [
        {
            content: "Crear un lote",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Nombre del lote",
            trigger: ".o_form_view .o_field_widget[name=name] input",
            run: "edit Nómina marzo 2026",
        },
        {
            content: "Abrir el inicio del período",
            trigger: ".o_field_widget[name=date_start] button[data-field=date_start]",
            run: "click",
        },
        {
            content: "Inicio del período",
            trigger: ".o_field_widget[name=date_start] input[data-field=date_start]",
            run: "edit 01/03/2026",
        },
        {
            content: "Abrir el fin del período",
            trigger: ".o_field_widget[name=date_start] button[data-field=date_end]",
            run: "click",
        },
        {
            content: "Fin del período",
            trigger: ".o_field_widget[name=date_start] input[data-field=date_end]",
            run: "edit 31/03/2026",
        },
        ...stepUtils.saveForm(),
        {
            content: "Generar las nóminas",
            trigger:
                ".o_statusbar_buttons button:contains(Generar nóminas), " +
                ".o_statusbar_buttons button:contains(Generate Payslips)",
            run: "click",
        },
        {
            content: "Agregar empleados",
            trigger:
                ".modal .o_field_widget[name=employee_ids] .o_field_x2many_list_row_add a",
            run: "click",
        },
        {
            content: "Elegir a Ana",
            trigger:
                ".modal .o_data_row:contains(Ana Ficticia Pérez) .o_list_record_selector input",
            run: "click",
        },
        {
            content: "Elegir a Carla",
            trigger:
                ".modal .o_data_row:contains(Carla Ejemplo Díaz) .o_list_record_selector input",
            run: "click",
        },
        {
            content: "Seleccionar",
            trigger: ".modal .o_select_button",
            run: "click",
        },
        {
            content: "Las dos empleadas están elegidas",
            trigger:
                ".modal .o_field_widget[name=employee_ids] .o_data_row:contains(Carla Ejemplo Díaz)",
        },
        {
            content: "Generar",
            trigger: ".modal button[name=compute_sheet]",
            run: "click",
        },
        {
            content: "Las nóminas del lote",
            trigger:
                ".o_form_view .o_field_widget[name=slip_ids] .o_data_row:contains(Carla Ejemplo Díaz)",
        },
        {
            content: "Abrir las nóminas",
            trigger: ".o_menu_sections [data-menu-xmlid='payroll.hr_payslip_menu']",
            run: "click",
        },
        {
            content: "Abrir la nómina de Carla",
            trigger:
                ".o_view_controller.o_list_view .o_data_row td:contains(Carla Ejemplo Díaz)",
            run: "click",
        },
        {
            content: "Volver a borrador para escribir el anticipo",
            trigger: ".o_form_view button[name=action_payslip_draft]",
            run: "click",
        },
        {
            content: "En borrador",
            trigger: ".o_statusbar_status .o_arrow_button_current[data-value=draft]",
        },
        {
            content: "Traer las entradas de la estructura",
            trigger: ".o_form_view button[name=onchange_employee]",
            run: "click",
        },
        {
            content: "La pestaña de entradas",
            trigger: ".o_notebook .nav-link[name=input]",
            run: "click",
        },
        {
            content: "El anticipo de salario",
            trigger:
                ".o_field_widget[name=input_line_ids] .o_data_row:contains(DO_ANT) td[name=amount]",
            run: "click",
        },
        {
            content: "Monto del anticipo",
            trigger:
                ".o_field_widget[name=input_line_ids] .o_data_row td[name=amount] input",
            run: "edit 30000",
        },
        ...stepUtils.saveForm(),
        {
            content: "Calcular",
            trigger: ".o_form_view button[name=compute_sheet]",
            run: "click",
        },
        {
            content: "Calculada",
            trigger: ".o_statusbar_status .o_arrow_button_current[data-value=verify]",
        },
        {
            content: "Abrir los lotes",
            trigger: ".o_menu_sections [data-menu-xmlid='payroll.hr_payslip_run_menu']",
            run: "click",
        },
        {
            content: "Abrir el lote",
            trigger: ".o_list_view .o_data_row td:contains(Nómina marzo 2026)",
            run: "click",
        },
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
            trigger:
                ".o_list_view:not(:has(.o_data_row:contains(Ana Ficticia))) .o_data_row:contains(Carla Ejemplo Díaz)",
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

/* R94 (I9): the payroll officer emails Ana's pay stub from her payslip. */
registry.category("web_tour.tours").add("l10n_do_payroll_document_tour", {
    steps: () => [
        {
            content: "Enviar el volante",
            trigger:
                ".o_form_view .o_statusbar_buttons button[name=action_l10n_do_send]",
            run: "click",
        },
        {
            content: "El volante va adjunto",
            trigger: ".modal .o_field_widget[name=attachment_ids]:contains(Volante)",
        },
        {
            content: "Enviar",
            trigger: ".modal button[name=action_send_mail]",
            run: "click",
        },
        {
            content: "Enviado",
            trigger: "body:not(:has(.modal))",
        },
    ],
});

/* R84 (I8): the payroll manager gives the department its payroll analytic
 * account. */
registry.category("web_tour.tours").add("l10n_do_payroll_department_tour", {
    steps: () => [
        {
            content: "La cuenta analítica de nómina",
            trigger: ".o_form_view label:contains(Cuenta analítica de nómina)",
        },
        {
            content: "Elegir la cuenta",
            trigger: ".o_field_widget[name=l10n_do_analytic_account_id] input",
            run: "edit Ventas",
        },
        {
            content: "La cuenta Ventas",
            trigger: ".o-autocomplete--dropdown-item a:contains(Ventas)",
            run: "click",
        },
        ...stepUtils.saveForm(),
    ],
});

/* R2 of specs/l10n_do_payroll_statutory_pay.md: the payroll manager records
 * the ordinary salary of a month earned before the suite was used, in
 * Spanish. */
registry.category("web_tour.tours").add("l10n_do_payroll_salary_history_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        ...openConfiguration(
            "l10n_do_payroll.menu_salary_history",
            "Abrir Historial de salario ordinario"
        ),
        {
            content: "La lista del historial está abierta, en español",
            trigger: ".o_breadcrumb .active:contains(Historial de salario ordinario)",
        },
        {
            content: "Nuevo registro",
            trigger: ".o_control_panel .o_list_button_add",
            run: "click",
        },
        {
            content: "El formulario está en español",
            trigger: ".o_form_view label:contains(Salario ordinario)",
        },
        {
            content: "Empleado",
            trigger: ".o_field_widget[name=employee_id] input",
            run: "edit Bruno Inventado",
        },
        {
            content: "Elegir a Bruno",
            trigger: ".o-autocomplete--dropdown-item a:contains(Bruno Inventado Gómez)",
            run: "click",
        },
        ...editDate(".o_form_view .o_field_widget[name=month]", "17/12/2025", "Mes"),
        {
            content: "Salario ordinario del mes",
            trigger: ".o_field_widget[name=amount] input",
            run: "edit 300000",
        },
        {
            content: "Fuente",
            trigger: ".o_field_widget[name=note] textarea",
            run: "edit Registro del sistema anterior",
        },
        ...stepUtils.saveForm(),
        {
            content: "Guardado como el mes de diciembre de 2025",
            trigger: ".o_breadcrumb .active:contains(Bruno Inventado Gómez 12/2025)",
        },
    ],
});

/* R8 of specs/l10n_do_payroll_statutory_pay.md: the payroll officer gives an
 * off-cycle payslip its pay date and computes it; the payslip shares the
 * withholding of the month of its pay date. */
registry.category("web_tour.tours").add("l10n_do_payroll_offcycle_tour", {
    steps: () => [
        {
            content: "Una nómina complementaria",
            trigger:
                ".o_field_widget[name=l10n_do_payslip_kind]:contains(Complemento), " +
                ".o_field_widget[name=l10n_do_payslip_kind] input:value(Complemento)",
        },
        {
            content: "Los campos están en español",
            trigger: ".o_form_view label:contains(Salario adelantado desde)",
        },
        ...editDate(
            ".o_form_view .o_field_widget[name=l10n_do_pay_date]",
            "10/03/2026",
            "Fecha de pago"
        ),
        {
            content: "El mes de retención es el de la fecha de pago",
            trigger:
                ".o_form_view .o_field_widget[name=l10n_do_month]:contains(mar de 2026)",
        },
        ...stepUtils.saveForm(),
        {
            content: "Calcular",
            trigger: ".o_form_view button[name=compute_sheet]",
            run: "click",
        },
        {
            content: "Calculada",
            trigger: ".o_statusbar_status .o_arrow_button_current[data-value=verify]",
        },
    ],
});

/* Issue #346: the payroll manager confirms a run larger than one request
 * takes; it is queued and the run shows the progress. */
registry.category("web_tour.tours").add("l10n_do_payroll_background_run_tour", {
    steps: () => [
        {
            content: "Confirmar las nóminas del lote",
            trigger: ".o_form_view button[name=action_l10n_do_confirm]",
            run: "click",
        },
        {
            content: "Se confirmarán en segundo plano",
            trigger:
                ".o_notification:contains(Las 2 nóminas se confirmarán en segundo plano)",
        },
        {
            content: "El lote muestra el avance",
            trigger:
                ".o_form_view .o_l10n_do_confirm_progress:contains(0 de 2 nóminas procesadas)",
        },
        {
            content: "El botón de confirmar ya no está",
            trigger:
                ".o_form_view .o_form_statusbar:not(:has(button[name=action_l10n_do_confirm]))",
        },
    ],
});

/* Issue #346: after the background confirmation, the run names the payslips
 * it left unconfirmed and lists them. */
registry.category("web_tour.tours").add("l10n_do_payroll_background_report_tour", {
    steps: () => [
        {
            content: "El lote nombra las nóminas sin confirmar",
            trigger:
                ".o_form_view .o_l10n_do_unconfirmed:contains(La confirmación en segundo plano dejó sin confirmar estas nóminas)",
        },
        {
            content: "La de Carla, con el motivo",
            trigger:
                ".o_form_view .o_l10n_do_unconfirmed .o_field_widget[name=l10n_do_confirm_report]:contains(Carla Ejemplo Díaz):contains(D-C7)",
        },
        {
            content: "Verlas",
            trigger:
                ".o_form_view .o_l10n_do_unconfirmed button[name=action_l10n_do_unconfirmed]",
            run: "click",
        },
        {
            content: "La lista de las nóminas no confirmadas",
            trigger: ".o_breadcrumb:contains(Nóminas no confirmadas)",
        },
        {
            content: "Solo la de Carla",
            trigger: ".o_list_view .o_data_row:contains(Carla Ejemplo Díaz)",
        },
    ],
});
