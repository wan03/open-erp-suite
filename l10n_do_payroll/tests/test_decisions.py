# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section C of specs/l10n_do_payroll.md: legal and setup decisions (R19-R27)."""

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from odoo.addons.l10n_do_payroll.models.lookup import Collector

from .common import D, DoPayrollCase

TABLE = {
    "D1": ["horas", "dias_2383", "dias_calendario"],
    "D2": ["siempre", "proporcional", "ninguno"],
    "D3": ["nada", "tres_dias", "completo"],
    "D4": ["nada", "mitad", "completo"],
    "D5": ["no", "si"],
    "D6": ["anualizar_todo", "marginal"],
    "D7": ["si", "no"],
    "D8": ["compensar", "reembolsar"],
    "D9": ["tal_cual", "neto_tss"],
    "D10": ["proporcional", "segunda_quincena"],
}


@tagged("post_install", "-at_install")
class TestDecisions(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()
        cls.Decision = cls.env["l10n_do.payroll.decision"]
        cls.Answer = cls.env["l10n_do.payroll.decision.answer"]
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll"], ["es_DO"], overwrite=True
        )

    def decision(self, code):
        return self.Decision.search([("code", "=", code)])

    def answer(self, code, option, start, user=None, **extra):
        decision = self.decision(code)
        values = {
            "decision_id": decision.id,
            "option_id": decision.option_ids.filtered(lambda o: o.code == option).id,
            "date_from": start,
            "adviser_name": "Contadora de prueba",
            "adviser_role": "Contador externo",
            "company_id": self.company.id,
        }
        values.update(extra)
        return self.Answer.with_user(user or self.manager).create(values)

    def lookup(self, code, day, company=None):
        collector = Collector()
        option = self.Decision.with_context(lang="es_DO").l10n_do_get_decision(
            code, day, company or self.company, collector=collector
        )
        return option, collector

    def test_r19_shipped_decisions(self):
        """R19, R26: the ten decisions of the table, each with a question, a
        condition and its options in the table's order, each with its basis."""
        self.assertEqual(
            self.Decision.search([("code", "in", list(TABLE))]).mapped("code"),
            list(TABLE),
        )
        for code, options in TABLE.items():
            with self.subTest(code=code):
                decision = self.decision(code)
                self.assertTrue(decision.question)
                self.assertTrue(decision.condition)
                self.assertEqual(decision.option_ids.mapped("code"), options)
                for option in decision.option_ids:
                    self.assertTrue(option.name)
                    self.assertTrue(option.basis)

    def test_r21_unanswered_decision(self):
        """R21, D-E4: no answer in force stops with the decision's code and
        question; no option is used by default."""
        option, collector = self.lookup("D5", D(2026, 3, 1))
        self.assertIsNone(option)
        question = self.decision("D5").with_context(lang="es_DO").question
        self.assertEqual(
            collector.errors,
            [
                "Esta nómina necesita una decisión que la empresa aún no ha tomado:"
                f" D5 «{question}». Un administrador de nómina debe registrarla, con"
                " su asesor, en Nómina › Configuración › Decisiones legales."
            ],
        )
        with self.assertRaisesRegex(UserError, "D5"):
            self.Decision.l10n_do_get_decision("D5", D(2026, 3, 1), self.company)

    def test_r20_answers_by_date(self):
        """R20: an answer applies from its date; a later answer replaces it from
        its own date, and the history stays."""
        first = self.answer("D5", "no", D(2026, 1, 1))
        self.answer("D5", "si", D(2026, 3, 1))
        self.assertIsNone(self.lookup("D5", D(2025, 12, 1))[0])
        self.assertEqual(self.lookup("D5", D(2026, 2, 1))[0], "no")
        option, collector = self.lookup("D5", D(2026, 3, 1))
        self.assertEqual(option, "si")
        self.assertEqual(collector.decisions["D5"].option_id.code, "si")
        self.assertEqual(len(self.decision("D5").answer_ids), 2)
        self.assertEqual(first.user_id, self.manager)
        self.assertTrue(first.create_date)

    def test_r20_answers_by_company(self):
        """R20: answers belong to the company that recorded them."""
        self.answer("D5", "no", D(2026, 1, 1))
        other = self.env["res.company"].create({"name": "Otra Empresa de Prueba"})
        self.assertIsNone(self.lookup("D5", D(2026, 3, 1), company=other)[0])

    def test_r20_answers_never_edited(self):
        """R20: answers are never edited nor deleted."""
        answer = self.answer("D5", "no", D(2026, 1, 1))
        with self.assertRaises(UserError):
            answer.with_user(self.manager).write({"date_from": D(2026, 2, 1)})
        with self.assertRaises(UserError):
            answer.with_user(self.manager).unlink()
        with self.assertRaises(UserError):
            answer.write({"adviser_name": "Otra persona"})

    def test_r26_required_fields(self):
        """R26: no option is pre-selected; an answer needs an option, a start
        date and an adviser."""
        decision = self.decision("D1")
        form = Form(
            self.Answer.with_user(self.manager).with_context(
                default_decision_id=decision.id
            ),
            view="l10n_do_payroll.decision_answer_view_form",
        )
        self.assertFalse(form.option_id)
        self.assertFalse(form.date_from)
        for missing in ("option_id", "date_from", "adviser_name"):
            values = {
                "decision_id": decision.id,
                "option_id": decision.option_ids[0].id,
                "date_from": D(2026, 1, 1),
                "adviser_name": "Contadora de prueba",
                "company_id": self.company.id,
            }
            del values[missing]
            with (
                self.subTest(missing=missing),
                self.assertRaises(IntegrityError),
                mute_logger("odoo.sql_db"),
                self.cr.savepoint(),
            ):
                self.Answer.create(values)

    def test_r26_option_of_its_decision(self):
        """R26: the option belongs to the decision answered."""
        with self.assertRaises(ValidationError):
            self.Answer.create(
                {
                    "decision_id": self.decision("D1").id,
                    "option_id": self.decision("D5").option_ids[0].id,
                    "date_from": D(2026, 1, 1),
                    "adviser_name": "Contadora de prueba",
                    "company_id": self.company.id,
                }
            )

    def test_r24_access(self):
        """R24 (test 41): payroll officers read decisions and answers; only
        payroll managers answer; other users cannot read them."""
        answer = self.answer("D5", "no", D(2026, 1, 1))
        self.assertEqual(answer.with_user(self.officer).option_id.code, "no")
        self.assertTrue(self.decision("D1").with_user(self.officer).question)
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.answer("D1", "horas", D(2026, 1, 1), user=self.officer)
        for user in (self.hr_user, self.accountant):
            with self.subTest(user=user.login):
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.Decision.with_user(user).search([]).mapped("question")
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.Answer.with_user(user).search([]).mapped("date_from")

    def test_r25_decisions_page(self):
        """R25: for each decision, whether the company answered it and the option
        in force."""
        self.answer("D5", "si", D(2026, 1, 1))
        decisions = self.Decision.with_context(
            l10n_do_date=D(2026, 3, 1), allowed_company_ids=self.company.ids
        ).search([("code", "in", ["D5", "D6"])])
        d5, d6 = decisions
        self.assertTrue(d5.answered)
        self.assertEqual(d5.option_in_force_id.code, "si")
        self.assertFalse(d6.answered)
        self.assertFalse(d6.option_in_force_id)

    def test_r23_later_payslips_listed(self):
        """R23: a new answer does not change confirmed payslips and lists those of
        later periods that used another answer."""
        first = self.answer("D5", "no", D(2026, 1, 1))
        employee = self.env["hr.employee"].create(
            {"name": "Ana Ficticia Pérez", "company_id": self.company.id}
        )
        payslip = self.env["hr.payslip"].create(
            {
                "employee_id": employee.id,
                "company_id": self.company.id,
                "date_from": D(2026, 3, 1),
                "date_to": D(2026, 3, 31),
                "l10n_do_decision_ids": [(0, 0, first._l10n_do_snapshot_values())],
            }
        )
        payslip.write({"state": "done"})
        later = self.answer("D5", "si", D(2026, 4, 1))
        self.assertEqual(later.affected_payslip_count, 0)
        answer = self.answer("D5", "si", D(2026, 3, 1))
        self.assertEqual(answer.affected_payslip_count, 1)
        self.assertEqual(payslip.l10n_do_decision_ids.option_code, "no")
        snapshot = payslip.l10n_do_decision_ids
        self.assertEqual(
            (snapshot.code, snapshot.date_from, snapshot.user_id, snapshot.adviser),
            (
                "D5",
                D(2026, 1, 1),
                self.manager,
                "Contadora de prueba (Contador externo)",
            ),
        )
