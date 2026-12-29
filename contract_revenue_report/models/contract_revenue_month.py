# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import date_utils

MOVEMENT_KINDS = [
    ("new", "New"),
    ("expansion", "Expansion"),
    ("reactivation", "Reactivation"),
    ("contraction", "Contraction"),
    ("churn", "Churn"),
    ("unchanged", "Unchanged"),
]


class ContractRevenueMonth(models.Model):
    """One customer contract in one month: its opening and closing monthly
    recurring revenue (MRR) and the kind of change (R6-R8).

    Rows are written only by the computation (R10, R13)."""

    _name = "contract.revenue.month"
    _description = "Recurring revenue of a contract in a month"
    _order = "month desc, contract_id"

    month = fields.Date(
        required=True,
        readonly=True,
        index=True,
        help="First day of the month.",
    )
    in_progress = fields.Boolean(
        readonly=True,
        help="The month contained the as-of date of the computation, so it was "
        "measured on that date instead of its last day.",
    )
    contract_id = fields.Many2one(
        comodel_name="contract.contract",
        required=True,
        readonly=True,
        index=True,
        ondelete="cascade",
    )
    commercial_partner_id = fields.Many2one(
        comodel_name="res.partner", string="Customer", readonly=True, index=True
    )
    country_id = fields.Many2one(
        comodel_name="res.country", string="Customer country", readonly=True
    )
    user_id = fields.Many2one(
        comodel_name="res.users", string="Salesperson", readonly=True
    )
    contract_template_id = fields.Many2one(
        comodel_name="contract.template", string="Contract template", readonly=True
    )
    company_id = fields.Many2one(
        comodel_name="res.company", required=True, readonly=True, index=True
    )
    company_currency_id = fields.Many2one(
        comodel_name="res.currency", string="Company currency", readonly=True
    )
    currency_id = fields.Many2one(
        comodel_name="res.currency", string="Contract currency", readonly=True
    )
    # Contract-currency amounts cannot be added across contracts: no aggregator,
    # so they are not offered as measures (R15).
    opening_mrr = fields.Monetary(
        string="Opening MRR (contract currency)",
        currency_field="currency_id",
        readonly=True,
        aggregator=None,
    )
    closing_mrr = fields.Monetary(
        string="Closing MRR (contract currency)",
        currency_field="currency_id",
        readonly=True,
        aggregator=None,
    )
    movement = fields.Monetary(
        string="Movement (contract currency)",
        currency_field="currency_id",
        readonly=True,
        aggregator=None,
    )
    opening_mrr_company = fields.Monetary(
        string="Opening MRR",
        currency_field="company_currency_id",
        readonly=True,
    )
    closing_mrr_company = fields.Monetary(
        string="Closing MRR",
        currency_field="company_currency_id",
        readonly=True,
    )
    movement_company = fields.Monetary(
        string="Movement",
        currency_field="company_currency_id",
        readonly=True,
    )
    currency_effect = fields.Monetary(
        currency_field="company_currency_id",
        readonly=True,
        help="Change of the company-currency figures caused by exchange rates.",
    )
    kind = fields.Selection(
        selection=MOVEMENT_KINDS,
        string="Movement kind",
        required=True,
        readonly=True,
        index=True,
    )
    computed_at = fields.Datetime(readonly=True)

    _contract_month_unique = models.Constraint(
        "UNIQUE(contract_id, month)",
        "A contract has one recurring revenue row per month.",
    )

    @api.depends("contract_id", "month")
    def _compute_display_name(self):
        for row in self:
            month = row.month.strftime("%Y-%m") if row.month else ""
            row.display_name = f"{row.contract_id.display_name} {month}".strip()

    # Computation ---------------------------------------------------------

    @api.model
    def _counting_lines(self, company, as_of):
        """R1: lines of customer contracts (archived ones too) that are neither
        sections, notes nor cancelled, and have started by the as-of date."""
        contracts = (
            self.env["contract.contract"]
            .with_context(active_test=False)
            .search([("contract_type", "=", "sale"), ("company_id", "=", company.id)])
        )
        return (
            self.env["contract.line"]
            .with_context(active_test=False)
            .search(
                [
                    ("contract_id", "in", contracts.ids),
                    ("display_type", "=", False),
                    ("is_canceled", "=", False),
                    ("date_start", "!=", False),
                    ("date_start", "<=", as_of),
                ]
            )
        )

    @api.model
    def _contract_mrr(self, lines, day, currency):
        """R3, R4: the MRR of a contract on ``day`` from its counting lines."""
        total = sum(
            line.monthly_recurring
            for line in lines
            if line.date_start <= day and (not line.date_end or line.date_end >= day)
        )
        return currency.round(max(total, 0.0))

    @api.model
    def _movement_kind(self, currency, opening, closing, had_revenue):
        """R7: the kind of a row's movement."""
        if currency.is_zero(opening):
            return "reactivation" if had_revenue else "new"
        if currency.is_zero(closing):
            return "churn"
        compare = currency.compare_amounts(closing, opening)
        if compare > 0:
            return "expansion"
        if compare < 0:
            return "contraction"
        return "unchanged"

    @api.model
    def _compute_company_revenue(self, company, as_of):
        """R5-R10, R12: replace the rows of the months after the freeze date, up
        to the month of ``as_of``, from contract data."""
        freeze = company.contract_revenue_freeze_date
        now = fields.Datetime.now()
        unfrozen = [("company_id", "=", company.id)]
        if freeze:
            unfrozen.append(("month", ">", freeze))
        # Rows after the freeze date are always rebuilt from contract data, so
        # none of them may survive from an older computation.
        self.search(unfrozen).unlink()
        company.contract_revenue_computed_at = now
        if freeze and as_of <= freeze:
            return

        as_of_month = date_utils.start_of(as_of, "month")
        first_open = freeze + relativedelta(days=1) if freeze else None
        lines = self._counting_lines(company, as_of)
        lines_by_contract = defaultdict(lambda: self.env["contract.line"])
        for line in lines:
            lines_by_contract[line.contract_id] |= line

        # The frozen month just before the first open month gives the opening
        # MRR (R6); any frozen month above 0 makes a later start a reactivation.
        previous = {}
        had_revenue = set()
        if first_open:
            frozen = self.search(
                [
                    ("company_id", "=", company.id),
                    ("month", "<=", freeze),
                    ("closing_mrr", ">", 0),
                ]
            )
            last_frozen_month = date_utils.start_of(freeze, "month")
            for row in frozen:
                had_revenue.add(row.contract_id.id)
                if row.month == last_frozen_month:
                    previous[row.contract_id] = row

        contracts = set(lines_by_contract) | set(previous)
        if not contracts:
            return
        start_month = date_utils.start_of(
            min(lines.mapped("date_start"), default=as_of_month), "month"
        )
        if previous:
            start_month = min(start_month, first_open)
        if first_open:
            start_month = max(start_month, first_open)
        months = []
        month = start_month
        while month <= as_of_month:
            months.append(month)
            month += relativedelta(months=1)

        company_currency = company.currency_id
        vals_list = []
        for contract in sorted(contracts, key=lambda c: c.id):
            vals_list += self._contract_rows(
                contract,
                lines_by_contract.get(contract, self.env["contract.line"]),
                months,
                as_of,
                company,
                company_currency,
                previous.get(contract),
                contract.id in had_revenue,
                now,
            )
        self.create(vals_list)

    @api.model
    def _contract_rows(
        self,
        contract,
        lines,
        months,
        as_of,
        company,
        company_currency,
        previous,
        had_revenue,
        now,
    ):
        """Values of one contract's rows for ``months`` (R5-R8)."""
        currency = contract.currency_id or company_currency
        opening = previous.closing_mrr if previous else 0.0
        opening_company = previous.closing_mrr_company if previous else 0.0
        partner = contract.commercial_partner_id
        copies = {
            "contract_id": contract.id,
            "company_id": company.id,
            "currency_id": currency.id,
            "company_currency_id": company_currency.id,
            "commercial_partner_id": partner.id,
            "country_id": partner.country_id.id,
            "user_id": contract.user_id.id,
            "contract_template_id": contract.contract_template_id.id,
            "computed_at": now,
        }
        vals_list = []
        for month in months:
            closing_day = min(date_utils.end_of(month, "month"), as_of)
            closing = self._contract_mrr(lines, closing_day, currency)
            if currency.is_zero(opening) and currency.is_zero(closing):
                opening = opening_company = 0.0
                continue
            movement = currency.round(closing - opening)
            closing_company = currency._convert(
                closing, company_currency, company, closing_day
            )
            movement_company = currency._convert(
                movement, company_currency, company, closing_day
            )
            vals_list.append(
                dict(
                    copies,
                    month=month,
                    in_progress=month <= as_of <= date_utils.end_of(month, "month"),
                    opening_mrr=opening,
                    closing_mrr=closing,
                    movement=movement,
                    kind=self._movement_kind(currency, opening, closing, had_revenue),
                    opening_mrr_company=opening_company,
                    closing_mrr_company=closing_company,
                    movement_company=movement_company,
                    currency_effect=company_currency.round(
                        closing_company - opening_company - movement_company
                    ),
                )
            )
            if not currency.is_zero(closing):
                had_revenue = True
            opening, opening_company = closing, closing_company
        return vals_list
