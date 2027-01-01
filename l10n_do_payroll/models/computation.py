# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The monthly computation of section F of specs/l10n_do_payroll.md for one
payslip.

The salary rules of the Dominican structures call this object, under the name
``do`` in their code: the earnings rules record their totals as they are
computed; the first rule that needs a base, a contribution or the ISR makes the
whole computation once, from the recorded earnings, the dated figures (R11) and
the company's decisions (R21).

Every missing figure or decision is recorded in the collector (R13). While
collecting, a missing value counts as nothing so that the computation can go on
and find the others; :meth:`finish` then stops the payslip with all of them in
one message, so that no amount computed that way is ever stored (R69)."""

from decimal import Decimal

from .engine import HUNDRED, TWELVE, ZERO, dec, isr_tax, money
from .lookup import Collector

FORTY_FOUR = Decimal("44")


class DoComputation:
    def __init__(self, payslip, contracts):
        self.slip = payslip
        self.env = payslip.env
        self.company = payslip.company_id
        self.employee = payslip.employee_id.sudo()
        self.version = contracts[:1].sudo()
        # R10: one month, one set of figures.
        self.day = payslip.date_from.replace(day=1)
        self.collector = Collector()
        self.lines = []
        self.results = None
        self.credit_uses = []
        self.values = {}
        self._refund = None
        self._d8 = None
        self._partial = None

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

    def salary(self):
        """``DO_SAL``: the version's monthly wage for a full month (R43)."""
        if self._part_of_month():
            # TODO(I5, R61-R63): prorate with D1. Until then a payslip of part of a
            # month needs D1 and stops instead of paying the whole month.
            option = self.decide("D1")
            if option:
                self.collector.error(
                    self.env._(
                        "The payslip of %(employee)s covers part of a month or "
                        "more than one version. Paying part of a month is not "
                        "available yet in this version of the module.",
                        employee=self.employee.name,
                    )
                )
            return 0.0
        return self.money(dec(self.version.wage))

    def dependants(self):
        """The number of additional dependants on the lookup date (R33)."""
        return self.employee.l10n_do_dependant_count(self.day)

    def education_refund(self):
        """``DO_REEMB``: the education credits paid once when D8 is
        ``reembolsar`` (R52)."""
        if self._refund is None:
            self._refund = ZERO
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

    def _part_of_month(self):
        """Whether the employee's versions leave out part of the month, or more
        than one version is in force in it (R61, R62)."""
        if self._partial is None:
            start, end = self.slip.date_from, self.slip.date_to
            versions = self.employee.version_ids.filtered(
                lambda v: v.contract_date_start
                and v.date_start <= end
                and (not v.date_end or v.date_end >= start)
            )
            self._partial = len(versions) != 1 or not (
                versions.date_start <= start
                and (not versions.date_end or versions.date_end >= end)
            )
        return self._partial

    def _credits(self, credit_type):
        """The employee's credits of a type with a balance, notified by the end of
        the period, oldest first (R35, R52)."""
        return (
            self.employee.l10n_do_credit_ids.filtered(
                lambda c: c.credit_type == credit_type
                and c.date_notified <= self.slip.date_to
                and money(c.balance) > ZERO
            )
        ).sorted(lambda c: (c.date_notified, c.id))

    def _weekly_hours(self):
        return dec(self.version.l10n_do_weekly_hours())

    def _compute(self):
        employee = self.employee
        earnings = [
            (rule, total) for rule, total in self.lines if rule._l10n_do_is_pay_item()
        ]
        for rule, _total in earnings:
            message = rule._l10n_do_flags_error()
            if message:
                self.collector.error(message)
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

        # ISR base (R49, R50, D9).
        agent = employee.l10n_do_withholding_agent(self.day)
        other_employers = self._other_employers(agent, tss["caps"])
        isr_base = bases["taxable"] + other_employers["added"] - tss["sfs"]
        isr_base -= tss["afp"]
        if d5 == "si":
            isr_base -= dependants
        isr = self._isr(agent, isr_base, bases["irregular"])
        applied = self._apply_credits(isr)
        isr_withheld = isr - sum(applied.values())

        self.results = {
            "DO_BASE_TSS": tss["base"],
            "DO_BASE_INFOTEP": bases["infotep"],
            "DO_SFS": tss["sfs"],
            "DO_AFP": tss["afp"],
            "DO_DEP": dependants,
            "DO_DEP_CHARGE": charge,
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
        document_type, document = self._identity()
        self.values = {
            "l10n_do_base_tss": float(tss["base"]),
            "l10n_do_base_infotep": float(bases["infotep"]),
            "l10n_do_base_isr": float(isr_base),
            "l10n_do_isr_before_credits": float(isr),
            "l10n_do_credit_ir13": float(applied["saldo_favor_ir13"]),
            "l10n_do_credit_ir18": float(applied["gastos_educativos_ir18"]),
            "l10n_do_isr_withheld": float(isr_withheld),
            "l10n_do_other_employers_pay": float(other_employers["reported"]),
            "l10n_do_agent_rnc": agent.agent_rnc
            if agent.kind == "otro_agente"
            else False,
            "l10n_do_exempt_income": {
                code: float(amount)
                for code, amount in bases["exempt"].items()
                if amount
            }
            or False,
            "l10n_do_other_pay_total": float(bases["other_pay"]),
            "l10n_do_dependant_count": count,
            "l10n_do_dependant_charge": float(dependants),
            "l10n_do_sfs_base": float(tss["sfs_base"]),
            "l10n_do_afp_base": float(tss["afp_base"]),
            "l10n_do_srl_base": float(tss["srl_base"]),
            "l10n_do_id_type": document_type,
            "l10n_do_id_number": document,
        }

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
        """ISR credits: IR-13 first, then IR-18 when offset (R52, D8)."""
        remaining = isr
        applied = {"saldo_favor_ir13": ZERO, "gastos_educativos_ir18": ZERO}
        self.education_refund()
        for credit_type in applied:
            if credit_type == "gastos_educativos_ir18" and self._d8 != "compensar":
                continue
            for credit in self._credits(credit_type):
                use = min(money(credit.balance), remaining)
                if use <= ZERO:
                    break
                self.credit_uses.append((credit, use, "isr"))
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
            # TODO(I5, R67): times paid scheduled hours ÷ scheduled hours of the
            # month; a payslip of part of a month stops for now (R61), so the
            # month is whole here.
            part_time = min(self._weekly_hours() / FORTY_FOUR, Decimal("1"))
            return max(base, money(minimum * part_time))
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
            reported = (
                dec(self.input("DO_OTROS_EMPL")) if typed else dec(agent.other_pay)
            )
        added = ZERO
        if reported > ZERO:
            option = self.decide("D9")
            if option == "tal_cual":
                added = reported
            elif option == "neto_tss":
                # TODO(question 3 of the PR): caps on the other pay alone, not on
                # the sum with this employer's pay.
                caps = caps or self._caps()
                rates = [self.fig(c) for c in ("DO_SFS_EMPLEADO", "DO_AFP_EMPLEADO")]
                if caps and None not in rates:
                    added = (
                        reported
                        - money(min(reported, caps[0]) * rates[0] / HUNDRED)
                        - money(min(reported, caps[1]) * rates[1] / HUNDRED)
                    )
        return {"reported": reported, "added": added}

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
