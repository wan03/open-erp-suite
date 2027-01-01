# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The computation of a settlement (R72-R80 of
specs/l10n_do_payroll_statutory_pay.md): l10n_do_payroll's computation of the
month so far (R8), the last payslip of its month, plus the termination amounts
its rules read as ``do``:

- ``DO_PREAV`` (R73), ``DO_CES`` (R74, D21, D24) and ``DO_ASIST`` (R75, D21,
  D23): days × the average daily wage of the last year (R4), as the reason
  chosen by a person pays them (table R72);
- ``DO_NAV``: the Christmas salary of the year up to T, when D13 is
  ``con_liquidacion``, less what the year's other payslips already paid of it
  (R7.1, R27);
- ``DO_VAC_NOD``: the vacation payout of R62;
- ``DO_ATRASO``: the late days of CT art. 86 (R76);
- ``DO_PREAV_TRAB``: the notice the worker did not give, when D25 deducts it
  (R78).

The amounts depend only on the termination record (its reason, dates and
notice given), the employee's service, salary and vacation, and the dated
figures and decisions: nothing else chooses what a reason pays.

The same structure computes the complement of late days (R76): an off-cycle
payslip of kind ``complement`` linked to the termination, which pays only
``DO_ATRASO`` for the days it was made for."""

from datetime import date, timedelta

from odoo.addons.l10n_do_payroll.models.computation import DoComputation
from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec, money
from odoo.addons.l10n_do_payroll.models.statutory import (
    amount,
    assistance_fraction_days,
    format_amount,
    format_rate,
    service,
    severance_fraction_days,
)

# Table R72: what each reason pays.
NOTICE_NOT_GIVEN = ("desahucio_empleador",)
NOTICE_ALL = ("despido_injustificado", "dimision_justificada")
SEVERANCE = ("desahucio_empleador", "despido_injustificado", "dimision_justificada")
ASSISTANCE = ("art82",)
WORKER_NOTICE = ("desahucio_trabajador",)
# R72: the typed amounts that have a cap, shown on the settlement.
JUDGMENT = ("despido_injustificado", "dimision_justificada")
FORCE_MAJEURE = ("fuerza_mayor",)
# R76, CT art. 86: the settlement is paid within ten days of T.
DEADLINE_DAYS = 10
# R74, CT art. 80 last paragraph: the Labour Code's date.
CODE_DATE = date(1992, 5, 29)
# CT art. 95 ordinal 3: at most six months of salary.
JUDGMENT_MONTHS = 6

# Months of the ranges of arts. 76, 80 and 82.
THREE = 3
SIX = 6
YEAR = 12
FIVE_YEARS = 60
# Days of art. 80 (severance).
SEVERANCE_SHORT = 6
SEVERANCE_HALF_YEAR = 13
SEVERANCE_YEAR = 21
SEVERANCE_YEAR_LONG = 23
SEVERANCE_BEFORE_CODE = 15
# Days of art. 82 (economic assistance).
ASSISTANCE_SHORT = 5
ASSISTANCE_HALF_YEAR = 10
ASSISTANCE_YEAR = 15
# Days of art. 76 (notice).
NOTICE_SHORT = 7
NOTICE_HALF_YEAR = 14
NOTICE_YEAR = 28

# The articles each line cites on the settlement document (R81).
ARTICLES = {
    "DO_SAL": "CT art. 192",
    "DO_PREAV": "CT art. 76",
    "DO_CES": "CT art. 80",
    "DO_ASIST": "CT art. 82",
    "DO_NAV": "CT art. 219",
    "DO_VAC_NOD": "CT arts. 182, 184",
    "DO_ATRASO": "CT art. 86",
    "DO_PREAV_TRAB": "CT art. 79",
}


def _mayor(decide):
    return decide("D21") == "mayor"


def notice_days(served, decide):
    """R73, CT art. 76: the notice days required by the service on T. Under 3
    months, none; from 3 to 6 months, 7; over 6 months and up to one year,
    14; over one year, 28. Exactly one year is in both of the last two
    ranges: decision D21."""
    if not served.at_least(THREE):
        return 0
    if served.exactly(YEAR):
        return NOTICE_YEAR if _mayor(decide) else NOTICE_HALF_YEAR
    if served.more_than(YEAR):
        return NOTICE_YEAR
    if served.more_than(SIX):
        return NOTICE_HALF_YEAR
    return NOTICE_SHORT


def severance_days(served, decide, years_before_code=0):
    """R74, CT art. 80: the severance days of the service on T. Under 3
    months, none; from 3 to 6 months, 6; from 6 months to one year, 13; from
    one to five years, 21 a completed year; from five years, 23; from one
    year, plus the fraction of R7.3. At exactly 6 months, one year and five
    years the ranges overlap: decision D21. ``years_before_code`` completed
    years before 29 May 1992 count 15 days each (D24 ``quince_dias``), the
    rate of the others being set by the whole service."""
    if not served.at_least(THREE):
        return 0
    if served.years == 0:
        if served.exactly(SIX):
            return SEVERANCE_HALF_YEAR if _mayor(decide) else SEVERANCE_SHORT
        return SEVERANCE_HALF_YEAR if served.more_than(SIX) else SEVERANCE_SHORT
    if served.exactly(YEAR):
        return SEVERANCE_YEAR if _mayor(decide) else SEVERANCE_HALF_YEAR
    if served.exactly(FIVE_YEARS):
        rate = SEVERANCE_YEAR_LONG if _mayor(decide) else SEVERANCE_YEAR
        return served.years * rate
    rate = SEVERANCE_YEAR_LONG if served.years >= FIVE_YEARS // YEAR else SEVERANCE_YEAR
    before = min(years_before_code, served.years)
    return (
        before * SEVERANCE_BEFORE_CODE
        + (served.years - before) * rate
        + severance_fraction_days(served, decide)
    )


def assistance_days(served, decide):
    """R75, CT art. 82: the economic-assistance days of the service on T.
    Under 3 months, none; from 3 to 6 months, 5; from 6 months to one year,
    10; from one year, 15 a completed year, plus the fraction of D23. At
    exactly 6 months and one year the ranges overlap: decision D21."""
    if not served.at_least(THREE):
        return 0
    if served.years == 0:
        if served.exactly(SIX):
            return ASSISTANCE_HALF_YEAR if _mayor(decide) else ASSISTANCE_SHORT
        return ASSISTANCE_HALF_YEAR if served.more_than(SIX) else ASSISTANCE_SHORT
    if served.exactly(YEAR):
        return ASSISTANCE_YEAR if _mayor(decide) else ASSISTANCE_HALF_YEAR
    return served.years * ASSISTANCE_YEAR + assistance_fraction_days(served, decide)


class SettlementComputation(DoComputation):
    def __init__(self, payslip, contracts):
        super().__init__(payslip, contracts)
        self.termination = payslip.sudo().l10n_do_termination_id
        self._terms = None
        self._adw = None
        self._christmas = None
        self._worker = None
        # code -> {"days", "value", "article"} for the document (R81).
        self.details = {}
        # What the settlement keeps of the computation (R81).
        self.summary = {}

    def is_settlement(self):
        return self.slip.l10n_do_payslip_kind == "settlement"

    # Salary --------------------------------------------------------------------

    def salary_advanced(self):
        """R9, R56: the salary of the settlement's period that other off-cycle
        payslips (a vacation pay) already paid in advance, at most the
        salary the settlement pays: it is not paid twice, and nothing paid
        before is deducted (CT art. 201)."""
        if self._advanced is None:
            self._advanced = ZERO
            if self.is_settlement():
                paid = ZERO
                for payslip in self.slip.sudo()._l10n_do_advance_payslips():
                    paid += sum(
                        (
                            money(line.total)
                            for line in payslip.line_ids
                            if line.code == "DO_SAL"
                        ),
                        ZERO,
                    )
                own = sum((amount for _v, amount in self.salary_parts()), ZERO)
                self._advanced = -min(paid, max(own, ZERO))
        return float(self._advanced)

    # Called from the rules ---------------------------------------------------------

    def term(self, code):
        """The termination amount of ``code`` (R72-R76, R62)."""
        return float(self._termination().get(code, ZERO))

    def input(self, code):
        """R62: the vacation payout is computed, not typed."""
        if code == "DO_VAC_NOD" and self.termination:
            return self.term(code)
        return super().input(code)

    def christmas_salary(self):
        """``DO_NAV`` on a settlement (R27, D13)."""
        return self.term("DO_NAV")

    def christmas_extra(self):
        return 0.0

    def christmas_taxable(self):
        return 0.0

    def worker_notice(self):
        """``DO_PREAV_TRAB`` (R78, D25): the notice the worker did not give,
        at most the net pay without the Christmas salary (CT art. 222)."""
        if self._worker is None:
            self._worker = self._worker_notice()
        return float(self._worker)

    # The termination amounts ----------------------------------------------------

    def average_daily_wage(self):
        """R4 on T, with this payslip's own ordinary lines (R80)."""
        if self._adw is None:
            slip = self.slip.sudo()
            self._adw = self.employee.l10n_do_average_daily_wage(
                self.termination.date_end, payslip=slip, collector=self.collector
            )
            self.summary.update(
                {
                    "l10n_do_term_window_from": self._adw.window_start,
                    "l10n_do_term_window_to": self._adw.window_end,
                    "l10n_do_term_ordinary": float(money(self._adw.ordinary_salary)),
                    "l10n_do_term_months": float(self._adw.months),
                    "l10n_do_term_adw": format_rate(self._adw.value),
                }
            )
        return self._adw.value

    def _detail(self, code, days, value, total):
        self.details[code] = {
            "days": float(days),
            "value": format_rate(value),
            "amount": float(total),
            "article": ARTICLES.get(code, ""),
        }

    def _by_days(self, code, days):
        if not days:
            return ZERO
        value = self.average_daily_wage()
        total = amount(days, value)
        self._detail(code, days, value, total)
        return total

    def _termination(self):
        if self._terms is None:
            self._terms = {}
            if not self.termination:
                self.collector.error(
                    self.env._(
                        "A settlement is made from its termination record "
                        "(Payroll › Terminations)."
                    )
                )
            elif self.is_settlement():
                self._terms = self._settlement()
            else:
                self._terms = self._late_complement()
        return self._terms

    def _late_complement(self):
        """R76: the complement of the late days counted after the payment."""
        days = self.slip.sudo().l10n_do_late_days
        return {"DO_ATRASO": self._by_days("DO_ATRASO", days)}

    def _settlement(self):
        termination = self.termination
        slip = self.slip.sudo()
        employee = self.employee
        end = termination.date_end
        if slip.date_to != end:
            self.collector.error(
                self.env._(
                    "The settlement ends on the termination date, %(date)s.",
                    date=end.strftime("%d/%m/%Y"),
                )
            )
            return {}
        served = employee.l10n_do_service(end)
        if not served:
            return {}
        reason = termination.reason
        decide = self.decide
        terms = {}
        self.summary.update(
            {
                "l10n_do_term_service_years": served.years,
                "l10n_do_term_service_months": served.months,
                "l10n_do_term_service_days": served.days,
                "l10n_do_term_deadline": end + timedelta(days=DEADLINE_DAYS),
            }
        )
        # R73: notice.
        if reason in NOTICE_NOT_GIVEN + NOTICE_ALL:
            required = notice_days(served, decide)
            days = required
            if reason in NOTICE_NOT_GIVEN:
                days = max(required - termination.notice_days_given, 0)
            terms["DO_PREAV"] = self._by_days("DO_PREAV", days)
        # R74: severance.
        if reason in SEVERANCE:
            terms["DO_CES"] = self._severance(served)
        # R75: economic assistance.
        if reason in ASSISTANCE:
            terms["DO_ASIST"] = self._by_days(
                "DO_ASIST", assistance_days(served, decide)
            )
        # R76: late days, on notice and severance only.
        if terms.get("DO_PREAV") or terms.get("DO_CES"):
            terms["DO_ATRASO"] = self._late_days(end)
        # R62: vacation payout; R27, D13: Christmas salary.
        terms["DO_VAC_NOD"] = self._vacation_payout(end)
        terms["DO_NAV"] = self._christmas_salary(end)
        self._typed_caps(reason, terms)
        self._check_other_settlements()
        self._check_regular_payslips()
        return terms

    def _severance(self, served):
        """R74 with D24 for service before 29 May 1992."""
        decide = self.decide
        before = 0
        if served.start < CODE_DATE:
            option = decide("D24")
            if option == "monto_manual":
                typed = dec(super().input("DO_CES"))
                if not typed:
                    self.collector.error(
                        self.env._(
                            "Decision D24 says that the company types the severance "
                            "of %(employee)s: type it as the input DO_CES, with the "
                            "adviser's note in its description.",
                            employee=self.employee.name,
                        )
                    )
                return money(typed)
            before = service(served.start, CODE_DATE - timedelta(days=1)).years
        return self._by_days(
            "DO_CES", severance_days(served, decide, years_before_code=before)
        )

    def _late_days(self, end):
        """R76, T-W2: the days between the deadline (T + 10 days) and the
        planned pay date, × the average daily wage."""
        deadline = end + timedelta(days=DEADLINE_DAYS)
        pay_date = self.slip.l10n_do_pay_date or end
        days = (pay_date - deadline).days
        if days <= 0:
            return ZERO
        self.collector.warning(
            "T-W2",
            self.env._(
                "The settlement is paid %(days)s days after the ten-day deadline "
                "(CT art. 86).",
                days=days,
            ),
        )
        return self._by_days("DO_ATRASO", days)

    def _vacation_payout(self, end):
        """R62 (CT arts. 182, 184)."""
        payout = self.employee.l10n_do_vacation_payout(
            end, collector=self.collector, payslip=self.slip.sudo()
        )
        self.summary["l10n_do_term_daily_rate"] = format_rate(payout.rate)
        if payout.amount:
            self._detail("DO_VAC_NOD", payout.days, payout.rate, payout.amount)
        return payout.amount

    def _christmas_salary(self, end):
        """R27, D13: the Christmas salary of the year up to T, without
        projection, when it is paid with the settlement; less what the
        year's other payslips paid of it, so that it is never paid twice."""
        option = self.decide("D13")
        if option != "con_liquidacion":
            return ZERO
        employee = self.employee
        salary = employee.l10n_do_christmas_salary(
            end.year,
            date_to=end,
            payslip=self.slip.sudo(),
            collector=self.collector,
        )
        paid = employee._l10n_do_christmas_paid(end.year, exclude=self.slip)
        already = paid["DO_NAV"] + paid["DO_NAV_EXTRA"] + paid["DO_NAV_GRAV"]
        if already:
            self.collector.info(
                "T-I3",
                self.env._(
                    "Christmas salary of %(year)s already paid: %(paid)s; owed "
                    "up to the termination date: %(owed)s.",
                    year=end.year,
                    paid=format_amount(already),
                    owed=format_amount(salary.amount),
                ),
            )
        total = max(salary.amount - already, ZERO)
        if total:
            self.details["DO_NAV"] = {
                "days": 0.0,
                "value": format_amount(salary.ordinary_salary),
                "amount": float(total),
                "article": ARTICLES["DO_NAV"],
            }
        return money(total)

    def _typed_caps(self, reason, terms):
        """R72: the typed amounts of a dismissal declared unjustified or a
        resignation declared justified (art. 95 ordinal 3: at most six months
        of salary) and of force majeure (at most the severance) show their
        cap, and warn above it."""
        if reason not in JUDGMENT + FORCE_MAJEURE:
            return
        typed = dec(super().input("DO_TERM_EXTRA"))
        if reason in JUDGMENT:
            # TODO: question 1 of issue #351: six months of the average
            # monthly ordinary salary of the last year (R4 × 23.83).
            divisor = self.fig("DO_DIVISOR_DIARIO") or ZERO
            cap = money(self.average_daily_wage() * divisor * JUDGMENT_MONTHS)
            message = self.env._(
                "Salaries of art. 95, ordinal 3, typed as additional termination "
                "pay: at most six months, %(cap)s.",
                cap=format_amount(cap),
            )
        else:
            decide = self.decide
            served = self.employee.l10n_do_service(self.termination.date_end)
            days = severance_days(served, decide)
            cap = amount(days, self.average_daily_wage()) if days else ZERO
            message = self.env._(
                "Indemnity funded by an insurance, typed as additional "
                "termination pay: at most the severance, %(cap)s (CT art. 74).",
                cap=format_amount(cap),
            )
        self.collector.info("T-I4", message)
        if typed > cap:
            self.collector.warning(
                "T-W3",
                self.env._(
                    "The additional termination pay typed, %(typed)s, is above "
                    "its cap of %(cap)s.",
                    typed=format_amount(typed),
                    cap=format_amount(cap),
                ),
            )

    def _check_other_settlements(self):
        """H3's D-C8 for settlements: one settlement per employee and end."""
        others = (
            self.slip.sudo()
            .search(
                [
                    ("id", "!=", self.slip.id),
                    ("employee_id", "=", self.employee.id),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("l10n_do_reversed", "=", False),
                    ("l10n_do_payslip_kind", "=", "settlement"),
                    ("date_to", ">=", self.slip.date_from),
                ]
            )
            .filtered(lambda p: p._l10n_do_applies())
        )
        if others:
            self.collector.check_error(
                "D-C8",
                self.env._(
                    "%(employee)s already has a confirmed payslip for this "
                    "period: %(number)s.",
                    employee=self.employee.name,
                    number=", ".join(others.mapped(lambda p: p._l10n_do_label())),
                ),
            )

    def _check_regular_payslips(self):
        """T-E6 (R80): the settlement replaces the regular payslip of its
        period; one not confirmed stops the settlement's confirmation."""
        slip = self.slip.sudo()
        regular = slip._l10n_do_pending_regular()
        for other in regular:
            self.collector.check_error(
                "T-E6", other._l10n_do_replaced_message(other.date_from, other.date_to)
            )

    def _worker_notice(self):
        """R78: (required notice days − days given) × the average daily wage,
        owed by a worker who ended the contract without giving notice (T-I1);
        with D25 ``descontar``, deducted up to the net pay without the
        Christmas salary."""
        termination = self.termination
        if (
            not termination
            or not self.is_settlement()
            or termination.reason not in WORKER_NOTICE
        ):
            return ZERO
        served = self.employee.l10n_do_service(termination.date_end)
        if not served:
            return ZERO
        days = max(
            notice_days(served, self.decide) - termination.notice_days_given, 0
        )
        if not days:
            return ZERO
        owed = self._by_days("DO_PREAV_TRAB", days)
        option = self.decide("D25")
        deducted = ZERO
        if option == "descontar":
            earnings = deductions = christmas = ZERO
            for rule, total in self.lines:
                if rule._l10n_do_is_pay_item():
                    earnings += total
                    if rule.code == "DO_NAV":
                        christmas += total
                elif rule.category_id.code == "DO_DED":
                    deductions += total
            available = max(earnings - deductions - christmas, ZERO)
            deducted = min(owed, available)
        self.collector.info(
            "T-I1",
            self.env._(
                "Notice not given by the worker: %(amount)s (CT art. 79). "
                "Deducted: %(deducted)s. Not deducted: %(rest)s.",
                amount=format_amount(owed),
                deducted=format_amount(deducted),
                rest=format_amount(owed - deducted),
            ),
        )
        if not deducted:
            self.details.pop("DO_PREAV_TRAB", None)
        return money(deducted)
