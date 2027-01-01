/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

const ADDRESS =
    "4AdUndXHHZ6cfufTMvppY6JwXNouMBzSkbLYfpAV5Usx3skxNgYeYTRj5UzqtReoS44qo9mtmXCqY45DJ852K5Jv2684Rge";

/* Acceptance test 103 (R82): the customer opens the link of the email, reads
 * the warning, enters the Monero address twice, ticks the box and submits. */
registry.category("web_tour.tours").add("payment_btcpay_refund_address", {
    steps: () => [
        {
            content: "The page warns about the network",
            trigger: ".o_btcpay_refund_warning:contains('el dinero se pierde')",
        },
        {
            content: "Enter the address",
            trigger: "input[name='address']",
            run: `edit ${ADDRESS}`,
        },
        {
            content: "Enter it again",
            trigger: "input[name='address_confirm']",
            run: `edit ${ADDRESS}`,
        },
        {
            content: "Confirm it is mine",
            trigger: "input[name='confirmed']",
            run: "click",
        },
        {
            content: "Send",
            trigger: "button.o_btcpay_refund_submit",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Thanks",
            trigger:
                ".o_btcpay_refund_thanks:contains('Gracias. Le avisaremos cuando enviemos su reembolso.')",
        },
    ],
});
