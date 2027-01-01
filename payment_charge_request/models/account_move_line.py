# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def reconcile(self):
        """R87: an invoice paid by other means cancels its unpaid charges."""
        res = super().reconcile()
        invoices = self.move_id.filtered(lambda move: move.move_type == "out_invoice")
        if invoices:
            charges = (
                self.env["payment.charge.request"]
                .sudo()
                .search(
                    [
                        ("invoice_id", "in", invoices.ids),
                        ("is_cancelled", "=", False),
                        ("state", "in", ("issued", "sent", "opened", "expired")),
                    ]
                )
            )
            for charge in charges:
                if charge.invoice_id.payment_state in ("paid", "in_payment"):
                    charge._cancel_paid_elsewhere()
        return res
