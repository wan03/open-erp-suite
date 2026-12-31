# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import fields, models


class ResCompany(models.Model):
    _name = "res.company"
    _inherit = ["res.company", "account.crypto.protected.mixin"]

    crypto_live_conversions = fields.Boolean(
        string="Allow real conversions",
        help="Off by default. While off, no order reaches any exchange (R56).",
    )
    crypto_two_person = fields.Boolean(
        string="Require approval by a second person",
        help="While on, changes of protected settings wait for another crypto "
        "treasury administrator (R62).",
    )

    def _crypto_protected_fields(self):
        return ["crypto_live_conversions", "crypto_two_person"]

    def _crypto_filter_protected(self, diff):
        # turning the two-person rule on is immediate; only turning it off
        # waits for approval (R62)
        if diff.get("crypto_two_person"):
            diff = dict(diff)
            diff.pop("crypto_two_person")
            self.env["account.crypto.change.request"]._crypto_log_change(
                self, {"crypto_two_person": True}
            )
        return diff

    def _crypto_change_company(self):
        self.ensure_one()
        return self

    def write(self, vals):
        if len(self) > 1 and set(vals) & set(self._crypto_protected_fields()):
            for company in self:
                company.write(vals)
            return True
        if len(self) == 1:
            vals = self._crypto_guarded_write(vals)
            if not vals:
                return True
        return super().write(vals)
