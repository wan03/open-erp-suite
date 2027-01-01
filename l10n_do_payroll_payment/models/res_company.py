# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    l10n_do_payroll_bank_contact = fields.Selection(
        [("none", "None"), ("work", "Work email and mobile")],
        string="Employee contact data in the bank file",
        default="none",
        required=True,
        help="What the bank file of a payroll order says about how to reach each "
        "employee: nothing, or their work email and work mobile.",
    )

    def _l10n_do_payroll_is_dominican(self):
        self.ensure_one()
        return self.country_id.code == "DO"

    def _payroll_date_warning(self, day):
        """R17, R52: for a Dominican company, the warning on a Sunday or on a
        holiday l10n_do_payroll loaded into the company's schedule also names
        the Labour Code (question 5 of issue #330: payroll_payment_batch names
        no country's law)."""
        warning = super()._payroll_date_warning(day)
        if warning and self._l10n_do_payroll_is_dominican():
            warning = " ".join(
                [
                    warning,
                    self.env._(
                        "The Labour Code (art. 196) asks for salary to be paid on a "
                        "working day."
                    ),
                ]
            )
        return warning
