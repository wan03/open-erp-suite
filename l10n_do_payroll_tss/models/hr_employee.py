# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R16, R17: what the TSS files read on the employee and the version."""

from odoo import fields, models

from .tss_format import INCOME_TYPES

PAYROLL_USER = "payroll.group_payroll_user"
LIST_LABELS = {
    "both": "both lists",
    "instructivo": "TSS instructions v6.0",
    "plantilla": "TSS Excel templates",
}


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    l10n_do_tss_first_names = fields.Char(
        string="Names (TSS)",
        groups=PAYROLL_USER,
        copy=False,
        help="Only for a worker registered with the TSS by passport: the names as "
        "the TSS has them.",
    )
    l10n_do_tss_last_name1 = fields.Char(
        string="First surname (TSS)",
        groups=PAYROLL_USER,
        copy=False,
        help="Only for a worker registered with the TSS by passport.",
    )
    l10n_do_tss_last_name2 = fields.Char(
        string="Second surname (TSS)",
        groups=PAYROLL_USER,
        copy=False,
        help="Only for a worker registered with the TSS by passport.",
    )


class HrVersion(models.Model):
    _inherit = "hr.version"

    l10n_do_tss_payroll_id = fields.Many2one(
        "l10n_do.payroll.tss.payroll",
        string="TSS payroll",
        groups=PAYROLL_USER,
        domain="[('company_id', '=', company_id)]",
        help="Empty means the company's default TSS payroll.",
    )
    l10n_do_tss_income_type = fields.Selection(
        selection_add=[
            (code, f"{code} {name} ({LIST_LABELS[origin]})")
            for code, name, origin in INCOME_TYPES
        ],
        ondelete={code: "set null" for code, _name, _origin in INCOME_TYPES},
        help="The type of income reported to the TSS. Empty means 0001 Normal, "
        "which both lists of codes share.",
    )
