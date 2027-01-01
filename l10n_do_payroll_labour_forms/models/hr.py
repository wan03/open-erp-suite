# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R81 of specs/l10n_do_payroll_filings.md: what the Ministry of Labour's lists
need that the payroll does not keep yet."""

from odoo import fields, models

# R81: the three classes of workers of Reg. 258-93 arts. 15, 18 and 19.
DGT_CLASSES = [
    ("fijo", "Permanent (indefinite, or for a given work or service)"),
    ("movil_ocasional", "Mobile or occasional"),
    ("estacional", "Seasonal"),
]


class HrContractType(models.Model):
    _inherit = "hr.contract.type"

    l10n_do_dgt_class = fields.Selection(
        DGT_CLASSES,
        string="DGT form class",
        help="Which Ministry of Labour list the workers on this contract type go "
        "in: DGT-3 and DGT-4 for permanent staff, DGT-5 for mobile or occasional "
        "staff.",
    )


class HrJob(models.Model):
    _inherit = "hr.job"

    l10n_do_occupation_code = fields.Char(
        string="Occupation code (Ministry of Labour)",
        help="The code of the job in the Ministry of Labour's occupation catalogue.",
    )


class ResourceCalendar(models.Model):
    _inherit = "resource.calendar"

    l10n_do_shift_id = fields.Char(
        string="Shift ID (OVI)",
        help="The ID the Ministry of Labour's online office gave this schedule.",
    )


class HrWorkLocation(models.Model):
    _inherit = "hr.work.location"

    l10n_do_establishment_id = fields.Char(
        string="Establishment ID (RNL)",
        help="The last four digits of the establishment's number in the "
        "Ministry of Labour's register.",
    )


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    l10n_do_disability = fields.Char(
        string="Disability",
        groups="hr.group_hr_user",
        help="As the Ministry of Labour's lists ask for it; empty means none.",
    )


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_do_dgt_vacation_leave_type_ids = fields.Many2many(
        "hr.leave.type",
        "l10n_do_dgt_vacation_leave_type_rel",
        "company_id",
        "leave_type_id",
        string="Vacation leave types",
        help="The validated time off of these types gives the vacation dates of "
        "the Ministry of Labour's lists.",
    )
