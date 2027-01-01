/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/payment_binance_pay.md, acceptance tests 35 and 36 through the browser:
 * a Dominican company's provider shows the Dominican notice with its six
 * sources (R112) and asks how its journal is reported to DGII (M21). The
 * decision form lists the three options with none chosen (R110, R16); the
 * administrator chooses "Other forms of sale" and enables the provider (R111). */
import {registry} from "@web/core/registry";

const NOTICE = ".o_field_widget[name='l10n_do_binance_notice']";

registry.category("web_tour.tours").add("l10n_do_payment_binance_merchant_setup_tour", {
    steps: () => [
        {
            content: "Open the eligibility tab",
            trigger: ".o_notebook a[name='binance_eligibility']",
            run: "click",
        },
        {
            content: "The Dominican notice states the facts (R112)",
            trigger: `${NOTICE}:contains('Dominican peso'):contains('taxable income')`,
        },
        {
            content: "The notice lists six sources (R112)",
            trigger: `${NOTICE} li.o_l10n_do_source:count(6)`,
        },
        {
            content: "Each source is named (R112)",
            trigger: `${NOTICE}:contains('Constitution'):contains('183-02'):contains('Central Bank'):contains('JM 210129-02'):contains('Tax Code'):contains('16 September 2024')`,
        },
        {
            content: "The journal's DGII column is not chosen yet (M21)",
            trigger:
                "div[name='l10n_do_binance_dgii_missing']:contains('Choose how this journal is reported to DGII before you enable Binance Pay.')",
        },
        {
            content: "Open the DGII decision form",
            trigger:
                "div[name='l10n_do_binance_dgii'] button[name='action_open_decision_form']",
            run: "click",
        },
        {
            content: "Three options, in the spec's order (R110)",
            trigger: ".modal .o_data_row:count(3)",
        },
        {
            content: "First: Other forms of sale, with its sources",
            trigger:
                ".modal .o_data_row:first:contains('Other forms of sale'):contains('field 23')",
        },
        {
            content: "Second: Barter",
            trigger: ".modal .o_data_row:eq(1):contains('Barter'):contains('field 22')",
        },
        {
            content: "Third: Cheque/transfer/deposit",
            trigger:
                ".modal .o_data_row:last:contains('Cheque/transfer/deposit'):contains('field 18')",
        },
        {
            content: "None is chosen (R16)",
            trigger: ".modal:not(:has(.o_data_row_selected)):not(:has(input:checked))",
        },
        {
            content: "Choose Other forms of sale",
            trigger:
                ".modal .o_data_row:contains('Other forms of sale') button[name='action_choose']",
            run: "click",
        },
        {
            content: "The choice is shown on the provider (R110)",
            trigger:
                "body:not(:has(.modal)) .o_field_widget[name='l10n_do_binance_dgii_choice']:contains('Other forms of sale')",
        },
        {
            content: "Enable the provider (R111)",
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
