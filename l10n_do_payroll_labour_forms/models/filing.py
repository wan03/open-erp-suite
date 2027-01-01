# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section D of specs/l10n_do_payroll_filings.md: the Ministry of Labour's lists
DGT-3, DGT-4 and DGT-5 as filed documents (R82-R88)."""

import re
from datetime import date, timedelta

from odoo import Command, api, fields, models

from odoo.addons.l10n_do_payroll_tss.models import tss_format as fmt

from . import dgt_format as dfmt

ESTABLISHMENT = re.compile(r"^\d{4}$")
# R83, R84: the DGT-4 and DGT-5 are due within five days after the month.
DUE_DAYS = 5
# What a row keeps of what Calcular proposed: the columns, not the links.
NOT_PROPOSED = {
    "employee_id",
    "version_id",
    "job_id",
    "calendar_id",
    "work_location_id",
    "vacation_count",
}


class PayrollFiling(models.Model):
    _inherit = "l10n_do.payroll.filing"

    kind = fields.Selection(
        selection_add=[
            ("DGT3", "DGT-3: permanent staff list"),
            ("DGT4", "DGT-4: changes in the permanent staff list"),
            ("DGT5", "DGT-5: mobile or occasional staff"),
        ],
        ondelete={"DGT3": "cascade", "DGT4": "cascade", "DGT5": "cascade"},
    )
    dgt_line_ids = fields.One2many(
        "l10n_do.payroll.dgt.line", "filing_id", string="Rows", copy=False
    )
    dgt_reference_date = fields.Date(
        string="Reference date",
        compute="_compute_dgt_reference_date",
        store=True,
        readonly=False,
        help="The DGT-3 lists the permanent staff under contract on this date.",
    )
    l10n_do_due_date = fields.Date(string="Due date", compute="_compute_due_date")

    @api.depends("kind", "period_year")
    def _compute_dgt_reference_date(self):
        """R82: 1 January of the year by default."""
        for filing in self:
            if filing.kind == "DGT3" and filing.period_year:
                filing.dgt_reference_date = date(filing.period_year, 1, 1)
            else:
                filing.dgt_reference_date = False

    @api.depends("period_month", "period_year", "kind")
    def _compute_dates(self):
        """A DGT-3 is for a calendar year."""
        yearly = self.filtered(lambda f: f.kind == "DGT3")
        result = super(PayrollFiling, self - yearly)._compute_dates()
        for filing in yearly:
            if filing.period_year:
                filing.date_from = date(filing.period_year, 1, 1)
                filing.date_to = date(filing.period_year, 12, 31)
                filing.period_code = str(filing.period_year)
            else:
                filing.date_from = filing.date_to = filing.period_code = False
        return result

    @api.depends("kind", "date_to", "period_year")
    def _compute_due_date(self):
        """R82: the DGT-3 by 15 January; R83, R84: the DGT-4 and DGT-5 within
        five days after the month ends."""
        for filing in self:
            if filing.kind == "DGT3" and filing.period_year:
                filing.l10n_do_due_date = date(filing.period_year, 1, 15)
            elif filing.kind in ("DGT4", "DGT5") and filing.date_to:
                filing.l10n_do_due_date = filing.date_to + timedelta(days=DUE_DAYS)
            else:
                filing.l10n_do_due_date = False

    def _l10n_do_is_dgt(self):
        return self.kind in dfmt.DGT_KINDS

    # Calcular (R5) ------------------------------------------------------------------

    def action_compute(self):
        """The lists are made from the employees' versions, not from payslips."""
        lists = self.filtered(lambda f: f.kind in dfmt.DGT_KINDS)
        super(PayrollFiling, self - lists).action_compute()
        for filing in lists:
            filing._l10n_do_check_draft()
            filing.company_id._l10n_do_payroll_check_filing_company()
            values = filing.sudo()._l10n_do_dgt_rows()
            filing.check_access("write")
            for sequence, row in enumerate(values, start=1):
                row["sequence"] = sequence
            filing.sudo()._l10n_do_write(
                {
                    "dgt_line_ids": [Command.clear()]
                    + [Command.create(row) for row in values]
                }
            )
            filing._l10n_do_run_checks()
        return True

    def _l10n_do_dgt_rows(self):
        self.ensure_one()
        if self.kind == "DGT3":
            return self._l10n_do_dgt3_rows()
        if self.kind == "DGT4":
            return self._l10n_do_dgt4_rows()
        return self._l10n_do_dgt5_rows()

    def _l10n_do_dgt_versions(self):
        """The company's versions with a contract start."""
        return (
            self.env["hr.version"]
            .sudo()
            .with_context(active_test=False)
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("employee_id", "!=", False),
                    ("contract_date_start", "!=", False),
                ]
            )
        )

    @staticmethod
    def _l10n_do_dgt_class(version):
        return version.contract_type_id.l10n_do_dgt_class

    def _l10n_do_dgt_versions_on(self, day):
        """The version in force on ``day`` of each employee under contract."""
        versions = self._l10n_do_dgt_versions().filtered(
            lambda v: v.contract_date_start <= day
            and (not v.contract_date_end or v.contract_date_end >= day)
            and v.date_version <= day
        )
        latest = {}
        for version in versions.sorted(lambda v: (v.date_version, v.id)):
            latest[version.employee_id.id] = version
        return list(latest.values())

    def _l10n_do_dgt3_rows(self):
        """R82: one row per employee whose version in force on the reference
        date has a contract type of class ``fijo``."""
        day = self.dgt_reference_date or self.date_from
        rows = [
            dict(self._l10n_do_dgt_row_values(version), change_type="ingreso")
            for version in self._l10n_do_dgt_versions_on(day)
            if self._l10n_do_dgt_class(version) == "fijo"
        ]
        return sorted(
            rows, key=lambda row: (row["worker_name"] or "", row["id_number"])
        )

    def _l10n_do_dgt4_rows(self):
        """R83: the hires (a permanent employee's service start in the month),
        the exits (the end of employment in the month) and, for a new version
        in the month, one Modificación row per item it changes."""
        start, end = self.date_from, self.date_to
        versions = self._l10n_do_dgt_versions().filtered("date_start")
        rows = []
        for employee in versions.employee_id:
            own = versions.filtered(
                lambda v, employee=employee: v.employee_id == employee
            ).sorted(lambda v: (v.date_start, v.id))
            for version in own:
                if not start <= version.date_start <= end:
                    continue
                if self._l10n_do_dgt_class(version) != "fijo":
                    continue
                if version.l10n_do_service_start() == version.date_start:
                    rows.append(
                        self._l10n_do_dgt4_row(version, "ingreso", version.date_start)
                    )
                    continue
                previous = own.filtered(
                    lambda v, version=version: v.date_end
                    and v.date_end + timedelta(days=1) == version.date_start
                )[-1:]
                if previous:
                    rows += [
                        self._l10n_do_dgt4_row(
                            version, "modificacion", version.date_start, *change
                        )
                        for change in self._l10n_do_dgt_changes(previous, version)
                    ]
            last = own[-1:]
            exit_day = self._l10n_do_exit_day(
                employee, own, set(own.mapped("date_start"))
            )
            if (
                exit_day
                and start <= exit_day <= end
                and self._l10n_do_dgt_class(last) == "fijo"
            ):
                rows.append(self._l10n_do_dgt4_row(last, "salida", exit_day))
        return sorted(
            rows,
            key=lambda row: (
                row["date_move"],
                dfmt.CHANGE_ORDER.index(row["change_type"]),
                row["worker_name"] or "",
                dfmt.CHANGED_ITEM_ORDER.index(row.get("changed_item") or "salario"),
            ),
        )

    def _l10n_do_dgt4_row(self, version, change_type, day, item=False, old="", new=""):
        values = self._l10n_do_dgt_row_values(version)
        values.update(
            change_type=change_type,
            date_move=day,
            changed_item=item,
            old_value=old or False,
            new_value=new or False,
        )
        values["proposed_values"].update(
            change_type=change_type,
            date_move=fields.Date.to_string(day),
            changed_item=item,
            old_value=old or False,
            new_value=new or False,
        )
        return values

    @api.model
    def _l10n_do_dgt_changes(self, old, new):
        """R83: (item, old value, new value) of each item a new version
        changes: wage, job position, working schedule, work location."""
        changes = []
        if fmt.money(old.wage) != fmt.money(new.wage):
            changes.append(("salario", dfmt.salary(old.wage), dfmt.salary(new.wage)))
        if old.job_id != new.job_id:
            changes.append(
                ("ocupacion", self._l10n_do_job(old), self._l10n_do_job(new))
            )
        if old.resource_calendar_id != new.resource_calendar_id:
            changes.append(
                (
                    "turno",
                    self._l10n_do_shift(old.resource_calendar_id),
                    self._l10n_do_shift(new.resource_calendar_id),
                )
            )
        if old.work_location_id != new.work_location_id:
            changes.append(
                (
                    "traslado",
                    self._l10n_do_place(old.work_location_id),
                    self._l10n_do_place(new.work_location_id),
                )
            )
        return changes

    @staticmethod
    def _l10n_do_job(version):
        """The occupation code and the job position (a new version may keep
        the previous job title)."""
        job = version.job_id
        parts = (job.l10n_do_occupation_code, job.name or version.job_title)
        return " ".join(part for part in parts if part)

    @staticmethod
    def _l10n_do_shift(calendar):
        return calendar.l10n_do_shift_id or calendar.name or ""

    @staticmethod
    def _l10n_do_place(location):
        """E.2: for a transfer, the establishment ID."""
        return location.l10n_do_establishment_id or location.name or ""

    def _l10n_do_dgt5_rows(self):
        """R84: one row per employee with a version of class
        ``movil_ocasional`` overlapping the month, with the days of the month
        the worker was employed."""
        start, end = self.date_from, self.date_to
        versions = self._l10n_do_dgt_versions().filtered(
            lambda v: self._l10n_do_dgt_class(v) == "movil_ocasional"
            and v.contract_date_start <= end
            and (not v.contract_date_end or v.contract_date_end >= start)
            and v.date_version <= end
        )
        rows = []
        for employee in versions.employee_id:
            own = versions.filtered(
                lambda v, employee=employee: v.employee_id == employee
            ).sorted(lambda v: (v.date_version, v.id))
            first = max(min(own.mapped("contract_date_start")), start)
            ends = own.mapped("contract_date_end")
            last = end if not all(ends) else min(max(ends), end)
            values = self._l10n_do_dgt_row_values(own[-1])
            values.update(date_from=first, date_to=last)
            values["proposed_values"].update(
                date_from=fields.Date.to_string(first),
                date_to=fields.Date.to_string(last),
            )
            rows.append(values)
        return sorted(
            rows, key=lambda row: (row["worker_name"] or "", row["id_number"])
        )

    def _l10n_do_dgt_person_values(self, employee):
        """R85: the values of a row added by hand: the employee's version in
        force on the list's date."""
        self.ensure_one()
        employee = employee.sudo()
        day = self.dgt_reference_date or self.date_to or self.date_from
        version = employee._get_version(day) if day else employee.version_id
        values = self._l10n_do_dgt_row_values(version)
        values.pop("proposed_values", None)
        if self.kind == "DGT3":
            values["change_type"] = "ingreso"
        return values

    def _l10n_do_dgt_row_values(self, version):
        """The columns of Appendix E.1 for a version (R87 for the document)."""
        version = version.sudo()
        employee = version.employee_id
        env = self.env
        id_type, number = self._l10n_do_version_identity(version)
        certificate = employee.certificate
        education = (
            dict(employee._fields["certificate"]._description_selection(env)).get(
                certificate, ""
            )
            if certificate
            else ""
        )
        job = version.job_id
        calendar = version.resource_calendar_id
        location = version.work_location_id
        leaves = self._l10n_do_dgt_vacations(employee)
        values = {
            "employee_id": employee.id,
            "version_id": version.id,
            "job_id": job.id,
            "calendar_id": calendar.id,
            "work_location_id": location.id,
            "id_type": id_type,
            "id_number": number,
            "worker_name": employee.name,
            "nationality": version.country_id.with_env(env).name or False,
            "sex": {"male": "M", "female": "F"}.get(version.sex, False),
            "education": education or False,
            "disability": employee.l10n_do_disability or False,
            "wage": float(fmt.money(version.wage)),
            "service_start": version.l10n_do_service_start(),
            "occupation_code": job.l10n_do_occupation_code or False,
            "occupation_name": version.job_title or job.name or False,
            "vacation_from": leaves[:1].request_date_from,
            "vacation_to": leaves[:1].request_date_to,
            "vacation_count": len(leaves),
            "shift_code": calendar.l10n_do_shift_id or False,
            "establishment_code": location.l10n_do_establishment_id or False,
        }
        values["proposed_values"] = {
            key: fields.Date.to_string(value) if isinstance(value, date) else value
            for key, value in values.items()
            if key not in NOT_PROPOSED
        }
        return values

    def _l10n_do_dgt_vacations(self, employee):
        """E.1: the validated time off of the company's vacation leave types
        starting in the year of the list."""
        types = self.company_id.sudo().l10n_do_dgt_vacation_leave_type_ids
        if not types:
            return self.env["hr.leave"]
        year = (self.date_from or fields.Date.today()).year
        return (
            self.env["hr.leave"]
            .sudo()
            .search(
                [
                    ("employee_id", "=", employee.id),
                    ("state", "=", "validate"),
                    ("holiday_status_id", "in", types.ids),
                    ("request_date_from", ">=", date(year, 1, 1)),
                    ("request_date_from", "<=", date(year, 12, 31)),
                ],
                order="request_date_from, id",
            )
        )

    # Comprobar (R86) ----------------------------------------------------------------

    def _l10n_do_checks(self):
        checks, answers, collector = super()._l10n_do_checks()
        if self.kind in dfmt.DGT_KINDS:
            self._l10n_do_dgt_checks(checks)
        return checks, answers, collector

    def _l10n_do_dgt_checks(self, checks):
        """L-E1, L-E2 and L-W1 to L-W5 on the rows not left out."""
        env = self.env
        schedules, places = set(), set()
        columns = {key for key, _header in dfmt.columns(env, self.kind)}
        for row in self.dgt_line_ids.filtered(lambda line: not line.excluded):
            employee = row.employee_id
            name = row.worker_name or employee.name
            if not (row.id_type and row.id_number):
                checks.add(
                    "error",
                    "L-E1",
                    env._(
                        "%(employee)s has no cédula, NSS or passport.", employee=name
                    ),
                    employee,
                )
            if fmt.money(row.wage) <= 0:
                checks.add(
                    "error",
                    "L-E2",
                    env._(
                        "The salary of %(employee)s must be greater than zero.",
                        employee=name,
                    ),
                    employee,
                )
            if row.job_id and not row.occupation_code:
                checks.add(
                    "warning",
                    "L-W1",
                    env._(
                        "The job position %(job)s of %(employee)s has no Ministry of "
                        "Labour occupation code.",
                        job=row.occupation_name or row.job_id.name,
                        employee=name,
                    ),
                    employee,
                )
            calendar = row.calendar_id
            if (
                "shift_code" in columns
                and calendar
                and not row.shift_code
                and calendar not in schedules
            ):
                schedules.add(calendar)
                checks.add(
                    "warning",
                    "L-W2",
                    env._(
                        "The schedule %(schedule)s has no shift ID of the Ministry's "
                        "portal.",
                        schedule=calendar.name,
                    ),
                )
            place = row.work_location_id
            if (
                place
                and not ESTABLISHMENT.match(row.establishment_code or "")
                and place not in places
            ):
                places.add(place)
                checks.add(
                    "warning",
                    "L-W3",
                    env._(
                        "The establishment ID of %(location)s must have 4 digits.",
                        location=place.name,
                    ),
                )
            if dfmt.has_cents(row.wage):
                checks.add(
                    "warning",
                    "L-W4",
                    env._(
                        "The salary of %(employee)s has cents; the portal asks for "
                        "the salary without points or commas.",
                        employee=name,
                    ),
                    employee,
                )
            if "vacation_from" in columns and row.vacation_count > 1:
                checks.add(
                    "warning",
                    "L-W5",
                    env._(
                        "%(employee)s has more than one vacation period in the year; "
                        "only the first is listed.",
                        employee=name,
                    ),
                    employee,
                )

    # Generar archivo (R85) -----------------------------------------------------

    def _l10n_do_outputs(self, answers):
        """R85: the XLSX and the PDF of the list, named
        ``<kind>_<RNC>_<period>``."""
        if self.kind not in dfmt.DGT_KINDS:
            return super()._l10n_do_outputs(answers)
        title, heading, headers, rows = self._l10n_do_dgt_document()
        base = f"{self.kind}_{self._l10n_do_company_rnc()}_{self.period_code}"
        return [
            (
                f"{base}.xlsx",
                dfmt.xlsx_bytes(title, heading, headers, rows),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            (
                f"{base}.pdf",
                dfmt.pdf_bytes(title, heading, headers, rows),
                "application/pdf",
            ),
        ]

    def _l10n_do_dgt_document(self):
        """The title, the heading lines, the headers and the rows' texts."""
        self.ensure_one()
        env = self.env
        kinds = dict(self._fields["kind"]._description_selection(env))
        title = kinds[self.kind]
        heading = [
            title,
            env._(
                "%(company)s, RNC %(rnc)s",
                company=self.company_id.name,
                rnc=self._l10n_do_company_rnc(),
            ),
        ]
        if self.kind == "DGT3":
            heading.append(
                env._(
                    "Year %(year)s; staff on %(date)s",
                    year=self.period_year,
                    date=dfmt.day(self.dgt_reference_date),
                )
            )
        else:
            heading.append(
                env._("Month %(period)s", period=self.date_from.strftime("%m/%Y"))
            )
        heading.append(
            env._("Due date: %(date)s", date=dfmt.day(self.l10n_do_due_date))
        )
        headers = [header for _key, header in dfmt.columns(env, self.kind)]
        rows = [
            [text for _header, text in line._l10n_do_columns()]
            for line in self.dgt_line_ids.filtered(lambda line: not line.excluded)
        ]
        return title, heading, headers, rows
