/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journeys of the vacation screens of
 * specs/l10n_do_payroll_statutory_pay.md, in Spanish. The Python side
 * (tests/test_tours.py) prepares the data and checks what the journeys saved.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const VACATION =
    ".o_menu_sections [data-menu-xmlid='l10n_do_payroll_vacation.menu_vacation']";

function openVacation(menu, content) {
    return [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Abrir Nómina"),
        {
            content: "Abrir Vacaciones",
            trigger: VACATION,
            run: "click",
        },
        {
            content,
            trigger: `.dropdown-item[data-menu-xmlid='${menu}']`,
            run: "click",
        },
    ];
}

/* R52: the payroll manager records Bruno's opening balance. */
registry.category("web_tour.tours").add("l10n_do_vacation_opening_tour", {
    steps: () => [
        ...openVacation(
            "l10n_do_payroll_vacation.menu_vacation_opening",
            "Saldo inicial"
        ),
        {
            content: "El formulario está en español",
            trigger: ".modal label:contains(Adquiridos el)",
        },
        {
            content: "Empleado",
            trigger: ".modal .o_field_widget[name=employee_id] input",
            run: "edit Bruno",
        },
        {
            content: "Elegir a Bruno",
            trigger: ".o-autocomplete--dropdown-item:contains(Bruno Inventado Gómez)",
            run: "click",
        },
        {
            content: "Días",
            trigger: ".modal .o_field_widget[name=number_of_days] input",
            run: "edit 5",
        },
        {
            content: "Nota",
            trigger: ".modal .o_field_widget[name=note] textarea",
            run: "edit Saldo al 31/12/2025 del registro anterior",
        },
        {
            content: "Crear",
            trigger: ".modal button[name=action_create]",
            run: "click",
        },
        {
            content: "La asignación muestra el saldo inicial",
            trigger:
                ".o_form_view .o_field_widget[name=l10n_do_vacation_rule]:contains(Saldo inicial)",
        },
    ],
});

/* R60 (a): the payroll officer lists the pending vacations. */
registry.category("web_tour.tours").add("l10n_do_vacation_pending_tour", {
    steps: () => [
        ...openVacation(
            "l10n_do_payroll_vacation.menu_pending_vacations",
            "Vacaciones pendientes"
        ),
        {
            content: "Ana está en la lista con V-W2",
            trigger:
                ".o_list_view .o_data_row:contains(Ana Ficticia Pérez):contains(V-W2)",
        },
        {
            content: "El aviso está en español",
            trigger:
                ".o_list_view .o_data_row:contains(sin disfrutar después de seis meses)",
        },
    ],
});

/* R55: the payroll officer pays an approved vacation with an off-cycle payslip. */
registry.category("web_tour.tours").add("l10n_do_vacation_pay_tour", {
    steps: () => [
        {
            content: "Pagar vacaciones",
            trigger:
                ".o_form_view button[name=action_l10n_do_pay_vacation]:contains(Pagar vacaciones)",
            run: "click",
        },
        {
            content: "El formulario de pago está en español",
            trigger: ".modal label:contains(Pagar con)",
        },
        {
            content: "La fecha de pago propuesta es el día antes de las vacaciones",
            trigger:
                ".modal .o_field_widget[name=pay_date] .o_input:contains(1 mar de 2026)",
        },
        {
            content: "Pagar",
            trigger: ".modal button[name=action_pay]",
            run: "click",
        },
        {
            content: "La nómina complementaria muestra las vacaciones pagadas",
            trigger: ".o_form_view .o_notebook a:contains(Vacaciones pagadas)",
            run: "click",
        },
        {
            content: "Las vacaciones están en la nómina",
            trigger:
                ".o_form_view .o_field_widget[name=l10n_do_vacation_leave_ids] .o_data_row:contains(12,589.17)",
        },
    ],
});
