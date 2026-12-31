/** @odoo-module **/
/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* Acceptance test 101 (R10, R40, R41): a customer pays an invoice of the portal
 * with Bitcoin. The coins are listed with their lines; after the payment the
 * status page does not wait for the network confirmations but goes back to the
 * invoice, which says that the payment is being confirmed. */
registry.category("web_tour.tours").add("payment_btcpay_coins_invoice", {
    steps: () => [
        {
            content: "Open the payment dialog",
            trigger: "a[data-bs-target='#pay_with']",
            run: "click",
        },
        {
            content: "Bitcoin is offered with its line",
            trigger:
                "#o_payment_form .o_btcpay_coin_line:contains('Se confirma en la red de Bitcoin')",
        },
        {
            content: "Lightning is offered",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_btc_ln']",
        },
        {
            content: "USDT on Tron is offered",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_usdt_tron']",
        },
        {
            content: "Monero is offered",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_xmr']",
        },
        {
            content: "Choose Bitcoin",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_btc']",
            run: "click",
        },
        {
            content: "Pay",
            trigger: "button[name='o_payment_submit_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Back on the invoice, the payment is being confirmed",
            trigger: ".o_account_payment_tx_status:contains('La red lo está confirmando')",
            timeout: 60000,
            expectUnloadPage: true,
        },
        {
            content: "Not a waiting page",
            trigger: "#portal_invoice_success, .o_portal_sidebar, #invoice_content",
        },
    ],
});
