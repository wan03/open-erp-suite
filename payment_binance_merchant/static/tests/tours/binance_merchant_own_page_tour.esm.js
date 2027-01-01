/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/payment_binance_pay.md, acceptance test 32 through the browser (R80,
 * R81): the customer picks Binance Pay on a payment link and lands on our own
 * page, with the amounts, a QR code drawn by our server, a button to open the
 * app and a link to Binance's web checkout. The page checks the state while it
 * is open; once the (fake) webhook marks the payment done, it goes to
 * /payment/status. */
import {registry} from "@web/core/registry";

function payWithBinance(details = true) {
    const steps = [
        {
            content: "Pick Binance Pay",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='binance_merchant']",
            run: "click",
        },
        {
            content: "Pay",
            trigger: "button[name='o_payment_submit_button']:not(:disabled)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Our own page, with the amounts (R80)",
            trigger:
                "[data-binance-pay-page]:contains('19.18699187 USDT'):contains('1,180.00')",
        },
    ];
    if (!details) {
        return steps;
    }
    return [
        ...steps,
        {
            content: "The QR code comes from our barcode route (R80)",
            trigger: "img[name='binance_qr'][src^='/report/barcode/?barcode_type=QR']",
        },
        {
            content: "The app button and the web checkout link (R80)",
            trigger:
                "a[name='binance_app'][href^='https://app.binance.com/payment/secpay']",
        },
        {
            content: "The web checkout link",
            trigger:
                "a[name='binance_web'][href='https://pay.binance.com/en/checkout/ficticio01']",
        },
        {
            content: "The countdown runs",
            trigger: "[name='binance_countdown']:not(:empty)",
        },
    ];
}

function landOnStatus() {
    return [
        {
            content: "Paid: the page goes to the payment status (R80)",
            trigger: "body:contains('Your payment has been processed')",
            timeout: 30000,
        },
    ];
}

function rect(selector) {
    const element = document.querySelector(selector);
    if (!element) {
        throw new Error(`${selector} is missing`);
    }
    return element.getBoundingClientRect();
}

registry.category("web_tour.tours").add("payment_binance_merchant_own_page_tour", {
    steps: () => [
        ...payWithBinance(),
        {
            content: "On a wide screen the QR code comes first, beside the buttons",
            trigger: "img[name='binance_qr']",
            run() {
                const qr = rect("[name='binance_qr_block']");
                const app = rect("[name='binance_app_block']");
                if (!(qr.left < app.left)) {
                    throw new Error("The QR code is not first on a wide screen");
                }
            },
            // The page leaves for /payment/status once the webhook is in.
            expectUnloadPage: true,
        },
        ...landOnStatus(),
    ],
});

registry
    .category("web_tour.tours")
    .add("payment_binance_merchant_own_page_phone_tour", {
        steps: () => [
            ...payWithBinance(),
            {
                content:
                    "On a phone the app button comes first, the QR code second (R81)",
                trigger: "img[name='binance_qr']",
                run() {
                    const qr = rect("[name='binance_qr_block']");
                    const app = rect("[name='binance_app_block']");
                    if (!(app.top < qr.top)) {
                        throw new Error("The app button is not above the QR code");
                    }
                    if (window.innerWidth > 576) {
                        throw new Error("The tour is not on a phone-sized screen");
                    }
                },
                expectUnloadPage: true,
            },
            ...landOnStatus(),
        ],
    });

registry
    .category("web_tour.tours")
    .add("payment_binance_merchant_own_page_expired_tour", {
        steps: () => [
            ...payWithBinance(false),
            {
                content: "The time is up: the page says so (M20)",
                trigger:
                    "[name='binance_expired']:not(.d-none):contains('The time to pay this order has ended')",
                timeout: 20000,
            },
            {
                content: "It links back to the document",
                trigger: "[name='binance_expired'] a[name='binance_back'][href]",
            },
        ],
    });
