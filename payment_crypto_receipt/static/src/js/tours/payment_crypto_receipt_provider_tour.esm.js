/* Spec specs/payment_crypto_treasury.md, R41: on the payment provider's form,
 * the tab "Criptoactivos" maps a coin and network to a place. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("payment_crypto_receipt_provider_tour", {
    steps: () => [
        {
            content: "Open the tab Criptoactivos",
            trigger: ".o_notebook a.nav-link:contains('Criptoactivos')",
            run: "click",
        },
        {
            content: "The rows already there",
            trigger: "div[name='crypto_place_ids'] td:contains('BTC:lightning')",
        },
        {
            content: "Add a row",
            trigger: "div[name='crypto_place_ids'] .o_field_x2many_list_row_add a",
            run: "click",
        },
        {
            content: "Pick the crypto asset",
            trigger:
                "div[name='crypto_place_ids'] .o_selected_row div[name='coin_id'] input",
            run: "edit BTC",
        },
        {
            content: "Choose BTC",
            trigger: ".o-autocomplete--dropdown-item:contains('BTC')",
            run: "click",
        },
        {
            content: "Open the networks",
            trigger:
                "div[name='crypto_place_ids'] .o_selected_row div[name='network'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Choose the bitcoin network",
            trigger: ".o_select_menu_item:contains('Bitcoin')",
            run: "click",
        },
        {
            content: "Pick the place",
            trigger:
                "div[name='crypto_place_ids'] .o_selected_row div[name='place_id'] input",
            run: "edit Billetera",
        },
        {
            content: "Choose Billetera BTCPay – BTC",
            trigger: ".o-autocomplete--dropdown-item:contains('Billetera BTCPay')",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Saved: the key is shown",
            trigger:
                ".o_form_saved div[name='crypto_place_ids'] td:contains('BTC:bitcoin')",
        },
    ],
});
