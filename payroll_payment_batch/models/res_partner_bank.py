# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models

# R35: what identifies where the money goes.
PAYEE_FIELDS = ("acc_number", "bank_id", "acc_holder_name", "partner_id")


class ResPartnerBank(models.Model):
    _inherit = "res.partner.bank"

    # R33: who created or last changed the account, and who last trusted it. Kept
    # here rather than read from the chatter, which may be turned off.
    payroll_edit_kind = fields.Selection(
        [("created", "Created"), ("modified", "Modified")],
        string="Last edit",
        readonly=True,
        copy=False,
    )
    payroll_edit_uid = fields.Many2one(
        "res.users", string="Last edited by", readonly=True, copy=False
    )
    payroll_edit_date = fields.Datetime(
        string="Last edited on", readonly=True, copy=False
    )
    payroll_trust_uid = fields.Many2one(
        "res.users", string="Trusted by", readonly=True, copy=False
    )
    payroll_trust_date = fields.Datetime(string="Trusted on", readonly=True, copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            vals.update(
                payroll_edit_kind="created",
                payroll_edit_uid=self.env.uid,
                payroll_edit_date=now,
            )
        accounts = super().create(vals_list)
        accounts.filtered("allow_out_payment").sudo().write(
            {"payroll_trust_uid": self.env.uid, "payroll_trust_date": now}
        )
        return accounts

    def write(self, vals):
        now = fields.Datetime.now()
        changed = self.browse()
        if any(name in vals for name in PAYEE_FIELDS):
            changed = self.filtered(lambda account: account._payroll_differs(vals))
        newly_trusted = self.browse()
        if vals.get("allow_out_payment"):
            newly_trusted = self.filtered(lambda account: not account.allow_out_payment)
        res = super().write(vals)
        if changed:
            changed.sudo().write(
                {
                    "payroll_edit_kind": "modified",
                    "payroll_edit_uid": self.env.uid,
                    "payroll_edit_date": now,
                }
            )
        if newly_trusted:
            newly_trusted.sudo().write(
                {"payroll_trust_uid": self.env.uid, "payroll_trust_date": now}
            )
        if changed or newly_trusted:
            self.env["account.payment.order"]._payroll_accounts_changed(
                changed | newly_trusted
            )
        return res

    def _payroll_differs(self, vals):
        self.ensure_one()
        for name in PAYEE_FIELDS:
            if name not in vals:
                continue
            value = self[name]
            current = value.id if isinstance(value, models.BaseModel) else value
            if (current or False) != (vals[name] or False):
                return True
        return False

    def _payroll_masked(self, number=None):
        """R33: ``••••`` and the last four characters of the number."""
        self.ensure_one()
        number = number if number is not None else self.sanitized_acc_number
        return "••••" + (number or "")[-4:]
