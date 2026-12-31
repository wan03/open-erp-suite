# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .payment_charge_policy_change import POLICIES

# R100: who may change each setting.
ACCOUNTING_FIELDS = {
    "charge_invoice_policy",
    "charge_product_id",
    "charge_accounting_user_id",
}
SALES_FIELDS = {
    "charge_default_validity_days",
    "charge_reminder_auto",
    "charge_reminder_days",
    "charge_reminder_before_expiry_days",
    "charge_customer_receipt",
    "charge_paid_activity",
    "charge_expired_activity",
}
REMINDER_DAYS_RE = re.compile(r"^\s*\d+\s*(,\s*\d+\s*)*$")


class ResCompany(models.Model):
    _inherit = "res.company"

    charge_invoice_policy = fields.Selection(
        POLICIES,
        string="Charge invoice policy",
        help="What fiscal document follows a charge's payment that no invoice "
        "covers.",
    )
    charge_product_id = fields.Many2one(
        "product.product",
        string="Product of charges without order",
        default=lambda self: self.env.ref(
            "payment_charge_request.product_charge_advance", raise_if_not_found=False
        ),
    )
    charge_default_validity_days = fields.Integer(
        string="Default validity (days)", default=7
    )
    charge_reminder_auto = fields.Boolean(string="Automatic reminders", default=True)
    charge_reminder_days = fields.Char(string="Days after sending", default="3")
    charge_reminder_before_expiry_days = fields.Integer(
        string="Days before expiry", default=1
    )
    charge_customer_receipt = fields.Boolean(
        string="Send a receipt to the customer", default=True
    )
    charge_paid_activity = fields.Boolean(string="Activity on payment", default=True)
    charge_expired_activity = fields.Boolean(string="Activity on expiry", default=True)
    charge_accounting_user_id = fields.Many2one(
        "res.users",
        string="Accounting contact for charges",
        domain="[('share', '=', False)]",
    )
    charge_policy_change_ids = fields.One2many(
        "payment.charge.policy.change", "company_id", string="Policy history"
    )

    @api.constrains("charge_reminder_days")
    def _check_charge_reminder_days(self):
        for company in self:
            value = company.charge_reminder_days
            if value and not REMINDER_DAYS_RE.match(value):
                raise ValidationError(
                    self.env._(
                        "Days after sending: give whole days separated by commas, "
                        "for example 3,7."
                    )
                )

    @api.constrains(
        "charge_default_validity_days", "charge_reminder_before_expiry_days"
    )
    def _check_charge_days(self):
        for company in self:
            if (
                company.charge_default_validity_days < 0
                or company.charge_reminder_before_expiry_days < 0
            ):
                raise ValidationError(self.env._("Days cannot be negative."))

    def _charge_check_setting_rights(self, vals):
        """R55, R100: a setting changes only when the user is in its group."""
        if self.env.su:
            return
        user = self.env.user
        for company in self:
            for name in vals:
                if name not in ACCOUNTING_FIELDS | SALES_FIELDS:
                    continue
                field = self._fields[name]
                if field.type == "many2one":
                    old = company[name].id or False
                    new = vals[name] or False
                    if hasattr(new, "id"):
                        new = new.id
                else:
                    old = company[name] or False
                    new = vals[name] or False
                if old == new:
                    continue
                group = (
                    "account.group_account_manager"
                    if name in ACCOUNTING_FIELDS
                    else "sales_team.group_sale_manager"
                )
                if not user.has_group(group):
                    raise AccessError(
                        self.env._(
                            "You are not allowed to change the setting "
                            "\"%(setting)s\".",
                            setting=field._description_string(self.env),
                        )
                    )

    def write(self, vals):
        self._charge_check_setting_rights(vals)
        history = []
        if "charge_invoice_policy" in vals:
            now = fields.Datetime.now()
            for company in self:
                if (company.charge_invoice_policy or False) != (
                    vals["charge_invoice_policy"] or False
                ):
                    history.append(
                        {
                            "company_id": company.id,
                            "old_value": company.charge_invoice_policy or False,
                            "new_value": vals["charge_invoice_policy"] or False,
                            "user_id": self.env.user.id,
                            "change_date": now,
                        }
                    )
        res = super().write(vals)
        if history:
            self.env["payment.charge.policy.change"].sudo().create(history)
        return res

    def _charge_last_policy_change(self):
        self.ensure_one()
        return (
            self.env["payment.charge.policy.change"]
            .sudo()
            .search(
                [("company_id", "=", self.id)],
                order="change_date desc, id desc",
                limit=1,
            )
        )
