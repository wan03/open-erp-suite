/* Spec specs/l10n_do_bill_pdf_text.md, browser tour (a): acceptance tests 1, 4 and 2
 * as one journey. The bill read from B01-ITBIS is open: the banner, the tab with the
 * sources and the two errors in Spanish; fix the ITBIS at 18 % and the total, confirm
 * the values, record a DGII check and post. */
import {registry} from "@web/core/registry";

const VALUES = '.o_field_widget[name="l10n_do_bill_value_ids"]';
const CHECKS = '.o_field_widget[name="l10n_do_bill_check_ids"]';
const ITBIS_ERROR =
    "ITBIS al 18 %: el documento dice 460.00; el 18 % de 2,500.00 es 450.00.";
const DIFFERS_ERROR = "La factura no coincide con el documento:";

function valueRow(label) {
    return `${VALUES} .o_data_row:has(td[name="label"]:contains("${label}"))`;
}

registry.category("web_tour.tours").add("l10n_do_bill_pdf_text_read_bill_tour", {
    steps: () => [
        {
            content: "The banner says the bill was read from a document",
            trigger:
                '.alert[name="l10n_do_bill_banner"]:contains("Leída de un documento: verifique los valores antes de contabilizar")',
        },
        {
            content: "Open the document reading tab",
            trigger: 'a.nav-link:contains("Lectura del documento")',
            run: "click",
        },
        {
            content: "Each value shows where it came from",
            trigger: `${valueRow("ITBIS al 18 %")}:contains("Texto del PDF"):contains("Página 1")`,
        },
        {
            content: "The currency comes from the company default",
            trigger: `${valueRow("Moneda")}:contains("Valor predeterminado de la empresa")`,
        },
        {
            content: "The ITBIS error is open, in Spanish",
            trigger: `${CHECKS} .o_data_row:not(.text-muted):contains("${ITBIS_ERROR}")`,
        },
        {
            content: "The bill differs from the document",
            trigger: `${CHECKS} .o_data_row:not(.text-muted):contains("${DIFFERS_ERROR}")`,
        },
        {
            content: "Edit the ITBIS at 18 %",
            trigger: `${valueRow("ITBIS al 18 %")} td[name="edit_value"]`,
            run: "click",
        },
        {
            content: "Type the ITBIS the rate gives",
            trigger: `${VALUES} .o_selected_row td[name="edit_value"] input`,
            run: "edit 450.00",
        },
        {
            content: "Edit the total",
            trigger: `${valueRow("Total")} td[name="edit_value"]`,
            run: "click",
        },
        {
            content: "Type the total of the amounts",
            trigger: `${VALUES} .o_selected_row:has(td[name="label"]:contains("Total")) td[name="edit_value"] input`,
            run: "edit 3,950.00",
        },
        {
            content: "Save the bill",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "The ITBIS error is closed",
            trigger: `${CHECKS} .o_data_row.text-muted:contains("${ITBIS_ERROR}")`,
        },
        {
            content: "The difference with the bill is closed",
            trigger: `${CHECKS} .o_data_row.text-muted:contains("${DIFFERS_ERROR}")`,
        },
        {
            content: "The edited value names who edited it",
            trigger: `${valueRow("ITBIS al 18 %")}:contains("Editado"):contains("Luis Cuentas")`,
        },
        {
            content: "Confirm the values",
            trigger: 'button[name="action_l10n_do_bill_confirm_values"]',
            run: "click",
        },
        {
            content: "The values read are confirmed",
            trigger: `${valueRow("RNC del proveedor")}:contains("Confirmado")`,
        },
        {
            content: "Open the DGII check",
            trigger: 'button[name="action_l10n_do_bill_dgii_check"]',
            run: "click",
        },
        {
            content: "The dialog explains how to check an NCF",
            trigger:
                '.modal:contains("Consulte este NCF en el sitio web de la DGII y luego registre lo que vio.")',
        },
        {
            content: "What was seen: valid",
            trigger: '.modal .o_field_widget[name="result"] input[data-value="valid"]',
            run: "click",
        },
        {
            content: "Record the check",
            trigger: '.modal button[name="action_record"]',
            run: "click",
        },
        {
            content: "The check is on the bill",
            trigger:
                'body:not(:has(.modal)) .o_field_widget[name="l10n_do_bill_dgii_check_ids"] .o_data_row:contains("Válido")',
        },
        {
            content: "Post the bill",
            trigger: '.o_form_statusbar button[name="action_post"]',
            run: "click",
        },
        {
            content: "The bill is posted: the banner is gone and it can be reset",
            trigger:
                '.o_form_view:not(:has(.alert[name="l10n_do_bill_banner"])) .o_form_statusbar button[name="button_draft"]',
        },
    ],
});

/* Spec specs/l10n_do_bill_pdf_text.md, R43, R50 and R54 on the settings screen: the
 * business-choice note, the published rules with their sources, a legal setting not
 * chosen yet; Marta chooses it and the screen names who chose it. */
registry.category("web_tour.tours").add("l10n_do_bill_pdf_text_settings_tour", {
    steps: () => [
        {
            content: "The choices are the company's",
            trigger:
                '.alert:contains("Estas decisiones son de la empresa. Cada opción muestra la norma en que se basa; el sistema no elige por usted.")',
        },
        {
            content: "The published rules are shown with their sources",
            trigger:
                '.o_field_widget[name="rules_html"]:contains("Tasa general del ITBIS: 18 %"):contains("Ley 11-92")',
        },
        {
            content: "Nobody chose the DGII check record yet",
            trigger:
                '.o_field_widget[name="p3_check_record_info"]:contains("Aún no elegido")',
        },
        {
            content: "Each option shows the rule it relies on",
            trigger:
                '.o_field_widget[name="p3_help_html"]:contains("Decreto 254-06, art. 27")',
        },
        {
            content: "Choose to require the record of the DGII check",
            trigger:
                '.o_field_widget[name="p3_check_record"] input[data-value="required"]',
            run: "click",
        },
        {
            content: "Save",
            trigger: 'button[name="action_save"]',
            run: "click",
        },
        {
            content: "The screen names who chose it",
            trigger:
                '.o_field_widget[name="p3_check_record_info"]:contains("Elegido por Marta Gerente")',
        },
    ],
});
