/* Spec specs/payment_crypto_treasury.md, Tour A (R11-R13): the accountant
 * opens a draft policy version, sees "Confirmar política" disabled, picks an
 * option for every choice, sees the source of each option, and confirms. */
import {registry} from "@web/core/registry";

function pick(field, value) {
    return [
        {
            content: `Pick ${value} for ${field}`,
            trigger: `div[name='${field}'] input[data-value='${value}']`,
            run: "click",
        },
        {
            content: `The source of ${field} is shown`,
            trigger: `div[name='${field}_source']:not(:empty)`,
        },
    ];
}

function type(field, value) {
    return [
        {
            content: `Type ${value} in ${field}`,
            trigger: `div[name='${field}'] input`,
            run: `edit ${value}`,
        },
        {
            content: "Leave the field",
            trigger: ".o_form_sheet .oe_title",
            run: "click",
        },
    ];
}

registry.category("web_tour.tours").add("account_crypto_ledger_policy_tour", {
    steps: () => [
        {
            content: "The choice labels are in Spanish",
            trigger: ".o_form_view label:contains('Método de costo')",
        },
        {
            content: "Confirm is disabled while choices are empty",
            trigger: "button.o_crypto_confirm_disabled[disabled]",
        },
        {
            content: "Every choice starts empty",
            trigger: "div[name='cost_method']:not(:has(input:checked))",
        },
        ...pick("cost_method", "fifo"),
        {
            content: "The source of the option names the IRS answers",
            trigger: "div[name='cost_method_source']:contains('IRS')",
        },
        ...pick("lot_pooling", "place"),
        ...pick("measurement", "cost"),
        ...pick("tax_gain_timing", "on_money"),
        {
            content: "The source of the option names DGII",
            trigger: "div[name='tax_gain_timing_source']:contains('DGII')",
        },
        ...pick("tax_gain_class", "ordinary"),
        ...pick("closing_price_source", "manual"),
        ...type("long_term_days", "365"),
        ...type("cutoff_time", "23:59:59"),
        {
            content: "Every option is explained with its source",
            trigger:
                "div[name='measurement_help'] li:contains('Revaluación con superávit en patrimonio')",
        },
        {
            content: "Confirm",
            trigger: "button[name='action_confirm']:contains('Confirmar política')",
            run: "click",
        },
        {
            content: "The version is confirmed",
            trigger:
                ".o_statusbar_status button.o_arrow_button_current:contains('Confirmada')",
        },
    ],
});
