/* Spec specs/website_storefront.md, acceptance test 24: acceptance test 10 through the
 * browser on W1 in es_DO. A guest buys P1, asks for a tax credit invoice for a new
 * company, accepts the terms and pays by wire transfer (R15-R17, R19, R25, R27). */
import * as tourUtils from "@website_sale/js/tours/tour_utils";
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("l10n_do_ecf_website_sale_tour", {
    steps: () => [
        {
            content: "Add the chair to the cart",
            trigger: "#product_detail form #add_to_cart",
            run: "click",
        },
        tourUtils.goToCart(),
        {
            content: "Check out (links carry the /es_DO prefix)",
            trigger: 'a[name="website_sale_main_button"][href*="/shop/checkout"]',
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Choose the Dominican Republic",
            trigger: "#o_country_id",
            run: "selectByLabel Dominican Republic",
        },
        ...[
            ["name", "Ana Prueba"],
            ["email", "ana@cliente.test"],
            ["phone", "+1 809 555 0199"],
            ["street", "Calle Prueba 5"],
            ["city", "Santo Domingo"],
            ["zip", "10101"],
        ].map(([field, value]) => ({
            content: `Address: ${field}`,
            trigger: `form.address_autoformat input[name=${field}]`,
            run: `edit ${value}`,
        })),
        {
            content: "Save the address",
            trigger: "a[name='website_sale_main_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Continue from the delivery step to the fiscal receipt",
            trigger: "a[name='website_sale_main_button'][href*='/shop/fiscal_receipt']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The step is in Spanish",
            trigger: "h3:contains('Comprobante fiscal')",
        },
        {
            content: "The consumer invoice is pre-selected",
            trigger: "input[name=receipt_kind][value='32']:checked",
        },
        {
            content: "Choose the tax credit invoice",
            trigger: "label:contains('Factura de crédito fiscal (e-CF 31)')",
            run: "click",
        },
        {
            content: "The RNC field is shown, in Spanish",
            trigger: "label[for=l10n_do_ecf_credit_vat]:contains('RNC o cédula')",
        },
        {
            content: "Enter the RNC",
            trigger: "input[name=credit_vat]",
            run: "edit 1-99-00700-1",
        },
        {
            content: "Enter the legal name",
            trigger: "label[for=l10n_do_ecf_credit_name]:contains('Razón social')",
        },
        {
            content: "Legal name",
            trigger: "input[name=credit_name]",
            run: "edit Ferretería Ejemplo SRL",
        },
        {
            content: "Continue to the payment",
            trigger: "a[name='website_sale_main_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The payment step shows ITBIS as its own row",
            trigger: "tr[name=l10n_do_ecf_tax_group] td:contains('ITBIS')",
        },
        {
            content: "The payment step has the terms checkbox (R27)",
            trigger: "#website_sale_tc_checkbox",
            run: "click",
        },
        {
            content: "Choose the wire transfer",
            trigger:
                'input[name="o_payment_radio"][data-payment-method-code="wire_transfer"]',
            run: "click",
        },
        ...tourUtils.pay({expectUnloadPage: true, waitFinalizeYourPayment: true}),
        {
            content: "The confirmation page names the fiscal receipt, in Spanish (R25)",
            trigger:
                ".o_l10n_do_ecf_receipt_line:contains('Comprobante fiscal: factura de crédito fiscal (e-CF 31) para RNC 199007001, Ferretería Ejemplo SRL')",
            timeout: 30000,
            run() {
                // Leave the page, which polls the payment status.
                window.location.href = "/contactus";
            },
            expectUnloadPage: true,
        },
        {
            content: "Left the confirmation page",
            trigger: "#wrap",
        },
    ],
});
