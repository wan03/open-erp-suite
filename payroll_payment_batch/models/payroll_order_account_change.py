# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models
from odoo.tools.misc import format_date

KINDS = [
    ("first", "First time"),
    ("other", "Different account"),
    ("modified", "Account modified"),
]


class PayrollOrderAccountChange(models.Model):
    """R32, R33: one row per employee and salary account of a payroll order whose
    account differs from what the employee was last paid to. No amounts."""

    _name = "payroll.order.account.change"
    _description = "Changed salary account of a payroll order"
    _order = "order_id, sequence, id"

    order_id = fields.Many2one(
        "account.payment.order",
        required=True,
        readonly=True,
        index=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(readonly=True)
    employee_name = fields.Char(string="Employee", readonly=True)
    kind = fields.Selection(KINDS, readonly=True)
    bank_name = fields.Char(string="Bank", readonly=True)
    account_masked = fields.Char(string="Account", readonly=True)
    previous_masked = fields.Char(string="Previous account", readonly=True)
    previous_bank_name = fields.Char(string="Previous bank", readonly=True)
    edit_kind = fields.Selection(
        [("created", "Created"), ("modified", "Modified")],
        string="Last edit",
        readonly=True,
    )
    edit_uid = fields.Many2one("res.users", string="Last edited by", readonly=True)
    edit_date = fields.Datetime(string="Last edited on", readonly=True)
    trust_uid = fields.Many2one("res.users", string="Trusted by", readonly=True)
    trust_date = fields.Datetime(string="Trusted on", readonly=True)
    previous_account = fields.Char(string="Before", compute="_compute_texts")
    edited = fields.Char(string="Created or changed", compute="_compute_texts")
    trusted = fields.Char(compute="_compute_texts")

    def _payroll_day(self, moment):
        local = fields.Datetime.context_timestamp(self, moment)
        return format_date(self.env, local.date())

    def _compute_texts(self):
        for change in self:
            previous = False
            if change.previous_masked:
                previous = change.previous_masked
                if change.previous_bank_name:
                    previous = f"{previous} ({change.previous_bank_name})"
            change.previous_account = previous
            edited = False
            if change.edit_uid and change.edit_date:
                values = {
                    "user": change.edit_uid.sudo().name,
                    "date": change._payroll_day(change.edit_date),
                }
                if change.edit_kind == "modified":
                    edited = self.env._("modified by %(user)s on %(date)s", **values)
                else:
                    edited = self.env._("created by %(user)s on %(date)s", **values)
            change.edited = edited
            trusted = False
            if change.trust_uid and change.trust_date:
                trusted = self.env._(
                    "trusted by %(user)s on %(date)s",
                    user=change.trust_uid.sudo().name,
                    date=change._payroll_day(change.trust_date),
                )
            change.trusted = trusted
