/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as PaymentScreen from "@point_of_sale/../tests/pos/tours/utils/payment_screen_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";
import {registry} from "@web/core/registry";

/* The cashier asks for an online payment of the open order PO1, whose crypto
 * payment is already known to the server: the waiting popup tells the cashier
 * what happened, and goes on waiting. */
function askOnlinePayment() {
    return [
        Chrome.startPoS(),
        ProductScreen.clickPayButton(),
        PaymentScreen.clickPaymentMethod("Pago en línea"),
        PaymentScreen.selectedPaymentlineHas("Pago en línea", "590.00"),
        PaymentScreen.validateButtonIsHighlighted(true),
        PaymentScreen.clickValidate(),
        {
            content: "The waiting popup shows the QR code and the amount",
            trigger: ".modal .modal-body .amount",
        },
    ].flat();
}

/* R112 */
registry.category("web_tour.tours").add("pos_online_payment_btcpay_till_pending", {
    steps: () =>
        [
            askOnlinePayment(),
            {
                content:
                    "The popup says that the customer paid and the network confirms",
                trigger:
                    ".modal .o_btcpay_pos_notice:contains('El cliente pagó en Bitcoin Lightning; esperando confirmación de la red.')",
            },
            {
                content: "It goes on waiting: the order is not validated",
                trigger: ".modal:not(:has(.receipt-screen))",
            },
        ].flat(),
});

/* R114 */
registry.category("web_tour.tours").add("pos_online_payment_btcpay_till_expired", {
    steps: () =>
        [
            askOnlinePayment(),
            {
                content: "The popup says that the crypto payment expired without money",
                trigger:
                    ".modal .o_btcpay_pos_notice:contains('El pago en cripto venció sin recibir dinero.')",
            },
        ].flat(),
});
