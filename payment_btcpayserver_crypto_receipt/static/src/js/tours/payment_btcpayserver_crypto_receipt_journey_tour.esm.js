/* Spec specs/payment_crypto_treasury.md, tests 17 and 37 as one journey
 * (R82-R87): the treasury manager gets the rows of a BTCPay statement from
 * BTCPay, sees the customer's payment and its wallet line reconciled and the
 * balances equal, and marks the statement "Conciliado". */
import {registry} from "@web/core/registry";

const LINES = ".o_field_widget[name='coin_line_ids']";

registry
    .category("web_tour.tours")
    .add("payment_btcpayserver_crypto_receipt_journey_tour", {
        steps: () => [
            {
                content: "The statement comes from BTCPay Server",
                trigger: ".o_form_view div[name='source'] input:value(BTCPay Server)",
            },
            {
                content: "Get the rows from BTCPay",
                trigger:
                    ".o_form_view button[name='action_fetch']:contains('Obtener de la fuente')",
                run: "click",
            },
            {
                content: "The customer's payment is reconciled",
                trigger: `${LINES} .o_data_row:contains('aaaa0000'):contains('Cobro'):contains('Conciliado')`,
            },
            {
                content: "Its wallet line too",
                trigger: `${LINES} .o_data_row:contains('Depósito'):contains('Conciliado')`,
            },
            {
                content: "Nothing is left to review",
                trigger: `${LINES}:not(:has(.o_data_row:contains('Falta en libros')))`,
            },
            {
                content: "BTCPay's balance is filled in",
                trigger:
                    ".o_form_view div[name='reported_balance_text'] input:value(0.00200000)",
            },
            {
                content: "It equals the books",
                trigger:
                    ".o_form_view div[name='balance_difference_display']:contains('0.00000000 BTC')",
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
