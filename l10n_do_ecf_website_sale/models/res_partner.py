import re

from odoo import api, models


class ResPartner(models.Model):
    _inherit = "res.partner"

    @api.model
    def _l10n_do_ecf_ws_digits(self, value):
        return re.sub(r"\D", "", value or "")

    @api.model
    def _l10n_do_ecf_ws_is_valid_buyer_id(self, digits):
        """Terms, "Buyer ID": 9 (RNC) or 11 (cédula) digits that base_vat's check
        for DO accepts."""
        return bool(
            digits
            and digits.isdigit()
            and len(digits) in (9, 11)
            and self.check_vat_do(digits)
        )

    def _l10n_do_ecf_ws_valid_buyer_id(self):
        """The partner's buyer ID if it is valid, else an empty string."""
        self.ensure_one()
        digits = self._l10n_do_ecf_ws_digits(self.vat)
        return digits if self._l10n_do_ecf_ws_is_valid_buyer_id(digits) else ""

    def _l10n_do_ecf_ws_has_posted_invoices(self):
        self.ensure_one()
        return bool(
            self.env["account.move"]
            .sudo()
            .search_count(
                [
                    ("commercial_partner_id", "=", self.commercial_partner_id.id),
                    ("state", "=", "posted"),
                    ("move_type", "in", ("out_invoice", "out_refund")),
                ],
                limit=1,
            )
        )
