/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import "@pos_online_payment/app/services/pos_store";
import {PosStore} from "@point_of_sale/app/services/pos_store";
import {patch} from "@web/core/utils/patch";

patch(PosStore.prototype, {
    async setup() {
        // Per order: what the waiting popup says about its crypto payment.
        this.btcpayOnlinePaymentNotices = {};
        return await super.setup(...arguments);
    },
    /**
     * R112, R114: keep what the server says about the latest crypto payment
     * of the order. The server is asked when the cashier asks for an online
     * payment and on each bus notification of the order.
     *
     * @override
     */
    processOnlinePaymentsDataFromServer(order, opData) {
        if (order && opData) {
            this.btcpayOnlinePaymentNotices = {
                ...this.btcpayOnlinePaymentNotices,
                [order.id]: opData.btcpay_notice || "",
            };
        }
        return super.processOnlinePaymentsDataFromServer(...arguments);
    },
});
