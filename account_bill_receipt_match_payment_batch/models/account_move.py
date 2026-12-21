# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

# Order states in which the bank may already have the payment (R50).
SENT_STATES = ("open", "generated", "uploaded")


class AccountMove(models.Model):
    _inherit = "account.move"

    def create_account_payment_line(self):
        """R45: refuse the whole selection when one bill is on receipt hold,
        before any payment order or payment line is created."""
        self._receipt_check_payable()
        return super().create_account_payment_line()

    def _receipt_hold_note_extra(self):
        """R50: name the payment orders that already hold this bill."""
        extra = super()._receipt_hold_note_extra()
        orders = self.line_ids.payment_line_ids.order_id.filtered(
            lambda order: order.state != "cancel"
        )
        if not orders:
            return extra
        states = dict(orders._fields["state"]._description_selection(self.env))
        extra.append(
            self.env._(
                "This bill is in payment orders: %s.",
                ", ".join(
                    f"{order.name} ({states.get(order.state, order.state)})"
                    for order in orders.sorted("id")
                ),
            )
        )
        sent = orders.filtered(lambda order: order.state in SENT_STATES)
        if sent:
            extra.append(
                self.env._(
                    "Payment orders %s are already confirmed: the payment may be on "
                    "its way to the bank. Check it with the bank.",
                    ", ".join(sent.sorted("id").mapped("name")),
                )
            )
        return extra
