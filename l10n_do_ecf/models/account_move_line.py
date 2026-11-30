from odoo import models


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    def _l10n_do_ecf_computation_key(self):
        """The taxes engine's computation key that Community stores in
        extra_tax_data, e.g. "global_discount,7" for a line added by the sales
        order's discount wizard."""
        self.ensure_one()
        data = self.extra_tax_data
        if not isinstance(data, dict):
            return ""
        return data.get("computation_key") or ""

    def _l10n_do_ecf_adjustment_kind(self):
        """R104: "discount" or "surcharge" when this product line is a global
        adjustment of the e-CF, else False. Down-payment deductions never are
        (Q30)."""
        self.ensure_one()
        if self.display_type != "product":
            return False
        key = self._l10n_do_ecf_computation_key()
        if key.startswith("down_payment") or (
            "is_downpayment" in self._fields and self.is_downpayment
        ):
            return False
        if key.startswith("global_discount"):
            return "discount"
        kind = self.product_id.l10n_do_ecf_adjustment_kind
        return kind if kind in ("discount", "surcharge") else False
