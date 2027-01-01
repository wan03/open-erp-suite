# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The monthly computation of section F of specs/l10n_do_payroll.md for one
payslip, and its use for fortnightly payslips (section G).

The salary rules of the Dominican structures call this object, under the name
``do`` in their code: the earnings rules record their totals as they are
computed; the first rule that needs a base, a contribution or the ISR makes the
whole computation once, from the recorded earnings, the dated figures (R11) and
the company's decisions (R21).

Every missing figure or decision is recorded in the collector (R13). While
collecting, a missing value counts as nothing so that the computation can go on
and find the others; :meth:`finish` then stops the payslip with all of them in
one message, so that no amount computed that way is ever stored (R69).

A fortnightly payslip runs the same monthly computation (R57, R58, D10). The
first fortnight pays the salary of its own fifteen days; with D10
``proporcional`` its other amounts are half of the month computed on twice its
earnings, with ``segunda_quincena`` they are nil. The second fortnight computes
the whole month, with the first fortnight's earnings, and pays or withholds the
month's amount less what the confirmed first fortnight did, line by line, so
that the two always add up to the month (R59).

Off-cycle payslips (R8 of specs/l10n_do_payroll_statutory_pay.md) belong to
the month of their pay date, a settlement to the month of its end. Every
payslip but a first fortnight computes the month so far: the month of section F
on the earnings of the month's confirmed payslips and its own, less what those
payslips withheld, line by line. A payslip with no confirmed payslip before it
in its month computes exactly as before. An off-cycle payslip pays salary only
for the days of a regular period it pays in advance; the regular payslip of
that period then adds ``DO_SAL_ADEL``, the opposite amount (R9)."""

import calendar
from decimal import Decimal

from . import paid_time
from .engine import HUNDRED, TWELVE, ZERO, dec, isr_tax, money
from .lookup import Collector

FORTY_FOUR = Decimal("44")
RESULT_CODES = (
    "DO_BASE_TSS",
    "DO_BASE_INFOTEP",
    "DO_SFS",
    "DO_AFP",
    "DO_DEP",
    "DO_BASE_ISR",
    "DO_ISR_BRUTO",
    "DO_CRED_IR13",
    "DO_CRED_IR18",
    "DO_ISR",
    "DO_SFS_PAT",
    "DO_AFP_PAT",
    "DO_SRL",
    "DO_INFOTEP",
)
ONE = Decimal("1")
TWO = Decimal("2")
# R98 fields that add up over the two fortnights of a month (R59).
ADDITIVE = (
    "l10n_do_base_tss",
    "l10n_do_base_infotep",
    "l10n_do_base_isr",
    "l10n_do_isr_before_credits",
    "l10n_do_credit_ir13",
    "l10n_do_credit_ir18",
    "l10n_do_isr_withheld",
    "l10n_do_other_employers_pay",
    "l10n_do_other_pay_total",
    "l10n_do_dependant_charge",
    "l10n_do_sfs_base",
    "l10n_do_afp_base",
    "l10n_do_srl_base",
)


class DoComputation:
    def __init__(self, payslip, contracts):
        self.slip = payslip
        self.env = payslip.env
        self.company = payslip.company_id
        self.employee = payslip.employee_id.sudo()
        self.version = contracts[:1].sudo()
        # R10: one month, one set of figures; the month of an off-cycle payslip
        # is that of its pay date (R8).
        self.day = payslip._l10n_do_pay_month()
        kind = payslip.struct_id._l10n_do_kind() if payslip.struct_id else False
        self.offcycle = kind == "offcycle"
        # Section G: None for a monthly payslip, else 1 or 2 for the fortnight.
        self.half = None
        if kind == "fortnightly":
            self.half = 1 if payslip.date_from.day == 1 else 2
        self.collector = Collector()
        self.lines = []
        self.results = None
        self.credit_uses = []
        self.values = {}
        self._refund = None
        self._d8 = None
        self._paid = None
        self._salary = None
        self._first = None
        self._done = None
        self._advanced = None
        self._dep_charge = ZERO

    # Figures and decisions -------------------------------------------------------

    def fig(self, code):
        """The figure as a Decimal, or None when it is missing (recorded)."""
        value = self.env["base.time.parameter"].l10n_do_get_figure(
            code, self.day, self.company, collector=self.collector
        )
        if value is None:
            return None
        return value if isinstance(value, list | dict | str) else dec(value)

    def decide(self, code):
        """The option of the decision in force, or None when unanswered
        (recorded)."""
        return self.env["l10n_do.payroll.decision"].l10n_do_get_decision(
            code, self.day, self.company, collector=self.collector
        )

    # Called from the salary rules ------------------------------------------------

    @staticmethod
    def money(value):
        """Rounded half up to the cent (section F)."""
        return float(money(value))

    def record(self, rule, total):
        """A rule has been computed with this total."""
        self.lines.append((rule, money(total)))

    def input(self, code):
        """The amount typed for the input ``code`` on the payslip."""
        return self.money(
            sum(
                dec(line.amount)
                for line in self.slip.input_line_ids
                if line.code == code
            )
        )

    def has_input(self, code):
        return bool(self.input(code))

    def pays_salary(self):
        """Whether the payslip has a ``DO_SAL`` line: a regular payslip always;
        an off-cycle one when it pays salary in advance (R9)."""
        return not self.offcycle or bool(self._pay()["parts"])

    def salary_advanced(self):
        """``DO_SAL_ADEL``: minus the salary of this regular period that
        confirmed off-cycle payslips paid in advance (R9)."""
        if self._advanced is None:
            self._advanced = ZERO
            if not self.offcycle:
                for payslip in self.slip.sudo()._l10n_do_advance_payslips():
                    self._advanced -= sum(
                        (
                            money(line.total)
                            for line in payslip.line_ids
                            if line.code == "DO_SAL"
                        ),
                        ZERO,
                    )
        return float(self._advanced)

    def salary(self):
        """``DO_SAL``: the version's monthly wage for a full month (R43), prorated
        with D1 for part of a month (R61-R63), one part per version (R62)."""
        return float(sum((amount for _v, amount in self.salary_parts()), ZERO))

    def salary_parts(self):
        """(version, amount) of each version's part of ``DO_SAL`` (R62). The
        second fortnight pays the month's part of each version less what the
        first fortnight paid of it (R57)."""
        if self._salary is None:
            parts = self._pay()["parts"]
            first = self._first_lines("DO_SAL")
            if first:
                paid = {}
                for line in first:
                    paid[line.contract_id] = paid.get(line.contract_id, ZERO) + money(
                        line.total
                    )
                result = [
                    (version, amount - paid.pop(version, ZERO))
                    for version, amount in parts
                ]
                result += [(version, -amount) for version, amount in paid.items()]
                parts = [part for part in result if part[1]] or result[-1:]
            self._salary = parts
        return self._salary

    def maternity_half(self):
        """``DO_SAL_LM``: half the salary of the time of maternity leave when D4
        is ``mitad`` (R66); in the second fortnight, less the first's."""
        paid = sum((money(line.total) for line in self._first_lines("DO_SAL_LM")), ZERO)
        return float(self._pay()["maternity"] - paid)

    def dependants(self):
        """The number of additional dependants on the lookup date (R33)."""
        return self.employee.l10n_do_dependant_count(self.day)

    def dependant_line(self):
        """``DO_DEP`` as (amount, quantity): the charge per dependant times
        their number when that is the line's total (a month), else the total
        once (a fortnight's share, R57)."""
        total = dec(self.amount("DO_DEP"))
        count = self.dependants()
        if count and money(self._dep_charge * count) == total:
            return float(self._dep_charge), count
        return float(total), 1

    def education_refund(self):
        """``DO_REEMB``: the education credits paid once when D8 is
        ``reembolsar`` (R52)."""
        if self._refund is None:
            self._refund = ZERO
            if self.half == 1:
                # Credits belong to the month: the second fortnight (R57).
                return float(self._refund)
            open_credits = self._credits("gastos_educativos_ir18")
            if open_credits:
                self._d8 = self.decide("D8")
                if self._d8 == "reembolsar":
                    for credit in open_credits:
                        balance = money(credit.balance)
                        self.credit_uses.append((credit, balance, "refund"))
                        self._refund += balance
        return float(self._refund)

    def amount(self, code):
        """A result of the monthly computation, by line code."""
        if self.results is None:
            self._compute()
        return float(self.results.get(code, ZERO))

    # The computation -------------------------------------------------------------

    def _frame(self):
        """The period whose salary the payslip pays, and the part of the monthly
        wage that a whole period pays: the calendar month, all of it; for the
        first fortnight, the 1st to the 15th, half of it (R57). The second
        fortnight pays the month less the first (R57, R60)."""
        start = self.day
        if self.half == 1:
            return start, start.replace(day=15), ONE / TWO
        end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
        return start, end, ONE

    def _first_slips(self):
        """The confirmed first fortnight of a second fortnight's month (R60)."""
        if self._first is None:
            self._first = self.env["hr.payslip"]
            if self.half == 2:
                self._first = (
                    self.slip.sudo()
                    ._l10n_do_first_fortnight()
                    .filtered(lambda p: p.state == "done")
                )
        return self._first

    def _first_lines(self, code=None):
        return self._first_slips().line_ids.filtered(
            lambda line: code is None or line.code == code
        )

    def _pay(self):
        if self._paid is None:
            if self.offcycle:
                self._paid = self._advance_pay()
            else:
                self._paid = self._prorate(*self._frame())
        return self._paid

    def _advance_pay(self):
        """R9: the salary an off-cycle payslip pays in advance, for days of one
        regular period (a month, or a fortnight for a version paid twice a
        month), prorated with D1 over that period. Nothing when the regular
        payslip of those days is already confirmed (R56: "unless that salary
        was already paid")."""
        nothing = {"parts": [], "maternity": ZERO, "paid_share": ONE, "versions": []}
        slip = self.slip.sudo()
        period = slip._l10n_do_advance_period()
        if not period or slip._l10n_do_advance_paid():
            return nothing
        start, end, share = period
        return self._prorate(
            start,
            end,
            share,
            paid=(slip.l10n_do_advance_date_from, slip.l10n_do_advance_date_to),
        )

    def _prorate(self, start, end, share, paid=None):
        """The salary of the period [start, end] (section H): each version's wage
        times ``share`` for the time it is paid, by the method of D1 when the
        period is not paid whole; the half paid during maternity leave (D4); and
        the part of the scheduled hours paid, for D2 (R67). With ``paid``, a
        pair of dates, only those days of the period are paid (R9)."""
        parts = paid_time.parts(self.employee, start, end)
        if paid:
            for part in parts:
                part.start = max(part.start, paid[0])
                part.end = min(part.end, paid[1])
            parts = [part for part in parts if part.start <= part.end]
        leaves = paid_time.leaves(self.employee, start, end)
        codes = set(leaves.holiday_status_id.mapped("l10n_do_work_entry_code"))
        d3 = self.decide("D3") if paid_time.SICK in codes else None
        d4 = self.decide("D4") if paid_time.MATERNITY in codes else None
        for part in parts:
            part.measure(leaves, d3, d4)
        result = {"parts": [], "maternity": ZERO, "paid_share": ONE, "versions": []}
        if not parts:
            return result
        result["versions"] = [part.version for part in parts]
        whole = (
            len(parts) == 1
            and parts[0].start == start
            and parts[0].end == end
            and not parts[0].reduced
        )
        if whole:
            version = parts[0].version
            result["parts"] = [(version, money(dec(version.wage) * share))]
            return result
        method = self.decide("D1")
        divisor = self.fig("DO_DIVISOR_DIARIO") if method == "dias_2383" else None
        maternity = scheduled = paid_hours = ZERO
        for part in parts:
            wage = dec(part.version.wage)
            period_wage = wage * share
            paid = half = ZERO
            if method == "horas" and part.frame_hours:
                paid = period_wage * part.hours / part.frame_hours
                half = period_wage * part.maternity_hours / part.frame_hours
            elif method == "dias_calendario":
                paid = period_wage * part.calendar_days / part.frame_days
                half = period_wage * part.maternity_calendar_days / part.frame_days
            elif method == "dias_2383" and divisor:
                paid = min(wage / divisor * part.working_days, period_wage)
                half = wage / divisor * part.maternity_working_days
            result["parts"].append((part.version, money(paid)))
            maternity += half / 2
            scheduled = part.frame_hours
            paid_hours += part.hours
        result["maternity"] = money(maternity)
        result["paid_share"] = min(paid_hours / scheduled, ONE) if scheduled else ZERO
        return result

    def _credits(self, credit_type, used=None):
        """The employee's credits of a type with a balance, notified by the end of
        the period, oldest first (R35, R52). ``used`` adds back to a credit's
        balance what the month's confirmed payslips used of it (R8)."""
        used = used or {}
        return (
            self.employee.l10n_do_credit_ids.filtered(
                lambda c: c.credit_type == credit_type
                and c.date_notified <= self.slip.date_to
                and money(c.balance) + used.get(c, ZERO) > ZERO
            )
        ).sorted(lambda c: (c.date_notified, c.id))

    def _month_credit_uses(self):
        """What the month's confirmed payslips used of each credit against the
        ISR (R8): the month so far applies the credits to the month's ISR."""
        used = {}
        if self.half == 1:
            return used
        for use in self._month_done().l10n_do_credit_use_ids:
            if use.use == "isr":
                used[use.credit_id] = used.get(use.credit_id, ZERO) + money(use.amount)
        return used

    def _weekly_hours(self):
        versions = self._pay()["versions"] or self.version
        return dec(versions[-1].l10n_do_weekly_hours())

    def _compute(self):
        self._check_identity()
        self._check_minimum_wage()
        earnings = [
            (rule, total) for rule, total in self.lines if rule._l10n_do_is_pay_item()
        ]
        for rule, _total in earnings:
            message = rule._l10n_do_flags_error()
            if message:
                self.collector.error(message)
        if not self.half:
            self._month_so_far(earnings)
            return
        option = self.decide("D10")
        if self.half == 1 and option == "segunda_quincena":
            # R58: the first fortnight withholds and charges nothing.
            results, values = self._month_free()
            self.results = dict.fromkeys(results, ZERO)
            self.values = values
        elif self.half == 1:
            # R57: half of the month computed on twice the fortnight's earnings;
            # credits are the second fortnight's.
            doubled = [(rule, total * TWO) for rule, total in earnings]
            results, values = self._month(doubled, with_credits=False)
            self.results = {
                code: money(amount / TWO) for code, amount in results.items()
            }
            self.values = self._scale(values, lambda amount: money(amount / TWO))
        else:
            # R57, R58, R60: the month, less what the first fortnight did; with
            # R8, less what every confirmed payslip of the month did.
            self._month_so_far(earnings)

    def _month_done(self):
        """The confirmed payslips of the employee and month, other than this
        one, not refunds and not reversed (R8): the first fortnight of a second
        fortnight among them (R57)."""
        if self._done is None:
            self._done = self.slip.sudo()._l10n_do_month_payslips()
        return self._done

    def _month_so_far(self, earnings):
        """R8: section F on the earnings of the month's confirmed payslips and
        this one's, less what those payslips paid or withheld, line by line.
        Alone in its month, a payslip computes its own month (section F)."""
        done = self._month_done()
        if not done:
            self.results, self.values = self._month(earnings)
            return
        earnings = earnings + [
            (line.salary_rule_id, money(line.total))
            for line in done.line_ids
            if line.salary_rule_id._l10n_do_is_pay_item()
        ]
        results, values = self._month(earnings)
        withheld = {}
        for line in done.line_ids:
            withheld[line.code] = withheld.get(line.code, ZERO) + money(line.total)
        self.results = {
            code: amount - withheld.get(code, ZERO) for code, amount in results.items()
        }
        self.values = self._less(values, done)

    @staticmethod
    def _scale(values, operation):
        """The R98 values with each additive amount passed through
        ``operation``."""
        values = dict(values)
        for field in ADDITIVE:
            values[field] = float(operation(dec(values[field])))
        exempt = values["l10n_do_exempt_income"] or {}
        values["l10n_do_exempt_income"] = {
            code: float(operation(dec(amount))) for code, amount in exempt.items()
        } or False
        return values

    @staticmethod
    def _less(values, first):
        """The month's R98 values less those of the first fortnight (R59)."""
        values = dict(values)
        for field in ADDITIVE:
            values[field] = float(
                money(dec(values[field]) - sum((dec(p[field]) for p in first), ZERO))
            )
        exempt = {
            code: dec(amount)
            for code, amount in (values["l10n_do_exempt_income"] or {}).items()
        }
        for payslip in first:
            for code, amount in (payslip.l10n_do_exempt_income or {}).items():
                exempt[code] = exempt.get(code, ZERO) - dec(amount)
        values["l10n_do_exempt_income"] = {
            code: float(money(amount)) for code, amount in exempt.items() if amount
        } or False
        return values

    def _month_free(self):
        """The result codes and R98 values of a payslip that withholds and
        charges nothing (R58)."""
        agent = self.employee.l10n_do_withholding_agent(self.day)
        results = dict.fromkeys(RESULT_CODES, ZERO)
        values = dict.fromkeys(ADDITIVE, 0.0)
        values.update(
            self._identity_values(agent, self.dependants()),
            l10n_do_exempt_income=False,
        )
        return results, values

    def _identity_values(self, agent, count):
        document_type, document = self._identity()
        return {
            "l10n_do_agent_rnc": agent.agent_rnc
            if agent.kind == "otro_agente"
            else False,
            "l10n_do_dependant_count": count,
            "l10n_do_id_type": document_type,
            "l10n_do_id_number": document,
        }

    def _month(self, earnings, with_credits=True):
        """The month of section F for these earnings: the result of each line
        code and the R98 values. Credits are applied unless ``with_credits`` is
        False (the first fortnight, R57)."""
        employee = self.employee
        bases = self._bases(earnings)
        tss = self._contributions(bases["tss"])
        infotep_rate = self.fig("DO_INFOTEP_EMPLEADOR")
        infotep = (
            money(bases["infotep"] * infotep_rate / HUNDRED)
            if infotep_rate is not None
            else ZERO
        )

        # Additional dependants (R48, D5).
        count = self.dependants()
        charge = dependants = ZERO
        d5 = None
        if count:
            d5 = self.decide("D5")
            charge = self.fig("DO_DEP_ADIC") or ZERO
            dependants = money(count * charge)
        self._dep_charge = charge

        # ISR base (R49, R50, D9).
        agent = employee.l10n_do_withholding_agent(self.day)
        other_employers = self._other_employers(agent, tss["caps"])
        isr_base = bases["taxable"] + other_employers["added"] - tss["sfs"]
        isr_base -= tss["afp"]
        if d5 == "si":
            isr_base -= dependants
        isr = self._isr(agent, isr_base, bases["irregular"])
        applied = (
            self._apply_credits(isr)
            if with_credits
            else {"saldo_favor_ir13": ZERO, "gastos_educativos_ir18": ZERO}
        )
        isr_withheld = isr - sum(applied.values())

        results = {
            "DO_BASE_TSS": tss["base"],
            "DO_BASE_INFOTEP": bases["infotep"],
            "DO_SFS": tss["sfs"],
            "DO_AFP": tss["afp"],
            "DO_DEP": dependants,
            "DO_BASE_ISR": isr_base,
            "DO_ISR_BRUTO": isr,
            "DO_CRED_IR13": applied["saldo_favor_ir13"],
            "DO_CRED_IR18": applied["gastos_educativos_ir18"],
            "DO_ISR": isr_withheld,
            "DO_SFS_PAT": tss["sfs_employer"],
            "DO_AFP_PAT": tss["afp_employer"],
            "DO_SRL": tss["srl"],
            "DO_INFOTEP": infotep,
        }
        # R98: what later items read on the payslip.
        values = {
            "l10n_do_base_tss": float(tss["base"]),
            "l10n_do_base_infotep": float(bases["infotep"]),
            "l10n_do_base_isr": float(isr_base),
            "l10n_do_isr_before_credits": float(isr),
            "l10n_do_credit_ir13": float(applied["saldo_favor_ir13"]),
            "l10n_do_credit_ir18": float(applied["gastos_educativos_ir18"]),
            "l10n_do_isr_withheld": float(isr_withheld),
            "l10n_do_other_employers_pay": float(other_employers["reported"]),
            "l10n_do_exempt_income": {
                code: float(amount)
                for code, amount in bases["exempt"].items()
                if amount
            }
            or False,
            "l10n_do_other_pay_total": float(bases["other_pay"]),
            "l10n_do_dependant_charge": float(dependants),
            "l10n_do_sfs_base": float(tss["sfs_base"]),
            "l10n_do_afp_base": float(tss["afp_base"]),
            "l10n_do_srl_base": float(tss["srl_base"]),
            **self._identity_values(agent, count),
        }
        return results, values

    def _bases(self, earnings):
        """The month's bases (R44) and what goes where (R38, D7)."""
        d7 = None
        if any(
            total and "d7" in (rule.l10n_do_tss_base, rule.l10n_do_tss_field)
            for rule, total in earnings
        ):
            d7 = self.decide("D7")
        bases = dict.fromkeys(
            ("tss", "infotep", "taxable", "irregular", "other_pay"), ZERO
        )
        bases["exempt"] = exempt = {}
        for rule, total in earnings:
            tss = rule.l10n_do_tss_base
            if tss == "yes" or (tss == "d7" and d7 == "si"):
                bases["tss"] += total
            if rule.l10n_do_infotep_base == "yes":
                bases["infotep"] += total
            if rule.l10n_do_isr == "taxable":
                bases["taxable"] += total
                if rule.l10n_do_irregular == "yes":
                    bases["irregular"] += total
            field = rule.l10n_do_tss_field
            if field == "d7":
                field = "salary" if d7 == "si" else "other"
            if field == "other":
                bases["other_pay"] += total
            elif field == "exempt":
                code = rule.l10n_do_exempt_code or ""
                exempt[code] = exempt.get(code, ZERO) + total
        return bases

    def _contributions(self, tss_raw):
        """Employee and employer contributions (R45-R47, R67)."""
        result = dict.fromkeys(
            (
                "sfs",
                "afp",
                "sfs_employer",
                "afp_employer",
                "srl",
                "sfs_base",
                "afp_base",
                "srl_base",
            ),
            ZERO,
        )
        result.update(base=tss_raw, caps=None)
        if not self.employee.l10n_do_contributes:
            self.collector.info(
                "D-I1",
                self.env._(
                    "%(employee)s does not contribute to Social Security (foreign "
                    "worker without residence).",
                    employee=self.employee.name,
                ),
            )
            return result
        caps = result["caps"] = self._caps()
        rates = [
            self.fig(code)
            for code in (
                "DO_SFS_EMPLEADO",
                "DO_AFP_EMPLEADO",
                "DO_SFS_EMPLEADOR",
                "DO_AFP_EMPLEADOR",
                "DO_SRL_RATE",
            )
        ]
        if tss_raw > ZERO:
            result["base"] = self._minimum_base(tss_raw)
        if not caps or None in rates:
            return result
        base = result["base"]
        sfs_rate, afp_rate, sfs_er_rate, afp_er_rate, srl_rate = rates
        sfs_base = result["sfs_base"] = min(base, caps[0])
        afp_base = result["afp_base"] = min(base, caps[1])
        srl_base = result["srl_base"] = min(base, caps[2])
        result["sfs"] = money(sfs_base * sfs_rate / HUNDRED)
        result["afp"] = money(afp_base * afp_rate / HUNDRED)
        result["sfs_employer"] = money(sfs_base * sfs_er_rate / HUNDRED)
        result["afp_employer"] = money(afp_base * afp_er_rate / HUNDRED)
        result["srl"] = money(srl_base * srl_rate / HUNDRED)
        return result

    def _isr(self, agent, isr_base, irregular):
        """The ISR of the month (R51, D6)."""
        if agent.kind == "otro_agente":
            self.collector.info(
                "D-I2",
                self.env._(
                    "The single ISR withholding agent of %(employee)s is another "
                    "employer (RNC %(rnc)s).",
                    employee=self.employee.name,
                    rnc=agent.agent_rnc,
                ),
            )
            return ZERO
        scale = self.fig("DO_ISR_ESCALA")
        d6 = self.decide("D6") if irregular > ZERO else None
        if scale is None:
            return ZERO
        if d6 == "marginal":
            regular = TWELVE * (isr_base - irregular)
            return money(
                isr_tax(scale, regular) / TWELVE
                + isr_tax(scale, regular + irregular)
                - isr_tax(scale, regular)
            )
        return money(isr_tax(scale, TWELVE * isr_base) / TWELVE)

    def _apply_credits(self, isr):
        """ISR credits: IR-13 first, then IR-18 when offset (R52, D8). In the
        month so far (R8), the credits go against the month's ISR, with what
        the month's confirmed payslips used of them added back; this payslip
        records the rest of each use."""
        remaining = isr
        applied = {"saldo_favor_ir13": ZERO, "gastos_educativos_ir18": ZERO}
        self.education_refund()
        used = self._month_credit_uses()
        for credit_type in applied:
            if credit_type == "gastos_educativos_ir18" and self._d8 != "compensar":
                continue
            for credit in self._credits(credit_type, used):
                before = used.get(credit, ZERO)
                use = min(money(credit.balance) + before, remaining)
                if use <= ZERO:
                    break
                if use != before:
                    self.credit_uses.append((credit, use - before, "isr"))
                applied[credit_type] += use
                remaining -= use
        return applied

    def _caps(self):
        """The SFS, AFP and SRL caps: multiples of the SMN (R45, R46)."""
        smn = self.fig("DO_SMN")
        multiples = [
            self.fig(code)
            for code in ("DO_TOPE_SFS_SMN", "DO_TOPE_AFP_SMN", "DO_TOPE_SRL_SMN")
        ]
        if smn is None or None in multiples:
            return None
        return [smn * times for times in multiples]

    def _minimum_base(self, base):
        """The base for SFS, AFP and SRL after decision D2 (R67)."""
        minimum = self.company.l10n_do_min_wage(self.day, self.collector)
        if minimum is None or base >= dec(minimum):
            return base
        minimum = dec(minimum)
        option = self.decide("D2")
        if option == "siempre":
            return minimum
        if option == "proporcional":
            part_time = min(self._weekly_hours() / FORTY_FOUR, ONE)
            share = self._pay()["paid_share"]
            if self.offcycle:
                # The month's paid share, not that of the days paid in advance.
                start, end, _whole = self._frame()
                share = self._prorate(start, end, ONE)["paid_share"]
            return max(base, money(minimum * part_time * share))
        return base

    def _other_employers(self, agent, caps):
        """Other employers' pay added to the ISR base (R50, D9)."""
        reported = ZERO
        if agent.kind == "esta_empresa":
            typed = [
                line
                for line in self.slip.input_line_ids
                if line.code == "DO_OTROS_EMPL" and line.amount
            ]
            if not typed and self.half != 1:
                # The month's figure typed on the first fortnight (R57) or on
                # another payslip of the month (R8).
                typed = [
                    line
                    for line in self._month_done().input_line_ids
                    if line.code == "DO_OTROS_EMPL" and line.amount
                ]
            reported = (
                money(sum((dec(line.amount) for line in typed), ZERO))
                if typed
                else dec(agent.other_pay)
            )
        added = ZERO
        if reported > ZERO:
            option = self.decide("D9")
            if option == "tal_cual":
                added = reported
            elif option == "neto_tss":
                # The caps apply to the other employers' pay alone, not to its sum
                # with this employer's pay (confirmed on issue #282).
                caps = caps or self._caps()
                rates = [self.fig(c) for c in ("DO_SFS_EMPLEADO", "DO_AFP_EMPLEADO")]
                if caps and None not in rates:
                    added = (
                        reported
                        - money(min(reported, caps[0]) * rates[0] / HUNDRED)
                        - money(min(reported, caps[1]) * rates[1] / HUNDRED)
                    )
        return {"reported": reported, "added": added}

    def _check_identity(self):
        """R70: the employee's identity documents (D-C1 to D-C4, D-C10)."""
        employee = self.employee
        cedula, nss = employee.identification_id, employee.ssnid
        passport = employee.passport_id
        if not (cedula or nss or passport):
            self.collector.check_error(
                "D-C1",
                self.env._(
                    "The cédula, NSS or passport of %(employee)s is missing.",
                    employee=employee.name,
                ),
            )
            return
        if cedula and not employee.l10n_do_cedula_is_well_formed():
            self.collector.check_error(
                "D-C2",
                self.env._(
                    "The cédula %(cedula)s of %(employee)s is not valid.",
                    cedula=cedula,
                    employee=employee.name,
                ),
            )
            return
        if cedula and not employee.l10n_do_cedula_is_valid():
            # Issue #333: TSS does not check the digit and real cédulas fail it.
            self.collector.warning(
                "D-C10",
                self.env._(
                    "The check digit of the cédula %(cedula)s of %(employee)s is "
                    "not the expected one. Compare the number with the identity "
                    "document.",
                    cedula=cedula,
                    employee=employee.name,
                ),
            )
        if cedula and not nss:
            self.collector.warning(
                "D-C3",
                self.env._(
                    "%(employee)s has no NSS; the TSS will identify them by their "
                    "cédula.",
                    employee=employee.name,
                ),
            )
        elif passport and not cedula and not nss and employee.l10n_do_contributes:
            self.collector.warning(
                "D-C4",
                self.env._(
                    "%(employee)s only has a passport but contributes to Social "
                    "Security: check their NSS.",
                    employee=employee.name,
                ),
            )

    def _check_minimum_wage(self):
        """R71: each version's monthly wage against the minimum in force on the
        lookup date (D-C5), unless it has a recorded exception (D-C6)."""
        for version in self._pay()["versions"] or self.version:
            message = version._l10n_do_min_wage_message(self.day, self.collector)
            if not message:
                continue
            reason = version.sudo().l10n_do_min_wage_exception
            if reason:
                self.collector.info(
                    "D-C6",
                    self.env._(
                        "Salary below the minimum with a recorded exception: "
                        "%(reason)s.",
                        reason=reason,
                    ),
                )
            else:
                self.collector.check_error("D-C5", message)

    def _identity(self):
        """The identity document of the employee used (R98)."""
        employee = self.employee
        if employee.identification_id:
            return "cedula", employee.identification_id
        if employee.passport_id:
            return "pasaporte", employee.passport_id
        return False, False

    def finish(self):
        """At the end of the rules: stop with every missing item (R13)."""
        if self.results is None:
            self._compute()
        self.collector.raise_if_errors()


__all__ = ["Collector", "DoComputation"]
