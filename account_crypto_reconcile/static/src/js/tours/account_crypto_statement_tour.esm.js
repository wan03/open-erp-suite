/* Spec specs/payment_crypto_treasury.md, Tour D (R80-R86): the treasury
 * manager imports test 38's file into a statement, confirms the suggested
 * line, explains the line whose quantity differs, and marks the statement
 * "Conciliado". The file is made up. */
import {registry} from "@web/core/registry";

const TEST_38_FILE = [
    "Referencia;Fecha;Moneda;Cantidad;Comision;Tipo;Orden",
    "PAGO-0001;15/01/2027 10:00;BTC;0,00200000;0;Cobro;",
    ";16/01/2027 10:00;BTC;0,00100000;0;Cobro;",
    "PAGO-0003;20/01/2027 08:00;BTC;0,00050001;0;Cobro;",
    "",
].join("\n");

const LINES = ".o_field_widget[name='coin_line_ids']";

registry.category("web_tour.tours").add("account_crypto_reconcile_statement_tour", {
    steps: () => [
        {
            content: "Import a file",
            trigger:
                ".o_form_view button[name='action_open_import']:contains('Importar archivo')",
            run: "click",
        },
        {
            content: "Pick the column template",
            trigger: ".modal div[name='template_id'] input",
            run: "edit Exportación",
        },
        {
            content: "Choose the template",
            trigger:
                ".o-autocomplete--dropdown-item:contains('Exportación de ejemplo')",
            run: "click",
        },
        {
            content: "Give the file",
            trigger: ".modal div[name='data_file']",
            run() {
                const input = document.querySelector(
                    ".modal div[name='data_file'] input[type='file']"
                );
                const transfer = new DataTransfer();
                transfer.items.add(
                    new File([TEST_38_FILE], "extracto.csv", {type: "text/csv"})
                );
                input.files = transfer.files;
                input.dispatchEvent(new Event("change", {bubbles: true}));
            },
        },
        {
            content: "The file is loaded",
            trigger:
                ".modal div[name='data_file']:contains('extracto.csv'), .modal div[name='data_file'] input:value(extracto.csv)",
        },
        {
            content: "Import",
            trigger: ".modal button[name='action_import']:contains('Importar')",
            run: "click",
        },
        {
            content: "The first row is reconciled",
            trigger:
                `${LINES} .o_data_row:contains('PAGO-0001'):contains('Conciliado')`,
        },
        {
            content: "The row with a different quantity is shown",
            trigger:
                `${LINES} .o_data_row:contains('PAGO-0003'):contains('Cantidad diferente')`,
        },
        {
            content: "Confirm the suggested row",
            trigger:
                `${LINES} .o_data_row:contains('Sugerido') button[name='action_confirm']:contains('Confirmar')`,
            run: "click",
        },
        {
            content: "No row is suggested any more",
            trigger: `${LINES}:not(:has(.o_data_row:contains('Sugerido')))`,
        },
        {
            content: "Explain the row with a different quantity",
            trigger:
                `${LINES} .o_data_row:contains('PAGO-0003') button[name='action_explain']:contains('Explicar')`,
            run: "click",
        },
        {
            content: "Write the explanation",
            trigger: ".modal div[name='note'] textarea",
            run: "edit Un satoshi de más en el archivo",
        },
        {
            content: "Save the explanation",
            trigger: ".modal button[name='action_apply']:contains('Explicar')",
            run: "click",
        },
        {
            content: "The row is explained",
            trigger: `${LINES} .o_data_row:contains('PAGO-0003'):contains('Explicado')`,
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
