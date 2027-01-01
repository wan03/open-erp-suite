/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* R116: a slow coin at the counter is flagged in the coins tab. */
registry.category("web_tour.tours").add("pos_online_payment_btcpay_coins_tab", {
    steps: () => [
        {
            content: "Open the coins tab",
            trigger: ".o_notebook .nav-link:contains('Monedas')",
            run: "click",
        },
        {
            content: "Monero is flagged as unfit for the counter",
            trigger:
                ".o_btcpay_counter_warning:contains('Monero puede tardar más de 10 minutos en confirmarse; no es adecuada para cobrar en caja.')",
        },
        {
            content: "The coins are still listed",
            trigger: ".o_field_one2many[name='btcpay_availability_ids'] .o_data_row",
        },
    ],
});
