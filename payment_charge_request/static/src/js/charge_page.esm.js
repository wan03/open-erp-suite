/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * The public page of a charge (specs/payment_charge_request.md, R43, R47).
 */
import {Interaction} from "@web/public/interaction";
import {PaymentForm} from "@payment/interactions/payment_form";
import {patch} from "@web/core/utils/patch";
import {registry} from "@web/core/registry";

export class ChargePage extends Interaction {
    static selector = ".o_charge_root";

    start() {
        // R47: one "opened" signal per page load, sent by the script so that
        // link previews (which do not run scripts) are not counted.
        const url = this.el.dataset.seenUrl;
        if (url) {
            fetch(url, {method: "POST", keepalive: true, credentials: "same-origin"});
        }
    }
}

registry.category("public.interactions").add("payment_charge_request.page", ChargePage);

patch(PaymentForm.prototype, {
    /**
     * R43: on a charge that allows partial payments, the amount is the one the
     * customer typed; the server checks it against the charge.
     *
     * @override
     */
    _prepareTransactionRouteParams() {
        const params = super._prepareTransactionRouteParams(...arguments);
        const input = document.querySelector("#o_charge_amount");
        if (input && this.el.closest(".o_charge_root")) {
            params.amount = parseFloat(input.value);
        }
        return params;
    },
});
