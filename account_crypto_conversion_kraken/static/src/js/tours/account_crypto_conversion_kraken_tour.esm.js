/* Spec specs/payment_crypto_treasury.md, R72 and R64: on a Kraken exchange
 * account, "Actualizar mercados" shows the Kraken asset of each place, the
 * market, the minimums and the status; "Verificar permisos" reads the key's
 * permissions. Spanish labels are checked. */
import {registry} from "@web/core/registry";

registry
    .category("web_tour.tours")
    .add("account_crypto_conversion_kraken_markets_tour", {
        steps: () => [
            {
                content: "The connector is Kraken",
                trigger: ".o_form_view div[name='connector'] input:value('Kraken')",
            },
            {
                content: "Refresh the markets",
                trigger:
                    "button[name='action_kraken_refresh_markets']:contains('Actualizar mercados')",
                run: "click",
            },
            {
                content: "Open the Kraken markets",
                trigger: ".o_notebook a.nav-link:contains('Mercados de Kraken')",
                run: "click",
            },
            {
                content: "The columns are in Spanish",
                trigger:
                    ".o_field_widget[name='kraken_market_ids'] th:contains('Activo en Kraken')",
            },
            {
                content: "The minimum quantity column",
                trigger:
                    ".o_field_widget[name='kraken_market_ids'] th:contains('Cantidad mínima')",
            },
            {
                content: "The BTC place has its market, online",
                trigger:
                    ".o_field_widget[name='kraken_market_ids'] tr.o_data_row:contains('XBTUSD'):contains('XXBT'):contains('En línea'):contains('0.00005000 BTC')",
            },
            {
                content: "Check the key's permissions",
                trigger:
                    "button[name='action_check_access']:contains('Verificar permisos')",
                run: "click",
            },
            {
                content: "Open the access check",
                trigger: ".o_notebook a.nav-link:contains('Verificación de permisos')",
                run: "click",
            },
            {
                content: "The check passed",
                trigger:
                    ".o_form_view div[name='access_detail']:contains('modify-trades')",
            },
        ],
    });
