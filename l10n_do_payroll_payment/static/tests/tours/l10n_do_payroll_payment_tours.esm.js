/* Spec specs/payroll_payment_batch.md, section G: the screens of
 * l10n_do_payroll_payment, in Spanish. An administrator chooses the employees'
 * contact data for the bank file in the payroll settings (R50); the payroll
 * manager records Ana's acceptance of payment by transfer on her employee
 * record (R47). */
import {registry} from "@web/core/registry";

const tours = registry.category("web_tour.tours");

tours.add("l10n_do_payroll_payment_settings_tour", {
    steps: () => [
        {
            content: "The setting reads in Spanish",
            trigger:
                '#l10n_do_payroll_bank_contact:contains("Datos de contacto del empleado en el archivo del banco")',
        },
        {
            content: "Open the choices",
            trigger: "#l10n_do_payroll_bank_contact .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Choose the work email and mobile",
            trigger: '.o_select_menu_item:contains("Correo y móvil de trabajo")',
            run: "click",
        },
        {
            content: "The settings have unsaved changes",
            trigger: ".o_dirty_warning",
        },
        {
            content: "Save the settings",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "The settings are saved",
            trigger: "body:not(:has(.o_dirty_warning)) #l10n_do_payroll_bank_contact",
        },
    ],
});

tours.add("l10n_do_payroll_payment_employee_tour", {
    steps: () => [
        {
            content: "Open the Dominican payroll tab",
            trigger: 'a.nav-link:contains("Nómina dominicana")',
            run: "click",
        },
        {
            content: "The acceptance is labelled in Spanish",
            trigger: 'label:contains("Aceptó el pago por transferencia el")',
        },
        {
            content: "The document too",
            trigger: 'label:contains("Documento de aceptación")',
        },
        {
            content: "Type the date Ana accepted",
            trigger: '.o_field_widget[name="l10n_do_transfer_accepted_date"] input',
            run: "edit 02/01/2025",
        },
        {
            content: "Save the employee",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o_form_view:not(:has(.o_form_button_save:visible))",
        },
    ],
});
