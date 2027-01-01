# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section B of specs/l10n_do_payroll.md: dated legal figures (R7-R17) and the
figures of Appendix A and B."""

import json
from decimal import Decimal

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.l10n_do_payroll.models.engine import isr_tax
from odoo.addons.l10n_do_payroll.models.lookup import Collector

from .common import D, DoPayrollCase

SCALE_2026 = [
    {"hasta": 416220.0, "fijo": 0.0, "tasa": 0.0, "sobre": 0.0},
    {"hasta": 624329.0, "fijo": 0.0, "tasa": 0.15, "sobre": 416220.0},
    {"hasta": 867123.0, "fijo": 31216.0, "tasa": 0.2, "sobre": 624329.0},
    {"hasta": None, "fijo": 79776.0, "tasa": 0.25, "sobre": 867123.0},
]
SCALE_2027 = [
    {"hasta": 480000.0, "fijo": 0.0, "tasa": 0.0, "sobre": 0.0},
    {"hasta": 685000.0, "fijo": 0.0, "tasa": 0.15, "sobre": 480000.0},
    {"hasta": 910000.0, "fijo": 30750.0, "tasa": 0.2, "sobre": 685000.0},
    {"hasta": 4800000.0, "fijo": 75750.0, "tasa": 0.25, "sobre": 910000.0},
    {"hasta": None, "fijo": 1048250.0, "tasa": 0.27, "sobre": 4800000.0},
]


@tagged("post_install", "-at_install")
class TestShippedFigures(DoPayrollCase):
    """Appendix A: the shipped figures, with no company."""

    def lookup(self, code, day):
        return self.Parameter.l10n_do_get_figure(code, day, company=self.company)

    def test_appendix_a1_values(self):
        """Appendix A.1: social security and INFOTEP figures and their states."""
        expected = [
            ("DO_SMN", D(2025, 4, 1), "21674.8", "oficial", False),
            ("DO_SMN", D(2026, 2, 1), "23223.0", "oficial", D(2027, 2, 26)),
            ("DO_TOPE_SFS_SMN", D(2025, 1, 1), "10.0", "oficial", False),
            ("DO_TOPE_AFP_SMN", D(2025, 1, 1), "20.0", "oficial", False),
            ("DO_TOPE_SRL_SMN", D(2025, 1, 1), "4.0", "oficial", False),
            ("DO_SFS_EMPLEADO", D(2025, 1, 1), "3.04", "oficial", False),
            ("DO_SFS_EMPLEADOR", D(2025, 1, 1), "7.09", "oficial", False),
            ("DO_AFP_EMPLEADO", D(2025, 1, 1), "2.87", "oficial", False),
            ("DO_AFP_EMPLEADOR", D(2025, 1, 1), "7.1", "oficial", False),
            ("DO_INFOTEP_EMPLEADOR", D(2025, 1, 1), "1.0", "oficial", False),
            ("DO_DEP_ADIC", D(2025, 11, 1), "1919.78", "oficial", False),
            ("DO_DEP_ADIC", D(2026, 10, 1), "1970.42", "oficial", False),
            ("DO_DEP_ADIC", D(2027, 1, 1), False, "pendiente", False),
            ("DO_DIVISOR_DIARIO", D(2025, 1, 1), "23.83", "oficial", False),
        ]
        for code, start, value, state, review in expected:
            with self.subTest(code=code, start=start):
                version = self.version(code, start)
                self.assertEqual(len(version), 1)
                self.assertFalse(version.company_id)
                self.assertEqual(version.value, value)
                self.assertEqual(version.l10n_do_state, state)
                self.assertEqual(version.l10n_do_review_date, review)
                self.assertTrue(version.l10n_do_source)
                self.assertFalse(version.l10n_do_date_to)

    def test_appendix_a2_minimum_wages(self):
        """Appendix A.2: minimum wages of the private non-sectorised sector."""
        expected = {
            "DO_MIN_WAGE_LARGE": (27988.80, 29988.00),
            "DO_MIN_WAGE_MEDIUM": (25656.96, 27489.60),
            "DO_MIN_WAGE_SMALL": (17193.12, 18421.20),
            "DO_MIN_WAGE_MICRO": (15860.32, 16993.20),
        }
        for code, (v2025, v2026) in expected.items():
            with self.subTest(code=code):
                self.assertEqual(self.lookup(code, D(2025, 4, 1)), v2025)
                self.assertEqual(self.lookup(code, D(2026, 2, 1)), v2026)
                self.assertEqual(
                    self.version(code, D(2026, 2, 1)).l10n_do_review_date,
                    D(2027, 2, 26),
                )

    def test_appendix_a3_isr_scales(self):
        """Appendix A.3 and B: three yearly ISR scales, each ending on 31 December,
        the 2027 one provisional."""
        for year, scale, state in (
            (2025, SCALE_2026, "oficial"),
            (2026, SCALE_2026, "oficial"),
            (2027, SCALE_2027, "provisional"),
        ):
            with self.subTest(year=year):
                version = self.version("DO_ISR_ESCALA", D(year, 1, 1))
                self.assertEqual(json.loads(version.value), scale)
                self.assertEqual(version.l10n_do_date_to, D(year, 12, 31))
                self.assertEqual(version.l10n_do_state, state)
                self.assertEqual(
                    len(version.l10n_do_bracket_ids), len(scale), "one row per bracket"
                )

    def test_appendix_a1_derived_caps(self):
        """Appendix A.1: the caps derived from the SMN equal TSS's published
        amounts."""
        for day, srl, sfs, afp in (
            (D(2025, 4, 1), 86699.20, 216748.00, 433496.00),
            (D(2026, 2, 1), 92892.00, 232230.00, 464460.00),
        ):
            smn = Decimal(str(self.lookup("DO_SMN", day)))
            for code, published in (
                ("DO_TOPE_SRL_SMN", srl),
                ("DO_TOPE_SFS_SMN", sfs),
                ("DO_TOPE_AFP_SMN", afp),
            ):
                with self.subTest(day=day, code=code):
                    times = Decimal(str(self.lookup(code, day)))
                    self.assertEqual(smn * times, Decimal(str(published)))

    def test_appendix_b_scale_amounts(self):
        """Appendix B, R51: the scale gives DGII's fixed amounts, "the excess over
        X.01" being computed over X."""
        self.assertEqual(isr_tax(SCALE_2026, Decimal("677448")), Decimal("41839.80"))
        self.assertEqual(isr_tax(SCALE_2026, Decimal("416220")), Decimal("0"))
        self.assertEqual(isr_tax(SCALE_2026, Decimal("624329")), Decimal("31216.35"))
        self.assertEqual(isr_tax(SCALE_2026, Decimal("867123")), Decimal("79774.80"))
        self.assertEqual(
            isr_tax(SCALE_2026, Decimal("3411962.52")), Decimal("715985.88")
        )
        self.assertEqual(isr_tax(SCALE_2027, Decimal("5000000")), Decimal("1102250"))
        self.assertEqual(isr_tax(SCALE_2026, Decimal("-100")), Decimal("0"))

    def test_r17_update_keeps_user_versions(self):
        """R17: loading the shipped figures again adds what is missing and never
        overwrites a version a user created or changed; a user's version on a
        shipped start date stays, with a warning in the log."""
        smn = self.version("DO_SMN", D(2026, 2, 1))
        smn.with_context(l10n_do_payroll_loading=True).write({"value": "1.0"})
        dep = self.version("DO_DEP_ADIC", D(2026, 10, 1))
        dep.unlink()
        self.figure("DO_DEP_ADIC").write(
            {
                "version_ids": [
                    (
                        0,
                        0,
                        {
                            "date_from": D(2026, 10, 1),
                            "value": "2000.0",
                            "l10n_do_source": "prueba",
                        },
                    )
                ]
            }
        )
        with self.assertLogs(
            "odoo.addons.l10n_do_payroll.models.figure", level="WARNING"
        ) as logs:
            self.Parameter._l10n_do_load_figures()
        self.assertEqual(self.version("DO_SMN", D(2026, 2, 1)).value, "1.0")
        user_version = self.version("DO_DEP_ADIC", D(2026, 10, 1))
        self.assertEqual(len(user_version), 1)
        self.assertEqual(user_version.value, "2000.0")
        self.assertIn("DO_DEP_ADIC", "\n".join(logs.output))
        count = self.Version.search_count([])
        with self.assertLogs(
            "odoo.addons.l10n_do_payroll.models.figure", level="WARNING"
        ):
            self.Parameter._l10n_do_load_figures()
        self.assertEqual(self.Version.search_count([]), count, "nothing duplicated")


@tagged("post_install", "-at_install")
class TestLookup(DoPayrollCase):
    """R8, R9, R11, R13: the lookup of a figure."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll"], ["es_DO"], overwrite=True
        )
        cls.test_figure = cls.Parameter.create(
            {
                "name": "Cifra de prueba",
                "code": "DO_PRUEBA",
                "company_id": False,
                "type": "float",
                "l10n_do_figure": True,
            }
        )

    def add(self, start, value, **extra):
        values = {
            "parameter_id": self.test_figure.id,
            "date_from": start,
            "value": value,
            "l10n_do_source": "Fuente de prueba",
        }
        values.update(extra)
        return self.Version.create(values)

    def lookup(self, day, code="DO_PRUEBA"):
        collector = Collector()
        value = self.Parameter.with_context(lang="es_DO").l10n_do_get_figure(
            code, day, company=self.company, collector=collector
        )
        return value, collector

    def test_r11_latest_official_version(self):
        """R11.1: the latest version starting on or before the date, if official."""
        self.add(D(2026, 1, 1), "10.0")
        self.add(D(2026, 6, 1), "12.5")
        value, collector = self.lookup(D(2026, 5, 31))
        self.assertEqual(value, 10.0)
        value, collector = self.lookup(D(2026, 6, 1))
        self.assertEqual(value, 12.5)
        self.assertFalse(collector.errors or collector.warnings)
        self.assertEqual(collector.figures["DO_PRUEBA"].date_from, D(2026, 6, 1))

    def test_r11_zero_is_a_value(self):
        """R11: a value of zero is a value, not a missing figure."""
        self.add(D(2026, 1, 1), "0.0")
        value, collector = self.lookup(D(2026, 3, 1))
        self.assertEqual(value, 0.0)
        self.assertFalse(collector.errors)

    def test_r11_missing_figure(self):
        """R11.3, D-E2: no version on the date stops with the figure's name, code,
        date and where to add it; nothing falls back to zero."""
        self.add(D(2026, 1, 1), "10.0")
        value, collector = self.lookup(D(2025, 12, 1))
        self.assertIsNone(value)
        self.assertEqual(
            collector.errors,
            [
                "Falta la cifra «Cifra de prueba» (DO_PRUEBA) vigente el 01/12/2025."
                " Un administrador de nómina puede agregarla, con su fuente, en"
                " Nómina › Configuración › Cifras legales."
            ],
        )
        with self.assertRaisesRegex(UserError, "DO_PRUEBA"):
            self.Parameter.l10n_do_get_figure("DO_PRUEBA", D(2025, 12, 1), self.company)

    def test_r11_unknown_code(self):
        """R11.3: a figure that does not exist at all is missing too."""
        value, collector = self.lookup(D(2026, 1, 1), code="DO_NO_EXISTE")
        self.assertIsNone(value)
        self.assertIn("(DO_NO_EXISTE)", collector.errors[0])

    def test_r8_r11_ended_version(self):
        """R8, R11.3: a version ended before the date is not used, and the older
        one is not used either."""
        self.add(D(2025, 1, 1), "8.0")
        self.add(D(2026, 1, 1), "10.0", l10n_do_date_to=D(2026, 12, 31))
        value, collector = self.lookup(D(2026, 12, 1))
        self.assertEqual(value, 10.0)
        value, collector = self.lookup(D(2027, 1, 1))
        self.assertIsNone(value)
        self.assertIn("vigente el 01/01/2027", collector.errors[0])

    def test_r11_pending_version(self):
        """R11.3, D-E3: a pending version has no value and stops the computation;
        the previous version is not used."""
        self.add(D(2026, 1, 1), "10.0")
        pending = self.add(D(2027, 1, 1), False, l10n_do_state="pendiente")
        self.assertFalse(pending.value)
        value, collector = self.lookup(D(2027, 1, 1))
        self.assertIsNone(value)
        self.assertEqual(
            collector.errors,
            [
                "La cifra «Cifra de prueba» (DO_PRUEBA) desde el 01/01/2027 está"
                " pendiente de publicación (Fuente de prueba). Introduzca el valor"
                " publicado antes de calcular esta nómina."
            ],
        )

    def test_r11_provisional_and_review_warnings(self):
        """R11.2, D-W1, D-W2: a provisional version, or one past its review date,
        gives its value with a warning."""
        self.add(D(2027, 1, 1), "10.0", l10n_do_state="provisional")
        value, collector = self.lookup(D(2027, 3, 1))
        self.assertEqual(value, 10.0)
        self.assertEqual(
            collector.warnings,
            [
                (
                    "D-W1",
                    "Se usó una cifra provisional: «Cifra de prueba» desde el"
                    " 01/01/2027 (Fuente de prueba). Confirme si ya se publicó la"
                    " cifra definitiva.",
                )
            ],
        )
        self.add(D(2028, 1, 1), "11.0", l10n_do_review_date=D(2028, 3, 1))
        value, collector = self.lookup(D(2028, 2, 1))
        self.assertFalse(collector.warnings, "before the review date")
        value, collector = self.lookup(D(2028, 3, 1))
        self.assertEqual(value, 11.0)
        self.assertEqual(
            collector.warnings,
            [
                (
                    "D-W2",
                    "La cifra «Cifra de prueba» no se ha revisado desde el"
                    " 01/01/2028. Confirme que sigue vigente.",
                )
            ],
        )

    def test_r13_all_missing_in_one_message(self):
        """R13: several missing figures are reported together."""
        collector = Collector()
        for code in ("DO_UNO", "DO_DOS"):
            self.Parameter.l10n_do_get_figure(
                code, D(2026, 1, 1), self.company, collector=collector
            )
        with self.assertRaises(UserError) as error:
            collector.raise_if_errors()
        self.assertIn("DO_UNO", str(error.exception))
        self.assertIn("DO_DOS", str(error.exception))

    def test_r9_company_figure_first(self):
        """R9: a company's figure comes before the shared one with the same code,
        and two matching parameters do not make the lookup fail."""
        self.add(D(2026, 1, 1), "10.0")
        self._company_figure("DO_PRUEBA", 15.0, D(2026, 1, 1))
        value, collector = self.lookup(D(2026, 3, 1))
        self.assertEqual(value, 15.0)
        other = self.env["res.company"].create({"name": "Otra Empresa de Prueba"})
        self.assertEqual(
            self.Parameter.l10n_do_get_figure("DO_PRUEBA", D(2026, 3, 1), other), 10.0
        )

    def test_r31_company_figures_by_company(self):
        """R9, R31: the SRL rate is a company figure; nothing is shipped."""
        value, collector = self.lookup(D(2026, 3, 1), code="DO_SRL_RATE")
        self.assertIsNone(value)
        self.assertIn("DO_SRL_RATE", collector.errors[0])
        self._company_figure("DO_SRL_RATE", 1.10, D(2025, 1, 1))
        value, collector = self.lookup(D(2026, 3, 1), code="DO_SRL_RATE")
        self.assertEqual(value, 1.10)
        figure = self.figure("DO_SRL_RATE", self.company)
        self.assertTrue(figure.l10n_do_figure)

    def test_r8_source_required(self):
        """R8: each version of a legal figure has a source."""
        with self.assertRaises(ValidationError):
            self.add(D(2026, 1, 1), "10.0", l10n_do_source=False)

    def test_r8_value_required_unless_pending(self):
        """R8: an official or provisional version has a valid value; a pending one
        has none."""
        with self.assertRaises(ValidationError):
            self.add(D(2026, 1, 1), False)
        with self.assertRaises(ValidationError):
            self.add(D(2026, 1, 1), "diez")
        with self.assertRaises(ValidationError):
            self.add(D(2026, 1, 1), "10.0", l10n_do_state="pendiente")


@tagged("post_install", "-at_install")
class TestScaleForm(DoPayrollCase):
    """R14 and Appendix B: the ISR scale as rows, stored as JSON."""

    def new_scale(self, rows, start=None):
        start = start or D(2030, 1, 1)
        figure = self.figure("DO_ISR_ESCALA")
        return self.Version.create(
            {
                "parameter_id": figure.id,
                "date_from": start,
                "l10n_do_date_to": start.replace(month=12, day=31),
                "l10n_do_source": "prueba",
                "l10n_do_bracket_ids": [(0, 0, row) for row in rows],
            }
        )

    def test_r14_rows_stored_as_json(self):
        """R14: one row per bracket (from, to, fixed amount, rate, over) gives the
        JSON value of Appendix B."""
        version = self.new_scale(
            [
                {"amount_from": 0, "amount_to": 500000, "rate": 0, "amount_over": 0},
                {
                    "amount_from": 500000,
                    "amount_to": 0,
                    "fixed_amount": 0,
                    "rate": 15,
                    "amount_over": 500000,
                },
            ]
        )
        self.assertEqual(
            json.loads(version.value),
            [
                {"hasta": 500000.0, "fijo": 0.0, "tasa": 0.0, "sobre": 0.0},
                {"hasta": None, "fijo": 0.0, "tasa": 0.15, "sobre": 500000.0},
            ],
        )
        version.l10n_do_bracket_ids[1].rate = 20
        self.assertEqual(json.loads(version.value)[1]["tasa"], 0.2)

    def test_r14_refuses_bad_scales(self):
        """Appendix B: brackets that are not ascending, overlap or leave a gap are
        refused, and only the last one is open."""
        bad_scales = {
            "gap": [
                {"amount_from": 0, "amount_to": 100, "amount_over": 0},
                {"amount_from": 200, "amount_to": 0, "rate": 15, "amount_over": 200},
            ],
            "overlap": [
                {"amount_from": 0, "amount_to": 100, "amount_over": 0},
                {"amount_from": 50, "amount_to": 0, "rate": 15, "amount_over": 50},
            ],
            "descending": [
                {"amount_from": 0, "amount_to": 100, "amount_over": 0},
                {"amount_from": 100, "amount_to": 50, "rate": 15, "amount_over": 100},
                {"amount_from": 50, "amount_to": 0, "rate": 20, "amount_over": 50},
            ],
            "closed": [
                {"amount_from": 0, "amount_to": 100, "amount_over": 0},
            ],
            "open in the middle": [
                {"amount_from": 0, "amount_to": 0, "amount_over": 0},
                {"amount_from": 0, "amount_to": 0, "rate": 15, "amount_over": 0},
            ],
        }
        for name, rows in bad_scales.items():
            with self.subTest(name), self.assertRaises(ValidationError):
                self.new_scale(rows)


@tagged("post_install", "-at_install")
class TestFigureAccess(DoPayrollCase):
    """R14: payroll managers create and edit versions; payroll officers read."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._users()

    def test_r14_officer_reads_manager_writes(self):
        smn = self.figure("DO_SMN")
        self.assertTrue(smn.with_user(self.officer).version_ids.mapped("value"))
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.Version.with_user(self.officer).create(
                {
                    "parameter_id": smn.id,
                    "date_from": D(2030, 1, 1),
                    "value": "1.0",
                    "l10n_do_source": "prueba",
                }
            )
        version = self.Version.with_user(self.manager).create(
            {
                "parameter_id": smn.id,
                "date_from": D(2030, 1, 1),
                "value": "30000.0",
                "l10n_do_source": "prueba",
            }
        )
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            version.with_user(self.officer).write({"value": "1.0"})
        version.with_user(self.manager).write({"value": "31000.0"})

    def test_r14_menu(self):
        """R14: the figures are under Payroll > Configuration."""
        menu = self.env.ref("l10n_do_payroll.menu_figures")
        self.assertEqual(
            menu.parent_id, self.env.ref("payroll.payroll_menu_configuration")
        )


@tagged("post_install", "-at_install")
class TestUsedVersions(DoPayrollCase):
    """R15, R16, R18: versions that confirmed payslips used."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        employee = cls.env["hr.employee"].create(
            {"name": "Ana Ficticia Pérez", "company_id": cls.company.id}
        )
        cls.sfs = cls.env["base.time.parameter.version"].search(
            [("code", "=", "DO_SFS_EMPLEADO"), ("date_from", "=", "2025-01-01")]
        )
        cls.payslip = cls.env["hr.payslip"].create(
            {
                "employee_id": employee.id,
                "company_id": cls.company.id,
                "date_from": D(2026, 3, 1),
                "date_to": D(2026, 3, 31),
                "l10n_do_figure_ids": [
                    (0, 0, cls.sfs._l10n_do_snapshot_values()),
                ],
            }
        )

    def confirm(self):
        self.payslip.write({"state": "done"})

    def test_r18_snapshot(self):
        """R18: the payslip keeps code, name, value, start date, state and
        source of each figure it used."""
        line = self.payslip.l10n_do_figure_ids
        self.assertEqual(
            (line.code, line.name, line.value, line.date_from, line.state),
            (
                "DO_SFS_EMPLEADO",
                "SFS, aporte del trabajador (%)",
                "3.04",
                D(2025, 1, 1),
                "oficial",
            ),
        )
        self.assertTrue(line.source)
        self.assertEqual(line.version_id, self.sfs)

    def test_r15_used_version_locked(self):
        """R15 (test 10): a version used by a confirmed payslip cannot be changed
        or deleted; the error names how many confirmed payslips used it."""
        self.sfs.write({"value": "3.04"})  # a draft payslip does not lock it
        self.confirm()
        self.assertEqual(self.sfs.l10n_do_payslip_count, 1)
        for values in (
            {"value": "3.05"},
            {"date_from": D(2025, 2, 1)},
            {"l10n_do_state": "provisional"},
            {"l10n_do_date_to": D(2026, 12, 31)},
        ):
            with self.subTest(values=values):
                with self.assertRaisesRegex(UserError, "1"):
                    self.sfs.write(values)
        with self.assertRaisesRegex(UserError, "1"):
            self.sfs.unlink()
        # Its review date and note are not part of the value.
        self.sfs.write({"l10n_do_review_date": D(2027, 1, 1), "l10n_do_note": "ok"})

    def test_r16_new_version_in_confirmed_period(self):
        """R16 (test 10): a new version starting on or before the end of a period
        with confirmed payslips is saved, with the number of those payslips and a
        way to list them; the payslips do not change."""
        self.confirm()
        figure = self.sfs.parameter_id
        values = {"parameter_id": figure.id, "value": "3.10", "l10n_do_source": "x"}
        later = self.Version.create(dict(values, date_from=D(2026, 4, 1)))
        self.assertEqual(later.l10n_do_affected_payslip_count, 0)
        version = self.Version.create(dict(values, date_from=D(2026, 3, 1)))
        self.assertEqual(version.l10n_do_affected_payslip_count, 1)
        action = version.action_l10n_do_affected_payslips()
        self.assertEqual(self.env["hr.payslip"].search(action["domain"]), self.payslip)
        self.assertEqual(self.payslip.l10n_do_figure_ids.value, "3.04")
