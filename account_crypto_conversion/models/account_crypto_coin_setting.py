# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class AccountCryptoCoinSetting(models.Model):
    """R45: "Al recibir" may now be "Convertir"; a protected setting (R62)."""

    _name = "account.crypto.coin.setting"
    _inherit = ["account.crypto.coin.setting", "account.crypto.protected.mixin"]

    on_receipt = fields.Selection(
        selection_add=[("convert", "Convert")], ondelete={"convert": "set default"}
    )

    def _crypto_protected_fields(self):
        return ["on_receipt"]

    @api.model_create_multi
    def create(self, vals_list):
        """Creating a setting already set to convert is a protected change
        too: the setting is created as "hold" and the change waits when it
        must."""
        later = []
        for vals in vals_list:
            if vals.get("on_receipt") == "convert" and not self.env.context.get(
                "crypto_change_apply"
            ):
                later.append(True)
                vals["on_receipt"] = "hold"
            else:
                later.append(False)
        records = super().create(vals_list)
        for record, convert in zip(records, later, strict=True):
            if convert:
                record.write({"on_receipt": "convert"})
        return records

    def write(self, vals):
        if len(self) > 1 and "on_receipt" in vals:
            for record in self:
                record.write(vals)
            return True
        if len(self) == 1:
            vals = self._crypto_guarded_write(vals)
            if not vals:
                return True
        return super().write(vals)

    @api.model
    def _crypto_on_receipt(self, company, coin):
        setting = self.sudo().search(
            [("company_id", "=", company.id), ("coin_id", "=", coin.id)], limit=1
        )
        return setting.on_receipt or "hold"
