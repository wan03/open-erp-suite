/* Spec specs/payment_crypto_treasury.md, test 18 and R88 as one journey: the
 * treasury manager gets the rows of a Binance Pay statement from Binance Pay,
 * sees the customer's payment reconciled, and marks the statement
 * "Conciliado". */
import {registry} from "@web/core/registry";

const LINES = ".o_field_widget[name='coin_line_ids']";

registry
    .category("web_tour.tours")
    .add("payment_binance_merchant_crypto_receipt_journey_tour", {
        steps: () => [
            {
                content: "Get the rows from Binance Pay",
                trigger:
                    ".o_form_view button[name='action_fetch']:contains('Obtener de la fuente')",
                run: "click",
            },
            {
                content: "The customer's payment is reconciled",
                trigger: `${LINES} .o_data_row:contains('383729303729303'):contains('Cobro'):contains('Conciliado')`,
            },
            {
                content: "Nothing is left to review",
                trigger: `${LINES}:not(:has(.o_data_row:contains('Falta en libros')))`,
            },
            {
                content: "Mark the statement as reconciled",
                trigger:
                    ".o_form_view button[name='action_done']:contains('Marcar como conciliado')",
                run: "click",
            },
            {
                content: "The statement is reconciled",
                trigger:
                    ".o_statusbar_status .o_arrow_button_current:contains('Conciliado')",
            },
        ],
    });
