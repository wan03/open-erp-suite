# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section C of specs/l10n_do_payroll_filings.md: the payroll reports
(R73-R80). Each report reads only payslips in force (R21) and their stored
values, and only those its reader may open: the payslips are searched with
the reader's own rights, so a payroll officer who sees one department gets
that department's rows and totals, and nothing else. The same tables are
shown on screen, printed and written as a spreadsheet."""

import calendar
import io
from datetime import date

import xlsxwriter
from dateutil.relativedelta import relativedelta
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_do_payroll_tss.models import tss_format as fmt
from odoo.addons.l10n_do_payroll_tss.models.filing import MONTHS

REPORTS = [
    ("register", "Payroll register"),
    ("ytd", "Year to date by employee"),
    ("cost", "Employer cost by department"),
    ("headcount", "Headcount"),
    ("ir3", "ISR check (IR-3)"),
    ("ir13", "Yearly check (IR-13)"),
]
# The categories of the Dominican structures (H3) the register groups by.
EARNINGS, DEDUCTIONS, EMPLOYER = "DO_DEV", "DO_DED", "DO_PAT"
GROSS, NET, EMPLOYER_COST = "DO_BRUTO", "DO_NETO", "DO_COSTO_PAT"
# R75: the employer contributions.
CONTRIBUTIONS = ("DO_SFS_PAT", "DO_AFP_PAT", "DO_SRL", "DO_INFOTEP")
STATUSES = [
    ("no_file", "No file"),
    ("difference", "Difference"),
    ("credit_ir18", "IR-18 credit"),
    ("no_ir4", "No IR-4"),
    ("matches", "Matches"),
]
SEX_COLUMNS = ("male", "female", "other")


def month_end(day):
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def money(value):
    return float(fmt.money(value))


class Table(dict):
    """A table of a report: title, columns, rows, a totals row and notes.
    Columns are (key, label, kind), kind ``text``, ``money`` or ``int``."""

    def __init__(self, title, columns, rows, total=None, notes=(), groups=None):
        super().__init__(
            title=title,
            columns=columns,
            rows=rows,
            total=total,
            notes=list(notes),
            groups=groups or [],
        )

    def column(self, label):
        """The values of the column with this label, then its total."""
        key = next(c[0] for c in self["columns"] if c[1] == label)
        total = (self["total"] or {}).get(key)
        return [row.get(key) for row in self["rows"]], total


class PayrollReport(models.TransientModel):
    _name = "l10n_do.payroll.report"
    _description = "Dominican payroll report"

    report_type = fields.Selection(REPORTS, required=True, default="register")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    register_scope = fields.Selection(
        [("period", "A month"), ("run", "A pay run")],
        string="Register of",
        default="period",
        required=True,
    )
    run_id = fields.Many2one(
        "hr.payslip.run",
        string="Pay run",
        domain="[('company_id', 'in', (company_id, False))]",
    )
    month = fields.Selection(MONTHS, default=lambda self: self._default_month())
    year = fields.Integer(default=lambda self: self._default_year())
    month_from = fields.Selection(MONTHS, string="From month", default="1")
    year_from = fields.Integer(
        string="From year", default=lambda self: self._default_year()
    )
    date = fields.Date(default=fields.Date.context_today)
    employee_ids = fields.Many2many(
        "hr.employee",
        string="Employees",
        domain="[('company_id', '=', company_id)]",
        help="Empty means every employee with payslips in the year.",
    )
    html = fields.Html(string="Report", readonly=True, sanitize=False)
    shown = fields.Boolean(readonly=True)
    ir3_line_ids = fields.One2many(
        "l10n_do.payroll.report.ir3.line", "report_id", string="Employees of the month"
    )
    isr_withheld_total = fields.Float(
        string="ISR withheld in the month",
        digits=(16, 2),
        readonly=True,
        help="To compare with the total of DGII's IR-3.",
    )

    @api.model
    def _default_month(self):
        """The month before today's: the payroll that was just paid."""
        return str((fields.Date.context_today(self) - relativedelta(months=1)).month)

    @api.model
    def _default_year(self):
        return (fields.Date.context_today(self) - relativedelta(months=1)).year

    @api.depends("report_type")
    def _compute_display_name(self):
        labels = dict(self._fields["report_type"]._description_selection(self.env))
        for report in self:
            report.display_name = labels.get(report.report_type) or ""

    @api.onchange("report_type", "register_scope", "run_id", "month", "year")
    def _onchange_parameters(self):
        self.shown = False

    # Buttons ---------------------------------------------------------------------

    def action_show(self):
        """Show the report on screen."""
        self.ensure_one()
        self._l10n_do_check()
        if self.report_type == "ir3":
            self._l10n_do_fill_ir3()
        else:
            self.html = self._l10n_do_html(self._l10n_do_tables())
        self.shown = True
        return True

    def action_pdf(self):
        self.ensure_one()
        self._l10n_do_check()
        return self.env.ref(
            "l10n_do_payroll_reports.action_report_payroll_report"
        ).report_action(self)

    def action_xlsx(self):
        self.ensure_one()
        self._l10n_do_check()
        return {
            "type": "ir.actions.act_url",
            "url": f"/l10n_do_payroll_reports/xlsx/{self.id}",
            "target": "download",
        }

    def _l10n_do_check(self):
        """R2: Dominican companies in DOP only; the period is complete."""
        self.company_id._l10n_do_payroll_check_filing_company()
        needs = {
            "register": ["run_id"]
            if self.register_scope == "run"
            else ["month", "year"],
            "ytd": ["month", "year"],
            "cost": ["month_from", "year_from", "month", "year"],
            "headcount": ["date"],
            "ir3": ["month", "year"],
            "ir13": ["year"],
        }[self.report_type]
        missing = [
            self._fields[name].get_description(self.env)["string"]
            for name in needs
            if not self[name]
        ]
        if missing:
            raise UserError(
                self.env._("Fill in: %(fields)s.", fields=", ".join(missing))
            )

    # What the reports read (R21, R80) ---------------------------------------------

    def _l10n_do_start(self, month=None, year=None):
        return date(year or self.year, int(month or self.month), 1)

    def _l10n_do_payslips(self, date_from=None, date_to=None, run=None):
        """R21, R80: the company's Dominican payslips in force whose start is
        in the dates (or of the pay run), among those the reader may open."""
        domain = [
            ("company_id", "=", self.company_id.id),
            ("state", "=", "done"),
            ("credit_note", "=", False),
            ("refunded_id", "=", False),
        ]
        if run:
            domain.append(("payslip_run_id", "=", run.id))
        else:
            domain += [("date_from", ">=", date_from), ("date_from", "<=", date_to)]
        # The reader's own rights: no sudo here.
        payslips = self.env["hr.payslip"].search(domain, order="date_from, id")
        return payslips.sudo().filtered(lambda p: p._l10n_do_applies())

    def _l10n_do_visible_employees(self, employees):
        """R80: the employees whose payslips the reader may open, by the rules
        of the payslips (for the reports that read versions, not payslips)."""
        employees = employees.sudo()
        if self.env.su or not employees:
            return employees
        domain = self.env["ir.rule"]._compute_domain("hr.payslip", "read")
        if domain.is_true():
            return employees
        Payslip = self.env["hr.payslip"].sudo()
        visible = employees.browse()
        for employee in employees:
            probe = Payslip.new(
                {"employee_id": employee.id, "company_id": self.company_id.id}
            )
            if probe.filtered_domain(domain):
                visible |= employee
        return visible

    @staticmethod
    def _l10n_do_amounts(payslips):
        """The line totals of the payslips by code."""
        totals = {}
        for line in payslips.line_ids:
            totals[line.code] = totals.get(line.code, 0.0) + line.total
        return totals

    def _l10n_do_department(self, payslip):
        """The department of a payslip: its version's department."""
        return payslip.contract_id.sudo().department_id.name or self.env._(
            "No department"
        )

    # R73: payroll register ---------------------------------------------------------

    def _l10n_do_register(self):
        run = self.run_id if self.register_scope == "run" else None
        if run:
            payslips = self._l10n_do_payslips(run=run)
            subtitle = run.name
        else:
            start = self._l10n_do_start()
            payslips = self._l10n_do_payslips(start, month_end(start))
            subtitle = start.strftime("%m/%Y")
        rows = []
        amounts = {}
        for payslip in payslips.sorted(lambda p: (p.employee_id.name or "", p.id)):
            values = self._l10n_do_amounts(payslip)
            amounts[payslip.id] = values
            rows.append(
                dict(
                    values,
                    employee=payslip.employee_id.name,
                    document=payslip.l10n_do_id_number or "",
                    department=self._l10n_do_department(payslip),
                )
            )
        lines = payslips.line_ids
        columns = [
            ("employee", self.env._("Employee"), "text"),
            ("document", self.env._("Document"), "text"),
            ("department", self.env._("Department"), "text"),
        ]
        groups = [(self.env._("Employee"), 3)]
        for code, label, closing in (
            (EARNINGS, self.env._("Earnings"), GROSS),
            (DEDUCTIONS, self.env._("Deductions"), None),
            (EMPLOYER, self.env._("Employer contributions"), None),
        ):
            rules = lines.filtered(
                lambda line, code=code: line.category_id.code == code
            )
            used = [
                rule
                for rule in rules.salary_rule_id.sorted(lambda r: (r.sequence, r.code))
                if any(fmt.money(amounts[p.id].get(rule.code)) for p in payslips)
            ]
            group = [(rule.code, rule.name, "money") for rule in used]
            if closing:
                group.append((closing, self.env._("Total earnings"), "money"))
            if group:
                columns += group
                groups.append((label, len(group)))
        columns += [
            (NET, self.env._("Net pay"), "money"),
            (EMPLOYER_COST, self.env._("Employer cost"), "money"),
        ]
        groups.append(("", 2))
        total = {key: 0.0 for key, _label, kind in columns if kind == "money"}
        for row in rows:
            for key in total:
                total[key] += row.get(key, 0.0)
        total = {key: money(value) for key, value in total.items()}
        total["employee"] = self.env._("Total (%(count)s payslips)", count=len(rows))
        return [
            Table(
                self.env._("Payroll register %(what)s", what=subtitle),
                columns,
                rows,
                total,
                groups=groups,
            )
        ]

    # R74: year to date by employee -------------------------------------------------

    def _l10n_do_ytd(self):
        year, last = self.year, int(self.month)
        payslips = self._l10n_do_payslips(
            date(year, 1, 1), month_end(date(year, last, 1))
        )
        employees = payslips.employee_id
        if self.employee_ids:
            employees = employees & self.employee_ids.sudo()
        columns = [
            ("month", self.env._("Month"), "text"),
            ("gross", self.env._("Gross pay"), "money"),
            ("base_tss", self.env._("TSS base"), "money"),
            ("base_infotep", self.env._("INFOTEP base"), "money"),
            ("sfs", self.env._("SFS"), "money"),
            ("afp", self.env._("AFP"), "money"),
            ("dependants", self.env._("Dependants' charge"), "money"),
            ("base_isr", self.env._("ISR base"), "money"),
            ("isr_before", self.env._("ISR before credits"), "money"),
            ("ir13", self.env._("IR-13 credit"), "money"),
            ("ir18", self.env._("IR-18 credit"), "money"),
            ("isr", self.env._("ISR withheld"), "money"),
            ("other_pay", self.env._("Other pay"), "money"),
            ("exempt", self.env._("Exempt income"), "money"),
            ("net", self.env._("Net pay"), "money"),
        ]
        tables = []
        for employee in employees.sorted("name"):
            rows = []
            for number in range(1, last + 1):
                own = payslips.filtered(
                    lambda p, employee=employee, number=number: p.employee_id
                    == employee
                    and p.date_from.month == number
                )
                rows.append(self._l10n_do_ytd_row(own, date(year, number, 1)))
            total = {
                key: money(sum(row[key] for row in rows))
                for key, _label, kind in columns
                if kind == "money"
            }
            total["month"] = self.env._("Year to date")
            tables.append(
                Table(
                    self.env._(
                        "Year to date %(year)s: %(employee)s",
                        year=year,
                        employee=employee.name,
                    ),
                    columns,
                    rows,
                    total,
                )
            )
        return tables

    def _l10n_do_ytd_row(self, payslips, start):
        amounts = self._l10n_do_amounts(payslips)

        def stored(field):
            return money(sum(payslips.mapped(field)))

        exempt = sum(
            amount
            for payslip in payslips
            for amount in (payslip.l10n_do_exempt_income or {}).values()
        )
        return {
            "month": start.strftime("%m/%Y"),
            "gross": money(amounts.get(GROSS)),
            "base_tss": stored("l10n_do_base_tss"),
            "base_infotep": stored("l10n_do_base_infotep"),
            "sfs": money(amounts.get("DO_SFS")),
            "afp": money(amounts.get("DO_AFP")),
            "dependants": stored("l10n_do_dependant_charge"),
            "base_isr": stored("l10n_do_base_isr"),
            "isr_before": stored("l10n_do_isr_before_credits"),
            "ir13": stored("l10n_do_credit_ir13"),
            "ir18": stored("l10n_do_credit_ir18"),
            "isr": stored("l10n_do_isr_withheld"),
            "other_pay": stored("l10n_do_other_pay_total"),
            "exempt": money(exempt),
            "net": money(amounts.get(NET)),
        }

    # R75: employer cost by department ----------------------------------------------

    def _l10n_do_cost(self):
        start = self._l10n_do_start(self.month_from, self.year_from)
        end = month_end(self._l10n_do_start())
        if end < start:
            raise UserError(self.env._("The last month is before the first one."))
        payslips = self._l10n_do_payslips(start, end)
        by_department = {}
        for payslip in payslips:
            by_department.setdefault(
                self._l10n_do_department(payslip), payslip.browse()
            )
            by_department[self._l10n_do_department(payslip)] |= payslip
        columns = [
            ("department", self.env._("Department"), "text"),
            ("employees", self.env._("Employees"), "int"),
            ("gross", self.env._("Gross pay"), "money"),
            ("DO_SFS_PAT", self.env._("SFS (employer)"), "money"),
            ("DO_AFP_PAT", self.env._("AFP (employer)"), "money"),
            ("DO_SRL", self.env._("SRL"), "money"),
            ("DO_INFOTEP", self.env._("INFOTEP"), "money"),
            ("contributions", self.env._("Employer contributions"), "money"),
            ("cost", self.env._("Total cost"), "money"),
        ]
        rows = []
        for name in sorted(by_department):
            own = by_department[name]
            amounts = self._l10n_do_amounts(own)
            row = {
                "department": name,
                "employees": len(own.employee_id),
                "gross": money(amounts.get(GROSS)),
            }
            row.update({code: money(amounts.get(code)) for code in CONTRIBUTIONS})
            row["contributions"] = money(sum(row[code] for code in CONTRIBUTIONS))
            row["cost"] = money(row["gross"] + row["contributions"])
            rows.append(row)
        total = {
            key: money(sum(row[key] for row in rows))
            for key, _label, kind in columns
            if kind == "money"
        }
        total.update(
            department=self.env._("Total"), employees=len(payslips.employee_id)
        )
        return [
            Table(
                self.env._(
                    "Employer cost by department, %(start)s to %(end)s",
                    start=start.strftime("%m/%Y"),
                    end=end.strftime("%m/%Y"),
                ),
                columns,
                rows,
                total,
            )
        ]

    # R76: headcount ----------------------------------------------------------------

    def _l10n_do_versions_on(self, day):
        """The version in force on ``day`` of each employee of the company
        with a contract on that day, among those the reader may see."""
        versions = (
            self.env["hr.version"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("employee_id", "!=", False),
                    ("contract_date_start", "!=", False),
                    ("contract_date_start", "<=", day),
                    "|",
                    ("contract_date_end", "=", False),
                    ("contract_date_end", ">=", day),
                ]
            )
            .with_context(active_test=False)
        )
        in_force = versions.filtered(
            lambda v: v.date_start
            and v.date_start <= day
            and (not v.date_end or v.date_end >= day)
        )
        visible = self._l10n_do_visible_employees(in_force.employee_id)
        return in_force.filtered(lambda v: v.employee_id in visible)

    def _l10n_do_headcount(self):
        day = self.date
        versions = self._l10n_do_versions_on(day)
        none = self.env._("No contract type")
        types = sorted({v.contract_type_id.name or none for v in versions})
        sexes = dict(
            self.env["hr.version"]._fields["sex"]._description_selection(self.env)
        )
        columns = [
            ("department", self.env._("Department"), "text"),
            ("total", self.env._("Employees"), "int"),
        ]
        columns += [(f"type:{name}", name, "int") for name in types]
        columns += [
            ("male", sexes.get("male", "male"), "int"),
            ("female", sexes.get("female", "female"), "int"),
            ("other", self.env._("Other or not given"), "int"),
        ]
        by_department = {}
        for version in versions:
            name = version.department_id.name or self.env._("No department")
            row = by_department.setdefault(
                name, {key: 0 for key, _label, _kind in columns[1:]}
            )
            row["total"] += 1
            row[f"type:{version.contract_type_id.name or none}"] += 1
            sex = version.sex if version.sex in ("male", "female") else "other"
            row[sex] += 1
        rows = [
            dict(row, department=name) for name, row in sorted(by_department.items())
        ]
        total = {
            key: sum(row[key] for row in rows) for key, _label, _kind in columns[1:]
        }
        total["department"] = self.env._("Total")
        start = day.replace(day=1)
        moves = self._l10n_do_moves(start)
        move_rows = [
            {
                "move": label,
                "employee": employee.name,
                "date": fmt.human_date(when),
                "department": employee._get_version(when).department_id.name
                or self.env._("No department"),
            }
            for label, employee, when in moves
        ]
        hires = sum(1 for move in moves if move[0] == self.env._("Hire"))
        return [
            Table(
                self.env._("Headcount on %(date)s", date=fmt.human_date(day)),
                columns,
                rows,
                total,
            ),
            Table(
                self.env._(
                    "Hires and exits of %(month)s", month=start.strftime("%m/%Y")
                ),
                [
                    ("move", self.env._("Movement"), "text"),
                    ("employee", self.env._("Employee"), "text"),
                    ("date", self.env._("Date"), "text"),
                    ("department", self.env._("Department"), "text"),
                ],
                move_rows,
                {
                    "move": self.env._(
                        "Hires: %(hires)s. Exits: %(exits)s.",
                        hires=hires,
                        exits=len(moves) - hires,
                    )
                },
            ),
        ]

    def _l10n_do_moves(self, start):
        """R76: the hires and exits of the month, as the NV finds them (R35's
        IN and SA events), of the employees the reader may see."""
        nv = self.env["l10n_do.payroll.filing"].new(
            {
                "kind": "NV",
                "company_id": self.company_id.id,
                "period_month": str(start.month),
                "period_year": start.year,
            }
        )
        labels = {"IN": self.env._("Hire"), "SA": self.env._("Exit")}
        events = [
            (labels[change], employee, when)
            for employee, change, when, _end, _leave in nv.sudo()._l10n_do_nv_events()
            if change in labels
        ]
        visible = self._l10n_do_visible_employees(
            self.env["hr.employee"].union(*(event[1] for event in events))
        )
        return sorted(
            (event for event in events if event[1] in visible),
            key=lambda event: (event[2], event[0] != labels["IN"], event[1].name),
        )

    # R77-R79: the ISR checks ---------------------------------------------------------

    def _l10n_do_reference(self, start):
        """R77: the reference TSS document of the month: the latest presented
        AM or AR (else the latest generated one), and an RT of the same kind
        made after it, which replaces the ISR fields."""
        documents = (
            self.env["l10n_do.payroll.filing"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("date_from", "=", start),
                    ("kind", "in", ("AM", "AR", "RT")),
                    ("state", "in", ("generated", "presented")),
                ]
            )
        )
        presented = documents.filtered(lambda d: d.state == "presented")
        pool = presented or documents

        def when(document):
            return (
                document.presented_date or document.generated_at.date(),
                document.presented_at or document.generated_at,
                document.id,
            )

        bases = pool.filtered(lambda d: d.kind in ("AM", "AR")).sorted(when)
        corrections = pool.filtered(lambda d: d.kind == "RT").sorted(when)
        base, rt = bases[-1:], corrections[-1:]
        if rt and base and when(rt) < when(base):
            rt = rt.browse()
        if not base:
            base, rt = rt, rt.browse()
        return base, rt

    @staticmethod
    def _l10n_do_file_incomes(document):
        """The taxable income per employee that a TSS document reports:
        Salario ISR (the salary when the file writes zeros, DT2), other pay
        and other employers' pay."""
        answers = {d.code: d.option_code for d in document.decision_ids}
        incomes = {}
        for line in document.line_ids:
            if not line._l10n_do_written(answers)["include"]:
                continue
            incomes[line.employee_id.id] = money(
                line.salary_isr + line.other_pay + line.other_employers_pay
            )
        return incomes

    def _l10n_do_ir3_rows(self, start):
        """R77: one row per employee with payslips in force in the month."""
        payslips = self._l10n_do_payslips(start, month_end(start))
        base, rt = self._l10n_do_reference(start)
        incomes = self._l10n_do_file_incomes(base) if base else None
        if incomes is not None and rt:
            incomes.update(self._l10n_do_file_incomes(rt))
        ir4 = {
            record.employee_id.id: record
            for record in self.env["l10n_do.payroll.ir4"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("month", "=", start),
                    ("employee_id", "in", payslips.employee_id.ids),
                ]
            )
        }
        rows = []
        for employee in payslips.employee_id.sorted("name"):
            own = payslips.filtered(
                lambda p, employee=employee: p.employee_id == employee
            )
            payroll = money(
                sum(own.mapped("l10n_do_salary_isr"))
                + sum(own.mapped("l10n_do_other_pay_total"))
                + sum(own.mapped("l10n_do_other_employers_pay"))
            )
            record = ir4.get(employee.id)
            row = {
                "employee_id": employee.id,
                "employee": employee.name,
                "month": start,
                "payroll_income": payroll,
                "file_income": None
                if incomes is None
                else incomes.get(employee.id, 0.0),
                "isr_withheld": money(sum(own.mapped("l10n_do_isr_withheld"))),
                "credit_ir18": money(sum(own.mapped("l10n_do_credit_ir18"))),
                "ir4_amount": record.amount if record else None,
                "document": base.name if base else "",
            }
            row["status"] = self._l10n_do_status(row)
            rows.append(row)
        return rows

    @staticmethod
    def _l10n_do_status(row):
        """R77: Sin archivo, Diferencia, Crédito IR-18, Sin IR-4 or Cuadra."""
        if row["file_income"] is None:
            return "no_file"
        if fmt.money(row["file_income"]) != fmt.money(row["payroll_income"]):
            return "difference"
        if fmt.money(row["credit_ir18"]):
            return "credit_ir18"
        if row["ir4_amount"] is None:
            return "no_ir4"
        if fmt.money(row["ir4_amount"]) != fmt.money(row["isr_withheld"]):
            return "difference"
        return "matches"

    def _l10n_do_fill_ir3(self):
        start = self._l10n_do_start()
        rows = self._l10n_do_ir3_rows(start)
        self.ir3_line_ids = [(5, 0, 0)] + [
            (
                0,
                0,
                {
                    "employee_id": row["employee_id"],
                    "month": row["month"],
                    "payroll_income": row["payroll_income"],
                    "file_income": row["file_income"] or 0.0,
                    "has_file": row["file_income"] is not None,
                    "document": row["document"],
                    "isr_withheld": row["isr_withheld"],
                    "credit_ir18": row["credit_ir18"],
                },
            )
            for row in rows
        ]
        self.isr_withheld_total = money(sum(row["isr_withheld"] for row in rows))

    def _l10n_do_ir3(self):
        start = self._l10n_do_start()
        rows = self._l10n_do_ir3_rows(start)
        labels = dict(status_labels(self.env))
        table_rows = []
        for row in rows:
            difference = (
                None
                if row["ir4_amount"] is None
                else money(row["ir4_amount"] - row["isr_withheld"])
            )
            table_rows.append(
                dict(
                    row,
                    status=labels[row["status"]],
                    file_income=row["file_income"],
                    ir4_difference=difference,
                    note=self._l10n_do_note(row["status"]),
                )
            )
        columns = [
            ("employee", self.env._("Employee"), "text"),
            ("payroll_income", self.env._("Taxable income per payroll"), "money"),
            ("file_income", self.env._("Taxable income per file"), "money"),
            ("isr_withheld", self.env._("ISR withheld"), "money"),
            ("credit_ir18", self.env._("IR-18 credit applied"), "money"),
            ("ir4_amount", self.env._("ISR per IR-4 (DGII)"), "money"),
            ("ir4_difference", self.env._("IR-4 difference"), "money"),
            ("status", self.env._("Status"), "text"),
            ("note", self.env._("Note"), "text"),
        ]
        total = {
            "employee": self.env._("Total"),
            "isr_withheld": money(sum(row["isr_withheld"] for row in rows)),
        }
        base, _rt = self._l10n_do_reference(start)
        notes = [
            self.env._(
                "ISR withheld in the month: %(amount)s, to compare with the total of "
                "DGII's IR-3.",
                amount=f"{total['isr_withheld']:,.2f}",
            )
        ]
        if base:
            notes.append(
                self.env._("Reference TSS document: %(name)s.", name=base.name)
            )
        return [
            Table(
                self.env._("ISR check (IR-3) %(month)s", month=start.strftime("%m/%Y")),
                columns,
                table_rows,
                total,
                notes,
            )
        ]

    def _l10n_do_note(self, status):
        if status == "difference":
            return self.env._("correct it with an AR or an RT")
        if status == "credit_ir18":
            return self.env._("DGII's figure will be higher by the credit")
        return ""

    def _l10n_do_ir13(self):
        """R79: one row per employee with the twelve monthly statuses."""
        year = self.year
        labels = dict(status_labels(self.env))
        by_employee = {}
        for number in range(1, 13):
            start = date(year, number, 1)
            for row in self._l10n_do_ir3_rows(start):
                data = by_employee.setdefault(
                    row["employee_id"],
                    {
                        "employee": row["employee"],
                        "payroll_income": 0.0,
                        "file_income": 0.0,
                        "exempt": 0.0,
                        "isr_withheld": 0.0,
                        "ir4_amount": 0.0,
                    },
                )
                data[f"m{number}"] = labels[row["status"]]
                data["payroll_income"] += row["payroll_income"]
                data["file_income"] += row["file_income"] or 0.0
                data["isr_withheld"] += row["isr_withheld"]
                data["ir4_amount"] += row["ir4_amount"] or 0.0
        payslips = self._l10n_do_payslips(date(year, 1, 1), date(year, 12, 31))
        for payslip in payslips:
            data = by_employee.get(payslip.employee_id.id)
            if data is not None:
                data["exempt"] += sum((payslip.l10n_do_exempt_income or {}).values())
        columns = [("employee", self.env._("Employee"), "text")]
        columns += [
            (f"m{number}", date(year, number, 1).strftime("%m"), "text")
            for number in range(1, 13)
        ]
        columns += [
            ("payroll_income", self.env._("Taxable income per payroll"), "money"),
            ("file_income", self.env._("Taxable income per files"), "money"),
            ("exempt", self.env._("Exempt income"), "money"),
            ("isr_withheld", self.env._("ISR withheld"), "money"),
            ("ir4_amount", self.env._("ISR per IR-4 (DGII)"), "money"),
        ]
        rows = []
        for data in sorted(by_employee.values(), key=lambda d: d["employee"]):
            for key in ("payroll_income", "file_income", "exempt", "isr_withheld"):
                data[key] = money(data[key])
            data["ir4_amount"] = money(data["ir4_amount"])
            rows.append(data)
        total = {
            key: money(sum(row[key] for row in rows))
            for key in (
                "payroll_income",
                "file_income",
                "exempt",
                "isr_withheld",
                "ir4_amount",
            )
        }
        total["employee"] = self.env._("Total")
        return [
            Table(
                self.env._("Yearly check (IR-13) %(year)s", year=year),
                columns,
                rows,
                total,
                [
                    self.env._(
                        "A month with payslips and no TSS document is «%(status)s»; "
                        "only TSS files correct what DGII receives.",
                        status=labels["no_file"],
                    )
                ],
            )
        ]

    # The same tables on screen, printed and as a spreadsheet --------------------

    def _l10n_do_tables(self):
        self.ensure_one()
        return getattr(self, f"_l10n_do_{self.report_type}")()

    @staticmethod
    def _l10n_do_cell(value, kind):
        if value is None or value == "":
            return ""
        if kind == "money":
            return f"{fmt.money(value):,.2f}"
        return str(value)

    def _l10n_do_html(self, tables):
        parts = []
        for table in tables:
            parts.append(Markup("<h3>%s</h3>") % table["title"])
            parts.append(
                Markup('<table class="table table-sm table-bordered o_l10n_do_report">')
            )
            if table["groups"]:
                parts.append(Markup("<thead><tr>"))
                for label, span in table["groups"]:
                    parts.append(
                        Markup('<th colspan="%s" class="text-center">%s</th>')
                        % (span, label)
                    )
                parts.append(Markup("</tr>"))
            else:
                parts.append(Markup("<thead>"))
            parts.append(Markup("<tr>"))
            for _key, label, kind in table["columns"]:
                css = "text-end" if kind != "text" else ""
                parts.append(Markup('<th class="%s">%s</th>') % (css, label))
            parts.append(Markup("</tr></thead><tbody>"))
            rows = list(table["rows"])
            for row in rows:
                parts.append(self._l10n_do_html_row(table, row))
            parts.append(Markup("</tbody>"))
            if table["total"]:
                parts.append(Markup('<tfoot class="fw-bold">'))
                parts.append(self._l10n_do_html_row(table, table["total"]))
                parts.append(Markup("</tfoot>"))
            parts.append(Markup("</table>"))
            for note in table["notes"]:
                parts.append(Markup("<p>%s</p>") % note)
            if not rows:
                parts.append(
                    Markup('<p class="text-muted">%s</p>')
                    % self.env._("Nothing to show for these dates.")
                )
        return Markup("").join(parts)

    def _l10n_do_html_row(self, table, row):
        cells = [
            Markup('<td class="%s">%s</td>')
            % (
                "text-end" if kind != "text" else "",
                escape(self._l10n_do_cell(row.get(key), kind)),
            )
            for key, _label, kind in table["columns"]
        ]
        return Markup("<tr>%s</tr>") % Markup("").join(cells)

    def _l10n_do_xlsx(self):
        """The report as a spreadsheet (written with XlsxWriter)."""
        self.ensure_one()
        self._l10n_do_check()
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {"in_memory": True})
        sheet = book.add_worksheet(self.env._("Report")[:31])
        bold = book.add_format({"bold": True})
        amount = book.add_format({"num_format": "#,##0.00"})
        amount_bold = book.add_format({"num_format": "#,##0.00", "bold": True})
        row_number = 0
        for table in self._l10n_do_tables():
            sheet.write(row_number, 0, table["title"], bold)
            row_number += 1
            for column, (_key, label, _kind) in enumerate(table["columns"]):
                sheet.write(row_number, column, label, bold)
            row_number += 1
            for row in [*table["rows"], table["total"]]:
                if not row:
                    continue
                total = row is table["total"]
                for column, (key, _label, kind) in enumerate(table["columns"]):
                    value = row.get(key)
                    if value is None or value == "":
                        continue
                    if kind == "money":
                        sheet.write_number(
                            row_number,
                            column,
                            float(value),
                            amount_bold if total else amount,
                        )
                    elif kind == "int":
                        sheet.write_number(
                            row_number, column, value, bold if total else None
                        )
                    else:
                        sheet.write(row_number, column, value, bold if total else None)
                row_number += 1
            for note in table["notes"]:
                sheet.write(row_number, 0, note)
                row_number += 1
            row_number += 1
        book.close()
        return output.getvalue()

    def _l10n_do_file_name(self, extension):
        labels = dict(self._fields["report_type"]._description_selection(self.env))
        return f"{labels[self.report_type]}.{extension}".replace("/", "-")


def status_labels(env):
    """The statuses of R77 in the reader's language."""
    Line = env["l10n_do.payroll.report.ir3.line"]
    return Line._fields["status"]._description_selection(env)


class PayrollReportIr3Line(models.TransientModel):
    """R77, R78: a row of the IR-3 check, where the reader types the ISR of
    DGII's IR-4 sheet."""

    _name = "l10n_do.payroll.report.ir3.line"
    _description = "Row of the ISR check (IR-3)"
    _order = "employee_name, id"

    report_id = fields.Many2one(
        "l10n_do.payroll.report", required=True, ondelete="cascade"
    )
    employee_id = fields.Many2one("hr.employee", readonly=True)
    employee_name = fields.Char(
        related="employee_id.name", string="Employee name", store=True
    )
    month = fields.Date(readonly=True)
    document = fields.Char(string="Reference TSS document", readonly=True)
    payroll_income = fields.Float(
        string="Taxable income per payroll", digits=(16, 2), readonly=True
    )
    has_file = fields.Boolean(readonly=True)
    file_income = fields.Float(
        string="Taxable income per file", digits=(16, 2), readonly=True
    )
    isr_withheld = fields.Float(string="ISR withheld", digits=(16, 2), readonly=True)
    credit_ir18 = fields.Float(
        string="IR-18 credit applied", digits=(16, 2), readonly=True
    )
    ir4_amount = fields.Float(
        string="ISR per IR-4 (DGII)",
        digits=(16, 2),
        compute="_compute_ir4",
        inverse="_inverse_ir4",
    )
    ir4_difference = fields.Float(
        string="IR-4 difference", digits=(16, 2), compute="_compute_status"
    )
    status = fields.Selection(STATUSES, compute="_compute_status")
    note = fields.Char(compute="_compute_status")

    def _l10n_do_ir4_record(self):
        self.ensure_one()
        return (
            self.env["l10n_do.payroll.ir4"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.report_id.company_id.id),
                    ("month", "=", self.month),
                    ("employee_id", "=", self.employee_id.id),
                ],
                limit=1,
            )
        )

    @api.depends("employee_id", "month")
    def _compute_ir4(self):
        for line in self:
            record = line._l10n_do_ir4_record() if line.employee_id else False
            line.ir4_amount = record.amount if record else 0.0

    def _inverse_ir4(self):
        """R78: the amount typed is kept per company, month and employee."""
        for line in self:
            line.env["l10n_do.payroll.ir4"]._l10n_do_set(
                line.report_id.company_id, line.month, line.employee_id, line.ir4_amount
            )

    @api.depends(
        "payroll_income", "file_income", "has_file", "credit_ir18", "ir4_amount"
    )
    def _compute_status(self):
        Report = self.env["l10n_do.payroll.report"]
        for line in self:
            # Typed once it is kept, or while the reader types it.
            typed = bool(line.ir4_amount) or bool(
                line.employee_id and line._l10n_do_ir4_record()
            )
            row = {
                "file_income": line.file_income if line.has_file else None,
                "payroll_income": line.payroll_income,
                "credit_ir18": line.credit_ir18,
                "ir4_amount": line.ir4_amount if typed else None,
                "isr_withheld": line.isr_withheld,
            }
            line.status = Report._l10n_do_status(row)
            line.ir4_difference = (
                money(line.ir4_amount - line.isr_withheld) if typed else 0.0
            )
            line.note = Report._l10n_do_note(line.status)
