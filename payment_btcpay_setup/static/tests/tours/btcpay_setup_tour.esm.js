/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* Acceptance test 104 (R96, R98): an administrator runs the connection test of
 * the BTCPay provider, sees the twelve results and opens the guide. */
registry.category("web_tour.tours").add("payment_btcpay_setup_provider", {
    steps: () => [
        {
            content: "Run the connection test",
            trigger:
                "button[name='action_btcpay_run_connection_test']:contains('Probar conexión')",
            run: "click",
        },
        {
            content: "The test is finished",
            trigger: ".o_notification:contains('Prueba de conexión terminada')",
        },
        {
            content: "Open the Diagnosis tab",
            trigger: ".o_notebook a[name='btcpay_diagnosis']:contains('Diagnóstico')",
            run: "click",
        },
        {
            content: "The first check is shown",
            trigger:
                ".o_field_widget[name='btcpay_check_ids'] tr.o_data_row:nth-child(1):contains('Dirección de BTCPay')",
        },
        {
            content: "The twelve checks are shown",
            trigger:
                ".o_field_widget[name='btcpay_check_ids'] tr.o_data_row:nth-child(12):contains('Decisiones legales y fiscales')",
        },
        {
            content: "A check that failed says what to do",
            trigger:
                ".o_field_widget[name='btcpay_check_ids'] tr.o_data_row:contains('BTCPay no podrá avisar a esta base de datos')",
        },
        {
            content: "Open the guide",
            trigger: "button[name='action_btcpay_open_guide']:contains('Guía')",
            run: "click",
        },
        {
            content: "The guide starts with what is needed",
            trigger: ".modal .o_btcpay_setup_guide h3:contains('Qué necesita')",
        },
        {
            content: "The guide has its last step",
            trigger: ".modal .o_btcpay_setup_guide h3:contains('Día a día')",
        },
        {
            content: "Close the guide",
            trigger: ".modal .modal-footer button:contains('Cerrar')",
            run: "click",
        },
        {
            content: "Back on the provider",
            trigger: "body:not(:has(.modal))",
        },
    ],
});

/* R76, R78: an administrator makes the notice choice. No option is selected at
 * first, and the options are shown with their sources. */
registry.category("web_tour.tours").add("payment_btcpay_setup_choice", {
    steps: () => [
        {
            content: "Make a choice",
            trigger: "button:contains('Tomar una decisión')",
            run: "click",
        },
        {
            content: "Choose the decision about the notice",
            trigger:
                ".modal .o_field_widget[name='policy'] label:contains('Aviso sobre criptomonedas')",
            run: "click",
        },
        {
            content: "The sources are shown",
            trigger:
                ".modal .o_field_widget[name='sources_html']:contains('Banco Central')",
        },
        {
            content: "No option is selected yet",
            trigger:
                ".modal .o_field_widget[name='option_notice']:not(:has(input:checked))",
        },
        {
            content: "Choose not to show the notice",
            trigger:
                ".modal .o_field_widget[name='option_notice'] label:contains('No mostrar el aviso')",
            run: "click",
        },
        {
            content: "Save the choice",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
        },
        {
            content: "The choice is listed",
            trigger: ".o_list_view .o_data_row:contains('No mostrar el aviso')",
        },
    ],
});
