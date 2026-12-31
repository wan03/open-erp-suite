/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/payment_binance_pay.md, acceptance tests 23 to 25 through the browser:
 * the administrator reads the eligibility notice and the country warning (R10,
 * R11), records the acknowledgement in the decision form, where no option is
 * preselected (R12, R15, R16), and enables the provider. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("payment_binance_merchant_setup_tour", {
    steps: () => [
        {
            content: "Test state moves real money (R4, M23)",
            trigger:
                "div[name='binance_test_warning']:contains('payments made in test state are real')",
        },
        {
            content: "Open the eligibility tab",
            trigger: ".o_notebook a[name='binance_eligibility']",
            run: "click",
        },
        {
            content: "The company's country is on the list (R11, M2)",
            trigger:
                "div[name='binance_country_warning']:contains('United States'):contains('01/05/2026')",
        },
        {
            content: "The merchant requirements are shown (R10)",
            trigger: ".o_field_widget[name='binance_eligibility_note']:contains('KYB')",
        },
        {
            content: "Confirm Binance's requirements",
            trigger: "button[name='action_open_decision_form']",
            run: "click",
        },
        {
            content: "The decision form lists the option with its sources (R16)",
            trigger:
                ".modal .o_data_row:contains('list-of-prohibited-countries'):contains('We hold an approved Binance merchant account')",
        },
        {
            content: "Choose it",
            trigger: ".modal .o_data_row button[name='action_choose']",
            run: "click",
        },
        {
            content: "The decision is listed (R15)",
            trigger: ".o_notebook a[name='binance_decisions']",
            run: "click",
        },
        {
            content: "One decision, by the administrator",
            trigger:
                ".o_field_widget[name='binance_decision_ids'] .o_data_row:contains('We hold an approved Binance merchant account')",
        },
        {
            content: "Enable the provider (R12)",
            trigger: ".o_field_widget[name='state'] input[data-value='enabled']",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o_form_saved",
        },
    ],
});
