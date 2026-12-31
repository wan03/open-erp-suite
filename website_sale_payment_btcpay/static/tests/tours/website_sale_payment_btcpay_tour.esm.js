/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* Acceptance test 102 (R10, R40, R41; M9): a visitor buys a service in the
 * Spanish-speaking shop and pays with Bitcoin Lightning. After BTCPay reports the
 * payment, the visitor reaches the order confirmation page, which says that the
 * network is confirming it. Run on a desktop and on a phone-sized screen. */
registry.category("web_tour.tours").add("website_sale_payment_btcpay_shop", {
    steps: () => [
        {
            content: "Add the service to the cart",
            trigger: "#add_to_cart",
            run: "click",
        },
        {
            content: "The cart has it",
            trigger: ".toast-body:contains('Asesoría en línea')",
        },
        {
            content: "Go to the checkout",
            trigger: "body",
            run: "goToUrl /shop/checkout",
            expectUnloadPage: true,
        },
        {
            content: "Country: Dominican Republic",
            trigger: "select#o_country_id",
            run() {
                const option = this.anchor.querySelector("option[code='DO']");
                if (this.anchor.value !== option.value) {
                    this.anchor.value = option.value;
                    this.anchor.dispatchEvent(new Event("change", {bubbles: true}));
                }
            },
        },
        {
            content: "Name",
            trigger: "form.address_autoformat input[name=name]",
            run: "edit Pedro Visitante",
        },
        {
            content: "Email",
            trigger: "form.address_autoformat input[name=email]",
            run: "edit pedro@ejemplo.test",
        },
        {
            content: "Phone",
            trigger: "form.address_autoformat input[name=phone]",
            run: "edit +1 809 555 0102",
        },
        {
            content: "Street",
            trigger: "form.address_autoformat input[name=street]",
            run: "edit Calle Ficticia 2",
        },
        {
            content: "City",
            trigger: "form.address_autoformat input[name=city]",
            run: "edit Santiago",
        },
        {
            content: "Postal code",
            trigger: "form.address_autoformat input[name=zip]",
            run: "edit 51000",
        },
        {
            content: "Save the address",
            trigger: "a[name='website_sale_main_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Go to the payment step",
            trigger: "body",
            run: "goToUrl /shop/payment",
            expectUnloadPage: true,
        },
        {
            content: "Lightning is offered with its line, in Spanish",
            trigger:
                "#o_payment_form .o_btcpay_coin_line:contains('Pago instantáneo con una billetera Lightning')",
        },
        {
            content: "Choose Bitcoin Lightning",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='btcpay_btc_ln']",
            run: "click",
        },
        {
            content: "Pay",
            trigger: "button[name='o_payment_submit_button']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "On the confirmation page, the network is confirming the payment",
            trigger:
                ".o_btcpay_shop_status:contains('Recibimos su pago en Bitcoin Lightning. La red lo está confirmando')",
            timeout: 60000,
        },
        {
            content: "The page is in Spanish",
            trigger: "html[lang^='es'] .o_btcpay_shop_status",
        },
    ],
});
