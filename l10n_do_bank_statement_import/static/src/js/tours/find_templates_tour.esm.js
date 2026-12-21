/* Spec specs/l10n_do_bank_statement_import.md, acceptance test 12 (R7, R11): an
 * accounting administrator finds the two Dominican templates in the list of sheet
 * mappings and opens the debit/credit one. */
import {registry} from "@web/core/registry";

const NAME_A = "Plantilla RD: columnas Débito y Crédito";
const NAME_B = "Plantilla RD: monto con signo";

registry
    .category("web_tour.tours")
    .add("l10n_do_bank_statement_import_find_templates", {
        steps: () => [
            {
                content: "The list of sheet mappings is open",
                trigger: ".o_list_view .o_searchview_input",
            },
            {
                content: "Search for the Dominican templates",
                trigger: ".o_searchview_input",
                run: "edit Plantilla RD",
            },
            {
                content: "Apply the search",
                trigger: ".o_searchview_input",
                run: "press Enter",
            },
            {
                content: "Exactly the two templates are listed",
                trigger: `.o_list_view tbody:has(.o_data_row:nth-child(2)):not(:has(.o_data_row:nth-child(3))):has(td[name='name']:contains('${NAME_A}')):has(td[name='name']:contains('${NAME_B}'))`,
            },
            {
                content: "Open the debit/credit template",
                trigger: `.o_data_row td[name='name']:contains('${NAME_A}')`,
                run: "click",
            },
            {
                content: "Dates are day/month/year",
                trigger:
                    ".o_form_view div[name='timestamp_format'] input:value(%d/%m/%Y)",
            },
            {
                content: "Money in (Credito) is read as OCA's debit amount column",
                trigger:
                    ".o_form_view div[name='amount_debit_column'] input:value(Credito)",
            },
            {
                content: "Money out (Debito) is read as OCA's credit amount column",
                trigger:
                    ".o_form_view div[name='amount_credit_column'] input:value(Debito)",
            },
        ],
    });
