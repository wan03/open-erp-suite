/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* R117, R72: the customer opens the pay page of a point of sale order on their
 * phone and reads the notice about crypto currencies under the coins. */
registry.category("web_tour.tours").add("pos_online_payment_btcpay_setup_notice", {
    steps: () => [
        {
            content: "Lightning is offered",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_btc_ln']",
        },
        {
            content: "The notice is under the coins",
            trigger:
                "#o_payment_methods ul ~ .o_btcpay_notice:contains('Las criptomonedas no son moneda de curso legal')",
        },
        {
            content: "and can be read on the phone's screen",
            trigger: ".o_btcpay_notice:visible",
        },
    ],
});
