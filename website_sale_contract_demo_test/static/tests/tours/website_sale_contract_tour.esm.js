/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * specs/contract_recurring_revenue.md, acceptance tests 31 and 37 through the
 * browser. Part 1: a public visitor puts Plan Básico mensual in the cart, is sent
 * to the sign-in page and reaches the payment step as alfa.portal (R39, R41,
 * R42). Part 2: the customer pays with the demo card 4242 and the confirmation
 * page links to the new contract (R43-R45, R48). */
import * as tourUtils from "@website_sale/js/tours/tour_utils";
import {registry} from "@web/core/registry";

function checkSignInPage() {
    const params = new URLSearchParams(window.location.search);
    if (
        !window.location.pathname.endsWith("/web/login") ||
        params.get("redirect") !== "/shop/checkout"
    ) {
        throw new Error(`Not the sign-in page back to checkout: ${window.location}`);
    }
}

registry.category("web_tour.tours").add("website_sale_contract_cart_tour", {
    steps: () => [
        {
            content: "The product page shows the invoicing rule (R39)",
            trigger: ".o_website_sale_contract_recurrence:contains('per month')",
        },
        {
            content: "The product page shows the renewal (R39)",
            trigger:
                ".o_website_sale_contract_recurrence:contains('Renews automatically every 1 month')",
        },
        {
            content: "Add Plan Básico mensual to the cart",
            trigger: "#product_detail form #add_to_cart",
            run: "click",
        },
        tourUtils.goToCart(),
        {
            content: "The cart shows the recurrence under the product name (R39)",
            trigger:
                "#cart_products .o_website_sale_contract_recurrence:contains('per month')",
        },
        {
            content: "No express checkout for this cart (R42)",
            trigger: "body:not(:has([name='o_express_checkout_container']))",
        },
        {
            content: "Check out",
            trigger: "a[name='website_sale_main_button'][href*='/shop/checkout']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The visitor is sent to the sign-in page, back to checkout (R41)",
            trigger: ".oe_login_form input[name='login']",
            run: checkSignInPage,
        },
        {
            content: "Login",
            trigger: ".oe_login_form input[name='login']",
            run: "edit alfa.portal",
        },
        {
            content: "Password",
            trigger: ".oe_login_form input[name='password']",
            run: "edit alfa.portal",
        },
        {
            content: "Sign in",
            trigger: ".oe_login_form button[type='submit']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Back at checkout, go on to the payment step",
            trigger: "a[name='website_sale_main_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Demo is offered (R42)",
            trigger: "input[name='o_payment_radio'][data-payment-method-code='demo']",
        },
        {
            content: "The payment method will be saved (R42)",
            trigger: ".o_website_sale_contract_token_notice",
        },
        {
            content: "No 'save my payment details' choice (R42)",
            trigger: "body:not(:has(input[name='o_payment_tokenize_checkbox']))",
        },
        {
            content: "The checkout summary shows the recurrence (R39)",
            trigger:
                "td[name='website_sale_cart_summary_product_name'] .o_website_sale_contract_recurrence:contains('per month')",
        },
    ],
});

registry.category("web_tour.tours").add("website_sale_contract_pay_tour", {
    steps: () => [
        {
            content: "From checkout, go on to the payment step",
            trigger: "a[name='website_sale_main_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The payment method will be saved (R42)",
            trigger: ".o_website_sale_contract_token_notice",
        },
        {
            content: "Choose Demo",
            trigger: "input[name='o_payment_radio'][data-payment-method-code='demo']",
            run: "click",
        },
        {
            content: "Demo card number",
            trigger: "input[name='customer_input']",
            run: "edit 4242",
        },
        ...tourUtils.pay({expectUnloadPage: true}),
        {
            content: "The payment is processed",
            trigger:
                "[name='order_confirmation']:contains('Your payment has been processed.')",
            timeout: 30000,
        },
        {
            content: "The confirmation page links to the contract (R48)",
            trigger: ".o_website_sale_contract_links a[href^='/my/contracts/']",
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
