/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * specs/payment_btcpay_coins.md, acceptance test 105 (R132, R134): the
 * customer's portal user buys a contract product whose template is paid by a
 * link, sees that later periods are paid by a link sent by email, and pays by
 * wire transfer without being asked to save a payment method. */
import * as tourUtils from "@website_sale/js/tours/tour_utils";
import {registry} from "@web/core/registry";

const LINK_TEXT = "You will pay each period with a link that we will email to you.";

registry.category("web_tour.tours").add("website_sale_contract_payment_link_tour", {
    steps: () => [
        {
            content: "The product page says how later periods are paid (R134)",
            trigger: `.o_website_sale_contract_recurrence:contains('${LINK_TEXT}')`,
        },
        {
            content: "Add Plan Enlace mensual to the cart",
            trigger: "#product_detail form #add_to_cart",
            run: "click",
        },
        tourUtils.goToCart(),
        {
            content: "The cart line says it too (R134)",
            trigger: `#cart_products .o_website_sale_contract_recurrence:contains('${LINK_TEXT}')`,
        },
        {
            content: "Check out",
            trigger: "a[name='website_sale_main_button'][href*='/shop/checkout']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Go on to the payment step",
            trigger: "a[name='website_sale_main_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Wire transfer is offered (R132)",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='wire_transfer']",
        },
        {
            content: "Nothing says the payment method will be saved (R132)",
            trigger: "body:not(:has(.o_website_sale_contract_token_notice))",
        },
        {
            content: "Choose wire transfer",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='wire_transfer']",
            run: "click",
        },
        {
            content: "Wire transfer is chosen",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='wire_transfer']:checked",
        },
        {
            content: "Wire transfer asks nothing about saving (R132)",
            trigger: "body:not(:has(input[name='o_payment_tokenize_checkbox']:visible))",
        },
        ...tourUtils.pay({expectUnloadPage: true, waitFinalizeYourPayment: true}),
        {
            content: "The order is waiting for the transfer",
            trigger: ".oe_cart [name='order_confirmation']",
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
