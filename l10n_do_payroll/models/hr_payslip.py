# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Dominican payslips: the computation of sections E and F, the stored values
of R98, the snapshot of figures and decisions (R18, R22) and the checks of
R74."""

import calendar

from odoo import api, fields, models
from odoo.exceptions import UserError

from .computation import DoComputation
from .figure import STATES
from .lookup import MissingItemsError, SharedLookups

STASH = "l10n_do_payroll_computations"
SEVERITIES = [
    ("error", "Error"),
    ("warning", "Warning"),
    ("info", "Information"),
]


class HrPayslip(models.Model):
    _inherit = "hr.payslip"  # pylint: disable=consider-merging-classes-inherited

    l10n_do_figure_ids = fields.One2many(
        "l10n_do.payroll.payslip.figure",
        "payslip_id",
        string="Figures used",
        readonly=True,
    )
    l10n_do_decision_ids = fields.One2many(
        "l10n_do.payroll.payslip.decision",
        "payslip_id",
        string="Decisions used",
        readonly=True,
    )
    l10n_do_credit_use_ids = fields.One2many(
        "l10n_do.payroll.payslip.credit",
        "payslip_id",
        string="ISR credits used",
        readonly=True,
    )
    l10n_do_check_ids = fields.One2many(
        "l10n_do.payroll.payslip.check",
        "payslip_id",
        string="Checks",
        readonly=True,
    )
    l10n_do_structure_kind = fields.Selection(
        [
            ("monthly", "Monthly"),
            ("fortnightly", "Fortnightly"),
            ("offcycle", "Off-cycle"),
        ],
        string="Dominican structure",
        compute="_compute_l10n_do_structure_kind",
    )
    # R98: stored per payslip for the TSS file, the IR-3 and audits.
    l10n_do_base_tss = fields.Float(string="TSS base", digits="Payroll", readonly=True)
    l10n_do_base_infotep = fields.Float(
        string="INFOTEP base", digits="Payroll", readonly=True
    )
    l10n_do_base_isr = fields.Float(
        string="ISR base of the month", digits="Payroll", readonly=True
    )
    l10n_do_isr_before_credits = fields.Float(
        string="ISR before credits", digits="Payroll", readonly=True
    )
    l10n_do_credit_ir13 = fields.Float(
        string="Balance in favour applied", digits="Payroll", readonly=True
    )
    l10n_do_credit_ir18 = fields.Float(
        string="Education credit applied", digits="Payroll", readonly=True
    )
    l10n_do_isr_withheld = fields.Float(
        string="ISR withheld", digits="Payroll", readonly=True
    )
    l10n_do_other_employers_pay = fields.Float(
        string="Other employers' pay", digits="Payroll", readonly=True
    )
    l10n_do_agent_rnc = fields.Char(
        string="RNC of the withholding agent", readonly=True
    )
    l10n_do_exempt_income = fields.Json(
        string="Exempt income by TSS code", readonly=True
    )
    l10n_do_other_pay_total = fields.Float(
        string="Other remuneration", digits="Payroll", readonly=True
    )
    l10n_do_dependant_count = fields.Integer(
        string="Additional dependants", readonly=True
    )
    l10n_do_dependant_charge = fields.Float(
        string="Additional dependants' charge", digits="Payroll", readonly=True
    )
    l10n_do_sfs_base = fields.Float(
        string="SFS contribution base", digits="Payroll", readonly=True
    )
    l10n_do_afp_base = fields.Float(
        string="AFP contribution base", digits="Payroll", readonly=True
    )
    l10n_do_srl_base = fields.Float(
        string="SRL contribution base", digits="Payroll", readonly=True
    )
    l10n_do_id_type = fields.Selection(
        [("cedula", "Cédula"), ("pasaporte", "Passport")],
        string="Identity document",
        readonly=True,
    )
    l10n_do_id_number = fields.Char(string="Document number", readonly=True)

    @api.depends("struct_id")
    def _compute_l10n_do_structure_kind(self):
        for payslip in self:
            payslip.l10n_do_structure_kind = (
                payslip.struct_id._l10n_do_kind() if payslip.struct_id else False
            )

    def _l10n_do_applies(self):
        self.ensure_one()
        return bool(self.struct_id and self.struct_id._l10n_do_kind())

    # Checks before computing (R2, R42, R56) -------------------------------------

    def _l10n_do_check_company(self):
        """R2, D-E1: Dominican companies in DOP only."""
        peso, country = self.env.ref("base.DOP"), self.env.ref("base.do")
        for company in self.company_id:
            if company.currency_id != peso or company.country_id != country:
                raise UserError(
                    self.env._(
                        "Dominican payroll is computed only for companies of the "
                        "Dominican Republic whose currency is DOP."
                    )
                )

    def _l10n_do_check_period(self):
        """R56: the monthly structure pays monthly versions for a calendar month;
        the fortnightly one pays versions paid twice a month, from the 1st to
        the 15th or from the 16th to the last day of a month (D-E5). An off-cycle
        payslip needs its pay date (R8 of the statutory pay spec)."""
        self.ensure_one()
        if self._l10n_do_offcycle():
            self._l10n_do_check_offcycle()
            return
        start, end = self.date_from, self.date_to
        last = calendar.monthrange(start.year, start.month)[1]
        fortnightly = self.struct_id._l10n_do_kind() == "fortnightly"
        if fortnightly:
            periods = (
                (start.replace(day=1), start.replace(day=15)),
                (start.replace(day=16), start.replace(day=last)),
            )
            if (start, end) not in periods:
                raise UserError(
                    self.env._(
                        "Fortnightly payslips run from the 1st to the 15th and from "
                        "the 16th to the last day of the month."
                    )
                )
        elif start.day != 1 or end != start.replace(day=last):
            raise UserError(
                self.env._(
                    "A monthly payslip covers one calendar month, from its first "
                    "day to its last."
                )
            )
        version = self.contract_id or self._get_employee_contracts()[:1]
        expected = "bi-monthly" if fortnightly else "monthly"
        if version.schedule_pay != expected:
            schedules = dict(
                version._fields["schedule_pay"]._description_selection(self.env)
            )
            schedule = schedules.get(version.schedule_pay, "")
            if fortnightly:
                message = self.env._(
                    "The fortnightly structure pays versions paid twice a month; "
                    "that of %(employee)s is «%(schedule)s».",
                    employee=self.employee_id.name,
                    schedule=schedule,
                )
            else:
                message = self.env._(
                    "The monthly structure pays versions with a monthly pay "
                    "schedule; that of %(employee)s is «%(schedule)s».",
                    employee=self.employee_id.name,
                    schedule=schedule,
                )
            raise UserError(message)

    def _l10n_do_first_fortnight(self):
        """For a second fortnight: the payslips of the employee's first fortnight
        of the same month that count, i.e. not cancelled, not refunds and not
        reversed (R60)."""
        self.ensure_one()
        Payslip = self.env["hr.payslip"].sudo()
        if self.struct_id._l10n_do_kind() != "fortnightly" or self.date_from.day != 16:
            return Payslip
        start = self.date_from.replace(day=1)
        return Payslip.search(
            [
                ("id", "not in", self.ids),
                ("employee_id", "=", self.employee_id.id),
                ("company_id", "=", self.company_id.id),
                ("date_from", "=", start),
                ("date_to", "=", start.replace(day=15)),
                ("state", "!=", "cancel"),
                ("credit_note", "=", False),
                ("l10n_do_reversed", "=", False),
            ],
            order="id",
        ).filtered(lambda p: p.struct_id._l10n_do_kind() == "fortnightly")

    def _l10n_do_check_first_fortnight(self):
        """R60: the second fortnight subtracts what the first paid and withheld
        (R57), so the first must be confirmed before the second is computed.
        TODO(#282 question 1): we read R60's "in draft" as "not yet confirmed"."""
        self.ensure_one()
        pending = self._l10n_do_first_fortnight().filtered(lambda p: p.state != "done")
        if pending:
            raise UserError(
                self.env._(
                    "The first fortnight of %(employee)s for this month, "
                    "%(payslip)s, is still a draft: confirm it before computing "
                    "the second.",
                    employee=self.employee_id.name,
                    payslip=pending[0]._l10n_do_label(),
                )
            )

    def _l10n_do_check_inputs(self):
        """R42: a typed input whose code the structure does not use is refused."""
        self.ensure_one()
        known = set(self._get_salary_rules().input_ids.mapped("code"))
        unknown = sorted(
            {
                line.code
                for line in self.input_line_ids
                if line.amount and line.code not in known
            }
        )
        if unknown:
            raise UserError(
                self.env._(
                    "The structure «%(structure)s» does not use these inputs: "
                    "%(codes)s. Remove them or use another structure.",
                    structure=self.struct_id.name,
                    codes=", ".join(unknown),
                )
            )

    # Computation -------------------------------------------------------------------

    def compute_sheet(self):
        dominican = self.filtered(lambda p: p._l10n_do_applies())
        dominican._l10n_do_check_company()
        for payslip in dominican:
            payslip._l10n_do_check_period()
            payslip._l10n_do_check_first_fortnight()
            payslip._l10n_do_check_inputs()
        dominican._l10n_do_number()
        stash = self.env.cr.cache.setdefault(STASH, {})
        with SharedLookups(self.env):
            # Issue #346: what the computation replaces is deleted at once for
            # all the payslips; each deletion empties the whole ORM cache, so
            # that deleting payslip by payslip made every payslip read again
            # what the previous ones had read.
            dominican._l10n_do_clear_results()
            try:
                res = super().compute_sheet()
                dominican._l10n_do_store_all(stash)
            finally:
                for payslip in dominican:
                    stash.pop(payslip.id, None)
        return res

    def _l10n_do_clear_results(self):
        """Delete the lines, checks, snapshots and credit uses that computing
        the payslips replaces."""
        if not self:
            return
        self.line_ids.unlink()
        slips = self.sudo()
        for field in (
            "l10n_do_check_ids",
            "l10n_do_figure_ids",
            "l10n_do_decision_ids",
            "l10n_do_credit_use_ids",
        ):
            slips[field].unlink()

    def _l10n_do_number(self):
        """OCA payroll numbers a payslip with the sequence of the current
        company; a Dominican payslip takes its own company's, made when the
        company's payroll is set up."""
        unnumbered = self.filtered(lambda p: not p.number)
        unnumbered.company_id._l10n_do_payroll_ensure_sequence()
        Sequence = self.env["ir.sequence"].sudo()
        for payslip in unnumbered:
            payslip.number = Sequence.with_company(payslip.company_id).next_by_code(
                "salary.slip"
            )

    def _l10n_do_computation(self, contracts):
        """The object the payslip's rules call ``do``: a module whose payslips
        need more (the settlement of the termination module) returns its own
        subclass of DoComputation here, so that every module that adds to the
        computation (the hours sheets, the vacation pay) works on the same
        object."""
        self.ensure_one()
        return DoComputation(self, contracts)

    def _get_baselocaldict(self, contracts):
        localdict = super()._get_baselocaldict(contracts)
        if self._l10n_do_applies():
            computation = self._l10n_do_computation(contracts)
            self.env.cr.cache.setdefault(STASH, {})[self.id] = computation
            localdict["do"] = computation
        return localdict

    def _get_lines_dict(
        self, rule, localdict, lines_dict, key, values, previous_amount
    ):
        computation = localdict.get("do")
        if computation is not None:
            total = values["quantity"] * values["rate"] * values["amount"] / 100.0
            computation.record(rule, total)
        return super()._get_lines_dict(
            rule, localdict, lines_dict, key, values, previous_amount
        )

    def get_lines_dict(self):
        lines = super().get_lines_dict()
        stash = self.env.cr.cache.get(STASH, {})
        for payslip in self:
            computation = stash.get(payslip.id)
            if computation is not None:
                computation.finish()
                payslip._l10n_do_split_salary(lines, computation.salary_parts())
        return lines

    def _l10n_do_split_salary(self, lines, parts):
        """R62: one ``DO_SAL`` line per version of the month."""
        self.ensure_one()
        if len(parts) < 2:
            return
        key = next(
            (
                key
                for key, line in lines.items()
                if line["code"] == "DO_SAL"
                and line["employee_id"] == self.employee_id.id
            ),
            None,
        )
        if key is None:
            return
        line = lines.pop(key)
        for version, amount in parts:
            lines[f"DO_SAL-{version.id}"] = dict(
                line,
                contract_id=version.id,
                amount=float(amount),
                quantity=1.0,
                rate=100.0,
                total=float(amount),
            )

    def _get_employee_contracts(self):
        """A Dominican payslip runs its rules once, on one version: the
        computation reads every version of the period itself (R62)."""
        contracts = self.env["hr.version"]
        for payslip in self:
            found = super(HrPayslip, payslip)._get_employee_contracts()
            if not found and payslip._l10n_do_second_fortnight():
                # R59: after an exit in the first fortnight, the second still
                # settles the month, on the month's last version.
                found = payslip._l10n_do_month_versions(payslip.contract_id)
            if not found and payslip._l10n_do_applies():
                if payslip._l10n_do_offcycle():
                    # R8: an off-cycle payslip paid after the contract ended
                    # (a leaver's Christmas salary) uses its last version.
                    found = (
                        payslip.employee_id.l10n_do_version_on(payslip.date_to) or found
                    )
            if found and payslip._l10n_do_applies():
                found = (payslip.contract_id & found) or found.sorted("date_version")[
                    -1:
                ]
            contracts |= found
        return contracts

    def _l10n_do_second_fortnight(self):
        self.ensure_one()
        return (
            self._l10n_do_applies()
            and self.struct_id._l10n_do_kind() == "fortnightly"
            and self.date_from.day == 16
        )

    def _l10n_do_month_versions(self, preferred=None):
        """The employee's latest version during the month up to the payslip's
        end, or ``preferred`` when it is one of them."""
        self.ensure_one()
        start = self.date_from.replace(day=1)
        versions = self.employee_id._get_contracts(
            date_start=start, date_end=self.date_to
        ).get(self.employee_id.id, self.env["hr.version"])
        if preferred and preferred in versions:
            return preferred
        return versions.sorted("date_version")[-1:]

    @api.model
    def get_payslip_vals(
        self, date_from, date_to, employee_id=False, contract_id=False, struct_id=False
    ):
        res = super().get_payslip_vals(
            date_from, date_to, employee_id, contract_id, struct_id
        )
        date_from = fields.Date.to_date(date_from) if date_from else date_from
        if res["value"].get("contract_id") or not (employee_id and date_to):
            return res
        if not date_from or date_from.day != 16:
            return res
        # R59: an employee who left in the first fortnight still has a second
        # fortnight that settles the month.
        employee = self.env["hr.employee"].browse(employee_id)
        versions = (
            employee._get_contracts(
                date_start=date_from.replace(day=1), date_end=date_to
            )
            .get(employee.id, self.env["hr.version"])
            .filtered(
                lambda v: v.struct_id and v.struct_id._l10n_do_kind() == "fortnightly"
            )
        )
        if not versions:
            return res
        return super(HrPayslip, self.with_context(contract=True)).get_payslip_vals(
            date_from,
            date_to,
            employee_id,
            versions.sorted("date_version")[-1].id,
            struct_id,
        )

    def _compute_leave_days(self, contract, day_from, day_to):
        """R64: the leave types of the Dominican structures carry their own code
        in the worked days."""
        leaves = list(super()._compute_leave_days(contract, day_from, day_to))
        codes = {
            leave_type.name: leave_type.l10n_do_work_entry_code
            for leave_type in self.env["hr.leave.type"]
            .sudo()
            .with_context(active_test=False)
            .search([("l10n_do_work_entry_code", "!=", False)])
        }
        for leave in leaves:
            if leave.get("name") in codes:
                leave["code"] = codes[leave["name"]]
        return leaves

    def _l10n_do_store_all(self, stash):
        """Keep what the computations of the payslips used and found (R18,
        R22, R74, R98): the rows of all the payslips are created together
        (issue #346)."""
        rows = {
            "l10n_do.payroll.payslip.check": [],
            "l10n_do.payroll.payslip.figure": [],
            "l10n_do.payroll.payslip.decision": [],
            "l10n_do.payroll.payslip.credit": [],
        }
        snapshots = {}

        def snapshot(record):
            key = (record._name, record.id)
            if key not in snapshots:
                snapshots[key] = record._l10n_do_snapshot_values()
            return snapshots[key]

        payslip_checks = self._l10n_do_payslip_checks_all()
        computations = {payslip: stash.pop(payslip.id) for payslip in self}
        for payslip, computation in computations.items():
            collector = computation.collector
            payslip.sudo().write(computation.values)
            checks = rows["l10n_do.payroll.payslip.check"]
            for severity, found in (
                ("error", collector.check_errors + payslip_checks[payslip]),
                ("warning", collector.warnings),
                ("info", collector.infos),
            ):
                checks += [
                    {
                        "payslip_id": payslip.id,
                        "severity": severity,
                        "code": code,
                        "message": message,
                    }
                    for code, message in found
                ]
            rows["l10n_do.payroll.payslip.figure"] += [
                dict(snapshot(version), payslip_id=payslip.id)
                for version in collector.figures.values()
            ]
            rows["l10n_do.payroll.payslip.decision"] += [
                dict(snapshot(answer), payslip_id=payslip.id)
                for answer in collector.decisions.values()
            ]
            rows["l10n_do.payroll.payslip.credit"] += [
                {
                    "payslip_id": payslip.id,
                    "credit_id": credit.id,
                    "amount": float(amount),
                    "use": use,
                }
                for credit, amount, use in computation.credit_uses
            ]
        for model, values in rows.items():
            if values:
                self.env[model].sudo().create(values)
        for payslip, computation in computations.items():
            payslip._l10n_do_store(computation)

    def _l10n_do_store(self, computation):
        """Called for each payslip once its computation is stored: a module
        that computes more values of a payslip keeps them here."""
        self.ensure_one()

    # Confirmation (R2) ------------------------------------------------------------

    def action_payslip_done(self):
        self.filtered(lambda p: p._l10n_do_applies())._l10n_do_check_company()
        return super().action_payslip_done()

    # For later items (R25) ------------------------------------------------------

    @api.model
    def _l10n_do_stopped_by_decisions(self, company):
        """R25: decision code -> number of the company's draft Dominican payslips
        whose computation stops because that decision has no answer."""
        counts = {}
        payslips = self.sudo().search(
            [("company_id", "=", company.id), ("state", "in", ("draft", "verify"))],
            limit=500,
        )
        for payslip in payslips.filtered(lambda p: p._l10n_do_applies()):
            try:
                with self.env.cr.savepoint():
                    payslip.get_lines_dict()
                    raise _DryRun()
            except _DryRun:
                continue
            except MissingItemsError as error:
                for code in error.collector.missing_decisions:
                    counts[code] = counts.get(code, 0) + 1
            except UserError:
                continue
        return counts


class _DryRun(Exception):
    """Rolls back a computation made only to see what it misses."""


class HrPayslipCheck(models.Model):
    """A check of a payslip: error, warning or information (section I)."""

    _name = "l10n_do.payroll.payslip.check"
    _description = "Payslip check"
    _order = "payslip_id, id"

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, ondelete="cascade", index=True
    )
    severity = fields.Selection(SEVERITIES, required=True)
    code = fields.Char(required=True)
    message = fields.Text(required=True)


class HrPayslipFigure(models.Model):
    """A figure a payslip used, as it was then (R18)."""

    _name = "l10n_do.payroll.payslip.figure"
    _description = "Figure used by a payslip"
    _order = "payslip_id, code"

    payslip_id = fields.Many2one(
        "hr.payslip", required=True, ondelete="cascade", index=True
    )
    version_id = fields.Many2one(
        "base.time.parameter.version", ondelete="set null", index=True
    )
    code = fields.Char(required=True)
    name = fields.Char()
    value = fields.Char()
    date_from = fields.Date(string="Version start")
    state = fields.Selection(STATES)
    source = fields.Char()
