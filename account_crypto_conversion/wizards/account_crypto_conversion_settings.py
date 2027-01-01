# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The company switches of R56 and R62, for crypto treasury
administrators."""

from odoo import api, fields, models
from odoo.exceptions import AccessError


class AccountCryptoConversionSettings(models.TransientModel):
    _name = "account.crypto.conversion.settings"
    _description = "Conversion settings"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    crypto_live_conversions = fields.Boolean(string="Allow real conversions")
    crypto_two_person = fields.Boolean(string="Require approval by a second person")
    admin_count = fields.Integer(compute="_compute_admin_count")
    pending_request_count = fields.Integer(compute="_compute_admin_count")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        company = self.env["res.company"].browse(
            values.get("company_id") or self.env.company.id
        )
        values.update(
            {
                "crypto_live_conversions": company.crypto_live_conversions,
                "crypto_two_person": company.crypto_two_person,
            }
        )
        return values

    @api.depends("company_id")
    def _compute_admin_count(self):
        group = self.env.ref("account_crypto_conversion.group_crypto_admin").sudo()
        for wizard in self:
            wizard.admin_count = len(
                group.all_user_ids.filtered(
                    lambda user, wizard=wizard: user.active
                    and wizard.company_id in user.company_ids
                )
            )
            company = wizard.company_id.sudo()
            wizard.pending_request_count = company.pending_request_count

    def action_save(self):
        self.ensure_one()
        if not self.env["account.crypto.change.request"]._crypto_is_admin():
            raise AccessError(
                self.env._("Only crypto treasury administrators change these settings.")
            )
        company = self.company_id
        before = company.sudo().pending_request_count
        company.sudo().write(
            {
                "crypto_live_conversions": self.crypto_live_conversions,
                "crypto_two_person": self.crypto_two_person,
            }
        )
        company.invalidate_recordset(["pending_request_count"])
        if company.sudo().pending_request_count > before:
            request = (
                self.env["account.crypto.change.request"]
                .sudo()
                .search(
                    [("res_model", "=", "res.company"), ("res_id", "=", company.id)],
                    order="id desc",
                    limit=1,
                )
            )
            return request._crypto_pending_notification()
        return {"type": "ir.actions.act_window_close"}
