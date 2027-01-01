# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R81: what the document "Liquidación de prestaciones laborales" shows: the
employee, T, the reason chosen and who chose it, the service, the last year
and its ordinary salary, the months worked, the average daily wage and the
daily rate with six decimals, and each line of the settlement with its days,
value, amount and article."""

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date

from odoo.addons.l10n_do_payroll.models.statutory import format_amount, format_days

from ..models.computation import ARTICLES

EARNINGS = "DO_DEV"
DEDUCTIONS = "DO_DED"


class ReportLiquidacion(models.AbstractModel):
    _name = "report.l10n_do_payroll_termination.liquidacion"
    _description = "Settlement document"

    @api.model
    def _get_report_values(self, docids, data=None):
        docs = self.env["l10n_do.payroll.termination"].browse(docids)
        docs.check_access("read")
        settlements = {}
        for termination in docs:
            slip = termination.settlement_id.sudo()
            if not slip:
                raise UserError(
                    self.env._(
                        "The termination of %(employee)s has no settlement yet.",
                        employee=termination.employee_id.name,
                    )
                )
            settlements[termination.id] = self._settlement(termination, slip)
        return {
            "doc_ids": docs.ids,
            "doc_model": "l10n_do.payroll.termination",
            "docs": docs,
            "settlements": settlements,
        }

    def _day(self, value):
        return format_date(self.env, value, date_format="dd/MM/yyyy") if value else ""

    def _settlement(self, termination, slip):
        details = slip.l10n_do_term_details or {}
        reasons = dict(
            termination._fields["reason"]._description_selection(self.env)
        )
        earnings = []
        deductions = []
        for line in slip.line_ids.sorted(lambda x: (x.sequence, x.id)):
            if not line.total:
                continue
            codes = set()
            category = line.category_id
            while category:
                codes.add(category.code)
                category = category.parent_id
            detail = details.get(line.code, {})
            row = {
                "name": line.name,
                "code": line.code,
                "days": format_days(detail["days"]) if detail.get("days") else "",
                "value": detail.get("value", ""),
                "amount": format_amount(line.total),
                "article": detail.get("article") or ARTICLES.get(line.code, ""),
            }
            if EARNINGS in codes:
                earnings.append(row)
            elif DEDUCTIONS in codes:
                deductions.append(row)
        total = {
            code: format_amount(
                sum(
                    slip.line_ids.filtered(lambda x, c=code: x.code == c).mapped(
                        "total"
                    )
                )
            )
            for code in ("DO_BRUTO", "DO_TOTAL_DESC", "DO_NETO")
        }
        return {
            "date_end": self._day(termination.date_end),
            "reason": reasons.get(termination.reason, ""),
            "chosen_by": termination.reason_user_id.name or "",
            "chosen_on": format_date(
                self.env, termination.reason_date, date_format="dd/MM/yyyy"
            )
            if termination.reason_date
            else "",
            "years": slip.l10n_do_term_service_years,
            "months": slip.l10n_do_term_service_months,
            "days": slip.l10n_do_term_service_days,
            "window_from": self._day(slip.l10n_do_term_window_from),
            "window_to": self._day(slip.l10n_do_term_window_to),
            "ordinary": format_amount(slip.l10n_do_term_ordinary),
            "months_worked": format_days(slip.l10n_do_term_months),
            "adw": slip.l10n_do_term_adw or "",
            "daily_rate": slip.l10n_do_term_daily_rate or "",
            "deadline": self._day(slip.l10n_do_term_deadline),
            "earnings": earnings,
            "deductions": deductions,
            "gross": total["DO_BRUTO"],
            "total_deductions": total["DO_TOTAL_DESC"],
            "net": total["DO_NETO"],
            "number": slip.number or "",
        }
