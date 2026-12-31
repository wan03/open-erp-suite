# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import pytz

from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    charge_invoice_policy = fields.Selection(
        related="company_id.charge_invoice_policy", readonly=False
    )
    charge_product_id = fields.Many2one(
        related="company_id.charge_product_id", readonly=False
    )
    charge_product_tax_ids = fields.Many2many(
        "account.tax",
        string="Taxes of the charge product",
        compute="_compute_charge_product_taxes",
    )
    charge_product_without_tax = fields.Boolean(
        compute="_compute_charge_product_taxes"
    )
    charge_default_validity_days = fields.Integer(
        related="company_id.charge_default_validity_days", readonly=False
    )
    charge_reminder_auto = fields.Boolean(
        related="company_id.charge_reminder_auto", readonly=False
    )
    charge_reminder_days = fields.Char(
        related="company_id.charge_reminder_days", readonly=False
    )
    charge_reminder_before_expiry_days = fields.Integer(
        related="company_id.charge_reminder_before_expiry_days", readonly=False
    )
    charge_customer_receipt = fields.Boolean(
        related="company_id.charge_customer_receipt", readonly=False
    )
    charge_paid_activity = fields.Boolean(
        related="company_id.charge_paid_activity", readonly=False
    )
    charge_expired_activity = fields.Boolean(
        related="company_id.charge_expired_activity", readonly=False
    )
    charge_accounting_user_id = fields.Many2one(
        related="company_id.charge_accounting_user_id", readonly=False
    )
    charge_policy_chosen_text = fields.Char(compute="_compute_charge_policy_chosen")

    @api.depends("charge_product_id", "company_id")
    def _compute_charge_product_taxes(self):
        """R60: the product's taxes, and a warning when it has none."""
        for settings in self:
            taxes = settings.charge_product_id.sudo().taxes_id.filtered(
                lambda tax, c=settings.company_id: tax.company_id in c.parent_ids
            )
            settings.charge_product_tax_ids = taxes
            settings.charge_product_without_tax = bool(
                settings.charge_product_id and not taxes
            )

    @api.depends("company_id", "charge_invoice_policy")
    def _compute_charge_policy_chosen(self):
        """R56: "Chosen by <user> on <date>"."""
        for settings in self:
            change = settings.company_id._charge_last_policy_change()
            if not change:
                settings.charge_policy_chosen_text = False
                continue
            tz = pytz.timezone(self.env.user.tz or "UTC")
            local = pytz.utc.localize(change.change_date).astimezone(tz)
            lang = self.env["res.lang"]._get_data(code=self.env.lang or "en_US")
            date_format = (lang and lang.date_format) or "%m/%d/%Y"
            settings.charge_policy_chosen_text = self.env._(
                "Chosen by %(user)s on %(date)s",
                user=change.user_id.name,
                date=local.strftime(date_format),
            )

    def action_charge_policy_history(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "payment_charge_request.action_payment_charge_policy_change"
        )
        action["domain"] = [("company_id", "=", self.company_id.id)]
        return action
