# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures of specs/l10n_do_payroll_statutory_pay.md, "Acceptance tests", that
the termination records need: H3's company, users and people (l10n_do_payroll's
own test fixtures), Ana with her version from 2021-01-04, and Tomás; and, since
confirming a record computes its settlement (R80), the 2026 public holidays,
the decisions answered from 2025-01-01 and the ordinary salary history of the
people the records end. Every name, cédula and date here is made up."""

from dateutil.relativedelta import relativedelta

from odoo import Command
from odoo.tests import Form, new_test_user

from odoo.addons.l10n_do_payroll.tests.common import D, DoPayrollCase, DoPayrollData

TERMINATION = "l10n_do.payroll.termination"
MODULES = ["l10n_do_payroll", "l10n_do_payroll_termination"]
# "Acceptance tests", Fixtures: the decisions answered from 2025-01-01, those of
# l10n_do_payroll's statutory fixtures and those of the settlement.
STATUTORY_ANSWERS = (
    ("D1", "horas"),
    ("D2", "ninguno"),
    ("D6", "anualizar_todo"),
    ("D7", "si"),
)
ANSWERS = (
    ("D13", "con_liquidacion"),
    ("D18", "medio_dia"),
    ("D20", "escala_180_siempre"),
    ("D21", "mayor"),
    ("D22", "meses_calendario"),
    ("D23", "fraccion_por_analogia"),
)
HISTORY_NOTE = "Registro anterior de prueba"


class DoTerminationData(DoPayrollData):
    @classmethod
    def _setup_termination(cls):
        """H3's users and people, Ana's earlier version, Tomás, Ana's user, and
        the officer as manager of Ventas (Ana's department), as the fixtures
        of H3 set them. Tracking is on: the chatter is under test."""
        cls._users()
        cls._setup_people()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=False))
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            MODULES, ["es_DO"], overwrite=True
        )
        # Ana: H3's version from 2025-01-01, and one from 2021-01-04 to
        # 2024-12-31 at the same wage (fixtures of the statutory pay spec).
        cls.ana.version_id.copy(
            {
                "date_version": D(2021, 1, 4),
                "contract_date_start": D(2021, 1, 4),
                "contract_date_end": D(2024, 12, 31),
            }
        )
        cls.tomas = cls._employee("Tomás Licencia Ortiz", 60000.0, "99900000110")
        manager = cls.env["hr.employee"].create(
            {
                "name": "Oficial de nómina",
                "company_id": cls.company.id,
                "user_id": cls.officer.id,
            }
        )
        cls.ventas.manager_id = manager
        cls.ana_user = new_test_user(
            cls.env,
            login="ana_ficticia",
            name="Ana Ficticia Pérez",
            groups="base.group_user",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.ana.user_id = cls.ana_user
        for user in (cls.officer, cls.manager):
            user.lang = "es_DO"
        cls._setup_settlement_fixtures()

    @classmethod
    def _setup_settlement_fixtures(cls):
        """R80: confirming a record computes its settlement, which needs the
        decisions of the fixtures and the ordinary salary of the last year
        (R2). Ana, Bruno and Tomás have their wage as ordinary salary for
        every month from January 2021 to August 2026."""
        cls.env["l10n_do.payroll.holiday.load"].create(
            {"year": 2026, "calendar_ids": [Command.set(cls.calendar.ids)]}
        ).action_load()
        for code, option in STATUTORY_ANSWERS + ANSWERS:
            cls.answer(cls, code, option, D(2025, 1, 1))
        cls.env["l10n_do.payroll.salary.history"].create(
            [
                {
                    "employee_id": employee.id,
                    "month": D(2021, 1, 1) + relativedelta(months=offset),
                    "amount": employee.version_id.wage,
                    "note": HISTORY_NOTE,
                }
                for employee in (cls.ana, cls.bruno, cls.tomas)
                for offset in range(68)
            ]
        )

    # Helpers -----------------------------------------------------------------------

    def termination(self, employee, date_end, communicated=None, user=None, **vals):
        """A draft termination created by a direct call, without a reason."""
        Termination = self.env[TERMINATION].with_user(user or self.officer)
        values = {
            "employee_id": employee.id,
            "date_end": date_end,
            "date_communicated": communicated or date_end,
        }
        values.update(vals)
        record = Termination.create(values).with_env(self.env)
        self.flush_tracking()
        return record

    def form(self, record=None, user=None):
        """The termination's form, as the payroll officer (or ``user``) opens
        it in the browser."""
        user = user or self.officer
        # A browser sends the user's language with every request.
        Termination = self.env[TERMINATION].with_user(user).with_context(lang=user.lang)
        if record:
            return Form(record.with_env(Termination.env))
        return Form(Termination)

    def choose(self, record, reason, user=None, **extra):
        """A person chooses the reason (and the fields it needs) in the form."""
        with self.form(record, user) as form:
            form.reason = reason
            for name, value in extra.items():
                setattr(form, name, value)
        self.flush_tracking()
        return record

    def flush_tracking(self):
        """Write the chatter's tracking, as the end of a request does."""
        self.env.flush_all()
        self.env.cr.precommit.run()

    def leave_type(self, name, code):
        return self.env["hr.leave.type"].create(
            {
                "name": name,
                "l10n_do_tss_change_code": code,
                "requires_allocation": False,
                "request_unit": "day",
                "company_id": self.company.id,
            }
        )

    def leave(self, employee, leave_type, start, end):
        """An approved leave of ``leave_type``."""
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Licencia de prueba",
                    "employee_id": employee.id,
                    "holiday_status_id": leave_type.id,
                    "request_date_from": start,
                    "request_date_to": end,
                }
            )
        )
        leave.action_approve()
        self.assertEqual(leave.state, "validate")
        return leave

    def spanish(self, record):
        return record.with_context(lang="es_DO")


class DoTerminationCase(DoTerminationData, DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_termination()
