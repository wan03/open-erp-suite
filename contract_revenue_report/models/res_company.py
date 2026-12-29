# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import date_utils


class ResCompany(models.Model):
    _inherit = "res.company"

    contract_revenue_freeze_date = fields.Date(
        string="Recurring revenue freeze date",
        help="Recurring revenue of months that end on or before this date is kept "
        "as it is: the computation never changes it again. It must be the last "
        "day of a month.",
    )
    contract_revenue_computed_at = fields.Datetime(
        string="Recurring revenue computed at", readonly=True, copy=False
    )

    @api.constrains("contract_revenue_freeze_date")
    def _check_contract_revenue_freeze_date(self):
        """R12: the freeze date is a month end."""
        for company in self:
            freeze = company.contract_revenue_freeze_date
            if freeze and freeze != date_utils.end_of(freeze, "month"):
                raise ValidationError(
                    self.env._(
                        "The recurring revenue freeze date must be the last day of "
                        "a month; %(date)s is not (company %(company)s).",
                        date=freeze,
                        company=company.name,
                    )
                )

    def _contract_revenue_compute(self, as_of=None):
        """R10: compute the revenue rows of these companies, each in its own
        context and currency, as of ``as_of`` (today by default)."""
        Rows = self.env["contract.revenue.month"].sudo()
        for company in self:
            company_rows = Rows.with_company(company)
            day = as_of or fields.Date.context_today(company_rows)
            company_rows._compute_company_revenue(company.sudo(), day)

    @api.model
    def _cron_contract_revenue_compute(self):
        """R10, R50: the daily scheduled computation, one active company at a
        time."""
        self.sudo().search([("active", "=", True)])._contract_revenue_compute()
