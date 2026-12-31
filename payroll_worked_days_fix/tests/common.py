# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Fictional data of specs/hr-payroll-survey.md, acceptance tests: company "Prueba
Nómina SRL" in the Dominican Republic and its employee Ana Ficticia Pérez, monthly
wage 60,000.00 on a version starting 2026-01-01."""

from datetime import date, datetime

from pytz import timezone

from odoo import Command
from odoo.tests.common import TransactionCase

TZ = "America/Santo_Domingo"


class PayrollFixData:
    """The fictional company, schedule, structure and employee, for transaction
    and browser tests."""

    @classmethod
    def _setup_payroll_data(cls):
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.env["res.company"].create(
            {
                "name": "Prueba Nómina SRL",
                "country_id": cls.env.ref("base.do").id,
                "currency_id": cls.env.ref("base.DOP").id,
            }
        )
        cls.env = cls.env(
            context=dict(
                cls.env.context,
                allowed_company_ids=[cls.company.id],
            )
        )
        cls.calendar = cls._calendar("Horario de prueba", [(8, 12), (13, 17)])
        if "account.journal" in cls.env:
            # payroll_account, when installed, requires a salary journal on each
            # payslip and takes the company's first general journal.
            cls.env["account.journal"].create(
                {
                    "name": "Nómina de prueba",
                    "code": "NOMP",
                    "type": "general",
                    "company_id": cls.company.id,
                }
            )
        category = cls.env["hr.salary.rule.category"].create(
            {"name": "Básico", "code": "BASIC", "company_id": cls.company.id}
        )
        basic = cls.env["hr.salary.rule"].create(
            {
                "name": "Salario",
                "code": "BASIC",
                "sequence": 1,
                "company_id": cls.company.id,
                "category_id": category.id,
                "condition_select": "none",
                "amount_select": "code",
                "amount_python_compute": "result = contract.wage",
            }
        )
        cls.structure = cls.env["hr.payroll.structure"].create(
            {
                "name": "Estructura de prueba",
                "code": "PRUEBA",
                "company_id": cls.company.id,
                "rule_ids": [Command.link(basic.id)],
            }
        )
        cls.ana = cls._employee("Ana Ficticia Pérez", "ana.ficticia@example.com")
        cls.version = cls.ana.version_id

    @classmethod
    def _calendar(cls, name, hours, tz=TZ):
        """A Monday-to-Friday schedule with the given (from, to) hour pairs."""
        return cls.env["resource.calendar"].create(
            {
                "name": name,
                "tz": tz,
                "company_id": cls.company.id,
                "attendance_ids": [
                    Command.clear(),
                    *(
                        Command.create(
                            {
                                "name": f"{day} {start}",
                                "dayofweek": str(day),
                                "hour_from": start,
                                "hour_to": end,
                                "day_period": "morning" if start < 12 else "afternoon",
                            }
                        )
                        for day in range(5)
                        for start, end in hours
                    ),
                ],
            }
        )

    @classmethod
    def _employee(cls, name, email, start=date(2026, 1, 1), end=False):
        employee = cls.env["hr.employee"].create(
            {
                "name": name,
                "work_email": email,
                "company_id": cls.company.id,
                "resource_calendar_id": cls.calendar.id,
                "tz": TZ,
            }
        )
        employee.version_id.write(
            {
                "date_version": start,
                "contract_date_start": start,
                "contract_date_end": end,
                "wage": 60000.0,
                "struct_id": cls.structure.id,
                "resource_calendar_id": cls.calendar.id,
            }
        )
        return employee

    @classmethod
    def _company_holiday(cls, day, calendar=None):
        """A holiday of the whole company on the schedule, for the whole day in the
        schedule's time zone."""
        tz = timezone(TZ)
        start = tz.localize(datetime.combine(day, datetime.min.time()))
        stop = tz.localize(datetime.combine(day, datetime.max.time()))
        return cls.env["resource.calendar.leaves"].create(
            {
                "name": "Feriado de prueba",
                "calendar_id": (calendar or cls.calendar).id,
                "company_id": cls.company.id,
                "resource_id": False,
                "date_from": start.astimezone(timezone("UTC")).replace(tzinfo=None),
                "date_to": stop.astimezone(timezone("UTC")).replace(tzinfo=None),
            }
        )

    def _send_payslip(self, payslip, user):
        """Send a payslip as payroll's list action "Send email with payslip" does,
        and return the email."""
        composer = (
            self.env["mail.compose.message"]
            .with_user(user)
            .with_context(
                default_composition_mode="mass_mail",
                default_template_id=self.env.ref("payroll.mail_template_hr_payslip").id,
                default_model="hr.payslip",
                default_res_ids=payslip.ids,
                active_model="hr.payslip",
                active_ids=payslip.ids,
            )
            .create({})
        )
        composer.action_send_mail()
        return self.env["mail.mail"].search(
            [("model", "=", "hr.payslip"), ("res_id", "=", payslip.id)],
            order="id desc",
            limit=1,
        )

    @staticmethod
    def _lines(worked_days):
        """Worked-day values by code, whether dicts or records."""
        return {line["code"]: line for line in worked_days}


class PayrollFixCase(PayrollFixData, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_payroll_data()
