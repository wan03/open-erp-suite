# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Filed documents (section 2.B of specs/l10n_do_payroll_filings.md): a file or
list this suite made, computed and checked in draft, then written once and kept
exactly as it was (R4-R11); and the TSS files of section A that are filed
documents."""

import base64
import calendar
import hashlib
from contextlib import contextmanager
from datetime import date, datetime, time, timedelta

from dateutil.relativedelta import relativedelta
from pytz import timezone, utc

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.l10n_do_payroll.models.lookup import Collector

from . import tss_format as fmt

PAYROLL_MANAGER = "payroll.group_payroll_manager"
# The module's own changes to a generated document (its state, an integrity
# check): a flag of the transaction, which no RPC call can set (R6).
INTERNAL = "l10n_do_payroll_tss_internal"
KINDS = [
    ("AM", "AM: monthly self-declaration"),
    ("AR", "AR: retroactive self-declaration"),
]
TSS_KINDS = ("AM", "AR")
SELF_DECLARATIONS = ("AM", "AR")
STATES = [
    ("draft", "Draft"),
    ("generated", "Generated"),
    ("presented", "Presented"),
    ("discarded", "Discarded"),
]
MONTHS = [
    ("1", "January"),
    ("2", "February"),
    ("3", "March"),
    ("4", "April"),
    ("5", "May"),
    ("6", "June"),
    ("7", "July"),
    ("8", "August"),
    ("9", "September"),
    ("10", "October"),
    ("11", "November"),
    ("12", "December"),
]
SEVERITIES = [("error", "Error"), ("warning", "Warning"), ("info", "Information")]
# R4: what a draft's buttons set, and never a user directly.
PROTECTED = {
    "state",
    "output_ids",
    "decision_ids",
    "check_ids",
    "corrects_id",
    "generated_by_id",
    "generated_at",
    "presented_date",
    "presented_reference",
    "presented_by_id",
    "presented_at",
    "discard_reason",
    "discarded_by_id",
    "discarded_at",
}
# What may still change on a generated document: its chatter.
FREE = {"message_main_attachment_id", "message_follower_ids", "activity_ids"}
# R29: the AM of a period is sent until the third working day of the next month.
WINDOW_WORKING_DAYS = 3


@contextmanager
def internal(env):
    """The module's own writes on generated documents (R6, R7)."""
    cache = env.cr.cache
    depth = cache.get(INTERNAL, 0)
    cache[INTERNAL] = depth + 1
    try:
        yield
    finally:
        cache[INTERNAL] = depth


def is_internal(env):
    return bool(env.cr.cache.get(INTERNAL))


def generated_error(env):
    """G-E1."""
    return UserError(
        env._(
            "This document has already been generated and cannot be changed. To "
            "correct it, use «Create correction»."
        )
    )


def presented_error(env):
    """G-E2."""
    return UserError(
        env._("A presented document cannot be discarded, deleted or returned to draft.")
    )


def format_amount(value):
    return f"{fmt.money(value):,.2f}"


class Checks(list):
    """The checks found by Comprobar: (severity, code, message, employee)."""

    def add(self, severity, code, message, employee=None):
        self.append((severity, code, message, employee))

    def errors(self):
        return [check for check in self if check[0] == "error"]


class PayrollFiling(models.Model):
    _name = "l10n_do.payroll.filing"
    _description = "Filed document"
    _inherit = ["mail.thread"]
    _order = "date_from desc, kind, id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    kind = fields.Selection(KINDS, required=True, tracking=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    period_month = fields.Selection(
        MONTHS, string="Month", default=lambda self: self._default_month()
    )
    period_year = fields.Integer(
        string="Year", required=True, default=lambda self: self._default_year()
    )
    date_from = fields.Date(
        string="Period start", compute="_compute_dates", store=True, index=True
    )
    date_to = fields.Date(string="Period end", compute="_compute_dates", store=True)
    period_code = fields.Char(string="Period", compute="_compute_dates", store=True)
    state = fields.Selection(
        STATES, default="draft", required=True, readonly=True, tracking=True
    )
    line_ids = fields.One2many(
        "l10n_do.payroll.tss.line", "filing_id", string="Lines", copy=False
    )
    check_ids = fields.One2many(
        "l10n_do.payroll.filing.check",
        "filing_id",
        string="Checks",
        readonly=True,
        copy=False,
    )
    decision_ids = fields.One2many(
        "l10n_do.payroll.filing.decision",
        "filing_id",
        string="Decisions used",
        readonly=True,
        copy=False,
    )
    output_ids = fields.One2many(
        "l10n_do.payroll.filing.output",
        "filing_id",
        string="Files",
        readonly=True,
        copy=False,
    )
    error_count = fields.Integer(string="Errors", compute="_compute_check_counts")
    warning_count = fields.Integer(string="Warnings", compute="_compute_check_counts")
    file_name = fields.Char(compute="_compute_file")
    file_sha256 = fields.Char(string="SHA-256", compute="_compute_file")
    generated_by_id = fields.Many2one(
        "res.users", string="Generated by", readonly=True, copy=False
    )
    generated_at = fields.Datetime(string="Generated on", readonly=True, copy=False)
    presented_date = fields.Date(string="Date presented", readonly=True, copy=False)
    presented_reference = fields.Char(string="Reference", readonly=True, copy=False)
    presented_by_id = fields.Many2one(
        "res.users", string="Marked as presented by", readonly=True, copy=False
    )
    presented_at = fields.Datetime(
        string="Marked as presented on", readonly=True, copy=False
    )
    discard_reason = fields.Text(readonly=True, copy=False)
    discarded_by_id = fields.Many2one(
        "res.users", string="Discarded by", readonly=True, copy=False
    )
    discarded_at = fields.Datetime(string="Discarded on", readonly=True, copy=False)
    corrects_id = fields.Many2one(
        "l10n_do.payroll.filing",
        readonly=True,
        copy=False,
        index=True,
        check_company=True,
    )
    correction_ids = fields.One2many(
        "l10n_do.payroll.filing", "corrects_id", string="Corrections", readonly=True
    )

    # Defaults and computed fields --------------------------------------------------

    @api.model
    def _l10n_do_today(self):
        return fields.Date.context_today(self)

    @api.model
    def _default_month(self):
        """The month before today's: the payroll that was just paid."""
        return str((self._l10n_do_today() - relativedelta(months=1)).month)

    @api.model
    def _default_year(self):
        return (self._l10n_do_today() - relativedelta(months=1)).year

    @api.depends("kind", "period_code")
    def _compute_name(self):
        for filing in self:
            filing.name = " ".join(
                part for part in (filing.kind, filing.period_code) if part
            )

    @api.depends("period_month", "period_year")
    def _compute_dates(self):
        for filing in self:
            if filing.period_month and filing.period_year:
                start = date(filing.period_year, int(filing.period_month), 1)
                last = calendar.monthrange(start.year, start.month)[1]
                filing.date_from = start
                filing.date_to = start.replace(day=last)
                filing.period_code = fmt.period(start)
            else:
                filing.date_from = filing.date_to = filing.period_code = False

    @api.depends("check_ids.severity")
    def _compute_check_counts(self):
        for filing in self:
            severities = filing.check_ids.mapped("severity")
            filing.error_count = severities.count("error")
            filing.warning_count = severities.count("warning")

    @api.depends("output_ids.name", "output_ids.sha256")
    def _compute_file(self):
        for filing in self:
            output = filing.output_ids[:1]
            filing.file_name = output.name
            filing.file_sha256 = output.sha256

    # What never changes (R6, R11) ------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if not is_internal(self.env):
            for vals in vals_list:
                if set(vals) & PROTECTED:
                    raise self._buttons_error()
        return super().create(vals_list)

    def write(self, vals):
        if not is_internal(self.env) and set(vals) - FREE:
            for filing in self:
                if filing.state == "presented" and "state" in vals:
                    raise presented_error(self.env)
                if filing.state != "draft":
                    raise generated_error(self.env)
            if set(vals) & PROTECTED:
                raise self._buttons_error()
        return super().write(vals)

    def _buttons_error(self):
        return UserError(
            self.env._("This is changed only through the document's buttons.")
        )

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        """R8, R11: only a draft is deleted."""
        for filing in self:
            if filing.state == "presented":
                raise presented_error(self.env)
            if filing.state != "draft":
                raise generated_error(self.env)

    def _l10n_do_write(self, vals):
        """The module's own write, allowed on a generated document."""
        with internal(self.env):
            return self.write(vals)

    def _l10n_do_check_draft(self):
        for filing in self:
            if filing.state == "presented":
                raise presented_error(self.env)
            if filing.state != "draft":
                raise generated_error(self.env)

    def _l10n_do_check_manager(self):
        """R8-R10, R13: what only a payroll manager does."""
        if not self.env.su and not self.env.user.has_group(PAYROLL_MANAGER):
            raise AccessError(
                self.env._("Only payroll managers can do this with a filed document.")
            )

    # Calcular, Comprobar, Generar archivo (R5) -------------------------------------

    def action_compute(self):
        """Calcular: rebuild the lines from the payroll data, then check them."""
        for filing in self:
            filing._l10n_do_check_draft()
            filing.company_id._l10n_do_payroll_check_filing_company()
            values = filing._l10n_do_compute_lines()
            # R13: an officer prepares the file of the whole company, including
            # payslips OCA's rules do not show them; the lines link them as the
            # module.
            filing.check_access("write")
            filing.sudo().write(
                {
                    "line_ids": [Command.clear()]
                    + [Command.create(line) for line in values]
                }
            )
            filing._l10n_do_run_checks()
        return True

    def action_check(self):
        """Comprobar: run every check and keep what it found."""
        for filing in self:
            filing._l10n_do_check_draft()
            filing._l10n_do_run_checks()
        return True

    def action_generate(self):
        """Generar archivo: with any error, stop and list them all; otherwise
        write the file, keep its bytes, name and SHA-256, and who made it when."""
        self.ensure_one()
        self._l10n_do_check_draft()
        self.company_id._l10n_do_payroll_check_filing_company()
        checks, answers = self._l10n_do_run_checks()
        errors = checks.errors()
        if errors:
            raise UserError(
                "\n".join(
                    [self.env._("The file was not made:")]
                    + [f"- {code}: {message}" for _s, code, message, _e in errors]
                )
            )
        outputs = self._l10n_do_outputs(answers)
        self._l10n_do_write(
            {
                "output_ids": [
                    Command.create(
                        {
                            "name": name,
                            "data": base64.b64encode(content),
                            "sha256": hashlib.sha256(content).hexdigest(),
                            "size": len(content),
                            "mimetype": mimetype,
                        }
                    )
                    for name, content, mimetype in outputs
                ],
                "state": "generated",
                "generated_by_id": self.env.user.id,
                "generated_at": fields.Datetime.now(),
            }
        )
        return True

    def _l10n_do_compute_lines(self):
        """The values of the document's lines, by kind."""
        self.ensure_one()
        if self.kind in TSS_KINDS:
            return self._l10n_do_tss_lines()
        return []

    def _l10n_do_outputs(self, answers):
        """(file name, bytes, mimetype) of each file the document makes."""
        self.ensure_one()
        if self.kind in TSS_KINDS:
            return [
                (
                    self._l10n_do_tss_file_name(),
                    self._l10n_do_tss_bytes(answers),
                    "text/plain",
                )
            ]
        return []

    def _l10n_do_run_checks(self):
        """Run every check (R47) and keep the checks and the decisions used."""
        self.ensure_one()
        checks, answers, collector = self._l10n_do_checks()
        self._l10n_do_write(
            {
                "check_ids": [Command.clear()]
                + [
                    Command.create(
                        {
                            "severity": severity,
                            "code": code,
                            "message": message,
                            "employee_id": employee.id if employee else False,
                        }
                    )
                    for severity, code, message, employee in checks
                ],
                "decision_ids": [Command.clear()]
                + [
                    Command.create(answer._l10n_do_snapshot_values())
                    for answer in collector.decisions.values()
                ],
            }
        )
        return checks, answers

    def _l10n_do_checks(self):
        """Every check of the document: (checks, decision options by code, the
        collector of the decisions looked up)."""
        self.ensure_one()
        checks = Checks()
        collector = Collector()
        answers = {}
        if self.kind in TSS_KINDS:
            answers = self._l10n_do_tss_checks(checks, collector)
        return checks, answers, collector

    # Descargar (R7) ----------------------------------------------------------------

    def action_download(self):
        self.ensure_one()
        if self.state == "draft" or not self.output_ids:
            raise UserError(self.env._("Generate the file before downloading it."))
        return self.output_ids[:1].action_download()

    # Marcar como presentado, Descartar, Crear corrección (R8-R10) ----------------

    def action_mark_presented(self):
        self.ensure_one()
        self._l10n_do_check_manager()
        self._l10n_do_check_generated()
        return self._l10n_do_wizard(
            "l10n_do.payroll.filing.present", self.env._("Mark as presented")
        )

    def action_discard(self):
        self.ensure_one()
        self._l10n_do_check_manager()
        self._l10n_do_check_generated()
        return self._l10n_do_wizard(
            "l10n_do.payroll.filing.discard", self.env._("Discard")
        )

    def _l10n_do_wizard(self, model, name):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_filing_id": self.id},
        }

    def _l10n_do_check_generated(self):
        """Mark as presented and discard apply to a generated document that was
        not presented (R8, R9)."""
        for filing in self:
            if filing.state == "presented":
                raise presented_error(self.env)
            if filing.state != "generated":
                raise UserError(
                    self.env._(
                        "Only a generated document that was neither presented nor "
                        "discarded can be marked as presented or discarded."
                    )
                )

    def _l10n_do_mark_presented(self, day, reference):
        """R8: the date it was presented (not after today) and the reference."""
        self.ensure_one()
        self._l10n_do_check_manager()
        self._l10n_do_check_generated()
        if day > self._l10n_do_today():
            raise UserError(self.env._("The date presented cannot be after today."))
        self._l10n_do_write(
            {
                "state": "presented",
                "presented_date": day,
                "presented_reference": reference or False,
                "presented_by_id": self.env.user.id,
                "presented_at": fields.Datetime.now(),
            }
        )

    def _l10n_do_discard(self, reason):
        """R9: a generated document that was not presented, with a reason; it
        stays readable and downloadable."""
        self.ensure_one()
        self._l10n_do_check_manager()
        self._l10n_do_check_generated()
        if not (reason or "").strip():
            raise UserError(self.env._("Give the reason for discarding the document."))
        self._l10n_do_write(
            {
                "state": "discarded",
                "discard_reason": reason,
                "discarded_by_id": self.env.user.id,
                "discarded_at": fields.Datetime.now(),
            }
        )

    def action_create_correction(self):
        """R10: a new draft of the same company and period, linked to this one,
        computed from the current data; an AM whose window is over is corrected
        by an AR."""
        self.ensure_one()
        self._l10n_do_check_manager()
        if self.state not in ("generated", "presented"):
            raise UserError(
                self.env._("Only a generated or presented document can be corrected.")
            )
        kind = self.kind
        if kind == "AM" and self._l10n_do_today() > self._l10n_do_window()[1]:
            kind = "AR"
        with internal(self.env):
            correction = self.create(
                {
                    "kind": kind,
                    "company_id": self.company_id.id,
                    "period_month": self.period_month,
                    "period_year": self.period_year,
                    "corrects_id": self.id,
                }
            )
        correction.action_compute()
        return {
            "type": "ir.actions.act_window",
            "name": correction.name,
            "res_model": self._name,
            "res_id": correction.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    # The AM window (R29) ----------------------------------------------------------

    def _l10n_do_window(self):
        """The first and last day on which the AM of the period can be sent: the
        day after the third working day of the period, and the third working
        day of the next month."""
        self.ensure_one()
        start = self.date_from
        return (
            self._l10n_do_working_day(start, WINDOW_WORKING_DAYS) + timedelta(days=1),
            self._l10n_do_working_day(
                start + relativedelta(months=1), WINDOW_WORKING_DAYS
            ),
        )

    def _l10n_do_working_day(self, start, count):
        """The ``count``-th working day from ``start`` (included): Monday to
        Friday, less the company-wide public holidays of the company's default
        working schedule."""
        holidays = self._l10n_do_holidays(start, start + timedelta(days=31))
        day, found = start, 0
        while True:
            if day.weekday() < 5 and day not in holidays:
                found += 1
                if found == count:
                    return day
            day += timedelta(days=1)

    def _l10n_do_holidays(self, start, end):
        calendar_ = self.company_id.resource_calendar_id
        tz = timezone(calendar_.tz or "America/Santo_Domingo")
        leaves = (
            self.env["resource.calendar.leaves"]
            .sudo()
            .search(
                [
                    ("resource_id", "=", False),
                    ("calendar_id", "in", [calendar_.id, False]),
                    ("company_id", "in", [self.company_id.id, False]),
                    ("date_from", "<=", datetime.combine(end, time.max)),
                    ("date_to", ">=", datetime.combine(start, time.min)),
                ]
            )
        )
        days = set()
        for leave in leaves:
            first = utc.localize(leave.date_from).astimezone(tz).date()
            last = utc.localize(leave.date_to).astimezone(tz).date()
            while first <= last:
                days.add(first)
                first += timedelta(days=1)
        return days

    # TSS files: lines (R21-R24) ----------------------------------------------------

    def _l10n_do_payslips_in_force(self):
        """R21: the company's Dominican payslips starting in the period,
        confirmed, neither refunds nor refunded."""
        self.ensure_one()
        return (
            self.env["hr.payslip"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("date_from", ">=", self.date_from),
                    ("date_from", "<=", self.date_to),
                    ("state", "=", "done"),
                    ("credit_note", "=", False),
                    ("refunded_id", "=", False),
                ],
                order="date_from, id",
            )
            .filtered(lambda p: p._l10n_do_applies())
        )

    def _l10n_do_tss_lines(self):
        """R22, R28: one line per employee with payslips in force, ordered by
        TSS payroll key, document type and document number."""
        self.ensure_one()
        payslips = self._l10n_do_payslips_in_force()
        values = [
            self._l10n_do_tss_line_values(
                employee,
                payslips.filtered(
                    lambda p, employee=employee: p.employee_id == employee
                ),
            )
            for employee in payslips.employee_id
        ]
        values.sort(
            key=lambda v: (
                v["payroll_key"] or "",
                v["id_type"] or "",
                v["id_number"] or "",
            )
        )
        for sequence, line in enumerate(values, start=1):
            line["sequence"] = sequence
        return values

    def _l10n_do_tss_line_values(self, employee, payslips):
        """R22-R24: the sum over the payslips in force of each stored value;
        identity and text from the latest payslip and its version."""
        employee = employee.sudo()
        latest = payslips.sorted(lambda p: (p.date_from, p.id))[-1]
        version = latest.contract_id.sudo()
        payroll = (
            version.l10n_do_tss_payroll_id
            or self.company_id._l10n_do_tss_default_payroll()
        )
        id_type, number = self._l10n_do_identity(latest, version)

        def total(field):
            return float(sum((fmt.money(p[field]) for p in payslips), fmt.ZERO))

        exempt = {}
        for payslip in payslips:
            for code, amount in (payslip.l10n_do_exempt_income or {}).items():
                exempt[code] = exempt.get(code, fmt.ZERO) + fmt.money(amount)
        values = {
            "employee_id": employee.id,
            "version_id": version.id,
            "payslip_ids": [Command.set(payslips.ids)],
            "payroll_key": payroll.key,
            "id_type": id_type,
            "id_number": number,
            "contributes": employee.l10n_do_contributes,
            "income_type": version.l10n_do_tss_income_type or fmt.DEFAULT_INCOME_TYPE,
            "agent_rnc": latest.l10n_do_agent_rnc or False,
            "salary_ss": total("l10n_do_base_tss"),
            "salary_isr": total("l10n_do_salary_isr"),
            "other_pay": total("l10n_do_other_pay_total"),
            "other_employers_pay": total("l10n_do_other_employers_pay"),
            "salary_infotep": total("l10n_do_base_infotep"),
            "balance_applied": total("l10n_do_credit_ir13"),
            "credit_ir18": total("l10n_do_credit_ir18"),
            "exempt_income": {
                code: float(amount) for code, amount in sorted(exempt.items())
            }
            or False,
        }
        if id_type == "P":
            sex = {"male": "M", "female": "F"}.get(version.sex, False)
            values.update(
                first_names=employee.l10n_do_tss_first_names or False,
                last_name1=employee.l10n_do_tss_last_name1 or False,
                last_name2=employee.l10n_do_tss_last_name2 or False,
                sex=sex,
                birthday=employee.birthday,
            )
        return values

    @api.model
    def _l10n_do_identity(self, payslip, version):
        """R24: the cédula of the payslip (C); else the version's NSS, padded to
        9 digits (N); else the passport (P)."""
        if payslip.l10n_do_id_type == "cedula" and payslip.l10n_do_id_number:
            return "C", payslip.l10n_do_id_number
        nss = fmt.digits(version.ssnid)
        if nss:
            return "N", nss.zfill(9)
        passport = (
            payslip.l10n_do_id_number
            if payslip.l10n_do_id_type == "pasaporte"
            else version.passport_id
        )
        if passport:
            return "P", passport
        return False, False

    # TSS files: checks (R47) -------------------------------------------------------

    def _l10n_do_company_rnc(self):
        return fmt.digits(self.company_id.vat)

    def _l10n_do_tss_decisions(self, collector):
        """R12, R19: the option of each decision the lines need, looked up on
        the first day of the period; an unanswered one is None (T-E16)."""
        self.ensure_one()
        Decision = self.env["l10n_do.payroll.decision"]
        company, day = self.company_id, self.date_from
        lines = self.line_ids
        answers = {}

        def decide(code):
            answers[code] = Decision.l10n_do_get_decision(
                code, day, company, collector=collector
            )

        if self.kind in SELF_DECLARATIONS and lines.filtered(
            lambda line: not line.contributes
        ):
            decide("DT4")
        if lines.filtered(lambda line: line.income_type not in fmt.SHARED_INCOME_TYPES):
            decide("DT1")
        if lines.filtered(lambda line: line._l10n_do_needs_dt3()):
            decide("DT3")
        if self.kind in SELF_DECLARATIONS and any(
            line._l10n_do_needs_dt2(answers) for line in lines
        ):
            decide("DT2")
        return answers

    def _l10n_do_tss_checks(self, checks, collector):
        """Every check of R47 that applies to the kind, on every line."""
        self.ensure_one()
        rnc = self._l10n_do_company_rnc()
        if len(rnc) not in (9, 11):
            checks.add(
                "error",
                "T-E1",
                self.env._(
                    "The RNC or cédula of the company must have 9 or 11 digits; it "
                    "has «%(value)s».",
                    value=self.company_id.vat or "",
                ),
            )
        if not self.line_ids:
            checks.add("error", "T-E3", self.env._("The document has no line."))
        answers = self._l10n_do_tss_decisions(collector)
        if collector.missing_decisions:
            decisions = self.env["l10n_do.payroll.decision"].search(
                [("code", "in", collector.missing_decisions)]
            )
            checks.add(
                "error",
                "T-E16",
                self.env._(
                    "This document needs decisions the company has not made yet: "
                    "%(decisions)s. A payroll manager must record them, with their "
                    "adviser, in Payroll › Configuration › Legal decisions.",
                    decisions="; ".join(
                        f"{decision.code} «{decision.question}»"
                        for decision in decisions.sorted("sequence")
                    ),
                ),
            )
        seen = {}
        for line in self.line_ids:
            line._l10n_do_checks(checks, answers)
            key = (line.payroll_key, line.id_type, line.id_number)
            if line.id_type and key in seen:
                checks.add(
                    "error",
                    "T-E10",
                    self.env._(
                        "%(employee)s appears more than once in the document "
                        "(%(detail)s).",
                        employee=line._l10n_do_name(),
                        detail=self.env._(
                            "TSS payroll %(key)s, document %(type)s %(number)s, also "
                            "on the line of %(other)s",
                            key=line.payroll_key or "",
                            type=line.id_type,
                            number=line.id_number or "",
                            other=seen[key]._l10n_do_name(),
                        ),
                    ),
                    line.employee_id,
                )
            seen.setdefault(key, line)
        return answers

    # TSS files: writing (R33, R50-R53, Appendix A) ---------------------------------

    def _l10n_do_tss_file_name(self):
        """R33: ``AM_<RNC>_<MMAAAA>.txt``."""
        self.ensure_one()
        return f"{self.kind}_{self._l10n_do_company_rnc()}_{self.period_code}.txt"

    def _l10n_do_tss_records(self, answers):
        """R50: the header, the detail records and the summary."""
        self.ensure_one()
        header = (
            "E"
            + self.kind
            + fmt.right(self._l10n_do_company_rnc(), 11)
            + fmt.period(self.date_from)
        )
        details = [
            line._l10n_do_record(answers)
            for line in self.line_ids.sorted(lambda x: (x.sequence, x.id))
            if line._l10n_do_written(answers)["include"]
        ]
        summary = "S" + str(len(details) + 2).zfill(6)
        return [header, *details, summary]

    def _l10n_do_tss_bytes(self, answers):
        """R18, R50-R53: the file's bytes, the same every time for the same
        data."""
        company = self.company_id
        return fmt.write_records(
            self._l10n_do_tss_records(answers),
            company.l10n_do_tss_encoding,
            company.l10n_do_tss_line_end,
        )


class PayrollFilingPart(models.AbstractModel):
    """What belongs to a filed document changes only while it is a draft
    (R6)."""

    _name = "l10n_do.payroll.filing.part"
    _description = "Part of a filed document"

    @api.model
    def _l10n_do_check_filings(self, filings):
        if is_internal(self.env):
            return
        if any(filing.state != "draft" for filing in filings.sudo()):
            raise generated_error(self.env)

    @api.model_create_multi
    def create(self, vals_list):
        ids = {vals.get("filing_id") for vals in vals_list if vals.get("filing_id")}
        self._l10n_do_check_filings(self.env["l10n_do.payroll.filing"].browse(ids))
        return super().create(vals_list)

    def write(self, vals):
        self._l10n_do_check_filings(self.sudo().filing_id)
        if "filing_id" in vals:
            self._l10n_do_check_filings(
                self.env["l10n_do.payroll.filing"].browse(vals["filing_id"])
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        self._l10n_do_check_filings(self.sudo().filing_id)


class PayrollFilingCheck(models.Model):
    """A check found on a filed document: error, warning or information (R47)."""

    _name = "l10n_do.payroll.filing.check"
    _inherit = ["l10n_do.payroll.filing.part"]
    _description = "Check of a filed document"
    _order = "filing_id, id"

    filing_id = fields.Many2one(
        "l10n_do.payroll.filing", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="filing_id.company_id", store=True)
    severity = fields.Selection(SEVERITIES, required=True)
    code = fields.Char(required=True)
    message = fields.Text(required=True)
    employee_id = fields.Many2one("hr.employee", ondelete="set null")


class PayrollFilingDecision(models.Model):
    """A decision answer a filed document used, as it was then (R4, R12)."""

    _name = "l10n_do.payroll.filing.decision"
    _inherit = ["l10n_do.payroll.filing.part"]
    _description = "Decision used by a filed document"
    _order = "filing_id, code"

    filing_id = fields.Many2one(
        "l10n_do.payroll.filing", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="filing_id.company_id", store=True)
    answer_id = fields.Many2one(
        "l10n_do.payroll.decision.answer", ondelete="set null", index=True
    )
    code = fields.Char(required=True)
    option_code = fields.Char(string="Option")
    option_name = fields.Char(string="Option name")
    date_from = fields.Date(string="Applies from")
    user_id = fields.Many2one("res.users", string="Recorded by")
    adviser = fields.Char(string="Advised by")


class PayrollFilingOutput(models.Model):
    """A file a filed document made: its bytes, name and SHA-256 (R5, R7)."""

    _name = "l10n_do.payroll.filing.output"
    _inherit = ["l10n_do.payroll.filing.part"]
    _description = "File of a filed document"
    _order = "filing_id, id"

    filing_id = fields.Many2one(
        "l10n_do.payroll.filing", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="filing_id.company_id", store=True)
    name = fields.Char(string="File name", required=True)
    data = fields.Binary(string="File", attachment=False, required=True)
    sha256 = fields.Char(string="SHA-256", required=True)
    size = fields.Integer(string="Size (bytes)")
    mimetype = fields.Char(string="Type")

    def _l10n_do_bytes(self):
        self.ensure_one()
        data = self.sudo().with_context(bin_size=False).data
        return base64.b64decode(data or b"")

    def _l10n_do_intact(self):
        """R7: the SHA-256 of the stored bytes is still the one kept."""
        self.ensure_one()
        return hashlib.sha256(self._l10n_do_bytes()).hexdigest() == self.sha256

    def action_download(self):
        """R7, Descargar: the stored bytes under the stored name, once their
        SHA-256 is checked; a mismatch is refused and becomes an error check of
        the document. Each download is logged in the document's chatter."""
        self.ensure_one()
        filing = self.filing_id
        if not self._l10n_do_intact():
            message = self.env._(
                "The stored file does not match its fingerprint and will not be "
                "downloaded. Tell the payroll administrator."
            )
            with internal(self.env):
                self.env["l10n_do.payroll.filing.check"].create(
                    {
                        "filing_id": filing.id,
                        "severity": "error",
                        "code": "G-E3",
                        "message": message,
                    }
                )
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {"type": "danger", "sticky": True, "message": message},
            }
        filing.message_post(
            body=self.env._(
                "File %(name)s downloaded (SHA-256 %(sha)s).",
                name=self.name,
                sha=self.sha256,
            ),
            message_type="comment",
            subtype_xmlid="mail.mt_note",
        )
        return {
            "type": "ir.actions.act_url",
            "url": f"/l10n_do_payroll_tss/download/{self.id}",
            "target": "self",
        }
