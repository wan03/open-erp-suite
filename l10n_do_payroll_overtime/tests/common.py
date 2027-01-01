# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/l10n_do_payroll_statutory_pay.md, "Acceptance tests", for
the hours sheets: H3's company "Prueba Nómina SRL" and its users, with Eva and
Nico. Every name, cédula and NSS here is made up."""

from datetime import datetime, timedelta

from pytz import timezone, utc

from odoo import Command
from odoo.exceptions import UserError

from odoo.addons.l10n_do_payroll.tests.common import TZ, D, DoPayrollCase, DoPayrollData

MODULES = ["l10n_do_payroll", "l10n_do_payroll_overtime"]


def utc_of(day, clock):
    """A local day and "HH:MM" of the company's zone as a naive UTC datetime;
    "24:00" is the next midnight."""
    hour, minute = (int(part) for part in clock.split(":"))
    moment = datetime.combine(day, datetime.min.time()) + timedelta(
        hours=hour, minutes=minute
    )
    return timezone(TZ).localize(moment).astimezone(utc).replace(tzinfo=None)


# A week of the 44-hour schedule: Monday to Friday 08:00-12:00 and 13:00-17:00,
# Saturday 08:00-12:00 (offset of the day from Monday, start, end).
REGULAR_WEEK = [
    (day, start, end)
    for day in range(5)
    for start, end in (("08:00", "12:00"), ("13:00", "17:00"))
] + [(5, "08:00", "12:00")]


class DoOvertimeData(DoPayrollData):
    @classmethod
    def _setup_overtime(cls):
        """H3's company, users and people, with Eva, Nico, the 2026 holidays
        and the answers of the fixtures."""
        cls._users()
        cls._setup_people()
        cls.company.partner_id.tz = TZ
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            MODULES, ["es_DO"], overwrite=True
        )
        # The schedule carries the 2026 public holidays (H3 R5).
        cls.env["l10n_do.payroll.holiday.load"].create(
            {"year": 2026, "calendar_ids": [Command.set(cls.calendar.ids)]}
        ).action_load()
        cls.eva = cls._employee(
            "Eva Turnos Rosario", 47660.0, "99900000078", "199000102", cls.ventas
        )
        cls.nico = cls._employee(
            "Nico Nocturno Peña", 47660.0, "99900000086", "199000110", cls.ventas
        )
        # Fixtures: the answers every test may need, from 2025-01-01.
        for code, option in (
            ("D1", "horas"),
            ("D2", "ninguno"),
            ("D6", "anualizar_todo"),
            ("D7", "si"),
        ):
            cls._answer(code, option, D(2025, 1, 1))
        cls.Sheet = cls.env["l10n_do.payroll.hours.sheet"]
        cls.es = cls.env(context=dict(cls.env.context, lang="es_DO"))

    @classmethod
    def _answer(cls, code, option, start):
        """Record the company's answer to a decision (H3 R20)."""
        decision = cls.env["l10n_do.payroll.decision"].search([("code", "=", code)])
        return cls.env["l10n_do.payroll.decision.answer"].create(
            {
                "decision_id": decision.id,
                "option_id": decision.option_ids.filtered(
                    lambda o: o.code == option
                ).id,
                "date_from": start,
                "adviser_name": "Contadora de prueba",
                "company_id": cls.company.id,
            }
        )

    def use(self, code, option):
        """Answer ``code`` with ``option``, replacing the answer in force: each
        new answer starts a day after the previous one, all before 2026."""
        answers = self.__dict__.setdefault("_answers", {})
        count = answers[code] = answers.get(code, -1) + 1
        return self._answer(code, option, D(2025, 1, 2) + timedelta(days=count))

    # Sheets ----------------------------------------------------------------------

    def lines(self, monday, intervals):
        """Line values for (offset of the day from Monday, "HH:MM", "HH:MM");
        an end earlier than the start is on the next day."""
        values = []
        for offset, start, end in intervals:
            day = monday + timedelta(days=offset)
            begin = utc_of(day, start)
            finish = utc_of(day, end)
            if finish <= begin:
                finish = utc_of(day + timedelta(days=1), end)
            values.append({"start": begin, "end": finish})
        return values

    def sheet(self, employee, monday, intervals, approve=True, choices=None):
        """A typed sheet, approved unless ``approve`` is False. ``choices``
        maps the offset of a day to the worker's choice for its rest work."""
        sheet = self.Sheet.create(
            {
                "employee_id": employee.id,
                "company_id": self.company.id,
                "week_start": monday,
                "line_ids": [
                    Command.create(values) for values in self.lines(monday, intervals)
                ],
            }
        )
        for offset, choice in (choices or {}).items():
            day = monday + timedelta(days=offset)
            sheet.line_ids.filtered(lambda line, day=day: line.date == day).write(
                {"rest_choice": choice}
            )
        if approve:
            sheet.action_approve()
        return sheet

    def attend(self, employee, day, start, end=None):
        """An attendance in local time; without ``end``, a forgotten
        check-out."""
        values = {"employee_id": employee.id, "check_in": utc_of(day, start)}
        if end:
            finish = utc_of(day, end)
            if finish <= values["check_in"]:
                finish = utc_of(day + timedelta(days=1), end)
            values["check_out"] = finish
        return self.env["hr.attendance"].create(values)

    @staticmethod
    def hours_by_code(sheet):
        totals = {}
        for result in sheet.result_ids:
            totals[result.code] = round(totals.get(result.code, 0.0) + result.hours, 2)
        return totals

    # Payslips ----------------------------------------------------------------------

    def compute_error(self, slip):
        """The message that stops the computation of ``slip``, in Spanish."""
        with self.assertRaises(UserError) as error:
            slip.with_context(lang="es_DO").compute_sheet()
        return str(error.exception)

    def checks(self, slip, code):
        return slip.l10n_do_check_ids.filtered(lambda c: c.code == code)

    def offcycle(self, employee, pay_date, period=None, kind=None, inputs=None):
        """An off-cycle payslip of ``employee`` paid on ``pay_date`` (P2), for
        ``period`` (the pay date alone by default), computed."""
        date_from, date_to = period or (pay_date, pay_date)
        version = employee.l10n_do_version_on(date_to)
        values = {
            "employee_id": employee.id,
            "company_id": self.company.id,
            "date_from": date_from,
            "date_to": date_to,
            "contract_id": version.id,
            "struct_id": self.company.l10n_do_payroll_structure("offcycle").id,
            "journal_id": self.journal.id,
            "l10n_do_pay_date": pay_date,
        }
        if kind:
            values["l10n_do_payslip_kind"] = kind
        slip = self.env["hr.payslip"].create(values)
        for code, amount in (inputs or {}).items():
            slip.input_line_ids.create(
                {
                    "payslip_id": slip.id,
                    "code": code,
                    "name": code,
                    "contract_id": version.id,
                    "amount": amount,
                }
            )
        slip.with_context(lang="es_DO").compute_sheet()
        return slip

    def paid_week(self, employee, monday, intervals):
        """R49: a week loaded from ``employee``'s attendances, approved and
        paid by the confirmed payslip of its month: (sheet, payslip,
        attendances in the order of ``intervals``)."""
        attendances = self.env["hr.attendance"]
        for offset, start, end in intervals:
            attendances |= self.attend(
                employee, monday + timedelta(days=offset), start, end
            )
        sheet = self.Sheet.create({"employee_id": employee.id, "week_start": monday})
        sheet.action_load_attendances()
        sheet.action_approve()
        slip = self.payslip(employee, monday.year, monday.month)
        slip.action_payslip_done()
        return sheet, slip, attendances

    def detail(self, slip, code):
        """(hours, hourly rate, amount) of each line of ``code``."""
        return [
            (round(d.hours, 2), round(d.hourly_rate, 6), round(d.amount, 2))
            for d in slip.l10n_do_hours_detail_ids
            if d.code == code
        ]


class DoOvertimeCase(DoOvertimeData, DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_overtime()
