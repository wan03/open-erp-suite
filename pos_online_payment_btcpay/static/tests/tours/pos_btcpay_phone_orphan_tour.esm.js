/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* R115, as decided on issue #290: the customer's payment arrived for an order
 * whose session was closed. The phone says that the payment arrived and to speak
 * to the staff; nothing looks like a finished purchase. */
registry.category("web_tour.tours").add("pos_online_payment_btcpay_phone_orphan", {
    steps: () => [
        {
            content: "The payment arrived: speak to the staff",
            trigger:
                ".o_btcpay_pos_orphan:contains('Pago recibido: hable con el personal')",
        },
        {
            content: "The staff will apply the payment or return the money",
            trigger:
                ".o_btcpay_pos_orphan:contains('aplicarán el pago a su compra o le devolverán el dinero')",
        },
        {
            content: "No success message, no waiting page",
            trigger:
                "body:not(:has(div[name='o_payment_status_alert'])):not(:has(.o_btcpay_pos_waiting))",
        },
    ],
});
