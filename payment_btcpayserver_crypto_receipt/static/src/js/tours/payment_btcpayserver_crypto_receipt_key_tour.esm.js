/* Spec specs/payment_crypto_treasury.md, R49: on a BTCPay provider, the tab
 * "Criptoactivos" says that reading BTCPay needs a key with the two read
 * permissions only, and takes that key. The key is made up. */
import {registry} from "@web/core/registry";

registry
    .category("web_tour.tours")
    .add("payment_btcpayserver_crypto_receipt_key_tour", {
        steps: () => [
            {
                content: "Open the tab Criptoactivos",
                trigger: ".o_notebook a.nav-link:contains('Criptoactivos')",
                run: "click",
            },
            {
                content: "The help names the two read permissions",
                trigger:
                    ".o_notebook .tab-pane.active:contains('btcpay.store.canviewinvoices'):contains('btcpay.store.canviewwallet'):contains('Use una clave sin ningún otro permiso')",
            },
            {
                content: "The field of the read-only key",
                trigger:
                    ".o_notebook .tab-pane.active label:contains('Clave de API de solo lectura')",
            },
            {
                content: "Type the read-only key",
                trigger: "div[name='btcpay_crypto_api_key'] input",
                run: "edit clave-lectura-ejemplo-0001",
            },
            {
                content: "Save",
                trigger: ".o_form_button_save",
                run: "click",
            },
            {
                content: "Saved",
                trigger: ".o_form_saved",
            },
        ],
    });
