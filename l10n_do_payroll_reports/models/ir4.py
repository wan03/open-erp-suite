# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R78 of specs/l10n_do_payroll_filings.md: the ISR of DGII's IR-4 sheet, typed
per company, month and employee, with who typed it and when."""

from odoo import api, fields, models


class PayrollIr4(models.Model):
    _name = "l10n_do.payroll.ir4"
    _inherit = ["mail.thread"]
    _description = "ISR of DGII's IR-4 sheet"
    _order = "month desc, employee_id"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    month = fields.Date(required=True, help="The first day of the month.")
    employee_id = fields.Many2one(
        "hr.employee", required=True, ondelete="cascade", check_company=True
    )
    amount = fields.Float(string="ISR per IR-4 (DGII)", digits=(16, 2))
    typed_by_id = fields.Many2one("res.users", string="Typed by", readonly=True)
    typed_at = fields.Datetime(string="Typed on", readonly=True)

    _month_employee_unique = models.Constraint(
        "unique (company_id, month, employee_id)",
        "Each employee has one IR-4 amount per company and month.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.update(typed_by_id=self.env.user.id, typed_at=fields.Datetime.now())
        return super().create(vals_list)

    def write(self, vals):
        """R78: a new amount keeps the previous one in the chatter."""
        if "amount" not in vals:
            return super().write(vals)
        previous = {record.id: record.amount for record in self}
        result = super().write(
            dict(vals, typed_by_id=self.env.user.id, typed_at=fields.Datetime.now())
        )
        for record in self:
            if round(previous[record.id] - record.amount, 2):
                record.message_post(
                    body=self.env._(
                        "IR-4 amount changed from %(old)s to %(new)s.",
                        old=f"{previous[record.id]:,.2f}",
                        new=f"{record.amount:,.2f}",
                    ),
                    message_type="comment",
                    subtype_xmlid="mail.mt_note",
                )
        return result

    @api.model
    def _l10n_do_set(self, company, month, employee, amount):
        """Type the IR-4 amount of an employee for a month."""
        record = self.search(
            [
                ("company_id", "=", company.id),
                ("month", "=", month),
                ("employee_id", "=", employee.id),
            ],
            limit=1,
        )
        if record:
            record.amount = amount
            return record
        return self.create(
            {
                "company_id": company.id,
                "month": month,
                "employee_id": employee.id,
                "amount": amount,
            }
        )
