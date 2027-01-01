/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* R110, R111, R117: the customer pays a point of sale order from their phone
 * with Bitcoin Lightning. Only the coins fit for a counter are offered, each
 * with its line. While the network confirms, the phone shows a waiting page
 * that reloads itself; once the payment is confirmed, the success page. */
registry.category("web_tour.tours").add("pos_online_payment_btcpay_phone", {
    steps: () => [
        {
            content: "Lightning is offered",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_btc_ln']",
        },
        {
            content: "with its line",
            trigger:
                ".o_btcpay_coin_line:contains('Pago instantáneo con una billetera Lightning')",
        },
        {
            content: "USDT on Tron is offered with its line",
            trigger: ".o_btcpay_coin_line:contains('USDT en la red Tron')",
        },
        {
            content: "Neither Bitcoin on-chain nor Monero at the counter",
            trigger:
                "#o_payment_form:not(:has(input[data-payment-method-code='btcpay_btc'])):not(:has(input[data-payment-method-code='btcpay_xmr']))",
        },
        {
            content: "Choose Lightning",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_btc_ln']",
            run: "click",
        },
        {
            content: "Pay",
            trigger: "button[name='o_payment_submit_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The phone waits for the network, and reloads itself",
            trigger:
                ".o_btcpay_pos_waiting:contains('Pago recibido. Esperando la confirmación de la red…')",
            timeout: 60000,
            expectUnloadPage: true,
        },
        {
            content: "Once confirmed, the success page",
            trigger:
                "div[name='o_payment_status_alert']:contains('Pago confirmado. ¡Gracias!')",
            timeout: 60000,
        },
        {
            content: "No waiting page any more",
            trigger: "body:not(:has(.o_btcpay_pos_waiting))",
        },
    ],
});
