/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journeys of specs/l10n_do_payroll_statutory_pay.md, steps T1 and T2, in
 * Spanish. The Python side (tests/test_tours.py) prepares the data and checks
 * what the journeys saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const REASON = ".o_form_view .o_field_widget[name=reason]";

/* Odoo 19 shows a date with a value as a button; focusing it shows the input.
 * Enter hands the typed date over while the input is still there. */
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

function openTerminations() {
    return [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        {
            content: "Abrir Terminaciones",
            trigger:
                ".o_menu_sections [data-menu-xmlid='l10n_do_payroll_termination.menu_terminations']:contains(Terminaciones)",
            run: "click",
        },
        {
            content: "La lista de terminaciones",
            trigger: ".o_control_panel .o_breadcrumb:contains(Terminaciones)",
        },
        {
            content: "Crear una terminación",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
    ];
}

function newRecord(employee, communicated, end) {
    return [
        {
            content: "Empleado",
            trigger: ".o_form_view .o_field_widget[name=employee_id] input",
            run: `edit ${employee}`,
        },
        {
            content: `Elegir a ${employee}`,
            trigger: `.o-autocomplete--dropdown-item a:contains(${employee})`,
            run: "click",
        },
        ...editDate(
            ".o_form_view .o_field_widget[name=date_communicated]",
            communicated,
            "Fecha de comunicación"
        ),
        ...editDate(
            ".o_form_view .o_field_widget[name=date_end]",
            end,
            "Fecha de terminación"
        ),
    ];
}

function chooseRadio(field, label, content) {
    return [
        {
            content,
            trigger: `${field} .o_radio_item:contains(${label}) input`,
            run: "click",
        },
        {
            content: `${content}: elegido`,
            trigger: `${field} .o_radio_item:contains(${label}) input:checked`,
        },
    ];
}

/* Acceptance test F3, the part of step T1 (R70, R71): the payroll officer
 * opens Nómina › Terminaciones, creates Ana's record, reads the table of what
 * each reason pays, chooses "Desahucio ejercido por el empleador",
 * confirms, and opens the draft settlement with net 507,530.72 (step T2). */
registry.category("web_tour.tours").add("l10n_do_payroll_termination_tour", {
    steps: () => [
        ...openTerminations(),
        {
            content: "El formulario está en español",
            trigger: ".o_form_view label:contains(Fecha de terminación)",
        },
        {
            content: "Ningún motivo está elegido",
            trigger: `${REASON}:not(:has(input:checked))`,
        },
        {
            content: "Los motivos van en el orden del Código de Trabajo",
            trigger: `${REASON} .o_radio_item:first-child:contains(Mutuo consentimiento)`,
        },
        {
            content: "El último motivo",
            trigger: `${REASON} .o_radio_item:last-child:contains(Dimisión declarada justificada)`,
        },
        {
            content: "La tabla de lo que paga cada motivo",
            trigger: ".o_l10n_do_reason_table:contains(Qué paga cada motivo)",
        },
        {
            content: "Lo que paga el desahucio ejercido por el empleador",
            trigger:
                ".o_l10n_do_reason_table tr:contains(Desahucio ejercido por el empleador):contains(Sí, por los días de preaviso no dados)",
        },
        ...newRecord("Ana Ficticia Pérez", "30/09/2026", "30/09/2026"),
        {
            content: "Llenar otros campos no elige un motivo",
            trigger: `${REASON}:not(:has(input:checked))`,
        },
        ...chooseRadio(
            REASON,
            "Desahucio ejercido por el empleador",
            "Elegir el motivo"
        ),
        ...stepUtils.saveForm(),
        {
            content: "Quién eligió el motivo",
            trigger:
                ".o_form_view .o_field_widget[name=reason_user_id]:contains(Oficial de nómina)",
        },
        {
            content: "Confirmar",
            trigger: ".o_form_view .o_form_statusbar button[name=action_confirm]",
            run: "click",
        },
        {
            content: "Confirmada",
            trigger: ".o_statusbar_status .o_arrow_button_current:contains(Confirmada)",
        },
        {
            content: "El motivo ya no cambia",
            trigger: `${REASON} input:checked:disabled, ${REASON}.o_readonly_modifier`,
        },
        {
            content: "El certificado de trabajo está disponible",
            trigger:
                ".o_form_view .o_form_statusbar button[name=action_print_certificate]:contains(Certificado de trabajo)",
        },
        {
            content: "La liquidación en borrador, con su neto",
            trigger: ".o_form_view .o_l10n_do_open_settlement:contains(507,530.72)",
            run: "click",
        },
        {
            content: "La nómina de liquidación está calculada, sin confirmar",
            trigger:
                ".o_form_view .o_statusbar_status .o_arrow_button_current[data-value=verify]",
        },
        {
            content: "Abrir el cálculo",
            trigger: ".o_form_view .o_notebook_headers a[name=computation]",
            run: "click",
        },
        {
            content: "El neto de la liquidación",
            trigger:
                ".o_form_view .o_field_widget[name=dynamic_filtered_payslip_lines] tr:contains(DO_NETO):contains(507,530.72)",
        },
    ],
});

/* R77 (test E9): the officer records a termination by the worker's death;
 * confirming without a payee stops with T-E5; the officer adds Lucía as the
 * payee and confirms. */
registry.category("web_tour.tours").add("l10n_do_payroll_termination_payee_tour", {
    steps: () => [
        ...openTerminations(),
        ...newRecord("Tomás Licencia Ortiz", "31/05/2026", "31/05/2026"),
        ...chooseRadio(REASON, "Terminación del art. 82", "Elegir el motivo"),
        {
            content: "Ningún ordinal está elegido",
            trigger:
                ".o_form_view .o_field_widget[name=art82_ordinal]:not(:has(input:checked))",
        },
        {
            content: "Los ordinales se muestran solo con su número",
            trigger:
                ".o_form_view .o_field_widget[name=art82_ordinal]:has(label:contains(Ordinal 5)):not(:has(label:contains(cierre)))",
        },
        ...chooseRadio(
            ".o_form_view .o_field_widget[name=art82_ordinal]",
            "Ordinal 2",
            "Elegir el ordinal 2"
        ),
        ...stepUtils.saveForm(),
        {
            content: "Confirmar sin beneficiarios",
            trigger: ".o_form_view .o_form_statusbar button[name=action_confirm]",
            run: "click",
        },
        {
            content: "T-E5",
            trigger:
                ".modal:contains(Indique quién recibe los pagos por el fallecimiento del trabajador)",
        },
        {
            content: "Cerrar el aviso",
            trigger: ".modal .modal-footer .btn-primary",
            run: "click",
        },
        {
            content: "Abrir Beneficiarios",
            trigger: ".o_notebook .nav-link:contains(Beneficiarios)",
            run: "click",
        },
        {
            content: "Agregar un beneficiario",
            trigger: ".o_field_widget[name=payee_ids] .o_field_x2many_list_row_add a",
            run: "click",
        },
        {
            content: "Persona",
            trigger:
                ".o_field_widget[name=payee_ids] .o_data_row td[name=partner_id] input",
            run: "edit Lucía Vidal",
        },
        {
            content: "Elegir a Lucía",
            trigger: ".o-autocomplete--dropdown-item a:contains(Lucía Vidal Ejemplo)",
            run: "click",
        },
        {
            content: "Documento de identidad",
            trigger:
                ".o_field_widget[name=payee_ids] .o_data_row td[name=identification] input",
            run: "edit 99900000219",
        },
        {
            content: "Designación",
            trigger:
                ".o_field_widget[name=payee_ids] .o_data_row td[name=basis] .o_select_menu_toggler, .o_field_widget[name=payee_ids] .o_data_row td[name=basis] select",
            run: "click",
        },
        {
            content: "Designado ante el Ministerio",
            trigger:
                ".o_select_menu_menu .o_select_menu_item:contains(Designado ante el Ministerio de Trabajo o un notario)",
            run: "click",
        },
        {
            content: "Parte",
            trigger: ".o_field_widget[name=payee_ids] .o_data_row td[name=share] input",
            run: "edit 100",
        },
        ...stepUtils.saveForm(),
        {
            content: "Confirmar",
            trigger: ".o_form_view .o_form_statusbar button[name=action_confirm]",
            run: "click",
        },
        {
            content: "Confirmada",
            trigger: ".o_statusbar_status .o_arrow_button_current:contains(Confirmada)",
        },
    ],
});
