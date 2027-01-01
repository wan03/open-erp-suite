/* Browser journeys of specs/rental_deposit_late_fee.md for rental_deposit:
 * the deposit on the order form and "Register deposit" (R87, R91, T17,
 * T20), "Settle deposit" (R101, T21), "Authorise without deposit" (R88,
 * T19), the deposit settings and "Create account" (R92), and the deposit
 * block of the customer portal (R87, R94). */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("rental_deposit_register_tour", {
    steps: () => [
        {
            content: "The deposit is shown next to the totals",
            trigger:
                ".o_form_view div[name='rental_deposit_required']:contains('10,000.00')",
        },
        {
            content: "Register the deposit",
            trigger: ".o_form_view button[name='action_rental_deposit_register']",
            run: "click",
        },
        {
            content: "The wizard proposes the outstanding amount",
            trigger: ".modal div[name='amount'] input:value(10,000.00)",
        },
        {
            content: "Pay part of it",
            trigger: ".modal div[name='amount'] input",
            run: "edit 4000",
        },
        {
            content: "Register",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
        },
        {
            content: "The order shows the deposit held",
            trigger:
                ".o_form_view button[name='action_view_rental_deposit'] .o_stat_value:contains('4,000.00')",
        },
        {
            content: "Open the deposit",
            trigger: ".o_form_view button[name='action_view_rental_deposit']",
            run: "click",
        },
        {
            content: "The deposit is partly collected",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='partial']",
        },
    ],
});

registry.category("web_tour.tours").add("rental_deposit_override_tour", {
    steps: () => [
        {
            content: "Authorise the handover without the deposit",
            trigger: ".o_form_view button[name='action_rental_deposit_override']",
            run: "click",
        },
        {
            content: "Reason",
            trigger: ".modal div[name='reason'] input",
            run: "edit Cliente con contrato marco",
        },
        {
            content: "Authorise",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
        },
        {
            content: "The authorisation is logged in the chatter",
            trigger: ".o-mail-Message:contains('Cliente con contrato marco')",
        },
    ],
});

registry.category("web_tour.tours").add("rental_deposit_settle_tour", {
    steps: () => [
        {
            content: "The deposit is collected",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='paid']",
        },
        {
            content: "Settle it",
            trigger: ".o_form_view button[name='action_settle']",
            run: "click",
        },
        {
            content: "The charge invoice is offered",
            trigger: ".modal .o_data_row td[name='amount_apply']:contains('1,600.00')",
        },
        {
            content: "The rest is returned",
            trigger: ".modal div[name='amount_refund']:contains('8,400.00')",
        },
        {
            content: "Settle",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
        },
        {
            content: "The deposit is settled",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='settled']",
        },
    ],
});

registry.category("web_tour.tours").add("rental_deposit_settings_tour", {
    steps: () => [
        {
            content: "The deposit settings are in the rental settings",
            trigger: "#rental_deposit_account_setting",
        },
        {
            content: "Create the deposit account",
            trigger:
                "#rental_deposit_account_setting button[name='action_rental_deposit_create_account']",
            run: "click",
        },
        {
            content: "Code of the account",
            trigger: ".modal div[name='code'] input",
            run: "edit 21059777",
        },
        {
            content: "Create",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The account is chosen",
            trigger:
                "#rental_deposit_account_setting div[name='rental_deposit_account_id'] input:value(Customer security deposits)",
        },
    ],
});

registry.category("web_tour.tours").add("rental_deposit_portal_tour", {
    steps: () => [
        {
            content: "The order page shows the deposit, outside the totals",
            trigger: "#rental_deposit:contains('Security deposit')",
        },
        {
            content: "The amount is shown",
            trigger: "#rental_deposit .o_rental_deposit_portal:contains('10,000.00')",
        },
        {
            content: "The receipt can be downloaded",
            trigger: "#rental_deposit .o_rental_deposit_documents a:contains('-1')",
        },
        {
            content: "Pay the rest of the deposit",
            trigger: "#rental_deposit a.o_rental_deposit_pay",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The payment page asks for the outstanding amount",
            trigger: "body:contains('6,000.00')",
        },
    ],
});
