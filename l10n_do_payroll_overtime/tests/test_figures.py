# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R39 of specs/l10n_do_payroll_statutory_pay.md (issue #347): the numbers of
the law the hours sheets use are dated figures with their source, and the gap
that joins intervals into one shift is a company setting, not a figure; with
acceptance tests C15 and C16. Money is compared to the cent."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoOvertimeCase
from .test_overtime import C1, C3, C8

# R39: code -> value of the version shipped from 2025-01-01, and the article of
# the Labour Code its source names.
SHIPPED = {
    "DO_HEX_RECARGO": (35.0, "art. 203, ordinal 1"),
    "DO_HEX_RECARGO_ALTO": (100.0, "art. 203, ordinal 2"),
    "DO_HEX_UMBRAL_ALTO": (68.0, "art. 203, ordinal 2"),
    "DO_NOCT_RECARGO": (15.0, "art. 204"),
    "DO_NOCHE_INICIO": (21.0, "art. 149"),
    "DO_NOCHE_FIN": (7.0, "art. 149"),
    "DO_NOCT_JORNADA_HORAS": (3.0, "art. 149"),
    "DO_DESCANSO_SEMANAL_HORAS": (36.0, "arts. 163 y 164"),
    "DO_HEX_TOPE_TRIMESTRE": (80.0, "art. 155"),
}


@tagged("post_install", "-at_install")
class TestFigures(DoOvertimeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Parameter = cls.env["base.time.parameter"]

    def new_version(self, code, start, value):
        """A payroll manager's new version of a figure (H3 section B)."""
        parameter = self.Parameter.search(
            [("code", "=", code), ("company_id", "=", False)]
        )
        return self.env["base.time.parameter.version"].create(
            {
                "parameter_id": parameter.id,
                "date_from": start,
                "value": str(float(value)),
                "l10n_do_source": "Ley de prueba",
            }
        )

    def test_r39_figures_shipped(self):
        """R39: each number of the law is a Dominican legal figure with a
        version from 2025-01-01, its value and its source in the Labour Code."""
        for code, (value, article) in SHIPPED.items():
            with self.subTest(code=code):
                parameter = self.Parameter.search(
                    [("code", "=", code), ("company_id", "=", False)]
                )
                self.assertEqual(len(parameter), 1)
                self.assertTrue(parameter.l10n_do_figure)
                version = parameter.version_ids
                self.assertEqual(len(version), 1)
                self.assertEqual(version.date_from, D(2025, 1, 1))
                self.assertEqual(version.l10n_do_state, "oficial")
                self.assertIn("Código de Trabajo", version.l10n_do_source)
                self.assertIn(article, version.l10n_do_source)
                self.assertEqual(
                    self.Parameter.l10n_do_get_figure(
                        code, D(2026, 3, 2), self.company
                    ),
                    value,
                )
        # Loading again adds nothing.
        count = self.env["base.time.parameter.version"].search_count([])
        self.Parameter._l10n_do_load_overtime_figures()
        self.assertEqual(
            self.env["base.time.parameter.version"].search_count([]), count
        )

    def test_c15_new_version_of_a_figure(self):
        """C15 (R39, R43): DO_HEX_RECARGO at 50 from 2026-07-01: the week of C8
        gives June 4 × 250.00 × 1.35 = 1,350.00 and July 6 × 250.00 × 1.50 =
        2,250.00; the hours keep their item DO_HEX35."""
        self.new_version("DO_HEX_RECARGO", D(2026, 7, 1), 50)
        self.sheet(self.eva, D(2026, 6, 29), C8)
        june = self.payslip(self.eva, 2026, 6)
        july = self.payslip(self.eva, 2026, 7)
        self.assertAmounts(june, {"DO_HEX35": 1350.00})
        self.assertAmounts(july, {"DO_HEX35": 2250.00})
        self.assertEqual(
            [(d.hours, d.factor) for d in july.l10n_do_hours_detail_ids],
            [(6.0, 1.5)],
        )
        self.assertIn("DO_HEX_RECARGO", july.l10n_do_figure_ids.mapped("code"))

    def test_c15_missing_figure(self):
        """C15 (R39): when the version of DO_HEX_UMBRAL_ALTO in force ends on
        2026-02-28, a sheet of March names the missing figure, classifies no
        hours and cannot be approved, and the March payslip stops naming it."""
        approved = self.sheet(self.eva, D(2026, 3, 2), C1)
        version = self.Parameter.search(
            [("code", "=", "DO_HEX_UMBRAL_ALTO"), ("company_id", "=", False)]
        ).version_ids
        version.l10n_do_date_to = D(2026, 2, 28)
        draft = self.sheet(self.eva, D(2026, 3, 9), C1, approve=False)
        self.assertIn("DO_HEX_UMBRAL_ALTO", draft.figure_errors)
        self.assertFalse(draft.result_ids)
        self.assertEqual(draft.overtime_35_hours, 0.0)
        with self.assertRaises(UserError) as error:
            draft.action_approve()
        self.assertIn("DO_HEX_UMBRAL_ALTO", str(error.exception))
        self.assertEqual(draft.state, "borrador")
        self.assertEqual(approved.state, "aprobada")
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        self.assertIn("DO_HEX_UMBRAL_ALTO", self.compute_error(slip))

    def test_r48_quarter_limit_is_a_figure(self):
        """R39, R48: with DO_HEX_TOPE_TRIMESTRE at 20 from 2026-01-01, the 28
        overtime hours of C3's week exceed the limit: H-W1 names 28 and 20."""
        self.new_version("DO_HEX_TOPE_TRIMESTRE", D(2026, 1, 1), 20)
        sheet = self.sheet(self.eva, D(2026, 3, 16), C3)
        message = (
            "Eva Turnos Rosario suma 28 horas extraordinarias en el trimestre; el "
            "límite es de 20 (CT art. 155)."
        )
        self.assertEqual(sheet.with_context(lang="es_DO").quarter_warning, message)
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        slip.with_context(lang="es_DO").compute_sheet()
        self.assertEqual(self.checks(slip, "H-W1").mapped("message"), [message])

    def test_r44_night_time_is_a_figure(self):
        """R39, R44: with night time from 22:00 (DO_NOCHE_INICIO 22 from
        2026-03-09), C4's Tuesday 17:00 to Wednesday 01:00 has 3 night hours and
        Thursday 14:00-22:00 none: ``por_hora`` pays 3 × 250.00 × 0.15 =
        112.50."""
        self.new_version("DO_NOCHE_INICIO", D(2026, 3, 9), 22)
        self.use("D15", "por_hora")
        self.sheet(
            self.nico, D(2026, 3, 9), [(1, "17:00", "01:00"), (3, "14:00", "22:00")]
        )
        slip = self.payslip(self.nico, 2026, 3)
        self.assertAmounts(slip, {"DO_NOCT": 112.50})

    def test_r41_weekly_rest_is_a_figure(self):
        """R39, R41: with a weekly rest of 24 hours (DO_DESCANSO_SEMANAL_HORAS
        from 2026-03-09), the rest of the week of 2026-03-09 ends on Sunday at
        12:00: Sunday 08:00-12:00 is weekly-rest time, 13:00-15:00 is working
        time."""
        self.new_version("DO_DESCANSO_SEMANAL_HORAS", D(2026, 3, 9), 24)
        sheet = self.sheet(
            self.eva,
            D(2026, 3, 9),
            [(6, "08:00", "12:00"), (6, "13:00", "15:00")],
            approve=False,
        )
        kinds = {}
        for result in sheet.result_ids:
            kinds[result.kind] = kinds.get(result.kind, 0.0) + result.hours
        self.assertEqual(kinds, {"rest": 4.0})
        self.assertEqual(sheet.working_week_hours, 2.0)

    def test_c16_shift_gap_setting(self):
        """C16 (R39, R44, D15): Nico, Thursday 2026-03-12 18:00-21:30 and
        23:00-02:00, ``por_jornada``. With the 2-hour gap they are one shift
        with 3.5 night hours: DO_NOCT 6.5 × 250.00 × 0.15 = 243.75. With the
        company's gap at 1 hour, two shifts: only the second gets it, 3 ×
        250.00 × 0.15 = 112.50."""
        self.assertEqual(self.company.l10n_do_shift_gap_hours, 2.0)
        self.use("D15", "por_jornada")
        self.sheet(
            self.nico, D(2026, 3, 9), [(3, "18:00", "21:30"), (3, "23:00", "02:00")]
        )
        slip = self.payslip(self.nico, 2026, 3)
        self.assertAmounts(slip, {"DO_NOCT": 243.75})
        self.company.l10n_do_shift_gap_hours = 1.0
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_NOCT": 112.50})

    def test_r39_shift_gap_on_the_settings_page(self):
        """R39: the payroll settings page shows the company's shift gap, saves
        it, says it is not a number of the law, and refuses a negative one."""
        Setup = self.env["l10n_do.payroll.setup"].with_user(self.manager)
        action = Setup.action_open()
        setup = Setup.browse(action["res_id"])
        self.assertEqual(setup.shift_gap_hours, 2.0)
        self.assertIn(
            "not a number of the law",
            setup._fields["shift_gap_hours"].get_description(self.env)["help"],
        )
        setup.shift_gap_hours = 1.5
        setup.action_apply()
        self.assertEqual(self.company.l10n_do_shift_gap_hours, 1.5)
        with self.assertRaises(ValidationError):
            self.company.l10n_do_shift_gap_hours = -1.0
        arch = self.es["l10n_do.payroll.setup"].get_view(
            self.es.ref("l10n_do_payroll.setup_view_form").id
        )["arch"]
        self.assertIn("no es un número de la ley", arch)
