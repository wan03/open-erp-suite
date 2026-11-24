/* Spec specs/l10n_do_ecf.md, acceptance tests 4, 9 and 15 as one user journey:
 * create an invoice, confirm it, see DGII's verdict and the security code, print. */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

registry.category("web_tour.tours").add("l10n_do_ecf_invoice_tour", {
    url: "/odoo/invoicing/new",
    steps: () => [
        {
            content: "Set the customer",
            trigger: 'div.o_field_widget[name="partner_id"] input',
            run: "edit Comprador Tour",
        },
        {
            content: "Pick the customer",
            trigger: '.ui-menu-item a:contains("Comprador Tour SRL")',
            run: "click",
        },
        {
            content: "The e-CF type is proposed from the customer",
            trigger:
                'div.o_field_widget[name="l10n_latam_document_type_id"] input:value("(31) Factura de Crédito Fiscal Electrónica")',
        },
        {
            content: "Add a line",
            trigger:
                'div[name="invoice_line_ids"] .o_field_x2many_list_row_add a:contains("Add a line")',
            run: "click",
        },
        {
            content: "Describe the line",
            trigger:
                'div[name="invoice_line_ids"] .o_selected_row .o_field_widget[name="name"] .o_input',
            run: "edit Servicio de prueba",
        },
        {
            content: "Set the price",
            trigger:
                'div[name="invoice_line_ids"] .o_selected_row .o_field_widget[name="price_unit"] input',
            run: "edit 100",
        },
        ...stepUtils.saveForm(),
        {
            content: "Confirm the invoice",
            trigger: 'button[name="action_post"]:contains("Confirm")',
            run: "click",
        },
        {
            content: "DGII accepted the e-CF",
            trigger:
                'div.o_field_widget[name="l10n_do_ecf_state"]:contains("Accepted")',
        },
        {
            content: "The e-NCF is shown",
            trigger:
                'div.o_field_widget[name="l10n_do_ecf_encf"]:contains("E310000000001")',
        },
        {
            content: "The security code is shown",
            trigger: 'div.o_field_widget[name="l10n_do_ecf_security_code"] span',
            run() {
                const code = this.anchor.textContent.trim();
                if (code.length !== 6) {
                    throw new Error(`Unexpected security code "${code}"`);
                }
            },
        },
        {
            content: "The invoice can be printed",
            trigger: 'button[name="action_print_pdf"]:contains("Print")',
        },
    ],
});
