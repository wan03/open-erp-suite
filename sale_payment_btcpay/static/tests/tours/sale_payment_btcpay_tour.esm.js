/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* R101, R102, R40, R41: a customer pays a quotation of the portal with Bitcoin.
 * After BTCPay reports the payment, the customer is back on the quotation, which
 * says that the payment is being confirmed and offers no second payment. Run on
 * a desktop and on a phone-sized screen. */
registry.category("web_tour.tours").add("sale_payment_btcpay_quotation", {
    steps: () => [
        {
            content: "Open the payment dialog",
            trigger:
                "#o_sale_portal_paynow, div[name='sale_order_actions'] a[data-bs-target='#modalaccept']",
            run: "click",
        },
        {
            content: "Bitcoin is offered with its line, in Spanish",
            trigger:
                "#o_payment_form .o_btcpay_coin_line:contains('Se confirma en la red de Bitcoin')",
        },
        {
            content: "Choose Bitcoin",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_btc']",
            run: "click",
        },
        {
            content: "Pay",
            trigger: "#modalaccept button[name='o_payment_submit_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Back on the quotation: no need to pay again",
            trigger:
                ".o_btcpay_order_confirming:contains('No necesita pagar de nuevo')",
            timeout: 60000,
        },
        {
            content: "The network is confirming the payment",
            trigger: ".o_portal_sidebar:contains('La red lo está confirmando')",
        },
        {
            content: "No pay button any more",
            trigger:
                ".o_portal_sidebar:not(:has(#o_sale_portal_paynow)):not(:has(div[name='sale_order_actions']))",
        },
    ],
});
