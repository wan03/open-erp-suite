# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The profit sharing run of section B of specs/l10n_do_payroll_filings.md
(R54-R65): the pool, each worker's cap and share, and the calculation kept as
it was once confirmed.

Amounts are computed exactly (fractions) and rounded half up to the cent once:
the pool, each cap, each share and each INFOTEP 0.5 % (R56, R57)."""

import calendar
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec, money
from odoo.addons.l10n_do_payroll.models.figure import format_day
from odoo.addons.l10n_do_payroll.models.lookup import Collector
from odoo.addons.l10n_do_payroll.models.statutory import decimal, service

PAYROLL_MANAGER = "payroll.group_payroll_manager"
# The module's own changes to a confirmed run: a flag of the transaction,
# which no RPC call can set (R65).
INTERNAL = "l10n_do_payroll_profit_sharing_internal"
STATES = [
    ("draft", "Draft"),
    ("computed", "Computed"),
    ("confirmed", "Confirmed"),
    ("paid", "Paid"),
]
FROZEN = ("confirmed", "paid")
SEVERITIES = [("error", "Error"), ("warning", "Warning"), ("info", "Information")]
# R58, CT art. 224: paid at the latest 120 days after the close.
DEADLINE_DAYS = 120
# R55: 60 days from 3 years of continuous service.
THREE_YEARS = 3
HUNDRED = Decimal(100)
TWELVE = 12
# What Calcular reads: changing it makes a computed run a draft again.
INPUTS = {
    "company_id",
    "date_from",
    "date_to",
    "profit",
    "profit_source",
    "payment_date",
}
# What the run's buttons set, and never a user directly.
PROTECTED = {
    "state",
    "line_ids",
    "check_ids",
    "decision_ids",
    "amount_to_share",
    "percentage",
    "divisor",
    "corrects_id",
    "confirmed_by_id",
    "confirmed_at",
    "report_attachment_id",
    "payslip_ids",
}
# What may still change on a confirmed run: its chatter.
FREE = {"message_main_attachment_id", "message_follower_ids", "activity_ids"}


@contextmanager
def internal(env):
    """The module's own writes on confirmed runs."""
    cache = env.cr.cache
    depth = cache.get(INTERNAL, 0)
    cache[INTERNAL] = depth + 1
    try:
        yield
    finally:
        cache[INTERNAL] = depth


def is_internal(env):
    return bool(env.cr.cache.get(INTERNAL))


def confirmed_error(env):
    """P-E4."""
    return UserError(
        env._(
            "This calculation is confirmed and cannot be changed. To correct it, "
            "use «Create correction»."
        )
    )


def fraction(value):
    return Fraction(dec(value))


def cents(value):
    """A Fraction or a number rounded half up to the cent."""
    if isinstance(value, Fraction):
        value = decimal(value)
    return money(value)


def fiscal_year_end(year, month, day):
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


class ProfitSharing(models.Model):
    _name = "l10n_do.payroll.profit.sharing"
    _description = "Profit sharing run"
    _inherit = ["mail.thread"]
    _order = "date_to desc, id desc"
    _check_company_auto = True

    name = fields.Char(string="Fiscal year", compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    date_from = fields.Date(
        string="Fiscal year start",
        compute="_compute_fiscal_year",
        store=True,
        readonly=False,
        precompute=True,
        required=True,
    )
    date_to = fields.Date(
        string="Fiscal year end",
        compute="_compute_fiscal_year",
        store=True,
        readonly=False,
        precompute=True,
        required=True,
        index=True,
    )
    profit = fields.Monetary(
        string="Net profit before ISR",
        tracking=True,
        help="The company's net profit of the fiscal year, before income tax and "
        "before bonuses to board members, directors, administrators and "
        "managers (CT art. 223).",
    )
    profit_source = fields.Char(
        string="Source of the profit",
        tracking=True,
        help="Where the profit comes from, for example the IR-2 return of the "
        "year.",
    )
    profit_attachment_ids = fields.Many2many(
        "ir.attachment",
        "l10n_do_payroll_profit_sharing_attachment_rel",
        "run_id",
        "attachment_id",
        string="Documents of the profit",
    )
    amount_to_share = fields.Monetary(
        string="Amount to share", readonly=True, copy=False
    )
    percentage = fields.Float(
        string="Percentage of the profit", readonly=True, copy=False
    )
    divisor = fields.Float(
        string="Daily divisor", digits=(16, 4), readonly=True, copy=False
    )
    payment_date = fields.Date(
        compute="_compute_payment_date",
        store=True,
        readonly=False,
        precompute=True,
        required=True,
        tracking=True,
        help="Profit sharing is paid between 90 and 120 days after the close of "
        "the fiscal year (CT art. 224).",
    )
    state = fields.Selection(
        STATES, default="draft", required=True, readonly=True, tracking=True
    )
    no_sharing = fields.Boolean(
        string="Without profit sharing", compute="_compute_no_sharing"
    )
    line_ids = fields.One2many(
        "l10n_do.payroll.profit.sharing.line", "run_id", string="Lines", copy=False
    )
    check_ids = fields.One2many(
        "l10n_do.payroll.profit.sharing.check",
        "run_id",
        string="Checks",
        readonly=True,
        copy=False,
    )
    decision_ids = fields.One2many(
        "l10n_do.payroll.profit.sharing.decision",
        "run_id",
        string="Decisions used",
        readonly=True,
        copy=False,
    )
    warning_count = fields.Integer(string="Warnings", compute="_compute_checks")
    info_count = fields.Integer(string="Information", compute="_compute_checks")
    total_cap = fields.Float(
        string="Total of the caps", digits=(16, 2), compute="_compute_totals"
    )
    total_share = fields.Float(
        string="Total shared", digits=(16, 2), compute="_compute_totals"
    )
    total_infotep = fields.Float(
        string="Total INFOTEP 0.5 %", digits=(16, 2), compute="_compute_totals"
    )
    corrects_id = fields.Many2one(
        "l10n_do.payroll.profit.sharing",
        readonly=True,
        copy=False,
        index=True,
        check_company=True,
    )
    correction_ids = fields.One2many(
        "l10n_do.payroll.profit.sharing",
        "corrects_id",
        string="Corrections",
        readonly=True,
    )
    confirmed_by_id = fields.Many2one(
        "res.users", string="Confirmed by", readonly=True, copy=False
    )
    confirmed_at = fields.Datetime(string="Confirmed on", readonly=True, copy=False)
    report_attachment_id = fields.Many2one(
        "ir.attachment", string="Calculation", readonly=True, copy=False
    )
    payslip_ids = fields.Many2many(
        "hr.payslip",
        "l10n_do_profit_sharing_payslip_rel",
        "run_id",
        "payslip_id",
        string="Payslips",
        readonly=True,
        copy=False,
    )

    # Defaults and computed fields ----------------------------------------------------

    @api.model
    def _l10n_do_today(self):
        return self.env.context.get("l10n_do_today") or fields.Date.context_today(
            self
        )

    @api.model
    def _l10n_do_last_closed_year(self, company):
        """R63: the company's last closed fiscal year, from the fiscal year
        end of its accounting settings; it need not be a calendar year."""
        today = self._l10n_do_today()
        month, day = int(company.fiscalyear_last_month), company.fiscalyear_last_day
        end = fiscal_year_end(today.year, month, day)
        if end >= today:
            end = fiscal_year_end(today.year - 1, month, day)
        start = fiscal_year_end(end.year - 1, month, day) + timedelta(days=1)
        return start, end

    @api.depends("company_id")
    def _compute_fiscal_year(self):
        for run in self:
            if run.company_id and not (run.date_from and run.date_to):
                run.date_from, run.date_to = self._l10n_do_last_closed_year(
                    run.company_id
                )

    @api.depends("date_to")
    def _compute_payment_date(self):
        """The last day of the legal time (R58), as a proposal."""
        for run in self:
            if run.date_to and not run.payment_date:
                run.payment_date = run._l10n_do_deadline()

    @api.depends("date_from", "date_to")
    def _compute_name(self):
        for run in self:
            if run.date_from and run.date_to:
                years = sorted({run.date_from.year, run.date_to.year})
                run.name = "-".join(str(year) for year in years)
            else:
                run.name = False

    @api.depends("name")
    def _compute_display_name(self):
        for run in self:
            run.display_name = self.env._(
                "Profit sharing %(year)s", year=run.name or ""
            ).strip()

    @api.depends("state", "amount_to_share")
    def _compute_no_sharing(self):
        for run in self:
            run.no_sharing = run.state in FROZEN and run.amount_to_share <= 0

    @api.depends("check_ids.severity")
    def _compute_checks(self):
        for run in self:
            severities = run.check_ids.mapped("severity")
            run.warning_count = severities.count("warning")
            run.info_count = severities.count("info")

    @api.depends("line_ids.cap", "line_ids.share", "line_ids.infotep")
    def _compute_totals(self):
        for run in self:
            lines = run.line_ids
            run.total_cap = float(sum((money(x.cap) for x in lines), ZERO))
            run.total_share = float(sum((money(x.share) for x in lines), ZERO))
            run.total_infotep = float(sum((money(x.infotep) for x in lines), ZERO))

    def _l10n_do_deadline(self):
        """R58: the last day on which the profit sharing is paid in time."""
        self.ensure_one()
        return self.date_to + timedelta(days=DEADLINE_DAYS)

    # What never changes (R65) -----------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if not is_internal(self.env):
            for vals in vals_list:
                if set(vals) & PROTECTED:
                    raise self._l10n_do_buttons_error()
        return super().create(vals_list)

    def write(self, vals):
        if not is_internal(self.env) and set(vals) - FREE:
            if any(run.state in FROZEN for run in self):
                raise confirmed_error(self.env)
            if set(vals) & PROTECTED:
                raise self._l10n_do_buttons_error()
        computed = self.filtered(lambda run: run.state == "computed")
        result = super().write(vals)
        if not is_internal(self.env) and computed and set(vals) & INPUTS:
            # What Calcular read changed: the lines no longer hold.
            computed._l10n_do_write(
                {
                    "state": "draft",
                    "line_ids": [Command.clear()],
                    "check_ids": [Command.clear()],
                    "decision_ids": [Command.clear()],
                    "amount_to_share": 0.0,
                }
            )
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_not_confirmed(self):
        if any(run.state in FROZEN for run in self):
            raise confirmed_error(self.env)

    def _l10n_do_buttons_error(self):
        return UserError(
            self.env._("This is changed only through the calculation's buttons.")
        )

    def _l10n_do_write(self, vals):
        with internal(self.env):
            return self.write(vals)

    def _l10n_do_check_open(self):
        for run in self:
            if run.state in FROZEN:
                raise confirmed_error(self.env)

    def _l10n_do_check_manager(self):
        """R13, R65: what only a payroll manager does."""
        if not self.env.su and not self.env.user.has_group(PAYROLL_MANAGER):
            raise AccessError(
                self.env._(
                    "Only payroll managers can do this with a profit sharing "
                    "calculation."
                )
            )

    # Calcular (R61-R64) -------------------------------------------------------------

    def action_compute(self):
        for run in self:
            run._l10n_do_check_open()
            run.check_access("write")
            values = run._l10n_do_compute()
            run._l10n_do_write(values)
        return True

    def _l10n_do_compute(self):
        """Everything Calcular writes on the run."""
        self.ensure_one()
        company = self.company_id
        company._l10n_do_payroll_check_filing_company()
        if not (self.profit_source or "").strip():
            raise UserError(
                self.env._(
                    "Give the source of the net profit, for example the IR-2 return."
                )
            )
        if self.date_from >= self.date_to:
            raise UserError(
                self.env._("The fiscal year must end after it starts.")
            )
        figures, decisions = Collector(), Collector()
        day = self.date_to
        Decision = self.env["l10n_do.payroll.decision"]
        exemption = Decision.l10n_do_get_decision("DP3", day, company, decisions)
        if exemption and exemption != "no":
            answer = decisions.decisions["DP3"]
            raise UserError(
                self.env._(
                    "The company is exempt from profit sharing (%(reason)s, since "
                    "%(date)s).",
                    reason=answer.option_id.name,
                    date=format_day(answer.date_from),
                )
            )
        service_rule = Decision.l10n_do_get_decision("DP2", day, company, decisions)
        if not self.env["hr.contract.type"].sudo().search_count(
            [("l10n_do_indefinite", "=", True)], limit=1
        ):
            raise UserError(
                self.env._(
                    "No contract type is marked «For an indefinite time (CT art. "
                    "223)». Mark them in the configuration of contract types."
                )
            )
        checks = []
        lines = []
        profit = money(self.profit)
        percentage = self._l10n_do_figure("DO_BONIF_PORCENTAJE", day, figures)
        divisor = self._l10n_do_figure("DO_DIVISOR_DIARIO", day, figures)
        pool = ZERO
        if profit <= ZERO:
            checks.append(
                (
                    "info",
                    "P-I1",
                    self.env._(
                        "The net profit is zero or negative: there is no profit "
                        "sharing to share."
                    ),
                )
            )
        elif percentage is not None:
            pool = cents(fraction(profit) * fraction(percentage) / 100)
        if pool > ZERO:
            lines = self._l10n_do_lines(service_rule, divisor, figures, decisions)
        self._l10n_do_raise_missing(figures, decisions)
        if lines:
            checks += self._l10n_do_split(lines, pool)
            rate = self._l10n_do_figure(
                "DO_INFOTEP_BONIF", self.payment_date, figures
            )
            self._l10n_do_raise_missing(figures, decisions)
            for line in lines:
                line["infotep"] = float(
                    cents(fraction(line["share"]) * fraction(rate) / 100)
                )
        if self.payment_date > self._l10n_do_deadline():
            checks.append(
                (
                    "warning",
                    "P-W1",
                    self.env._(
                        "The payment date %(date)s is past the time of 120 days "
                        "after the close of the fiscal year (%(limit)s), CT art. "
                        "224.",
                        date=format_day(self.payment_date),
                        limit=format_day(self._l10n_do_deadline()),
                    ),
                )
            )
        checks += [
            ("warning", code, message) for code, message in figures.warnings
        ]
        return {
            "state": "computed",
            "amount_to_share": float(pool),
            "percentage": float(percentage or 0),
            "divisor": float(divisor or 0),
            "line_ids": [Command.clear()]
            + [Command.create(line) for line in lines],
            "check_ids": [Command.clear()]
            + [
                Command.create(
                    {"severity": severity, "code": code, "message": message}
                )
                for severity, code, message in checks
            ],
            "decision_ids": [Command.clear()]
            + [
                Command.create(answer._l10n_do_snapshot_values())
                for answer in decisions.decisions.values()
            ],
        }

    def _l10n_do_figure(self, code, day, collector):
        value = self.env["base.time.parameter"].l10n_do_get_figure(
            code, day, self.company_id, collector=collector
        )
        return None if value is None else dec(value)

    def _l10n_do_raise_missing(self, figures, decisions):
        """R12, H3 R13: stop with every missing decision and figure at once."""
        messages = []
        if decisions.missing_decisions:
            found = self.env["l10n_do.payroll.decision"].search(
                [("code", "in", decisions.missing_decisions)]
            )
            messages.append(
                self.env._(
                    "This calculation needs decisions the company has not made "
                    "yet: %(decisions)s. A payroll manager must record them, with "
                    "their adviser, in Payroll › Configuration › Legal decisions.",
                    decisions="; ".join(
                        f"{decision.code} «{decision.question}»"
                        for decision in found.sorted("sequence")
                    ),
                )
            )
        messages += figures.errors
        if messages:
            raise UserError("\n".join(messages))

    def _l10n_do_versions(self):
        """R64: the company's versions with a contract type for an indefinite
        time that are in force on at least one day of the fiscal year."""
        self.ensure_one()
        versions = (
            self.env["hr.version"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("employee_id", "!=", False),
                    ("contract_type_id.l10n_do_indefinite", "=", True),
                    ("contract_date_start", "!=", False),
                    ("contract_date_start", "<=", self.date_to),
                    "|",
                    ("contract_date_end", "=", False),
                    ("contract_date_end", ">=", self.date_from),
                ]
            )
        )
        return versions.filtered(
            lambda v: v.date_start <= self.date_to
            and (not v.date_end or v.date_end >= self.date_from)
        )

    def _l10n_do_lines(self, service_rule, divisor, figures, decisions):
        """R56, R64: each worker's line, without the share."""
        versions = self._l10n_do_versions()
        days_by_service = {
            False: self._l10n_do_figure(
                "DO_BONIF_DIAS_MENOS_3", self.date_to, figures
            ),
            True: self._l10n_do_figure("DO_BONIF_DIAS_3_O_MAS", self.date_to, figures),
        }
        lines = []
        for employee in versions.employee_id.sorted("name"):
            lines.append(
                self._l10n_do_line(
                    employee,
                    versions.filtered(lambda v, e=employee: v.employee_id == e),
                    service_rule,
                    divisor,
                    days_by_service,
                    decisions,
                )
            )
        return lines

    def _l10n_do_line(
        self, employee, versions, service_rule, divisor, days_by_service, decisions
    ):
        """One worker's service, days, ordinary salary, daily salary and cap
        (R55, R56, DP1, DP2)."""
        start, end = self.date_from, self.date_to
        employee = employee.sudo()
        last = versions.sorted("date_start")[-1]
        service_start = last.l10n_do_service_start()
        exit_date = employee.l10n_do_employment_end(end)
        service_date = self.payment_date if service_rule == "pago" else end
        if exit_date and exit_date < service_date:
            # A worker who left counts service to the day they left (DP2).
            service_date = exit_date
        years = service(service_start, service_date).years
        days = days_by_service[years >= THREE_YEARS]
        covered = set()
        for version in versions:
            day = max(start, version.date_start)
            last_day = min(end, version.date_end or end)
            while day <= last_day:
                covered.add(day)
                day += timedelta(days=1)
        whole_year = len(covered) == (end - start).days + 1
        ordinary = self._l10n_do_ordinary_salary(employee)
        daily = None
        if divisor:
            average = fraction(ordinary) / TWELVE / fraction(divisor)
            if whole_year and years >= 1:
                option = self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
                    "DP1", end, self.company_id, decisions
                )
                if option == "salario_vigente":
                    wage = employee.l10n_do_version_on(end).wage
                    daily = fraction(wage) / fraction(divisor)
                elif option == "promedio_ejercicio":
                    daily = average
            else:
                daily = average
        cap = ZERO
        if daily is not None and days is not None:
            cap = cents(daily * fraction(days))
        return {
            "employee_id": employee.id,
            "version_id": last.id,
            "service_start": service_start,
            "service_date": service_date,
            "service_years": years,
            "days": int(days or 0),
            "whole_year": whole_year,
            "ordinary_salary": float(ordinary),
            "daily_salary": float(decimal(daily)) if daily is not None else 0.0,
            "cap": float(cap),
            "share": 0.0,
            "infotep": 0.0,
        }

    def _l10n_do_ordinary_salary(self, employee):
        """R56: the ordinary salary earned in the fiscal year (H3 R99: lines
        flagged as ordinary salary on confirmed payslips, refunds subtracted),
        only from payslips whose version has a contract type for an
        indefinite time."""
        payslips = (
            self.env["hr.payslip"]
            ._l10n_do_confirmed_payslips(employee, self.date_from, self.date_to)
            .filtered(
                lambda p: self.date_from <= p.date_from <= self.date_to
                and p.contract_id.contract_type_id.l10n_do_indefinite
            )
        )
        return cents(
            sum((p._l10n_do_ordinary_lines() for p in payslips), ZERO)
        )

    def _l10n_do_split(self, lines, pool):
        """R57: each worker gets the cap if the pool covers the sum of the
        caps; otherwise cap × pool ÷ sum of caps, rounded; a difference left
        by rounding is shown (P-W2), no cent is moved."""
        total = sum((money(line["cap"]) for line in lines), ZERO)
        if pool >= total:
            for line in lines:
                line["share"] = line["cap"]
            return []
        shared = ZERO
        for line in lines:
            share = cents(fraction(line["cap"]) * fraction(pool) / fraction(total))
            line["share"] = float(share)
            shared += share
        if shared == pool:
            return []
        return [
            (
                "warning",
                "P-W2",
                self.env._(
                    "Because of rounding, what is shared differs from the amount to "
                    "share by %(difference)s.",
                    difference=f"{abs(pool - shared):,.2f}",
                ),
            )
        ]

    # Confirmar, Crear corrección (R65) ---------------------------------------------

    def action_confirm(self):
        """R65: freeze the lines and the decisions used, and attach the
        calculation as a PDF."""
        self.ensure_one()
        self._l10n_do_check_manager()
        self._l10n_do_check_open()
        if self.state != "computed":
            raise UserError(
                self.env._("Compute the profit sharing before confirming it.")
            )
        self._l10n_do_write(
            {
                "state": "confirmed",
                "confirmed_by_id": self.env.user.id,
                "confirmed_at": fields.Datetime.now(),
            }
        )
        attachment = self._l10n_do_attach_report()
        self._l10n_do_write({"report_attachment_id": attachment.id})
        self.message_post(
            body=self.env._("Profit sharing confirmed."),
            attachment_ids=attachment.ids,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        return True

    def _l10n_do_attach_report(self):
        """The PDF «Profit sharing calculation» of the run."""
        self.ensure_one()
        content, _kind = (
            self.env["ir.actions.report"]
            .sudo()
            ._render_qweb_pdf(
                "l10n_do_payroll_profit_sharing.action_report_profit_sharing",
                self.ids,
            )
        )
        return (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": self.env._(
                        "Profit sharing calculation %(year)s.pdf", year=self.name
                    ),
                    "raw": content,
                    "mimetype": "application/pdf",
                    "res_model": self._name,
                    "res_id": self.id,
                    "company_id": self.company_id.id,
                }
            )
        )

    def action_create_correction(self):
        """R65: a new draft run linked to this one; this one never changes."""
        self.ensure_one()
        self._l10n_do_check_manager()
        if self.state not in FROZEN:
            raise UserError(
                self.env._("Only a confirmed calculation can be corrected.")
            )
        with internal(self.env):
            correction = self.create(
                {
                    "company_id": self.company_id.id,
                    "date_from": self.date_from,
                    "date_to": self.date_to,
                    "profit": self.profit,
                    "profit_source": self.profit_source,
                    "profit_attachment_ids": [
                        Command.set(self.profit_attachment_ids.ids)
                    ],
                    "payment_date": self.payment_date,
                    "corrects_id": self.id,
                }
            )
        return {
            "type": "ir.actions.act_window",
            "name": correction.display_name,
            "res_model": self._name,
            "res_id": correction.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }


    # Crear pagos (R66) ----------------------------------------------------------------

    def action_create_payments(self):
        """R66: each share above zero goes as input ``DO_BONIF`` on the
        worker's payslip of the payment month: their regular Dominican payslip
        when they still work for the company (a draft one, made when missing),
        otherwise a payslip «Pago de participación RD» on their last
        indefinite version. Lines already paid are left alone, so a second
        click pays nobody twice."""
        self.ensure_one()
        self._l10n_do_check_manager()
        if self.state != "confirmed":
            raise UserError(
                self.env._("Payments are created from a confirmed calculation.")
            )
        start = self.payment_date.replace(day=1)
        end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
        plans = []
        for line in self.line_ids:
            if line.share <= 0 or (
                line.payslip_id and line.payslip_id.state != "cancel"
            ):
                continue
            version = self._l10n_do_version_in_force(line.employee_id)
            if version:
                first = start
                if version.schedule_pay == "bi-monthly":
                    first = start.replace(day=16)
                plans.append((line, version, first, end))
            else:
                plans.append((line, False, start, end))
        blocked = self.env["hr.employee"]
        for line, version, first, last in plans:
            if version and self._l10n_do_regular_payslips(
                line.employee_id, first, last, ("done",)
            ):
                blocked |= line.employee_id
        if blocked:
            raise UserError(
                self.env._(
                    "These people already have a confirmed payslip for the payment "
                    "month and cannot receive the profit sharing on it: "
                    "%(employees)s.",
                    employees=", ".join(blocked.sorted("name").mapped("name")),
                )
            )
        for line, version, first, last in plans:
            if version:
                slip = self._l10n_do_regular_payslips(
                    line.employee_id, first, last, ("draft", "verify")
                )[:1] or self._l10n_do_new_payslip(line, version, first, last)
            else:
                slip = self._l10n_do_new_payslip(line, line.version_id, first, last)
            slip._l10n_do_set_profit_sharing(line.share)
            with internal(self.env):
                line.payslip_id = slip
                self.payslip_ids = [Command.link(slip.id)]
        if plans:
            self.message_post(
                body=self.env._(
                    "Profit sharing added to %(count)s payslips.", count=len(plans)
                ),
                message_type="comment",
                subtype_xmlid="mail.mt_note",
            )
        return True

    def _l10n_do_version_in_force(self, employee):
        """The employee's version in force on the payment date; None once
        their contract has ended."""
        version = employee.l10n_do_version_on(self.payment_date)
        if version and (not version.date_end or version.date_end >= self.payment_date):
            return version
        return None

    def _l10n_do_regular_payslips(self, employee, start, end, states):
        """The employee's monthly or fortnightly payslips of the period that
        are not refunds."""
        return (
            self.env["hr.payslip"]
            .search(
                [
                    ("employee_id", "=", employee.id),
                    ("company_id", "=", self.company_id.id),
                    ("date_from", "=", start),
                    ("date_to", "=", end),
                    ("state", "in", states),
                    ("credit_note", "=", False),
                ],
                order="id",
            )
            .filtered(
                lambda p: p.struct_id
                and p.struct_id._l10n_do_kind() in ("monthly", "fortnightly")
            )
        )

    def _l10n_do_new_payslip(self, line, version, start, end):
        """A draft payslip of the period: the regular one of ``version``, or
        a payslip «Pago de participación RD» when the worker has left."""
        company = self.company_id
        Payslip = self.env["hr.payslip"]
        if self._l10n_do_version_in_force(line.employee_id):
            values = Payslip.get_payslip_vals(start, end, line.employee_id.id)["value"]
            version = self.env["hr.version"].browse(values["contract_id"]) or version
            kind = "fortnightly" if start.day == 16 else "monthly"
            structure = (
                values.get("struct_id")
                or version.struct_id.id
                or company.l10n_do_payroll_structure(kind).id
            )
            worked_days = values.get("worked_days_line_ids") or []
            inputs = values.get("input_line_ids") or []
        else:
            structure = company.l10n_do_payroll_structure("bonus").id
            worked_days, inputs = [], []
        values = {
            "employee_id": line.employee_id.id,
            "company_id": company.id,
            "date_from": start,
            "date_to": end,
            "contract_id": version.id,
            "struct_id": structure,
            "worked_days_line_ids": [Command.create(v) for v in worked_days],
            "input_line_ids": [Command.create(v) for v in inputs],
        }
        if company.l10n_do_payroll_journal_id:
            values["journal_id"] = company.l10n_do_payroll_journal_id.id
        slip = Payslip.create(values)
        if structure == company.l10n_do_payroll_structure("bonus").id:
            slip.name = self.env._("Profit sharing payment %(year)s", year=self.name)
        return slip

    def _l10n_do_check_paid(self):
        """R66: a run is paid when every payslip it touched is confirmed."""
        for run in self:
            if run.state != "confirmed" or not run.payslip_ids:
                continue
            if all(slip.state == "done" for slip in run.payslip_ids):
                run._l10n_do_write({"state": "paid"})
                run.message_post(
                    body=self.env._(
                        "Every payslip of the profit sharing is confirmed."
                    ),
                    message_type="comment",
                    subtype_xmlid="mail.mt_note",
                )


class ProfitSharingPart(models.AbstractModel):
    """What belongs to a run changes only while it is not confirmed (R65)."""

    _name = "l10n_do.payroll.profit.sharing.part"
    _description = "Part of a profit sharing calculation"

    @api.model
    def _l10n_do_check_runs(self, runs):
        if is_internal(self.env):
            return
        if any(run.state in FROZEN for run in runs.sudo()):
            raise confirmed_error(self.env)

    @api.model_create_multi
    def create(self, vals_list):
        ids = {vals.get("run_id") for vals in vals_list if vals.get("run_id")}
        self._l10n_do_check_runs(
            self.env["l10n_do.payroll.profit.sharing"].browse(ids)
        )
        return super().create(vals_list)

    def write(self, vals):
        self._l10n_do_check_runs(self.sudo().run_id)
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_not_confirmed(self):
        self._l10n_do_check_runs(self.sudo().run_id)


class ProfitSharingLine(models.Model):
    """One worker's part of the profit (R64)."""

    _name = "l10n_do.payroll.profit.sharing.line"
    _inherit = ["l10n_do.payroll.profit.sharing.part"]
    _description = "Line of a profit sharing calculation"
    _order = "run_id, employee_name, id"

    run_id = fields.Many2one(
        "l10n_do.payroll.profit.sharing",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="run_id.company_id", store=True)
    employee_id = fields.Many2one(
        "hr.employee", required=True, ondelete="restrict", index=True
    )
    employee_name = fields.Char(related="employee_id.name", store=True)
    version_id = fields.Many2one(
        "hr.version",
        string="Last indefinite version",
        ondelete="set null",
    )
    service_start = fields.Date()
    service_date = fields.Date(string="Service counted to")
    service_years = fields.Integer(string="Years of service")
    days = fields.Integer()
    whole_year = fields.Boolean(string="Whole fiscal year")
    ordinary_salary = fields.Float(
        string="Ordinary salary of the year", digits=(16, 2)
    )
    daily_salary = fields.Float(digits=(16, 6))
    cap = fields.Float(digits=(16, 2))
    share = fields.Float(digits=(16, 2))
    infotep = fields.Float(string="INFOTEP withholding 0.5 %", digits=(16, 2))
    payslip_id = fields.Many2one(
        "hr.payslip", string="Paid on", readonly=True, ondelete="set null", copy=False
    )


class ProfitSharingCheck(models.Model):
    """A warning or information of a run (P-W1, P-W2, P-I1)."""

    _name = "l10n_do.payroll.profit.sharing.check"
    _inherit = ["l10n_do.payroll.profit.sharing.part"]
    _description = "Check of a profit sharing calculation"
    _order = "run_id, id"

    run_id = fields.Many2one(
        "l10n_do.payroll.profit.sharing",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="run_id.company_id", store=True)
    severity = fields.Selection(SEVERITIES, required=True)
    code = fields.Char(required=True)
    message = fields.Text(required=True)


class ProfitSharingDecision(models.Model):
    """A decision answer a run used, as it was then (R12, R65)."""

    _name = "l10n_do.payroll.profit.sharing.decision"
    _inherit = ["l10n_do.payroll.profit.sharing.part"]
    _description = "Decision used by a profit sharing calculation"
    _order = "run_id, code"

    run_id = fields.Many2one(
        "l10n_do.payroll.profit.sharing",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="run_id.company_id", store=True)
    answer_id = fields.Many2one(
        "l10n_do.payroll.decision.answer", ondelete="set null", index=True
    )
    code = fields.Char(required=True)
    option_code = fields.Char(string="Option")
    option_name = fields.Char(string="Option name")
    date_from = fields.Date(string="Applies from")
    user_id = fields.Many2one("res.users", string="Recorded by")
    adviser = fields.Char(string="Advised by")
