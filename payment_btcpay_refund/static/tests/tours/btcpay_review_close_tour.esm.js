/* Copyright 2026 open-erp-suite contributors
 * License GPL-3.0 or later (https://www.gnu.org/licenses/gpl). */
import {registry} from "@web/core/registry";

/* Issue #288 (question 3): the claim link of a refund was never used. A billing
 * administrator writes a note, closes the review by hand and confirms after the
 * warning that the link may still pay. */
registry.category("web_tour.tours").add("payment_btcpay_refund_close_by_hand", {
    steps: () => [
        {
            content: "The review is being refunded through BTCPay",
            trigger:
                "button[name='action_btcpay_close_refund']:contains('Cerrar a mano')",
        },
        {
            content: "Write a note",
            trigger: "div[name='note'] textarea",
            run: "edit El cliente no reclamó el enlace",
        },
        {
            content: "Close by hand",
            trigger: "button[name='action_btcpay_close_refund']",
            run: "click",
        },
        {
            content: "The warning says the claim link may still pay",
            trigger:
                ".modal:not(.o_inactive_modal) .modal-body:contains('El enlace de reclamo del cliente sigue vigente en BTCPay y todavía puede pagar este reembolso.')",
        },
        {
            content: "Confirm",
            trigger: ".modal:not(.o_inactive_modal) .modal-footer button.btn-primary",
            run: "click",
        },
        {
            content: "The review is closed",
            trigger:
                ".o_statusbar_status button.o_arrow_button_current:contains('Cerrado')",
        },
        {
            content: "and can no longer be closed by hand",
            trigger: "body:not(:has(button[name='action_btcpay_close_refund']))",
        },
    ],
});
