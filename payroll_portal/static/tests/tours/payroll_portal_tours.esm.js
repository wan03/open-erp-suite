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
            trigger: ".o_portal_index_card a[href$='/my/payslips']:contains(Volantes de pago)",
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
            trigger: "a.o_payroll_portal_download:contains(Descargar)[href$='/pdf?download=1']",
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
            content: "La página se abre de nuevo con lo guardado",
            trigger:
                ".o_field_widget[name=publish] .o_radio_item:contains(Al pagarlo) input:checked",
        },
    ],
});
