/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {OnlinePaymentPopup} from "@pos_online_payment/app/components/popups/online_payment_popup/online_payment_popup";
import {patch} from "@web/core/utils/patch";
import {usePos} from "@point_of_sale/app/hooks/pos_hook";
import {useState} from "@odoo/owl";

patch(OnlinePaymentPopup.prototype, {
    setup() {
        super.setup(...arguments);
        this.btcpayPos = useState(usePos());
    },
    /**
     * R112, R114: the text about the crypto payment of the order, if any.
     *
     * @returns {String}
     */
    get btcpayNotice() {
        const order = this.btcpayPos.getOrder();
        return (order && this.btcpayPos.btcpayOnlinePaymentNotices[order.id]) || "";
    },
});
