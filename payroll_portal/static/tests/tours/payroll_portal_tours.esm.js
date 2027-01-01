/* Copyright 2027 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * Browser journeys of specs/payroll_payment_batch.md, section H, in Spanish.
 * The Python side (tests/test_tours.py) prepares the data and checks what the
 * journeys saved.
 */
import {registry} from "@web/core/registry";

/* Acceptance test 42 (R55, R57): Ana opens her payslips from the portal
 * home, opens SLIP/101 and finds its PDF and the download button. */
registry.category("web_tour.tours").add("payroll_portal_employee_tour", {
    steps: () => [
        {
            content: "La tarjeta Volantes de pago cuenta dos",
            trigger: ".o_portal_index_card a[href$='/my/payslips']:contains(2)",
        },
        {
            content: "Abrir Volantes de pago",
            trigger:
                ".o_portal_index_card a[href$='/my/payslips']:contains(Volantes de pago)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "La lista muestra el período de marzo, sin montos",
            trigger:
                ".o_payroll_portal_payslips tr:contains(SLIP/101) td:contains(01/03/2026 – 31/03/2026)",
        },
        {
            content: "Columnas en español",
            trigger: ".o_payroll_portal_payslips th:contains(Período)",
        },
        {
            content: "Abrir SLIP/101",
            trigger: ".o_payroll_portal_payslips a:contains(SLIP/101)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "El volante se muestra en la página",
            trigger: "iframe.o_payroll_portal_pdf[src$='/pdf']",
        },
        {
            content: "El botón Descargar está",
            trigger:
                "a.o_payroll_portal_download:contains(Descargar)[href$='/pdf?download=1']",
        },
    ],
});

/* R65: the payroll manager publishes payslips once paid and turns the
 * email on, on the page Volantes en el portal. */
registry.category("web_tour.tours").add("payroll_portal_settings_tour", {
    steps: () => [
        {
            content: "Abrir Configuración",
            trigger:
                ".o_menu_sections [data-menu-xmlid='payroll.payroll_menu_configuration']",
            run: "click",
        },
        {
            content: "Abrir Volantes en el portal",
            trigger:
                ".dropdown-item[data-menu-xmlid='payroll_portal.menu_portal_settings']:contains(Volantes en el portal)",
            run: "click",
        },
        {
            content: "La página está en español",
            trigger: ".o_payroll_portal_settings label:contains(Publicar el volante)",
        },
        {
            content: "Publicar al pagarlo",
            trigger:
                ".o_field_widget[name=publish] .o_radio_item:contains(Al pagarlo) input",
            run: "click",
        },
        {
            content: "Avisar por correo",
            trigger: ".o_field_widget[name=notify] input",
            run: "click",
        },
        {
            content: "Guardar",
            trigger: ".o_payroll_portal_settings button[name=action_save]",
            run: "click",
        },
        {
            // A page opened again is a new record: neither changed nor saved yet.
            // Without this the tour could end before "Guardar" has finished.
            content: "La página se abre de nuevo con lo guardado",
            trigger:
                ".o_form_renderer:not(.o_form_dirty):not(.o_form_saved) .o_field_widget[name=publish] .o_radio_item:contains(Al pagarlo) input:checked",
        },
    ],
});

/* Test 36 (b) (R65, R68, R70): the payroll manager reads that nothing is
 * decided about former employees and chooses a period of 90 days. */
registry.category("web_tour.tours").add("payroll_portal_former_tour", {
    steps: () => [
        {
            content: "Abrir Configuración",
            trigger:
                ".o_menu_sections [data-menu-xmlid='payroll.payroll_menu_configuration']",
            run: "click",
        },
        {
            content: "Abrir Volantes en el portal",
            trigger:
                ".dropdown-item[data-menu-xmlid='payroll_portal.menu_portal_settings']",
            run: "click",
        },
        {
            content: "Nada decidido, y un ex empleado con acceso al portal",
            trigger:
                ".o_payroll_portal_settings .alert-warning:contains(Aún no se ha decidido):contains(Ex empleados con acceso al portal: 1.)",
        },
        {
            content: "Sin decidir",
            trigger:
                ".o_payroll_portal_settings .o_field_widget[name=policy_in_force]:contains(Sin decidir)",
        },
        {
            content: "Registrar una decisión",
            trigger: ".o_payroll_portal_settings button[name=action_choose_policy]",
            run: "click",
        },
        {
            content: "Ninguna opción está elegida",
            trigger: ".modal .o_field_widget[name=option_id]:not(:has(input:checked))",
        },
        {
            content: "Elegir «Sigue durante un plazo»",
            trigger:
                ".modal .o_field_widget[name=option_id] .o_radio_item:contains(Sigue durante un plazo) input",
            run: "click",
        },
        {
            content: "Se ve la base de la opción",
            trigger: ".modal .o_field_widget[name=basis]:contains(Código de Trabajo)",
        },
        {
            content: "Días después de la salida",
            trigger: ".modal .o_field_widget[name=days] input",
            run: "edit 90",
        },
        {
            content: "Desde: abrir",
            trigger:
                ".modal .o_field_widget[name=date_from] button, .modal .o_field_widget[name=date_from] input",
            run: "click",
        },
        {
            content: "Desde",
            trigger: ".modal .o_field_widget[name=date_from] input",
            run: "edit 01/07/2026 && press Enter",
        },
        {
            content: "Asesor",
            trigger: ".modal .o_field_widget[name=adviser] input",
            // The text has parentheses, which a run string would cut.
            async run(helpers) {
                await helpers.edit("Abogada laboral (ficticia)");
            },
        },
        {
            content: "Guardar la decisión",
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "El historial muestra la decisión",
            trigger:
                ".o_payroll_portal_settings .o_field_widget[name=policy_ids] .o_data_row:contains(Sigue durante un plazo):contains(Abogada laboral (ficticia))",
        },
    ],
});
