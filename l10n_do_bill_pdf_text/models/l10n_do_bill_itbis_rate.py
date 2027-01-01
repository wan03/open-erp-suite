from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.l10n_do_ecf.const import BILLING_INDICATORS


class L10nDoBillItbisRate(models.Model):
    """R43.1: an ITBIS rate and its billing indicator, preset per company and
    editable by accounting managers; every change is in the history (R50.2)."""

    _name = "l10n_do_bill.itbis_rate"
    _description = "ITBIS rate of read bills"
    _order = "company_id, rate desc"
    _rec_name = "rate"

    company_id = fields.Many2one(
        "res.company", required=True, index=True, ondelete="cascade"
    )
    rate = fields.Integer(required=True)
    indicator = fields.Selection(
        BILLING_INDICATORS, string="Billing indicator", required=True
    )
    source = fields.Char(compute="_compute_source")

    _unique_rate = models.Constraint(
        "UNIQUE(company_id, rate)", "This ITBIS rate is already listed."
    )

    @api.depends("rate", "indicator")
    @api.depends_context("lang")
    def _compute_source(self):
        """Texts "Legal settings and rule values": the source of each row."""
        for row in self:
            if row.rate == 18 and row.indicator == "1":
                row.source = self.env._(
                    "General ITBIS rate: 18 %, billing indicator 1. Ley 11-92 "
                    "(Código Tributario), art. 345, as modified by Ley 253-12, "
                    "art. 23; DGII's ITBIS page."
                )
            elif row.rate == 16 and row.indicator == "2":
                row.source = self.env._(
                    "Reduced ITBIS rate: 16 %, billing indicator 2. Ley 11-92, "
                    "art. 345, as modified by Ley 253-12, art. 23; DGII answer "
                    "CA1836."
                )
            else:
                row.source = self.env._("Entered by the company")

    @api.constrains("rate")
    def _check_rate(self):
        for row in self:
            if not 0 < row.rate < 100:
                raise ValidationError(self.env._("An ITBIS rate is between 1 and 99."))

    def _log_values(self):
        return {
            company: ", ".join(
                f"{row.rate}:{row.indicator}"
                for row in self.search([("company_id", "=", company.id)])
            )
            for company in self.company_id
        }

    @api.model_create_multi
    def create(self, vals_list):
        companies = self.env["res.company"].browse(
            {vals.get("company_id") for vals in vals_list}
        )
        before = self.search([("company_id", "in", companies.ids)])._log_values()
        rows = super().create(vals_list)
        if not self.env.context.get("l10n_do_bill_preset"):
            rows._log_change(before)
        return rows

    def write(self, vals):
        before = self._log_values()
        res = super().write(vals)
        self._log_change(before)
        return res

    def unlink(self):
        before = self._log_values()
        companies = self.company_id
        res = super().unlink()
        self.env["l10n_do_bill.itbis_rate"].search(
            [("company_id", "in", companies.ids)], limit=1
        )._log_change(before, companies)
        return res

    def _log_change(self, before, companies=None):
        """R43, R50.2: one history line per company whose rows changed."""
        companies = companies or self.company_id
        changes = []
        for company in companies:
            rows = self.search([("company_id", "=", company.id)])
            new = ", ".join(f"{row.rate}:{row.indicator}" for row in rows)
            old = before.get(company, "")
            if new != old:
                changes.append((company, "itbis_rates", old, new))
        if changes:
            self.env["l10n_do_bill.setting_log"]._l10n_do_bill_log(changes)
