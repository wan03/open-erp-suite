/* Spec specs/payment_crypto_treasury.md, R39 and R48: the treasury manager
 * opens a transaction whose crypto receipt is pending, reads why, presses
 * "Reintentar" and sees the receipt in the section "Criptoactivos". */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("payment_crypto_receipt_retry_tour", {
    steps: () => [
        {
            content: "The transaction says the crypto receipt is pending, and why",
            trigger:
                ".o_crypto_receipt_pending:contains('Cobro en criptoactivos pendiente'):contains('Asigne una ubicación para BTC en la red bitcoin')",
        },
        {
            content: "Retry",
            trigger: "button[name='action_crypto_retry']:contains('Reintentar')",
            run: "click",
        },
        {
            content: "The receipt is in the section Criptoactivos",
            trigger:
                ".o_crypto_receipt_section:contains('Criptoactivos') div[name='crypto_movement_ids'] td:contains('0.00200000 BTC')",
        },
        {
            content: "Its kind is shown in Spanish",
            trigger:
                "div[name='crypto_movement_ids'] td:contains('Cobro recibido')",
        },
        {
            content: "The pending notice is gone",
            trigger: "body:not(:has(.o_crypto_receipt_pending:visible))",
        },
    ],
});
