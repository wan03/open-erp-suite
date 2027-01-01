# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models

from .common import PAYROLL_GROUPS


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    # R47: readable and editable by payroll users only.
    l10n_do_transfer_accepted_date = fields.Date(
        string="Accepted payment by transfer on",
        groups=PAYROLL_GROUPS,
        help="The day the employee accepted being paid by bank transfer. With "
        "decision DP1 answered “each employee accepts”, an employee without a "
        "date on or before the execution date is not paid by bank.",
    )
    l10n_do_transfer_document = fields.Binary(
        string="Acceptance document", attachment=True, groups=PAYROLL_GROUPS
    )
    l10n_do_transfer_document_name = fields.Char(
        string="Acceptance document name", groups=PAYROLL_GROUPS
    )
