/* Spec specs/payment_crypto_treasury.md, R48: Community's payment form has a
 * smart button "Movimientos de criptoactivos" that opens the receipts. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("payment_crypto_receipt_payment_tour", {
    steps: () => [
        {
            content: "Open the crypto movements of the payment",
            trigger:
                "button[name='action_view_crypto_movements']:contains('Movimientos de criptoactivos')",
            run: "click",
        },
        {
            content: "The receipt is listed",
            trigger:
                ".o_data_row:contains('Cobro recibido'):contains('0.00200000 BTC')",
        },
    ],
});
