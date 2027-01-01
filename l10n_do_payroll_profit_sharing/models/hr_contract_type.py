# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R62 of specs/l10n_do_payroll_filings.md: which contract types are for an
indefinite time, the only ones that share in the profit (CT art. 223)."""

from odoo import api, fields, models
from odoo.exceptions import AccessError

PAYROLL_MANAGER = "payroll.group_payroll_manager"


class HrContractType(models.Model):
    _inherit = "hr.contract.type"

    l10n_do_indefinite = fields.Boolean(
        string="For an indefinite time (CT art. 223)",
        help="Workers on versions of this contract type share in the company's "
        "yearly profit. Nothing is flagged when the module is installed: the "
        "company decides which of its contract types are indefinite.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if any(vals.get("l10n_do_indefinite") for vals in vals_list):
            self._l10n_do_check_manager()
        return super().create(vals_list)

    def write(self, vals):
        if "l10n_do_indefinite" in vals:
            self._l10n_do_check_manager()
        return super().write(vals)

    def _l10n_do_check_manager(self):
        """R62: only payroll managers flag the indefinite contract types
        (payroll officers may edit contract types otherwise)."""
        if not self.env.su and not self.env.user.has_group(PAYROLL_MANAGER):
            raise AccessError(
                self.env._(
                    "Only payroll managers mark contract types as for an "
                    "indefinite time."
                )
            )
