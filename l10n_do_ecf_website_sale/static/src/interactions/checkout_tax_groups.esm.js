/* R12: after a change of delivery method, redraw the tax group rows of the order
 * summary with the values the server returns. */
import {Checkout} from "@website_sale/interactions/checkout";
import {patch} from "@web/core/utils/patch";

patch(Checkout.prototype, {
    _updateCartSummary(result, targetEl) {
        super._updateCartSummary(result, targetEl);
        const rows = result["l10n_do_ecf_website_sale.tax_group_rows"];
        const body = targetEl.querySelector('tbody[name="l10n_do_ecf_tax_groups"]');
        if (rows !== undefined && body) {
            const doc = new DOMParser().parseFromString(
                `<table><tbody>${rows}</tbody></table>`,
                "text/html"
            );
            body.replaceChildren(...doc.querySelector("tbody").children);
        }
    },
});
