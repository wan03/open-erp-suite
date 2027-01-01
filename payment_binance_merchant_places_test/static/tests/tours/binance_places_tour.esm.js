/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * specs/payment_binance_pay.md, acceptance test 33 (R100): at each place that
 * takes online payments, the customer picks Binance Pay, pays, and is sent to the
 * checkout page, which a local page stands in for. The Python test then sends
 * Binance's signed confirmation and checks the document. */
import * as wsTourUtils from "@website_sale/js/tours/tour_utils";
import {registry} from "@web/core/registry";

const BINANCE_RADIO =
    "input[name='o_payment_radio'][data-payment-method-code='binance_merchant']";

/* Pick Binance Pay in the payment form shown (page or modal), pay, and land on
 * the fake checkout. */
function payWithBinance(scope = "") {
    return [
        {
            content: "Binance Pay is offered: pick it",
            trigger: `${scope} ${BINANCE_RADIO}`,
            run: "click",
        },
        {
            content: "Pay",
            trigger: `${scope} button[name='o_payment_submit_button']:not(:disabled)`,
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "On Binance's checkout (a local page stands in for it)",
            trigger: "div[name='o_payment_status']",
            run() {
                if (!window.location.search.includes("fake_binance_checkout=1")) {
                    throw new Error(`Not on the fake checkout: ${window.location}`);
                }
            },
        },
    ];
}

function shopUntilCart() {
    return [
        {
            content: "Add the bread to the cart",
            trigger: "#product_detail form #add_to_cart",
            run: "click",
        },
        wsTourUtils.goToCart(),
        wsTourUtils.goToCheckout(),
    ];
}

function acceptTerms() {
    return {
        content: "Accept the terms (Dominican websites ask for them)",
        trigger: "#website_sale_tc_checkbox",
        run: "click",
    };
}

registry.category("web_tour.tours").add("binance_places_shop", {
    steps: () => [
        ...shopUntilCart(),
        wsTourUtils.confirmOrder(),
        acceptTerms(),
        ...payWithBinance(),
    ],
});

registry.category("web_tour.tours").add("binance_places_shop_fiscal_receipt", {
    steps: () => [
        ...shopUntilCart(),
        {
            content: "The fiscal receipt step comes before the payment",
            trigger: "a[name='website_sale_main_button'][href*='/shop/fiscal_receipt']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The consumer invoice is chosen",
            trigger: "input[name=receipt_kind][value='32']:checked",
        },
        {
            content: "No payment form yet",
            trigger: "body:not(:has(input[name='o_payment_radio']))",
        },
        {
            content: "Continue to the payment",
            trigger: "a[name='website_sale_main_button']",
            run: "click",
            expectUnloadPage: true,
        },
        acceptTerms(),
        ...payWithBinance(),
    ],
});

registry.category("web_tour.tours").add("binance_places_event", {
    steps: () => [
        {
            content: "Open the tickets",
            trigger: ".btn-primary:contains(Register)",
            run: "click",
        },
        {
            content: "One ticket",
            trigger: ".modal input.o_wevent_input_nb_tickets",
            run: "edit 1",
        },
        {
            content: "Register",
            trigger: ".modal .modal-footer button.btn-primary.a-submit",
            run: "click",
        },
        {
            content: "The attendees' form is open",
            trigger: ".modal.modal_shown.show form[id='attendee_registration']",
        },
        {
            content: "Attendee details",
            trigger:
                ".modal.show form[id='attendee_registration'] input[name*='1-name']",
            run: "edit Ana Ficticia Pérez",
        },
        {
            content: "Attendee email",
            trigger:
                ".modal.show form[id='attendee_registration'] input[name*='1-email']",
            run: "edit ana@example.do",
        },
        {
            content: "Attendee phone",
            trigger:
                ".modal.show form[id='attendee_registration'] input[name*='1-phone']",
            run: "edit +1 809 555 0101",
        },
        {
            content: "Go to the payment",
            trigger: ".modal.show form[id='attendee_registration'] button[type=submit]",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Confirm the order if the checkout asks",
            trigger: "a[href^='/shop/payment'], #website_sale_tc_checkbox",
            run() {
                const confirm = document.querySelector("a[href^='/shop/payment']");
                if (confirm) {
                    confirm.click();
                }
            },
        },
        acceptTerms(),
        ...payWithBinance(),
    ],
});

function portalPay(button, scope) {
    return [
        {
            content: "Open the payment",
            trigger: button,
            run: "click",
        },
        ...payWithBinance(scope),
    ];
}

registry.category("web_tour.tours").add("binance_places_quotation", {
    steps: () => portalPay("#o_sale_portal_paynow", ".modal"),
});

registry.category("web_tour.tours").add("binance_places_quotation_down_payment", {
    steps: () => [
        {
            content: "Open the payment",
            trigger: "#o_sale_portal_paynow",
            run: "click",
        },
        {
            content: "The down payment is offered",
            trigger: ".modal #o_sale_portal_use_amount_prepayment:contains('590.00')",
        },
        ...payWithBinance(".modal"),
    ],
});

registry.category("web_tour.tours").add("binance_places_order_link", {
    steps: () => [
        {
            content: "The link opens the payment of the order",
            trigger: ".modal.show:contains('1,180.00')",
        },
        ...payWithBinance(".modal.show"),
    ],
});

registry.category("web_tour.tours").add("binance_places_invoice", {
    steps: () => portalPay("a[data-bs-target='#pay_with']", "#pay_with"),
});

registry.category("web_tour.tours").add("binance_places_invoice_link", {
    steps: () => [
        {
            content: "The link opens the payment of the invoice",
            trigger: "#pay_with.show",
        },
        ...payWithBinance("#pay_with"),
    ],
});

registry.category("web_tour.tours").add("binance_places_overdue", {
    steps: () => payWithBinance(),
});

registry.category("web_tour.tours").add("binance_places_free_amount", {
    steps: () => payWithBinance(),
});

registry.category("web_tour.tours").add("binance_places_donation", {
    steps: () => payWithBinance(),
});

registry.category("web_tour.tours").add("binance_places_pos", {
    steps: () => payWithBinance(),
});
