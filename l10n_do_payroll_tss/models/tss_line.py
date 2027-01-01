# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""A line of a TSS file: one employee's values for the period (R22-R24), what
the file writes for them (R30-R32, the decisions DT1-DT5), the checks of R47
on the line, and its record (Appendix A)."""

from odoo import api, fields, models

from . import tss_format as fmt
from .filing import internal, is_internal

AMOUNTS = (
    "salary_ss",
    "salary_isr",
    "other_pay",
    "other_employers_pay",
    "balance",
    "salary_infotep",
)
# R43, R47 T-E12: the ISR fields, the amounts of an RT (Appendix A.3).
RT_AMOUNTS = ("salary_isr", "other_pay", "other_employers_pay", "balance")


class TssLine(models.Model):
    _name = "l10n_do.payroll.tss.line"
    _inherit = ["l10n_do.payroll.filing.part"]
    _description = "Line of a TSS file"
    _order = "filing_id, sequence, id"

    filing_id = fields.Many2one(
        "l10n_do.payroll.filing", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="filing_id.company_id", store=True)
    sequence = fields.Integer(default=10)
    employee_id = fields.Many2one("hr.employee", ondelete="restrict", index=True)
    version_id = fields.Many2one("hr.version", ondelete="set null")
    payslip_ids = fields.Many2many(
        "hr.payslip",
        "l10n_do_payroll_tss_line_payslip_rel",
        "line_id",
        "payslip_id",
        string="Payslips used",
    )
    payroll_key = fields.Char(string="Payroll key")
    id_type = fields.Selection(
        [("C", "C: cédula"), ("N", "N: NSS"), ("P", "P: passport")],
        string="Document type",
    )
    id_number = fields.Char(string="Document number")
    first_names = fields.Char(string="Names (TSS)")
    last_name1 = fields.Char(string="First surname (TSS)")
    last_name2 = fields.Char(string="Second surname (TSS)")
    sex = fields.Selection([("M", "M"), ("F", "F")])
    birthday = fields.Date(string="Date of birth")
    contributes = fields.Boolean(string="Contributes to Social Security", default=True)
    income_type = fields.Char(default=fmt.DEFAULT_INCOME_TYPE)
    agent_rnc = fields.Char(string="RNC of the withholding agent")
    salary_ss = fields.Float(string="Social Security salary", digits=(16, 2))
    salary_isr = fields.Float(string="ISR salary", digits=(16, 2))
    other_pay = fields.Float(string="Other remuneration", digits=(16, 2))
    other_employers_pay = fields.Float(string="Other employers' pay", digits=(16, 2))
    salary_infotep = fields.Float(string="INFOTEP salary", digits=(16, 2))
    balance_applied = fields.Float(string="Balance in favour applied", digits=(16, 2))
    balance_available = fields.Float(
        string="Balance in favour available", digits=(16, 2)
    )
    no_version = fields.Boolean(
        string="No contract in force",
        help="Paid in the period without a contract in force in it (decision DT5).",
    )
    credit_ir18 = fields.Float(string="Education credit applied", digits=(16, 2))
    exempt_income = fields.Json(string="Exempt income by code")
    exempt_summary = fields.Char(
        string="Exempt income", compute="_compute_exempt_summary"
    )
    # Changes (NV): R35-R39.
    change_type = fields.Selection(fmt.CHANGE_TYPES, string="Type of change")
    date_start = fields.Date(string="Start date")
    date_end = fields.Date(string="End date")
    leave_id = fields.Many2one("hr.leave", string="Time off", ondelete="set null")
    projected = fields.Boolean(
        string="Projected amounts",
        readonly=True,
        help="No payslip of the period was confirmed yet: the amounts come from "
        "the wage in force on the date of the change.",
    )
    excluded = fields.Boolean(
        help="Left out of the file by hand; the line stays in the document."
    )
    proposed_values = fields.Json(
        string="Original proposal",
        readonly=True,
        help="What Compute proposed, before any change made by hand.",
    )
    proposal_summary = fields.Char(
        string="Proposed", compute="_compute_proposal_summary"
    )
    changed_by_id = fields.Many2one(
        "res.users", string="Changed by hand by", readonly=True
    )
    changed_at = fields.Datetime(string="Changed by hand on", readonly=True)

    @api.depends("exempt_income")
    def _compute_exempt_summary(self):
        for line in self:
            line.exempt_summary = ", ".join(
                f"{code}: {fmt.money(amount):,.2f}"
                for code, amount in sorted((line.exempt_income or {}).items())
            )

    @api.depends("proposed_values", "changed_by_id")
    def _compute_proposal_summary(self):
        """R39: what Compute proposed for each value changed by hand."""
        for line in self:
            proposal = line.proposed_values or {}
            parts = []
            for field, value in proposal.items():
                if field in ("date_start", "date_end"):
                    value = fields.Date.to_date(value)
                    changed = value != (line[field] or None)
                    shown = fmt.human_date(value) if value else ""
                elif field == "change_type":
                    changed, shown = value != line[field], value or ""
                else:
                    changed = fmt.money(value) != fmt.money(line[field])
                    shown = f"{fmt.money(value):,.2f}"
                if changed:
                    parts.append(f"{line._l10n_do_label(field)}: {shown}")
            line.proposal_summary = "; ".join(parts) or False

    # Changes made by hand (R39) ---------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        """R39: a line a payroll officer adds to a draft NV takes the
        employee's identity and values for the period, unless typed; it is
        marked as made by hand."""
        if is_internal(self.env):
            return super().create(vals_list)
        self._l10n_do_check_own_fields(vals_list)
        Filing = self.env["l10n_do.payroll.filing"]
        links = []
        for vals in vals_list:
            filing = Filing.browse(vals.get("filing_id")).sudo()
            employee = self.env["hr.employee"].sudo().browse(vals.get("employee_id"))
            if filing.kind != "NV" or not employee:
                links.append(False)
                continue
            filled = filing._l10n_do_nv_line_values(
                employee,
                vals.get("change_type") or "AD",
                fields.Date.to_date(vals.get("date_start")) or filing.date_from,
                fields.Date.to_date(vals.get("date_end")),
            )
            links.append(filled.pop("payslip_ids"))
            del filled["proposed_values"]
            # What the user typed wins; an empty value (a new row of the
            # form sends every field) keeps what the period gives.
            for field, value in vals.items():
                if value or field not in filled:
                    filled[field] = value
            filled.update(
                changed_by_id=self.env.user.id, changed_at=fields.Datetime.now()
            )
            vals.clear()
            vals.update(filled)
        lines = super().create(vals_list)
        with internal(self.env):
            for line, link in zip(lines, links, strict=True):
                if link:
                    line.sudo().write({"payslip_ids": link})
        return lines

    def write(self, vals):
        """R39: changing a line of an NV by hand records who and when; the
        original proposal stays on the line."""
        if is_internal(self.env):
            return super().write(vals)
        self._l10n_do_check_own_fields([vals])
        result = super().write(vals)
        if set(vals) & set(fmt.NV_EDITABLE):
            nv = self.filtered(lambda line: line.filing_id.kind == "NV")
            with internal(self.env):
                nv.write(
                    {
                        "changed_by_id": self.env.user.id,
                        "changed_at": fields.Datetime.now(),
                    }
                )
        return result

    def _l10n_do_check_own_fields(self, vals_list):
        """What Compute and the module set is never typed (R39)."""
        own = {"proposed_values", "projected", "changed_by_id", "changed_at"}
        if any(set(vals) & own for vals in vals_list):
            raise self.env["l10n_do.payroll.filing"]._buttons_error()

    @api.depends("employee_id", "id_number")
    def _compute_display_name(self):
        for line in self:
            line.display_name = line._l10n_do_name()

    def _l10n_do_name(self):
        self.ensure_one()
        return self.employee_id.sudo().name or self.id_number or ""

    def _l10n_do_label(self, field):
        return self._fields[field].get_description(self.env)["string"]

    # What the file writes (R30-R32, R44) ------------------------------------------

    def _l10n_do_written(self, answers):
        """The amounts as the file writes them, with the decisions' options
        (an unanswered decision leaves the amount as stored)."""
        self.ensure_one()
        kind = self.filing_id.kind
        include = not self.excluded
        salary_ss = fmt.money(self.salary_ss)
        if self.no_version:
            # R25, DT5: a payee with no contract in force in the period.
            dt5 = answers.get("DT5")
            include = include and dt5 != "excluir"
            if dt5 == "incluir":
                salary_ss = fmt.ZERO
        if not self.contributes and answers.get("DT4") == "ss_cero":
            salary_ss = fmt.ZERO
        salary_isr = fmt.money(self.salary_isr)
        if (
            kind in ("AM", "AR", "NV")
            and salary_isr > fmt.ZERO
            and salary_isr == salary_ss
            and answers.get("DT2") == "ceros"
        ):
            salary_isr = fmt.ZERO
        infotep = fmt.money(self.salary_infotep)
        if infotep == salary_ss:
            infotep = fmt.ZERO
        return {
            "include": include,
            "salary_ss": salary_ss,
            "salary_isr": salary_isr,
            "other_pay": fmt.money(self.other_pay),
            "other_employers_pay": fmt.money(self.other_employers_pay),
            "balance": self._l10n_do_balance(answers),
            "salary_infotep": infotep,
            "exempt": {
                code: fmt.money(amount)
                for code, amount in sorted((self.exempt_income or {}).items())
            },
        }

    def _l10n_do_balance(self, answers):
        """R32, DT3: the balance in favour the payroll applied in the period,
        or the one available at its start. R37: an NV writes it only on
        hires, data changes and exits."""
        if not self._l10n_do_writes_balance():
            return fmt.ZERO
        if answers.get("DT3") == "disponible":
            return fmt.money(self.balance_available)
        return fmt.money(self.balance_applied)

    def _l10n_do_needs_dt2(self, answers):
        """DT2 is needed when Salario ISR is above zero and equals Salario_SS."""
        self.ensure_one()
        written = self._l10n_do_written(dict(answers, DT2=None))
        return (
            written["include"]
            and written["salary_isr"] > fmt.ZERO
            and written["salary_isr"] == written["salary_ss"]
        )

    def _l10n_do_needs_dt3(self):
        """DT3 is needed when the employee has an IR-13 balance available in
        the period or used one in it."""
        self.ensure_one()
        return self._l10n_do_writes_balance() and (
            fmt.money(self.balance_applied) > fmt.ZERO
            or fmt.money(self.balance_available) > fmt.ZERO
        )

    def _l10n_do_writes_balance(self):
        """R37: the line writes a balance in favour."""
        return self.filing_id.kind != "NV" or self.change_type in fmt.BALANCE_CHANGES

    # Checks (R47) -----------------------------------------------------------------

    def _l10n_do_checks(self, checks, answers):
        """The checks of R47 on this line."""
        self.ensure_one()
        name = self._l10n_do_name()
        employee = self.employee_id
        if self.changed_by_id:
            checks.add(
                "info",
                "T-I1",
                self.env._(
                    "Line changed by hand by %(user)s on %(date)s.",
                    user=self.changed_by_id.name,
                    date=fmt.human_date(
                        fields.Datetime.context_timestamp(self, self.changed_at)
                    ),
                ),
                employee,
            )
        written = self._l10n_do_written(answers)
        if not written["include"]:
            return
        self._l10n_do_check_identity(checks, name, employee)
        self._l10n_do_check_names(checks, name, employee)
        self._l10n_do_check_amounts(checks, name, employee, written)
        if self.agent_rnc and len(fmt.digits(self.agent_rnc)) not in (9, 11):
            checks.add(
                "error",
                "T-E14",
                self.env._(
                    "The RNC of the withholding agent of %(employee)s must have 9 "
                    "or 11 digits.",
                    employee=name,
                ),
                employee,
            )
        for code, value in written["exempt"].items():
            if code not in fmt.EXEMPT_CODES and value:
                checks.add(
                    "error",
                    "T-E15",
                    self.env._(
                        "%(employee)s has exempt income with the code %(code)s, "
                        "which the file does not accept.",
                        employee=name,
                        code=code,
                    ),
                    employee,
                )
        self._l10n_do_check_encoding(checks, name, employee)
        income_list = answers.get("DT1")
        if income_list and self.income_type not in fmt.INCOME_LISTS[income_list]:
            checks.add(
                "error",
                "T-E19",
                self.env._(
                    "The income type %(code)s of %(employee)s is not in the list "
                    "the company chose (%(list)s).",
                    code=self.income_type or "",
                    employee=name,
                    list=", ".join(fmt.INCOME_LISTS[income_list]),
                ),
                employee,
            )
        if self.filing_id.kind == "NV":
            self._l10n_do_nv_checks(checks, name, employee)
        if self.filing_id.kind != "RT" and self._l10n_do_key() is None:
            checks.add(
                "error",
                "T-E21",
                self.env._(
                    "The TSS payroll key «%(key)s» is not valid: it must be a number "
                    "from 1 to 999.",
                    key=self.payroll_key or "",
                ),
                employee,
            )

    def _l10n_do_nv_checks(self, checks, name, employee):
        """T-E18, T-W3, T-W4 and T-I1 of an NV line (R36, R38, R39)."""
        problems = []
        leave = self.change_type in fmt.LEAVES
        if not self.change_type:
            problems.append(self.env._("the change type is missing"))
        if not self.date_start:
            problems.append(self.env._("the start date is missing"))
        if leave and not self.date_end:
            problems.append(self.env._("the end date is missing"))
        if self.change_type and not leave and self.date_end:
            problems.append(
                self.env._(
                    "a change of type %(type)s has no end date",
                    type=self.change_type,
                )
            )
        if self.date_start and self.date_end and self.date_end < self.date_start:
            problems.append(self.env._("the end date is before the start date"))
        for problem in problems:
            checks.add(
                "error",
                "T-E18",
                self.env._(
                    "Change %(type)s of %(employee)s: %(problem)s.",
                    type=self.change_type or "",
                    employee=name,
                    problem=problem,
                ),
                employee,
            )
        if self.projected:
            checks.add(
                "warning",
                "T-W3",
                self.env._(
                    "Projected amounts for %(employee)s: there is no confirmed "
                    "payslip of this period yet.",
                    employee=name,
                ),
                employee,
            )
        today = self.filing_id._l10n_do_today()
        for day in (self.date_start, self.date_end if leave else False):
            if day and day > today:
                checks.add(
                    "warning",
                    "T-W4",
                    self.env._(
                        "The date %(date)s of %(employee)s is after today; the "
                        "TSS template does not accept future dates.",
                        date=fmt.human_date(day),
                        employee=name,
                    ),
                    employee,
                )

    def _l10n_do_check_identity(self, checks, name, employee):
        """T-E4 to T-E8."""
        number = self.id_number or ""
        if not self.id_type or not number:
            checks.add(
                "error",
                "T-E4",
                self.env._(
                    "%(employee)s has no cédula, NSS or passport.", employee=name
                ),
                employee,
            )
            return
        if self.id_type == "C" and not (len(number) == 11 and number.isdigit()):
            checks.add(
                "error",
                "T-E5",
                self.env._(
                    "The cédula %(number)s of %(employee)s must have 11 digits.",
                    number=number,
                    employee=name,
                ),
                employee,
            )
        elif self.id_type == "N" and not fmt.nss_is_valid(number):
            checks.add(
                "error",
                "T-E6",
                self.env._(
                    "The NSS %(number)s of %(employee)s is not valid: it must have 9 "
                    "digits and a correct check digit.",
                    number=number,
                    employee=name,
                ),
                employee,
            )
        elif self.id_type == "P":
            if len(number) > 25 or not (number.isascii() and number.isalnum()):
                checks.add(
                    "error",
                    "T-E7",
                    self.env._(
                        "The passport %(number)s of %(employee)s can only have "
                        "letters and digits, up to 25.",
                        number=number,
                        employee=name,
                    ),
                    employee,
                )
            missing = [
                label
                for label, value in (
                    (self._l10n_do_label("first_names"), self.first_names),
                    (self._l10n_do_label("last_name1"), self.last_name1),
                    (self.env._("sex"), self.sex),
                    (self.env._("date of birth"), self.birthday),
                )
                if not value
            ]
            if missing:
                checks.add(
                    "error",
                    "T-E8",
                    self.env._(
                        "%(employee)s is registered with a passport and lacks: "
                        "%(fields)s.",
                        employee=name,
                        fields=", ".join(missing),
                    ),
                    employee,
                )

    def _l10n_do_check_names(self, checks, name, employee):
        """T-E9: names of Appendix C.4's characters, within their fields."""
        if self.id_type != "P":
            return
        for field, length in fmt.NAME_LENGTHS.items():
            value = self[field] or ""
            details = []
            bad = fmt.bad_characters(value, fmt.NAME_CHARS)
            if bad:
                details.append(
                    self.env._(
                        "characters not accepted: %(chars)s",
                        chars=", ".join(f"«{char}»" for char in bad),
                    )
                )
            if len(value) > length:
                details.append(
                    self.env._("longer than %(length)s characters", length=str(length))
                )
            if details:
                checks.add(
                    "error",
                    "T-E9",
                    self.env._(
                        "The field %(field)s of %(employee)s is not valid for the "
                        "TSS: %(detail)s.",
                        field=self._l10n_do_label(field),
                        employee=name,
                        detail="; ".join(details),
                    ),
                    employee,
                )

    def _l10n_do_amount_labels(self):
        return {
            "salary_ss": self._l10n_do_label("salary_ss"),
            "salary_isr": self._l10n_do_label("salary_isr"),
            "other_pay": self._l10n_do_label("other_pay"),
            "other_employers_pay": self._l10n_do_label("other_employers_pay"),
            "balance": self.env._("Balance in favour of the period"),
            "salary_infotep": self._l10n_do_label("salary_infotep"),
        }

    def _l10n_do_file_amounts(self, written):
        """(field label, amount) of each amount the file writes for the line."""
        labels = self._l10n_do_amount_labels()
        amounts = [(labels[field], written[field]) for field in self._l10n_do_fields()]
        amounts += [
            (self.env._("Exempt income %(code)s", code=code), value)
            for code, value in written["exempt"].items()
        ]
        return amounts

    def _l10n_do_fields(self):
        """The amount fields the file of this kind writes."""
        return RT_AMOUNTS if self.filing_id.kind == "RT" else AMOUNTS

    def _l10n_do_check_amounts(self, checks, name, employee, written):
        """T-E11 to T-E13."""
        amounts = self._l10n_do_file_amounts(written)
        for label, value in amounts:
            if value < fmt.ZERO:
                checks.add(
                    "error",
                    "T-E11",
                    self.env._(
                        "The amount «%(field)s» of %(employee)s is negative: "
                        "%(amount)s.",
                        field=label,
                        employee=name,
                        amount=f"{value:,.2f}",
                    ),
                    employee,
                )
            if value > fmt.MAX_AMOUNT:
                checks.add(
                    "error",
                    "T-E13",
                    self.env._(
                        "The amount «%(field)s» of %(employee)s does not fit in the "
                        "file: %(amount)s.",
                        field=label,
                        employee=name,
                        amount=f"{value:,.2f}",
                    ),
                    employee,
                )
        if not any(value for _label, value in amounts):
            checks.add(
                "error",
                "T-E12",
                self.env._(
                    "The line of %(employee)s has no amount above zero.",
                    employee=name,
                ),
                employee,
            )

    def _l10n_do_check_encoding(self, checks, name, employee):
        """T-E17: every character can be written in the company's encoding."""
        encoding = self.filing_id.company_id.l10n_do_tss_encoding
        texts = [(self._l10n_do_label("id_number"), self.id_number)]
        if self.id_type == "P":
            texts += [
                (self._l10n_do_label(field), self[field]) for field in fmt.NAME_LENGTHS
            ]
        for label, value in texts:
            for char in value or "":
                if fmt.encodable(char, encoding) is None:
                    checks.add(
                        "error",
                        "T-E17",
                        self.env._(
                            "The character «%(char)s» of %(field)s of %(employee)s "
                            "cannot be written with the encoding %(encoding)s.",
                            char=char,
                            field=label,
                            employee=name,
                            encoding=encoding,
                        ),
                        employee,
                    )
                    break

    # The record (Appendix A) ------------------------------------------------------

    def _l10n_do_key(self):
        """The TSS payroll key as a number from 1 to 999, or None."""
        key = (self.payroll_key or "").strip()
        if not key.isdigit() or not 1 <= int(key) <= 999:
            return None
        return int(key)

    def _l10n_do_person(self):
        """Document type and number, then names, sex and date of birth, which
        only passport lines write (R24)."""
        passport = self.id_type == "P"
        return (
            (self.id_type or " ")
            + fmt.left(self.id_number, 25)
            + fmt.left(self.first_names if passport else "", 50)
            + fmt.left(self.last_name1 if passport else "", 40)
            + fmt.left(self.last_name2 if passport else "", 40)
            + fmt.right(self.sex if passport else "", 1)
            + fmt.day(self.birthday if passport else False)
        )

    @staticmethod
    def _l10n_do_blocks(written):
        """R20.3: exempt income blocks, codes with an amount, in code order."""
        return "".join(
            code + fmt.amount(value)
            for code, value in sorted(written["exempt"].items())
            if value > fmt.ZERO
        )

    def _l10n_do_record(self, answers):
        """The detail record of the line (Appendix A.1, or A.3 for an RT)."""
        self.ensure_one()
        written = self._l10n_do_written(answers)
        if self.filing_id.kind == "RT":
            return self._l10n_do_rt_record(written)
        key = self._l10n_do_key()
        change = ""
        if self.filing_id.kind == "NV":
            # Appendix A.2: change type, start date and, for a time off, its
            # end date, between the payroll key and the person.
            change = (
                fmt.left(self.change_type, 2)
                + fmt.day(self.date_start)
                + fmt.day(self.date_end if self.change_type in fmt.LEAVES else False)
            )
        return (
            "D"
            + (f"{key:03d}" if key is not None else fmt.left(self.payroll_key, 3))
            + change
            + self._l10n_do_person()
            + fmt.amount(written["salary_ss"])
            + fmt.amount(0)
            + fmt.amount(written["salary_isr"])
            + fmt.amount(written["other_pay"])
            + fmt.right(fmt.digits(self.agent_rnc), 11)
            + fmt.amount(written["other_employers_pay"])
            + fmt.amount(0)
            + fmt.amount(written["balance"])
            + fmt.amount(written["salary_infotep"])
            + fmt.left(self.income_type or fmt.DEFAULT_INCOME_TYPE, 4)
            + self._l10n_do_blocks(written)
        )

    def _l10n_do_rt_record(self, written):
        """The detail record of an RT (Appendix A.3): worker type P for a
        pensioner before Ley 87-01 (income type 0006), N otherwise (R43);
        Salario ISR always with its amount (R44)."""
        return (
            "D"
            + ("P" if self.income_type == fmt.PENSIONER else "N")
            + self._l10n_do_person()
            + fmt.amount(written["salary_isr"])
            + fmt.amount(written["other_pay"])
            + fmt.right(fmt.digits(self.agent_rnc), 11)
            + fmt.amount(written["other_employers_pay"])
            + fmt.amount(0)
            + fmt.amount(written["balance"])
            + self._l10n_do_blocks(written)
        )
