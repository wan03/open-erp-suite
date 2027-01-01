# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from odoo import models

STATUS_NOTIFICATION = "ONLINE_PAYMENT_STATUS"


class PosConfig(models.Model):
    _inherit = "pos.config"

    def _notify(self, *notifications, private=True):
        """R113: `pos_online_payment_self_order` reports to the self-order
        kiosk as `fail` any payment that is not done when the customer comes
        back from the provider. A BTCPay payment that the network is still
        confirming is reported as `progress` instead. This is done here, on
        the bus, because that module is not a dependency of this one."""
        if notifications and isinstance(notifications[0], str):
            if len(notifications) == 2:
                notifications = tuple(self._btcpay_progress_not_fail(notifications))
        else:
            notifications = tuple(
                tuple(self._btcpay_progress_not_fail(n)) if len(n) == 2 else n
                for n in notifications
            )
        return super()._notify(*notifications, private=private)

    def _btcpay_progress_not_fail(self, notification):
        name, message = notification
        if (
            name == STATUS_NOTIFICATION
            and isinstance(message, dict)
            and message.get("status") == "fail"
            and message.get("order_id")
        ):
            order = self.env["pos.order"].sudo().browse(message["order_id"]).exists()
            tx = order and order._btcpay_last_transaction()
            if tx and tx.state == "pending":
                message = dict(message, status="progress")
        return name, message
