/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/payment_binance_pay.md, acceptance tests 5 and 20 through the browser:
 * the customer picks Binance Pay on a payment link, is sent to the checkout page
 * by a GET form (R34; a local page stands in for Binance's), comes back through
 * the return route, which queries the order (R40), and sees the payment
 * confirmed. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("payment_binance_merchant_payment_tour", {
    steps: () => [
        {
            content: "Pick Binance Pay",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='binance_merchant']",
            run: "click",
        },
        {
            content: "Pay",
            trigger: "button[name='o_payment_submit_button']:not(:disabled)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Back from Binance, the payment is confirmed",
            trigger: "body:contains('Your payment has been processed')",
        },
    ],
});
