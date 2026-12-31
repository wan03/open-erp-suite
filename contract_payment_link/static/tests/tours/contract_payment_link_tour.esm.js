/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Journeys of specs/payment_btcpay_coins.md, section 15.12 (M7):
 * - test 97 and 92 (R129, R123): the customer opens the contract in the
 *   portal, reads how it is paid and pays the open invoice from it;
 * - test 97 (R120, R128): a billing user sends a payment link by hand.
 */
import {registry} from "@web/core/registry";

const tours = registry.category("web_tour.tours");

tours.add("contract_payment_link_portal", {
    steps: () => [
        {
            content: "The contract says how it is paid",
            trigger:
                "#contract_payment_link:contains(Forma de pago: enlace con cada factura)",
        },
        {
            content: "Pay the open invoice",
            trigger: "#contract_payment_link a.o_contract_link_pay:contains(Pagar)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The invoice's payment form offers the company's provider",
            trigger: "#pay_with .o_payment_form:has([data-provider-code=none])",
        },
    ],
});

tours.add("contract_payment_link_backend", {
    steps: () => [
        {
            content: "Open the invoicing tab",
            trigger: ".o_notebook .nav-link[name=invoicing]",
            run: "click",
        },
        {
            content: "The contract is paid by link",
            trigger: ".o_form_view .o_field_widget[name=charge_by_link] input:checked",
        },
        {
            content: "The option has its Spanish label",
            trigger:
                ".o_form_view label:contains(Enviar enlace de pago con cada factura)",
        },
        {
            content: "Send a payment link by hand",
            trigger: ".o_form_view button[name=action_charge_send_link]",
            run: "click",
        },
        {
            content: "The link is queued",
            trigger: ".o_notification:contains(Enlaces de pago en cola: 1)",
        },
    ],
});
