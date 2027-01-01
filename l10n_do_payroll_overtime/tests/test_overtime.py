# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section C of specs/l10n_do_payroll_statutory_pay.md: hours sheets, kinds of
time, overtime tiers, night, holiday and weekly-rest work, and their payslip
lines (R40-R47, R12), with acceptance tests C1-C9, C11 and C12. Eva's hourly
rate is 47,660.00 ÷ 23.83 ÷ 8 = 250.00. Money is compared to the cent."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import REGULAR_WEEK, DoOvertimeCase

# C1: Monday to Wednesday 08:00-12:00 and 13:00-19:00, Thursday and Friday
# 08:00-12:00 and 13:00-17:00, Saturday 08:00-12:00 (50 hours).
C1 = (
    [
        (day, s, e)
        for day in range(3)
        for s, e in (("08:00", "12:00"), ("13:00", "19:00"))
    ]
    + [
        (day, s, e)
        for day in (3, 4)
        for s, e in (("08:00", "12:00"), ("13:00", "17:00"))
    ]
    + [(5, "08:00", "12:00")]
)
# C2: Monday 08:00-12:00 and 13:00-21:00, Tuesday 08:00-12:00, Wednesday to
# Friday 8 hours, Saturday 4 hours (44 hours).
C2 = (
    [(0, "08:00", "12:00"), (0, "13:00", "21:00"), (1, "08:00", "12:00")]
    + [
        (day, s, e)
        for day in (2, 3, 4)
        for s, e in (("08:00", "12:00"), ("13:00", "17:00"))
    ]
    + [(5, "08:00", "12:00")]
)
# C3: Monday to Friday 07:00-12:00 and 12:30-21:00, Saturday 07:00-11:30.
C3 = [
    (day, s, e) for day in range(5) for s, e in (("07:00", "12:00"), ("12:30", "21:00"))
] + [(5, "07:00", "11:30")]
# C5: Monday 08:00-12:00 and 13:00-23:00, Tuesday to Friday 8 hours,
# Saturday 4 hours.
C5 = (
    [(0, "08:00", "12:00"), (0, "13:00", "23:00")]
    + [
        (day, s, e)
        for day in (1, 2, 3, 4)
        for s, e in (("08:00", "12:00"), ("13:00", "17:00"))
    ]
    + [(5, "08:00", "12:00")]
)
# C8: Monday to Friday 08:00-12:00 and 13:00-19:00, Saturday 08:00-12:00.
C8 = [
    (day, s, e) for day in range(5) for s, e in (("08:00", "12:00"), ("13:00", "19:00"))
] + [(5, "08:00", "12:00")]


@tagged("post_install", "-at_install")
class TestOvertime(DoOvertimeCase):
    def test_c01_weekly_and_daily_excess_agree(self):
        """C1 (R6, R42, R43): 50 hours, W = D = 6: 6 hours DO_HEX35 = 2,025.00,
        with either D14 option and without needing D14."""
        sheet = self.sheet(self.eva, D(2026, 3, 2), C1)
        self.assertEqual(sheet.worked_hours, 50.0)
        self.assertEqual(self.hours_by_code(sheet), {"DO_HEX35": 6.0})
        self.assertFalse(sheet.pending_decisions)
        slip = self.payslip(self.eva, 2026, 3)
        self.assertAmounts(slip, {"DO_HEX35": 2025.00, "DO_HEX100": None})
        self.assertEqual(self.detail(slip, "DO_HEX35"), [(6.0, 250.0, 2025.00)])
        self.assertNotIn("D14", slip.l10n_do_decision_ids.mapped("code"))
        for option in ("semanal", "diaria_y_semanal"):
            with self.subTest(option=option):
                self.use("D14", option)
                slip.compute_sheet()
                self.assertAmounts(slip, {"DO_HEX35": 2025.00})

    def test_c02_daily_excess_needs_d14(self):
        """C2 (R42, D14): 44 hours with a 12-hour Monday: D = 4 > W = 0, so the
        March payslip stops naming D14. ``semanal``: no overtime;
        ``diaria_y_semanal``: 4 hours on Monday = 1,350.00."""
        sheet = self.sheet(self.eva, D(2026, 3, 9), C2)
        self.assertEqual(sheet.worked_hours, 44.0)
        self.assertEqual(sheet.pending_decisions, "D14")
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        self.assertIn("D14", self.compute_error(slip))
        self.use("D14", "semanal")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_HEX35": None})
        self.use("D14", "diaria_y_semanal")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_HEX35": 1350.00})
        self.assertEqual(
            slip.l10n_do_decision_ids.filtered(lambda d: d.code == "D14").option_code,
            "diaria_y_semanal",
        )
        # The hours are Monday's 17:00-21:00.
        sheet.action_draft()
        sheet.action_approve()
        monday = sheet.result_ids.filtered(lambda r: r.code == "DO_HEX35")
        self.assertEqual(monday.mapped("date"), [D(2026, 3, 9)])
        self.assertEqual(sum(monday.mapped("hours")), 4.0)

    def test_c03_tiers(self):
        """C3 (R43; survey Example D): 72 hours: 24 DO_HEX35 = 8,100.00 and the
        latest 4 (Friday 17:30-21:00, Saturday 11:00-11:30) DO_HEX100 =
        2,000.00; total 10,100.00."""
        sheet = self.sheet(self.eva, D(2026, 3, 16), C3)
        self.assertEqual(sheet.worked_hours, 72.0)
        self.assertEqual(
            self.hours_by_code(sheet), {"DO_HEX35": 24.0, "DO_HEX100": 4.0}
        )
        top = sheet.result_ids.filtered(lambda r: r.code == "DO_HEX100")
        self.assertEqual(
            sorted((r.date, round(r.hours, 2)) for r in top),
            [(D(2026, 3, 20), 3.5), (D(2026, 3, 21), 0.5)],
        )
        slip = self.payslip(self.eva, 2026, 3)
        self.assertAmounts(slip, {"DO_HEX35": 8100.00, "DO_HEX100": 2000.00})

    def test_c04_night_shift_needs_d15(self):
        """C4 (R44, D15): Nico, Tuesday 17:00 to Wednesday 01:00 (4 night hours)
        and Thursday 14:00-22:00 (1 night hour), no overtime: the payslip stops
        naming D15; ``por_hora``: 5 hours, DO_NOCT 187.50; ``por_jornada``: only
        Tuesday's shift, 8 hours, DO_NOCT 300.00."""
        sheet = self.sheet(
            self.nico, D(2026, 3, 9), [(1, "17:00", "01:00"), (3, "14:00", "22:00")]
        )
        self.assertEqual(sheet.worked_hours, 16.0)
        self.assertEqual(sheet.pending_decisions, "D15")
        slip = self.payslip(self.nico, 2026, 3, compute=False)
        self.assertIn("D15", self.compute_error(slip))
        self.use("D15", "por_hora")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_NOCT": 187.50, "DO_HEX35": None})
        self.assertEqual(self.detail(slip, "DO_NOCT"), [(5.0, 250.0, 187.50)])
        self.use("D15", "por_jornada")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_NOCT": 300.00})
        self.assertEqual(self.detail(slip, "DO_NOCT"), [(8.0, 250.0, 300.00)])

    def test_c05_night_on_overtime(self):
        """C5 (R42, R44, R11): the overtime is Monday 17:00-23:00, one shift with
        2 night hours: DO_HEX35 2,025.00; ``por_hora`` adds DO_NOCT_HEX
        2 × 250.00 × 0.15 = 75.00; ``por_jornada`` nothing."""
        self.sheet(self.eva, D(2026, 3, 23), C5)
        self.use("D15", "por_hora")
        slip = self.payslip(self.eva, 2026, 3)
        self.assertAmounts(
            slip, {"DO_HEX35": 2025.00, "DO_NOCT_HEX": 75.00, "DO_NOCT": None}
        )
        self.use("D15", "por_jornada")
        slip.compute_sheet()
        self.assertAmounts(
            slip, {"DO_HEX35": 2025.00, "DO_NOCT_HEX": None, "DO_NOCT": None}
        )

    def test_c06_holiday(self):
        """C6 (R41, R45, D16): Thursday 2026-06-04 is a holiday: 8 holiday
        hours, no overtime (36 working-week hours on a 36-hour week); the June
        payslip stops naming D16; ``doble`` 4,000.00, ``recargo`` 2,000.00."""
        intervals = [item for item in REGULAR_WEEK]
        sheet = self.sheet(self.eva, D(2026, 6, 1), intervals)
        self.assertEqual(sheet.working_week_hours, 36.0)
        self.assertEqual(sheet.scheduled_hours, 36.0)
        self.assertEqual(self.hours_by_code(sheet), {"DO_FERIADO": 8.0})
        slip = self.payslip(self.eva, 2026, 6, compute=False)
        self.assertIn("D16", self.compute_error(slip))
        self.use("D16", "doble")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_FERIADO": 4000.00, "DO_HEX35": None})
        self.use("D16", "recargo")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_FERIADO": 2000.00})

    def test_c07_weekly_rest(self):
        """C7 (R46, D17): Sunday 2026-03-15 08:00-12:00: the sheet is not
        approved until the worker's choice is recorded (H-E2). ``pago``:
        DO_DESCANSO ``doble`` 2,000.00, ``recargo`` 1,000.00;
        ``descanso_compensatorio``: nothing, information H-I1."""
        sheet = self.sheet(
            self.eva,
            D(2026, 3, 9),
            REGULAR_WEEK + [(6, "08:00", "12:00")],
            approve=False,
        )
        self.assertEqual(self.hours_by_code(sheet), {"DO_DESCANSO": 4.0})
        with self.assertRaises(UserError) as error:
            sheet.with_context(lang="es_DO").action_approve()
        self.assertEqual(
            str(error.exception),
            "Registre la elección de Eva Turnos Rosario para el trabajo en su "
            "descanso semanal del 15/03/2026: pago o descanso compensatorio (CT "
            "art. 164).",
        )
        self.assertEqual(sheet.state, "borrador")
        sunday = sheet.line_ids.filtered(lambda line: line.date == D(2026, 3, 15))
        sunday.rest_choice = "pago"
        sheet.action_approve()
        self.assertEqual(sheet.state, "aprobada")
        self.assertEqual(sheet.approved_by_id, self.env.user)
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        self.assertIn("D17", self.compute_error(slip))
        self.use("D17", "doble")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_DESCANSO": 2000.00})
        self.use("D17", "recargo")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_DESCANSO": 1000.00})
        sheet.action_draft()
        sunday.rest_choice = "descanso_compensatorio"
        sheet.action_approve()
        slip.with_context(lang="es_DO").compute_sheet()
        self.assertAmounts(slip, {"DO_DESCANSO": None})
        self.assertEqual(
            self.checks(slip, "H-I1").mapped("message"),
            ["Descanso compensatorio elegido por el trabajador por el 15/03/2026."],
        )

    def test_c08_week_across_two_months(self):
        """C8 (R42, R47): the week of 2026-06-29 (54 hours) gives June 29-30
        4 hours = 1,350.00 and July 1-3 6 hours = 2,025.00; with a raise to
        52,426.00 from 2026-07-01 (hourly 275.00) July pays 2,227.50 and June
        is unchanged. Each payslip links only its own days' intervals; the
        sheet is paid when both are confirmed."""
        sheet = self.sheet(self.eva, D(2026, 6, 29), C8)
        self.assertEqual(sheet.worked_hours, 54.0)
        self.assertEqual(self.hours_by_code(sheet), {"DO_HEX35": 10.0})
        june = self.payslip(self.eva, 2026, 6)
        july = self.payslip(self.eva, 2026, 7)
        self.assertAmounts(june, {"DO_HEX35": 1350.00})
        self.assertAmounts(july, {"DO_HEX35": 2025.00})
        self.assertEqual(
            set(june.l10n_do_hours_line_ids.mapped("date")),
            {D(2026, 6, 29), D(2026, 6, 30)},
        )
        self.assertEqual(len(july.l10n_do_hours_line_ids), 7)
        july.action_payslip_cancel()
        self.eva.create_version({"date_version": D(2026, 7, 1), "wage": 52426.0})
        june.compute_sheet()
        self.assertAmounts(june, {"DO_HEX35": 1350.00})
        july = self.payslip(self.eva, 2026, 7)
        self.assertAmounts(july, {"DO_HEX35": 2227.50})
        self.assertEqual(self.detail(july, "DO_HEX35"), [(6.0, 275.0, 2227.50)])
        june.action_payslip_done()
        self.assertEqual(sheet.state, "aprobada", "July's days are not paid yet")
        july.action_payslip_done()
        self.assertEqual(sheet.state, "pagada")

    def test_c08_raise_in_the_middle_of_a_period(self):
        """R47: a raise from Thursday 2026-07-02 splits the July hours of the
        week of 2026-06-29 into one line per hourly rate: July 1 (2 hours) at
        250.00 = 675.00 and July 2-3 (4 hours) at 275.00 = 1,485.00."""
        self.sheet(self.eva, D(2026, 6, 29), C8)
        self.eva.create_version({"date_version": D(2026, 7, 2), "wage": 52426.0})
        july = self.payslip(self.eva, 2026, 7)
        self.assertEqual(
            self.detail(july, "DO_HEX35"),
            [(2.0, 250.0, 675.00), (4.0, 275.0, 1485.00)],
        )
        lines = july.line_ids.filtered(lambda line: line.code == "DO_HEX35")
        self.assertEqual(sorted(round(x.total, 2) for x in lines), [675.00, 1485.00])

    def test_r47_week_across_two_fortnights(self):
        """R47: on fortnightly pay (D10 ``proporcional``), the week of
        2026-04-13 with C8's hours gives the first fortnight its Monday to
        Wednesday (6 hours = 2,025.00) and the second its Thursday and Friday
        (4 hours = 1,350.00)."""
        self.eva.version_id.write(
            {
                "schedule_pay": "bi-monthly",
                "struct_id": self.company.l10n_do_payroll_structure("fortnightly").id,
            }
        )
        self.use("D10", "proporcional")
        self.sheet(self.eva, D(2026, 4, 13), C8)
        first = self.payslip_for(self.eva, D(2026, 4, 1), D(2026, 4, 15))
        self.assertAmounts(first, {"DO_HEX35": 2025.00})
        first.action_payslip_done()
        second = self.payslip_for(self.eva, D(2026, 4, 16), D(2026, 4, 30))
        self.assertAmounts(second, {"DO_HEX35": 1350.00})

    def test_c09_payslip_with_overtime(self):
        """C9 (R47, R11; survey Example D): Eva's March payslip with C1's week:
        DO_HEX35 2,025.00 outside the TSS base; SFS 1,448.86; AFP 1,367.84;
        ISR 1,827.50 with either D6 option; net 45,040.80."""
        self.sheet(self.eva, D(2026, 3, 2), C1)
        slip = self.payslip(self.eva, 2026, 3)
        expected = {
            "DO_SAL": 47660.00,
            "DO_HEX35": 2025.00,
            "DO_BASE_TSS": 47660.00,
            "DO_SFS": 1448.86,
            "DO_AFP": 1367.84,
            "DO_ISR": 1827.50,
            "DO_NETO": 45040.80,
        }
        self.assertAmounts(slip, expected)
        self.use("D6", "marginal")
        slip.compute_sheet()
        self.assertAmounts(slip, expected)

    def test_c11_draft_sheet_and_typed_hours(self):
        """C11 (R47): a draft sheet for a week of March: the March payslip warns
        H-W3 and pays no overtime from it. A typed DO_HEX35 input of 10 hours
        replaces an approved sheet (10 × 250.00 × 1.35 = 3,375.00) with
        warning H-W2."""
        sheet = self.sheet(self.eva, D(2026, 3, 2), C1, approve=False)
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        slip.with_context(lang="es_DO").compute_sheet()
        self.assertAmounts(slip, {"DO_HEX35": None})
        self.assertEqual(
            self.checks(slip, "H-W3").mapped("message"),
            [
                "La hoja de horas de Eva Turnos Rosario de la semana del 02/03/2026 "
                "no está aprobada y no se pagó."
            ],
        )
        sheet.action_approve()
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_HEX35": 2025.00})
        self.assertFalse(self.checks(slip, "H-W3"))
        slip.action_payslip_cancel()
        typed = self.payslip(self.eva, 2026, 3, inputs={"DO_HEX35": 10}, compute=False)
        typed.with_context(lang="es_DO").compute_sheet()
        self.assertAmounts(typed, {"DO_HEX35": 3375.00})
        self.assertEqual(
            self.checks(typed, "H-W2").mapped("message"),
            [
                "Las horas extraordinarias escritas a mano reemplazan la hoja de "
                "horas de la semana del 02/03/2026."
            ],
        )

    def test_c12_typed_sheet_equals_attendance_sheet(self):
        """C12 (R40): a typed sheet with C1's intervals gives the same lines as
        the sheet made from the same attendances."""
        monday = D(2026, 3, 2)
        for values in self.lines(monday, C1):
            self.env["hr.attendance"].create(
                {
                    "employee_id": self.nico.id,
                    "check_in": values["start"],
                    "check_out": values["end"],
                }
            )
        loaded = self.Sheet.create({"employee_id": self.nico.id, "week_start": monday})
        loaded.action_load_attendances()
        self.assertEqual(set(loaded.line_ids.mapped("source")), {"attendance"})
        typed = self.sheet(self.eva, monday, C1, approve=False)
        self.assertEqual(set(typed.line_ids.mapped("source")), {"typed"})

        def rows(sheet):
            return sorted(
                (r.date, r.kind, r.code, round(r.hours, 2)) for r in sheet.result_ids
            )

        def intervals(sheet):
            return sorted((line.start, line.end, line.date) for line in sheet.line_ids)

        self.assertEqual(rows(loaded), rows(typed))
        self.assertEqual(intervals(loaded), intervals(typed))
        self.assertEqual(loaded.worked_hours, typed.worked_hours)

    def test_r12_pay_items(self):
        """R12, Appendix B: the items' flags, their Spanish names and their
        place in both Dominican structures, as inputs too (H3 R101)."""
        expected = {
            "DO_HEX35": ("no", "no", "taxable", "yes", "no", "other"),
            "DO_HEX100": ("no", "no", "taxable", "yes", "no", "other"),
            "DO_NOCT": ("yes", "yes", "taxable", "no", "yes", "salary"),
            "DO_NOCT_HEX": ("no", "no", "taxable", "yes", "no", "other"),
            "DO_FERIADO": ("no", "no", "taxable", "yes", "no", "other"),
            "DO_DESCANSO": ("no", "no", "taxable", "yes", "no", "other"),
        }
        names = {
            "DO_HEX35": "Horas extraordinarias (35 %)",
            "DO_HEX100": "Horas extraordinarias sobre 68 horas (100 %)",
            "DO_NOCT": "Aumento por trabajo nocturno",
            "DO_NOCT_HEX": "Aumento nocturno en horas extraordinarias",
            "DO_FERIADO": "Trabajo en día feriado",
            "DO_DESCANSO": "Trabajo en el descanso semanal",
        }
        monthly = self.payslip(self.eva, 2026, 3, compute=False)
        self.eva.version_id.write(
            {
                "schedule_pay": "bi-monthly",
                "struct_id": self.company.l10n_do_payroll_structure("fortnightly").id,
            }
        )
        fortnightly = self.payslip_for(
            self.eva, D(2026, 4, 1), D(2026, 4, 15), compute=False
        )
        self.assertEqual(fortnightly.struct_id.l10n_do_kind, "fortnightly")
        for kind, slip in (("monthly", monthly), ("fortnightly", fortnightly)):
            rules = slip.with_context(lang="es_DO")._get_salary_rules()
            self.assertNotIn(
                "DO_HEX35",
                slip.struct_id.rule_ids.mapped("code"),
                "the structure's own rules are left as l10n_do_payroll ships them",
            )
            for code, flags in expected.items():
                with self.subTest(kind=kind, code=code):
                    rule = rules.filtered(lambda r, code=code: r.code == code)
                    self.assertEqual(len(rule), 1)
                    self.assertEqual(
                        (
                            rule.l10n_do_tss_base,
                            rule.l10n_do_infotep_base,
                            rule.l10n_do_isr,
                            rule.l10n_do_irregular,
                            rule.l10n_do_ordinary,
                            rule.l10n_do_tss_field,
                        ),
                        flags,
                    )
                    self.assertEqual(rule.name, names[code])
                    self.assertIn(code, rule.input_ids.mapped("code"))
        self.company._l10n_do_payroll_map_accounts()
        rule = self.env.ref("l10n_do_payroll_overtime.rule_do_hex35").with_company(
            self.company
        )
        self.assertEqual(rule.account_debit.code, "61011300")


@tagged("post_install", "-at_install")
class TestHoursThatGoWrong(DoOvertimeCase):
    """The cases the issue names: a shift across midnight, a week split by two
    payslips (C8 above), a forgotten check-out, a holiday on a rest day and
    attendance corrected after the payslip was confirmed."""

    def test_shift_across_midnight(self):
        """R40, R42, R44: Tuesday 22:00 to Wednesday 06:00 from attendance is one
        interval of Tuesday: 8 hours of Tuesday's schedule (no daily excess on
        Wednesday, so no D14), 8 night hours in one night shift (the same for
        both D15 options): DO_NOCT 8 × 250.00 × 0.15 = 300.00."""
        monday = D(2026, 3, 9)
        for offset, start, end in [item for item in REGULAR_WEEK if item[0] != 1] + [
            (1, "22:00", "06:00")
        ]:
            self.attend(self.eva, D(2026, 3, 9 + offset), start, end)
        sheet = self.Sheet.create({"employee_id": self.eva.id, "week_start": monday})
        sheet.action_load_attendances()
        night = sheet.line_ids.filtered(lambda line: line.duration == 8.0)
        self.assertEqual(night.date, D(2026, 3, 10))
        self.assertEqual(sheet.worked_hours, 44.0)
        self.assertEqual(self.hours_by_code(sheet), {"DO_NOCT": 8.0})
        self.assertFalse(sheet.pending_decisions)
        sheet.action_approve()
        slip = self.payslip(self.eva, 2026, 3)
        self.assertAmounts(slip, {"DO_NOCT": 300.00, "DO_HEX35": None})

    def test_shift_across_the_end_of_the_week(self):
        """R40: Sunday 22:00 to Monday 06:00 is cut at Sunday 24:00: the first
        two hours are in the week of Sunday (weekly rest), the other six in the
        next week, on Monday."""
        self.attend(self.eva, D(2026, 3, 15), "22:00", "06:00")
        first = self.Sheet.create(
            {"employee_id": self.eva.id, "week_start": D(2026, 3, 9)}
        )
        second = self.Sheet.create(
            {"employee_id": self.eva.id, "week_start": D(2026, 3, 16)}
        )
        (first | second).action_load_attendances()
        self.assertEqual(first.line_ids.duration, 2.0)
        self.assertEqual(first.line_ids.date, D(2026, 3, 15))
        self.assertEqual(second.line_ids.duration, 6.0)
        self.assertEqual(second.line_ids.date, D(2026, 3, 16))
        self.assertEqual(self.hours_by_code(first)["DO_DESCANSO"], 2.0)
        self.assertNotIn("DO_DESCANSO", self.hours_by_code(second))

    def test_shift_across_midnight_into_a_holiday(self):
        """R41: Wednesday 2026-06-03 22:00 to the holiday of Thursday 06:00: the
        two hours before midnight are working-week time, the six after are
        holiday time, all of them Wednesday's shift."""
        sheet = self.sheet(
            self.eva, D(2026, 6, 1), [(2, "22:00", "06:00")], approve=False
        )
        holiday = sheet.result_ids.filtered(lambda r: r.code == "DO_FERIADO")
        self.assertEqual(sum(holiday.mapped("hours")), 6.0)
        self.assertEqual(holiday.mapped("date"), [D(2026, 6, 3)])

    def test_forgotten_check_out(self):
        """R40: an attendance without check-out is not in the sheet, which says
        so; once the check-out is recorded, loading again takes it."""
        monday = D(2026, 3, 9)
        for offset, start, end in REGULAR_WEEK[:-1]:
            self.attend(self.eva, D(2026, 3, 9 + offset), start, end)
        forgotten = self.attend(self.eva, D(2026, 3, 14), "08:00")
        sheet = self.Sheet.create({"employee_id": self.eva.id, "week_start": monday})
        sheet.action_load_attendances()
        self.assertEqual(len(sheet.line_ids), 10)
        self.assertEqual(sheet.worked_hours, 40.0)
        self.assertEqual(
            sheet.with_context(lang="es_DO").open_attendance_note,
            "La asistencia que empieza el 14/03/2026 08:00 no tiene salida: no "
            "está en la hoja. Registre la salida en Asistencias y cárguelas de "
            "nuevo, o escriba el intervalo.",
        )
        forgotten.check_out = forgotten.check_in.replace(hour=16)  # 12:00 local
        sheet.action_load_attendances()
        self.assertEqual(len(sheet.line_ids), 11)
        self.assertEqual(sheet.worked_hours, 44.0)
        self.assertFalse(sheet.open_attendance_note)

    def test_holiday_on_the_weekly_rest(self):
        """R41: a public holiday on Sunday is weekly-rest time: work on it is
        DO_DESCANSO with the worker's choice, never DO_FERIADO, and the week's
        schedule keeps its 44 hours."""
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Feriado de prueba en domingo",
                "calendar_id": self.calendar.id,
                "company_id": self.company.id,
                "date_from": "2026-03-15 04:00:00",
                "date_to": "2026-03-16 03:59:59",
            }
        )
        sheet = self.sheet(
            self.eva,
            D(2026, 3, 9),
            REGULAR_WEEK + [(6, "08:00", "12:00")],
            choices={6: "pago"},
        )
        self.assertEqual(sheet.scheduled_hours, 44.0)
        self.assertEqual(self.hours_by_code(sheet), {"DO_DESCANSO": 4.0})
        self.use("D17", "doble")
        slip = self.payslip(self.eva, 2026, 3)
        self.assertAmounts(slip, {"DO_DESCANSO": 2000.00, "DO_FERIADO": None})
        self.assertNotIn("D16", slip.l10n_do_decision_ids.mapped("code"))

    def test_attendance_corrected_after_confirmation(self):
        """R40: once a confirmed payslip used a sheet, correcting an attendance
        changes neither the sheet nor the payslip; the sheet cannot go back to
        draft nor be loaded again."""
        monday = D(2026, 3, 2)
        attendances = self.env["hr.attendance"]
        for offset, start, end in C1:
            attendances |= self.attend(self.eva, D(2026, 3, 2 + offset), start, end)
        sheet = self.Sheet.create({"employee_id": self.eva.id, "week_start": monday})
        sheet.action_load_attendances()
        sheet.action_approve()
        slip = self.payslip(self.eva, 2026, 3)
        slip.action_payslip_done()
        self.assertEqual(sheet.state, "pagada")
        before = sorted((line.start, line.end) for line in sheet.line_ids)
        attendances[-1].check_out = attendances[-1].check_out.replace(hour=20)
        self.assertEqual(
            sorted((line.start, line.end) for line in sheet.line_ids), before
        )
        self.assertAmounts(slip, {"DO_HEX35": 2025.00})
        with self.assertRaises(UserError):
            sheet.action_draft()
        with self.assertRaises(UserError):
            sheet.action_load_attendances()
        with self.assertRaises(UserError):
            sheet.line_ids[:1].end = sheet.line_ids[:1].end.replace(hour=22)

    def test_r40_states(self):
        """R40: an approved sheet goes back to draft while no confirmed payslip
        used it; a draft sheet is replaced by loading attendances; an approved
        sheet's intervals are not edited."""
        sheet = self.sheet(self.eva, D(2026, 3, 2), C1)
        with self.assertRaises(UserError):
            sheet.line_ids[:1].unlink()
        slip = self.payslip(self.eva, 2026, 3)
        self.assertTrue(slip.l10n_do_hours_line_ids)
        sheet.action_draft()
        self.assertEqual(sheet.state, "borrador")
        self.assertFalse(sheet.approved_by_id)
        sheet.action_load_attendances()
        self.assertFalse(sheet.line_ids, "no attendance that week")
