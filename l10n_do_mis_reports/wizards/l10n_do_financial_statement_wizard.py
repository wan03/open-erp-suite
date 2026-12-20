# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

# Statement key (spec R2) -> XML id of its MIS template.
STATEMENT_TEMPLATES = {
    "BS": "l10n_do_mis_reports.mis_report_do_bs",
    "PL": "l10n_do_mis_reports.mis_report_do_pl",
    "CF": "l10n_do_mis_reports.mis_report_do_cf",
    "A1": "l10n_do_mis_reports.mis_report_do_a1",
    "B1": "l10n_do_mis_reports.mis_report_do_b1",
}
ANNEXES = ("A1", "B1")
DO_CHART = "do"


def _ddmmyyyy(date):
    return date.strftime("%d/%m/%Y")


class L10nDoFinancialStatementWizard(models.TransientModel):
    _name = "l10n_do.financial.statement.wizard"
    _description = "Dominican financial statements"

    allowed_company_ids = fields.Many2many(
        comodel_name="res.company",
        compute="_compute_allowed_company_ids",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        required=True,
        domain="[('id', 'in', allowed_company_ids)]",
    )
    statement = fields.Selection(
        selection=[
            ("BS", "DO – Statement of financial position (NIIF for SMEs)"),
            ("PL", "DO – Income statement by nature (NIIF for SMEs)"),
            ("CF", "DO – Statement of cash flows, indirect method (NIIF for SMEs)"),
            ("A1", "DO – IR-2 annex A-1, balance sheet (working paper)"),
            ("B1", "DO – IR-2 annex B-1, income statement (working paper)"),
        ],
        required=True,
        default="BS",
    )
    date_to = fields.Date(string="End date", required=True)
    comparative = fields.Boolean(string="Comparative column", default=True)
    show_details = fields.Boolean(string="Show account details", default=False)

    # R4, R40: only the user's companies that use the Dominican chart.
    @api.model
    def _get_do_companies(self):
        return self.env.user.company_ids.filtered(
            lambda c: c.chart_template == DO_CHART
        )

    @api.depends_context("uid")
    def _compute_allowed_company_ids(self):
        companies = self._get_do_companies()
        for wizard in self:
            wizard.allowed_company_ids = companies

    @api.model
    def _last_closed_fiscal_year_end(self, company, today):
        """Last day of the company's latest fiscal year ended on or before today."""
        fy = company.compute_fiscalyear_dates(today)
        if fy["date_to"] <= today:
            return fy["date_to"]
        return fy["date_from"] - relativedelta(days=1)

    @api.model
    def default_get(self, fields_list):
        companies = self._get_do_companies()
        if not companies:
            raise UserError(
                self.env._(
                    "The Dominican financial statements need the Dominican chart of "
                    "accounts. None of your companies uses it."
                )
            )
        res = super().default_get(fields_list)
        company = self.env.company if self.env.company in companies else companies[0]
        if "company_id" in fields_list and not res.get("company_id"):
            res["company_id"] = company.id
        if "date_to" in fields_list and not res.get("date_to"):
            res["date_to"] = self._last_closed_fiscal_year_end(
                company, fields.Date.context_today(self)
            )
        return res

    @api.onchange("company_id")
    def _onchange_company_id(self):
        if self.company_id:
            self.date_to = self._last_closed_fiscal_year_end(
                self.company_id, fields.Date.context_today(self)
            )

    # R42: columns
    def _get_columns(self):
        """Return [(label, date_from, date_to)] for the chosen statement."""
        self.ensure_one()
        company = self.company_id
        end = self.date_to
        fy = company.compute_fiscalyear_dates(end)
        if self.statement in ANNEXES:
            if fy["date_to"] != end:
                nearest = fy["date_from"] - relativedelta(days=1)
                raise UserError(
                    self.env._(
                        "The IR-2 annexes cover a whole fiscal year: the end date "
                        "must be the last day of a fiscal year of %(company)s. The "
                        "nearest earlier fiscal year end is %(date)s.",
                        company=company.name,
                        date=_ddmmyyyy(nearest),
                    )
                )
            label = f"Año fiscal {_ddmmyyyy(fy['date_from'])} – {_ddmmyyyy(end)}"
            return [(label, fy["date_from"], end)]
        # relativedelta maps 29 February to 28 February
        prev_end = end - relativedelta(years=1)
        if self.statement == "BS":
            columns = [(f"Al {_ddmmyyyy(end)}", fy["date_from"], end)]
            if self.comparative:
                prev_fy = company.compute_fiscalyear_dates(prev_end)
                columns.append(
                    (f"Al {_ddmmyyyy(prev_end)}", prev_fy["date_from"], prev_end)
                )
            return columns
        columns = [
            (
                f"Del {_ddmmyyyy(fy['date_from'])} al {_ddmmyyyy(end)}",
                fy["date_from"],
                end,
            )
        ]
        if self.comparative:
            prev_from = company.compute_fiscalyear_dates(prev_end)["date_from"]
            columns.append(
                (
                    f"Del {_ddmmyyyy(prev_from)} al {_ddmmyyyy(prev_end)}",
                    prev_from,
                    prev_end,
                )
            )
        return columns

    def _get_instance_name(self, report):
        """R43: <template> — <company> — RNC <tax ID> — <end date>."""
        self.ensure_one()
        parts = [report.name, self.company_id.name]
        if self.company_id.vat:
            parts.append(f"RNC {self.company_id.vat}")
        parts.append(_ddmmyyyy(self.date_to))
        return " — ".join(parts)

    def _prepare_instance_vals(self):
        self.ensure_one()
        report = self.env.ref(STATEMENT_TEMPLATES[self.statement])
        periods = [
            fields.Command.create(
                {
                    "name": label,
                    "sequence": seq,
                    "mode": "fix",
                    "source": "actuals",
                    "manual_date_from": date_from,
                    "manual_date_to": date_to,
                }
            )
            for seq, (label, date_from, date_to) in enumerate(
                self._get_columns(), start=1
            )
        ]
        # R41, R43, R44: temporary, fixed-date columns (comparison mode), posted
        # entries, this company only, company currency.
        return {
            "name": self._get_instance_name(report),
            "report_id": report.id,
            "temporary": True,
            "target_move": "posted",
            "company_id": self.company_id.id,
            "multi_company": False,
            "currency_id": False,
            "no_auto_expand_accounts": not self.show_details,
            "period_ids": periods,
        }

    def _create_instance(self):
        self.ensure_one()
        if self.company_id not in self._get_do_companies():
            raise UserError(
                self.env._(
                    "The Dominican financial statements need the Dominican chart of "
                    "accounts. Company %(company)s does not use it.",
                    company=self.company_id.name,
                )
            )
        if self.company_id not in self.env.companies:
            raise UserError(
                self.env._(
                    "Select company %(company)s in the company switcher first.",
                    company=self.company_id.name,
                )
            )
        vals = self._prepare_instance_vals()
        # Accountants who may read MIS instances may not create them; the
        # temporary instance is created on their behalf (MIS removes it later).
        instance = self.env["mis.report.instance"].sudo().create(vals)
        return instance.sudo(False)

    def action_show(self):
        self.ensure_one()
        instance = self._create_instance()
        # MIS Builder's preview widget finds its instance through the action
        # context (active_model/active_id), as when MIS opens it from an instance.
        return instance.with_context(
            active_model=instance._name,
            active_id=instance.id,
            active_ids=instance.ids,
        ).preview()
