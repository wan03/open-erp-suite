/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {PaymentPostProcessing} from "@payment/interactions/post_processing";
import {patch} from "@web/core/utils/patch";

patch(PaymentPostProcessing, {
    /**
     * R40: a BTCPay payment waiting for network confirmations is final for the
     * status page, so the customer goes on to the landing page of the flow.
     *
     * @override
     * @param {String} providerCode - The code of the provider of the transaction.
     * @returns {Set} The final states.
     */
    getFinalStates(providerCode) {
        const finalStates = super.getFinalStates(...arguments);
        if (providerCode === "btcpayserver") {
            finalStates.add("pending");
        }
        return finalStates;
    },
});
