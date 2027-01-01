# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section D of specs/l10n_do_payroll.md: employee and version data (R28, R32-R36,
R93)."""

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from .common import D, DoPayrollCase


@tagged("post_install", "-at_install")
class TestEmployeeData(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()
        cls._setup_people()

    def test_r28_cedula_stored_without_dashes(self):
        """R28: a cédula typed with dashes is stored as its 11 digits; its check
        digit is that of stdnum.do.cedula."""
        self.ana.identification_id = "999-0000001-1"
        self.assertEqual(self.ana.identification_id, "99900000011")
        self.assertEqual(self.ana.version_id.identification_id, "99900000011")
        self.assertTrue(self.ana.l10n_do_cedula_is_valid())
        self.ana.identification_id = "99900000012"
        self.assertFalse(self.ana.l10n_do_cedula_is_valid())
        self.ana.identification_id = "9990000001"
        self.assertFalse(self.ana.l10n_do_cedula_is_valid(), "not 11 digits")
        self.ana.identification_id = False
        self.assertFalse(self.ana.l10n_do_cedula_is_valid())

    def test_r28_cedula_well_formed(self):
        """R28, R70 (issue #333): a cédula is well formed when it has 11 digits,
        whatever its check digit; letters or another length are not."""
        self.ana.identification_id = "99900000012"
        self.assertTrue(self.ana.l10n_do_cedula_is_well_formed())
        self.assertFalse(self.ana.l10n_do_cedula_is_valid(), "check digit")
        self.ana.identification_id = "999-0000001-1"
        self.assertTrue(self.ana.l10n_do_cedula_is_well_formed())
        for cedula in ("9990000001", "999000000111", "9990000AB01", False):
            with self.subTest(cedula=cedula):
                self.ana.identification_id = cedula
                self.assertFalse(self.ana.l10n_do_cedula_is_well_formed())

    def test_r28_nss_kept_as_digits(self):
        """R28: the NSS is kept as digits; its length is not checked here."""
        self.ana.ssnid = "1990-0002 1"
        self.assertEqual(self.ana.ssnid, "199000021")
        self.ana.ssnid = "12"
        self.assertEqual(self.ana.ssnid, "12")

    def test_r28_passport_untouched(self):
        """R28: a passport number is kept as typed."""
        self.ana.passport_id = "X0000001"
        self.assertEqual(self.ana.passport_id, "X0000001")

    def test_r32_contributes_by_default(self):
        """R32: "Cotiza a la Seguridad Social" is yes unless set to no."""
        self.assertTrue(self.ana.l10n_do_contributes)
        frank = self._employee("Frank Extranjero Lima", 60000.0, passport_id="X0000001")
        frank.l10n_do_contributes = False
        self.assertFalse(frank.l10n_do_contributes)

    def test_r33_dependants_count_on_date(self):
        """R33: the month's count is the number of dependants whose dates cover
        the payslip's lookup date."""
        self.ana.write(
            {
                "l10n_do_dependant_ids": [
                    Command.create(
                        {
                            "name": "Madre de Ana",
                            "relationship": "parent",
                            "date_start": D(2025, 12, 1),
                        }
                    ),
                    Command.create(
                        {
                            "name": "Suegro de Ana",
                            "relationship": "parent_in_law",
                            "date_start": D(2026, 1, 1),
                            "date_end": D(2026, 3, 31),
                        }
                    ),
                ]
            }
        )
        self.assertEqual(self.ana.l10n_do_dependant_count(D(2025, 11, 1)), 0)
        self.assertEqual(self.ana.l10n_do_dependant_count(D(2025, 12, 1)), 1)
        self.assertEqual(self.ana.l10n_do_dependant_count(D(2026, 3, 1)), 2)
        self.assertEqual(self.ana.l10n_do_dependant_count(D(2026, 4, 1)), 1)
        relationships = dict(
            self.env["l10n_do.payroll.dependant"]._fields["relationship"].selection
        )
        self.assertEqual(
            set(relationships), {"parent", "parent_in_law", "child", "other"}
        )

    def test_r33_dependant_dates(self):
        """R33: a dependant ends on or after the day it starts."""
        with self.assertRaises(ValidationError):
            self.env["l10n_do.payroll.dependant"].create(
                {
                    "employee_id": self.ana.id,
                    "name": "Madre de Ana",
                    "relationship": "parent",
                    "date_start": D(2026, 3, 1),
                    "date_end": D(2026, 2, 1),
                }
            )

    def test_r34_withholding_agent_by_date(self):
        """R34: the row in force on a date; none means only this employer."""
        Agent = self.env["l10n_do.payroll.withholding.agent"]
        self.assertFalse(self.ana.l10n_do_withholding_agent(D(2026, 3, 1)))
        row = Agent.create(
            {
                "employee_id": self.ana.id,
                "date_from": D(2026, 1, 1),
                "kind": "esta_empresa",
                "other_employer_ids": [
                    Command.create(
                        {
                            "rnc": "199000048",
                            "name": "Otro Empleador de Prueba",
                            "monthly_pay": 30000.0,
                        }
                    )
                ],
            }
        )
        later = Agent.create(
            {
                "employee_id": self.ana.id,
                "date_from": D(2026, 6, 1),
                "kind": "otro_agente",
                "agent_rnc": "199000048",
            }
        )
        self.assertEqual(self.ana.l10n_do_withholding_agent(D(2026, 3, 1)), row)
        self.assertEqual(row.other_pay, 30000.0)
        self.assertEqual(self.ana.l10n_do_withholding_agent(D(2026, 6, 1)), later)
        kinds = dict(Agent._fields["kind"].selection)
        self.assertEqual(set(kinds), {"unico_empleador", "esta_empresa", "otro_agente"})

    def test_r34_other_agent_needs_rnc(self):
        """R34: a row where another employer is the single agent names its RNC."""
        with self.assertRaises(ValidationError):
            self.env["l10n_do.payroll.withholding.agent"].create(
                {
                    "employee_id": self.ana.id,
                    "date_from": D(2026, 1, 1),
                    "kind": "otro_agente",
                }
            )

    def test_r35_credit_balance(self):
        """R35: a credit's balance is its amount less what confirmed payslips
        used of it; drafts do not count."""
        credit = self.env["l10n_do.payroll.isr.credit"].create(
            {
                "employee_id": self.ana.id,
                "credit_type": "saldo_favor_ir13",
                "amount": 5000.0,
                "date_notified": D(2026, 3, 5),
                "dgii_reference": "IR13-PRUEBA-1",
            }
        )
        self.assertEqual(credit.balance, 5000.0)
        payslip = self.env["hr.payslip"].create(
            {
                "employee_id": self.ana.id,
                "company_id": self.company.id,
                "date_from": D(2026, 3, 1),
                "date_to": D(2026, 3, 31),
                "journal_id": self.journal.id,
                "l10n_do_credit_use_ids": [
                    Command.create({"credit_id": credit.id, "amount": 3486.65})
                ],
            }
        )
        credit.invalidate_recordset(["balance"])
        self.assertEqual(credit.balance, 5000.0)
        payslip.write({"state": "done"})
        credit.invalidate_recordset(["balance"])
        self.assertAlmostEqual(credit.balance, 1513.35, places=2)
        types = dict(credit._fields["credit_type"].selection)
        self.assertEqual(set(types), {"saldo_favor_ir13", "gastos_educativos_ir18"})

    def test_r36_version_fields(self):
        """R36: the minimum-wage exception reason and the TSS income type, empty
        by default."""
        version = self.ana.version_id
        self.assertFalse(version.l10n_do_min_wage_exception)
        self.assertFalse(version.l10n_do_tss_income_type)
        version.with_user(
            self.manager
        ).l10n_do_min_wage_exception = "Contrato de aprendizaje"
        self.assertEqual(version.l10n_do_min_wage_exception, "Contrato de aprendizaje")

    def test_r36_officer_cannot_set_exception(self):
        """R36, R92 (test 31, 41): only payroll managers set the exception
        reason; payroll officers read it."""
        version = self.ana.version_id
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            version.with_user(self.officer).write(
                {"l10n_do_min_wage_exception": "Contrato de aprendizaje"}
            )
        version.l10n_do_min_wage_exception = "Contrato de aprendizaje"
        self.assertEqual(
            version.with_user(self.officer).l10n_do_min_wage_exception,
            "Contrato de aprendizaje",
        )

    def test_r33_r35_payroll_users_only(self):
        """R33-R35, R89 (test 38): payroll officers read and edit dependants,
        withholding agents and credits; an HR user cannot read them."""
        self.ana.write(
            {
                "l10n_do_dependant_ids": [
                    Command.create(
                        {
                            "name": "Madre de Ana",
                            "relationship": "parent",
                            "date_start": D(2025, 12, 1),
                        }
                    )
                ]
            }
        )
        ana = self.ana.with_user(self.officer)
        self.assertEqual(ana.l10n_do_dependant_ids.name, "Madre de Ana")
        ana.write(
            {
                "l10n_do_credit_ids": [
                    Command.create(
                        {
                            "credit_type": "gastos_educativos_ir18",
                            "amount": 5000.0,
                            "date_notified": D(2026, 3, 5),
                        }
                    )
                ]
            }
        )
        for model in (
            "l10n_do.payroll.dependant",
            "l10n_do.payroll.withholding.agent",
            "l10n_do.payroll.other.employer",
            "l10n_do.payroll.isr.credit",
        ):
            with self.subTest(model=model):
                with self.assertRaises(AccessError), mute_logger("odoo.models"):
                    self.env[model].with_user(self.hr_user).search([]).mapped(
                        "create_date"
                    )
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.ana.with_user(self.hr_user).l10n_do_dependant_ids.mapped("name")
        self.assertEqual(
            self.ana.with_user(self.hr_user).identification_id, "99900000011"
        )

    def test_r93_multi_company(self):
        """R93: the payroll data of an employee follows multi-company rules."""
        other = self.env["res.company"].create({"name": "Otra Empresa de Prueba"})
        self.officer.company_ids |= other
        dependant = self.env["l10n_do.payroll.dependant"].create(
            {
                "employee_id": self.ana.id,
                "name": "Madre de Ana",
                "relationship": "parent",
                "date_start": D(2025, 12, 1),
            }
        )
        self.assertEqual(dependant.company_id, self.company)
        Dependant = (
            self.env["l10n_do.payroll.dependant"]
            .with_user(self.officer)
            .with_context(allowed_company_ids=other.ids)
        )
        self.assertFalse(Dependant.search([("id", "=", dependant.id)]))

    def test_r100_version_rates(self):
        """R100: daily rate = monthly wage ÷ 23.83, hourly rate = daily rate ÷
        hours of the normal working day."""
        version = self.ana.version_id
        self.assertAlmostEqual(
            version.l10n_do_daily_rate(D(2026, 3, 1)), 60000.0 / 23.83, places=6
        )
        self.assertAlmostEqual(
            version.l10n_do_hourly_rate(D(2026, 3, 1)), 60000.0 / 23.83 / 8, places=6
        )

    def test_r100_service_start(self):
        """R100: the service start date runs back over consecutive versions."""
        first = self.ana.version_id
        first.contract_date_end = D(2025, 12, 31)
        second = first.copy(
            {
                "date_version": D(2026, 1, 1),
                "contract_date_start": D(2026, 1, 1),
                "contract_date_end": False,
                "wage": 66000.0,
            }
        )
        self.assertEqual(second.l10n_do_service_start(), D(2025, 1, 1))
        self.assertEqual(first.l10n_do_service_start(), D(2025, 1, 1))

    def test_employee_form(self):
        """The employee form shows the payroll data to payroll officers."""
        form = Form(self.ana.with_user(self.officer))
        self.assertTrue(form.l10n_do_contributes)
        with form.l10n_do_dependant_ids.new() as row:
            row.name = "Hija de Ana"
            row.relationship = "child"
            row.date_start = D(2026, 1, 1)
        form.save()
        self.assertEqual(self.ana.l10n_do_dependant_ids.name, "Hija de Ana")
