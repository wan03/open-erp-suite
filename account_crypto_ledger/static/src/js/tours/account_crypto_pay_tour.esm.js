/* Spec specs/payment_crypto_treasury.md, Tour B (R36): the treasury manager
 * opens a vendor bill, clicks "Pagar con criptoactivos", picks the Binance Pay
 * place, types 200 and the price, sees the preview of W7's entry, posts, and
 * the bill shows "Pagado". */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("account_crypto_ledger_pay_tour", {
    steps: () => [
        {
            content: "Pay with crypto assets",
            trigger:
                "button[name='action_crypto_pay']:contains('Pagar con criptoactivos')",
            run: "click",
        },
        {
            content: "Pick the place",
            trigger: ".modal div[name='place_id'] input",
            run: "edit Binance",
        },
        {
            content: "Choose Binance Pay – USDT",
            trigger: ".o-autocomplete--dropdown-item:contains('Binance Pay')",
            run: "click",
        },
        {
            content: "Type the price",
            trigger: ".modal div[name='price_text'] input",
            run: "edit 1.000000",
        },
        {
            content: "Type the amount",
            trigger: ".modal div[name='amount'] input",
            run: "edit 200",
        },
        {
            content: "Type the network fee",
            trigger: ".modal div[name='fee_text'] input",
            run: "edit 1.000000",
        },
        {
            content: "Leave the field",
            trigger: ".modal div[name='quantity_text'] input",
            run: "click",
        },
        {
            content: "The quantity is computed from the amount",
            trigger: ".modal div[name='quantity_text'] input:value(200.000000)",
        },
        {
            content: "The preview shows W7's entry",
            trigger:
                ".modal .o_crypto_preview:contains('12,400.00'):contains('12,200.00'):contains('61.00')",
        },
        {
            content: "Post",
            trigger: ".modal button[name='action_post']:contains('Registrar')",
            run: "click",
        },
        {
            content: "The bill is paid",
            trigger: ".o_form_view .ribbon:contains('Pagado')",
        },
    ],
});
