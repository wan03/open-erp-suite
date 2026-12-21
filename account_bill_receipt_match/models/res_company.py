# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

RECHECK_FIELDS = ("receipt_match_tolerance", "receipt_match_check_service")


class ResCompany(models.Model):
    _inherit = "res.company"

    receipt_match_tolerance = fields.Float(
        string="Over-billing tolerance (%)",
        digits=(16, 2),
        default=0.0,
        help="Percentage of the received quantity that a vendor may bill on top "
        "of what was received before the bill is put on hold.",
    )
    receipt_match_check_service = fields.Boolean(
        string="Check service lines",
        default=False,
        help="Also compare billed services with the received quantity typed on "
        "the purchase order line.",
    )

    @api.constrains("receipt_match_tolerance")
    def _check_receipt_match_tolerance(self):
        """R38: the tolerance is a percentage between 0 and 100."""
        for company in self:
            if not 0.0 <= company.receipt_match_tolerance <= 100.0:
                raise ValidationError(
                    self.env._(
                        "The over-billing tolerance must be between 0 and 100 %%. "
                        "%(company)s has %(value)s.",
                        company=company.display_name,
                        value=company.receipt_match_tolerance,
                    )
                )

    def write(self, vals):
        changed = self.browse()
        if any(fname in vals for fname in RECHECK_FIELDS):
            changed = self.filtered(
                lambda company: any(
                    fname in vals and company[fname] != vals[fname]
                    for fname in RECHECK_FIELDS
                )
            )
        res = super().write(vals)
        if changed:
            changed._receipt_match_recheck_open_bills()
        return res

    def _receipt_match_recheck_open_bills(self):
        """R39: recheck the open vendor bills of these companies.

        Paid, in-payment and reversed bills keep their state until their next
        trigger or a manual recheck.
        """
        moves = (
            self.env["account.move"]
            .sudo()
            .search(
                [
                    ("company_id", "in", self.ids),
                    ("move_type", "=", "in_invoice"),
                    ("state", "=", "posted"),
                    ("payment_state", "in", ("not_paid", "partial", "blocked")),
                    ("line_ids.purchase_line_id", "!=", False),
                ]
            )
        )
        moves._receipt_recheck()
