# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Hours sheets on Dominican payslips (R47 of
specs/l10n_do_payroll_statutory_pay.md): the regular payslip and the settlement
read the approved sheets' hours of the days of their period and pay them at the
hourly rate of the day they were worked (R6), one line per rate; other
off-cycle payslips never read the sheets. The increases are dated figures
(R39), and attendance changed after payment is shown, never paid (R49)."""

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from odoo import Command, fields, models

from odoo.addons.l10n_do_payroll.models.engine import ZERO, dec, money
from odoo.addons.l10n_do_payroll.models.figure import format_day

from . import hours as engine
from .hours_sheet import SYSTEM
from .salary_rule import ACCOUNTS, MODULE

STASH = "l10n_do_payroll_overtime_pay"
# R39, R43, R44: the figure (a percentage) of the increase each item pays, and
# whether the item pays the hour itself too. Holiday and weekly-rest work take
# their factor from D16 and D17 (R45, R46).
INCREASES = {
    engine.HEX35: ("DO_HEX_RECARGO", True),
    engine.HEX100: ("DO_HEX_RECARGO_ALTO", True),
    engine.NOCT: ("DO_NOCT_RECARGO", False),
    engine.NOCT_HEX: ("DO_NOCT_RECARGO", False),
}
HUNDRED = Decimal(100)
DOUBLE_OR_INCREASE = {"doble": Decimal("2"), "recargo": Decimal("1")}
DECISION_OF = {engine.FERIADO: "D16", engine.DESCANSO: "D17"}


class HoursPay:
    """The hours a payslip pays, computed once, the first time a rule asks
    (the rules call it ``do_hours`` in their code)."""

    def __init__(self, payslip, computation):
        self.slip = payslip
        self.env = payslip.env
        self.do = computation
        self.collector = computation.collector
        self._parts = None
        # sheet lines of the days of the period, to link to the payslip
        self.lines = self.env["l10n_do.payroll.hours.line"]
        # attendance changed after payment, shown on the payslip (R49)
        self.corrections = self.env["l10n_do.payroll.hours.correction"]

    # Called from the salary rules --------------------------------------------------

    def has(self, code):
        return bool(self.parts(code))

    def amount(self, code):
        return float(sum((part["amount"] for part in self.parts(code)), ZERO))

    def parts(self, code=None):
        """The payslip's lines of the hours items: one per item and hourly
        rate (R47)."""
        if self._parts is None:
            self._parts = self._compute()
        if code is None:
            return self._parts
        return [part for part in self._parts if part["code"] == code]

    # Computation ---------------------------------------------------------------

    def reads_sheets(self):
        """R47: a regular payslip and a settlement read the hours sheets; any
        other off-cycle payslip never does."""
        slip = self.slip
        return (
            not slip._l10n_do_offcycle()
            or slip.l10n_do_payslip_kind == "settlement"
        )

    def _sheets(self, states):
        """The employee's sheets of the given states whose week touches the
        payslip's dates."""
        slip = self.slip
        if not self.reads_sheets():
            return self.env["l10n_do.payroll.hours.sheet"]
        return (
            self.env["l10n_do.payroll.hours.sheet"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", slip.employee_id.id),
                    ("company_id", "=", slip.company_id.id),
                    ("state", "in", states),
                    ("week_start", "<=", slip.date_to),
                    ("week_start", ">=", slip.date_from - timedelta(days=6)),
                ],
                order="week_start",
            )
        )

    def _in_period(self, day):
        return self.slip.date_from <= day <= self.slip.date_to

    def _typed(self):
        """Hours typed as payslip inputs of the items' codes (R47): hours (test
        C11), priced at the rate of the payslip's last day."""
        typed = defaultdict(Decimal)
        for line in self.slip.input_line_ids:
            if line.code in engine.CODES and line.amount:
                typed[line.code] += dec(line.amount)
        return dict(typed)

    def _compute(self):
        slip = self.slip
        if slip.credit_note:
            return []
        hours = defaultdict(Decimal)  # (code, day) -> hours
        for sheet in self._sheets(("borrador",)):
            if any(self._in_period(line.date) for line in sheet.line_ids):
                # H-W3
                self.collector.warning(
                    "H-W3",
                    self.env._(
                        "The hours sheet of %(employee)s for the week of %(day)s "
                        "is not approved and was not paid.",
                        employee=slip.employee_id.name,
                        day=format_day(sheet.week_start),
                    ),
                )
        typed = self._typed()
        sheets = self._sheets(("aprobada", "pagada"))
        for sheet in sheets:
            self._read_sheet(sheet, hours)
        if typed:
            for sheet in sheets:
                if any(self._in_period(line.date) for line in sheet.line_ids):
                    # H-W2
                    self.collector.warning(
                        "H-W2",
                        self.env._(
                            "The overtime typed by hand replaces the hours sheet "
                            "of the week of %(day)s.",
                            day=format_day(sheet.week_start),
                        ),
                    )
            hours = defaultdict(
                Decimal,
                {key: value for key, value in hours.items() if key[0] not in typed},
            )
            for code, amount in typed.items():
                hours[(code, slip.date_to)] += amount
        if self.reads_sheets():
            self._check_quarter()
            self._check_corrections()
        return self._price(hours)

    def _check_quarter(self):
        """R48, H-W1: more overtime hours in the quarter of the payslip's last
        day, up to that day, than the figure of that day allows."""
        slip = self.slip
        Sheet = self.env["l10n_do.payroll.hours.sheet"]
        first, _last = engine.quarter(slip.date_to)
        total = Sheet._l10n_do_quarter_overtime(
            slip.employee_id, slip.company_id, first, slip.date_to
        )
        message = Sheet._l10n_do_quarter_message(
            slip.employee_id,
            total,
            slip.date_to,
            slip.company_id,
            collector=self.collector,
        )
        if message:
            self.collector.warning("H-W1", message)

    def _check_corrections(self):
        """R49, H-W4: the employee's attendance changed after a payment, until
        a confirmed payslip has shown it. Nothing is paid or deducted."""
        slip = self.slip
        self.corrections = (
            self.env["l10n_do.payroll.hours.correction"]
            ._l10n_do_open(slip.employee_id, slip.company_id)
            .with_env(self.env)
        )
        for correction in self.corrections:
            self.collector.warning("H-W4", correction.message)

    def _read_sheet(self, sheet, hours):
        """Add the hours of the sheet's days inside the period (R47)."""
        slip = self.slip
        lines = sheet.line_ids.filtered(
            lambda line: self._in_period(line.date)
            and not (
                line.payslip_id
                and line.payslip_id != slip
                and line.payslip_id.state == "done"
                and not line.payslip_id.l10n_do_reversed
            )
        )
        if not lines:
            return
        week = sheet._l10n_do_week(self.collector)
        if week is None:
            # R39: a missing figure stops the computation (in the collector).
            return
        self.lines |= lines
        d14, d15, d26 = sheet._l10n_do_options(week, self.do.day, self.collector)
        rows = week.rows(d14, d15, d26)
        keys = set(lines.ids)
        choices = {line.id: line.rest_choice for line in lines}
        compensated = set()
        for (day, key, kind, code), seconds in rows.items():
            if key not in keys:
                continue
            date = week.date(day)
            if kind == engine.REST and choices.get(key) != "pago":
                # R46: rest compensated by rest pays nothing, nor its night
                # increase.
                compensated.add(date)
                continue
            hours[(code, date)] += engine.hours(seconds)
        for date in sorted(compensated):
            # H-I1
            self.collector.info(
                "H-I1",
                self.env._(
                    "Compensatory rest chosen by the worker for %(day)s.",
                    day=format_day(date),
                ),
            )

    def _rate(self, version, day):
        """R6: the hourly rate on the day the hours were worked, unrounded."""
        divisor = self.env["base.time.parameter"].l10n_do_get_figure(
            "DO_DIVISOR_DIARIO", day, self.slip.company_id, collector=self.collector
        )
        day_hours = dec(version.l10n_do_working_day_hours())
        if divisor is None or not day_hours:
            return ZERO
        return dec(version.wage) / dec(divisor) / day_hours

    def _factor(self, code, day):
        """The factor of the hourly value that ``code`` pays for hours worked
        on ``day``: 1 + the increase for overtime, the increase alone for night
        work, from the figures in force that day (R39, R43, R44); D16 or D17
        for holiday and weekly-rest work (R45, R46)."""
        if code in INCREASES:
            figure, with_hour = INCREASES[code]
            increase = self.env["base.time.parameter"].l10n_do_get_figure(
                figure, day, self.slip.company_id, collector=self.collector
            )
            if increase is None:
                return ZERO
            factor = dec(increase) / HUNDRED
            return factor + 1 if with_hour else factor
        option = self.do.decide(DECISION_OF[code])
        return DOUBLE_OR_INCREASE.get(option, ZERO)

    def _price(self, hours):
        """One part per item, hourly rate and factor; a raise, or a new version
        of a figure, applies to the hours of the days on or after its start
        (R39, R47)."""
        employee = self.slip.employee_id.sudo()
        grouped = defaultdict(Decimal)
        for (code, day), amount in sorted(hours.items()):
            if not amount:
                continue
            version = employee._get_version(day)
            key = (code, version, self._rate(version, day), self._factor(code, day))
            grouped[key] += amount
        parts = []
        order = {code: index for index, code in enumerate(engine.CODES)}
        for (code, version, rate, factor), amount in sorted(
            grouped.items(),
            key=lambda item: (order[item[0][0]], item[0][1].id, item[0][3]),
        ):
            parts.append(
                {
                    "code": code,
                    "version": version,
                    "hours": amount,
                    "rate": rate,
                    "factor": factor,
                    "amount": money(amount * rate * factor),
                }
            )
        return parts


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    l10n_do_hours_detail_ids = fields.One2many(
        "l10n_do.payroll.hours.detail",
        "payslip_id",
        string="Hours paid",
        readonly=True,
    )
    l10n_do_hours_line_ids = fields.One2many(
        "l10n_do.payroll.hours.line",
        "payslip_id",
        string="Worked intervals paid",
        readonly=True,
    )
    l10n_do_hours_correction_ids = fields.Many2many(
        "l10n_do.payroll.hours.correction",
        string="Attendance changed after payment",
        readonly=True,
        copy=False,
        help="Changes of attendance after a payment that this payslip shows "
        "(warning H-W4). Nothing of them is paid or deducted by itself.",
    )

    def _get_salary_rules(self):
        """H3 R101: every Dominican payslip, whatever copy of the structures it
        uses, runs the hours items and accepts their inputs."""
        rules = super()._get_salary_rules()
        if len(self) == 1 and rules and self._l10n_do_applies():
            rules = (rules | self._l10n_do_hours_rules()).sorted("sequence")
        return rules

    def _l10n_do_hours_rules(self):
        rules = self.env["hr.salary.rule"]
        for xmlid in ACCOUNTS:
            rules |= (
                self.env.ref(f"{MODULE}.{xmlid}", raise_if_not_found=False) or rules
            )
        return rules

    def _get_baselocaldict(self, contracts):
        localdict = super()._get_baselocaldict(contracts)
        computation = localdict.get("do")
        if computation is not None:
            pay = HoursPay(self, computation)
            self.env.cr.cache.setdefault(STASH, {})[self.id] = pay
            localdict["do_hours"] = pay
        return localdict

    def get_lines_dict(self):
        lines = super().get_lines_dict()
        stash = self.env.cr.cache.get(STASH, {})
        for payslip in self:
            pay = stash.get(payslip.id)
            if pay is not None:
                payslip._l10n_do_split_hours(lines, pay)
        return lines

    def _l10n_do_split_hours(self, lines, pay):
        """R47: one line per item and hourly rate."""
        self.ensure_one()
        for code in engine.CODES:
            parts = pay.parts(code)
            if len(parts) < 2:
                continue
            key = next(
                (
                    key
                    for key, line in lines.items()
                    if line["code"] == code
                    and line["employee_id"] == self.employee_id.id
                ),
                None,
            )
            if key is None:
                continue
            line = lines.pop(key)
            for index, part in enumerate(parts):
                amount = float(part["amount"])
                lines[f"{code}-{part['version'].id}-{index}"] = dict(
                    line,
                    contract_id=part["version"].id,
                    amount=amount,
                    quantity=1.0,
                    rate=100.0,
                    total=amount,
                )

    def compute_sheet(self):
        stash = self.env.cr.cache.setdefault(STASH, {})
        try:
            res = super().compute_sheet()
            for payslip in self:
                pay = stash.pop(payslip.id, None)
                if pay is not None:
                    payslip._l10n_do_store_hours(pay)
        finally:
            for payslip in self:
                stash.pop(payslip.id, None)
        return res

    def _l10n_do_store_hours(self, pay):
        """Keep the hours paid with their rates (R13, R47) and link the sheet
        lines of the period to the payslip."""
        self.ensure_one()
        details = [(5, 0, 0)] + [
            (
                0,
                0,
                {
                    "code": part["code"],
                    "version_id": part["version"].id,
                    "hours": float(part["hours"]),
                    "hourly_rate": float(part["rate"]),
                    "factor": float(part["factor"]),
                    "amount": float(part["amount"]),
                },
            )
            for part in pay.parts()
        ]
        self.sudo().write(
            {
                "l10n_do_hours_detail_ids": details,
                "l10n_do_hours_correction_ids": [
                    Command.set(pay.corrections.ids)
                ],
            }
        )
        Line = (
            self.env["l10n_do.payroll.hours.line"].sudo().with_context(**{SYSTEM: True})
        )
        Line.search([("payslip_id", "=", self.id)]).filtered(
            lambda line: line not in pay.lines
        ).write({"payslip_id": False})
        pay.lines.sudo().with_context(**{SYSTEM: True}).write({"payslip_id": self.id})

    def action_payslip_done(self):
        res = super().action_payslip_done()
        self.sudo().l10n_do_hours_line_ids.sheet_id._l10n_do_update_paid()
        for payslip in self.sudo().filtered(lambda p: p.state == "done"):
            # R49: a confirmed payslip that showed a change closes it.
            payslip.l10n_do_hours_correction_ids.filtered(
                lambda c: c.reported_payslip_id.state != "done"
            ).write({"reported_payslip_id": payslip.id})
        return res

    def action_payslip_cancel(self):
        sheets = self.sudo().l10n_do_hours_line_ids.sheet_id
        res = super().action_payslip_cancel()
        sheets._l10n_do_update_paid()
        return res


class HoursDetail(models.Model):
    """The hours a payslip paid by item and hourly rate (R13, R47)."""

    _name = "l10n_do.payroll.hours.detail"
    _description = "Hours paid on a payslip"
    _order = "payslip_id, id"

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, ondelete="cascade", index=True
    )
    code = fields.Char(required=True)
    version_id = fields.Many2one("hr.version", ondelete="set null")
    hours = fields.Float(digits=(16, 2))
    hourly_rate = fields.Float(digits=(16, 6))
    factor = fields.Float(digits=(16, 2))
    amount = fields.Float(digits=(16, 2))
