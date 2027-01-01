# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R15: the payrolls ("nóminas") the employer has in SUIR."""

from odoo import api, fields, models


class TssPayroll(models.Model):
    _name = "l10n_do.payroll.tss.payroll"
    _description = "TSS payroll"
    _order = "company_id, key, id"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    key = fields.Char(
        string="Payroll key",
        required=True,
        help="The number under which the workers are registered in SUIR: 1 to 3 "
        "digits, written 001 to 999 in the files.",
    )
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)

    _key_unique = models.Constraint(
        "unique (company_id, key)", "Each TSS payroll of a company has its own key."
    )

    @api.depends("key", "name")
    def _compute_display_name(self):
        for payroll in self:
            payroll.display_name = f"{payroll.key or ''} {payroll.name or ''}".strip()
