# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R44-R46 and decision D26 of specs/l10n_do_payroll_statutory_pay.md (issue
#347): whether night hours on a public holiday or on the weekly rest also get
the night increase is the company's decision, with no default. Acceptance test
C19; Eva's hourly rate is 250.00; money is compared to the cent."""

from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import REGULAR_WEEK, DoOvertimeCase

# C19: Wednesday 2026-06-03 22:00 to the holiday of Thursday 06:00.
INTO_THE_HOLIDAY = [(2, "22:00", "06:00")]
# C19: the week of 2026-03-09 as scheduled, and Sunday 21:00-24:00 (3 night
# hours: one night shift for both options of D15).
SUNDAY_NIGHT = REGULAR_WEEK + [(6, "21:00", "24:00")]


@tagged("post_install", "-at_install")
class TestHolidayNight(DoOvertimeCase):
    def test_c19_holiday_night_needs_d26(self):
        """C19 (R44, R45, D26): 6 holiday hours, D16 ``doble``: DO_FERIADO
        3,000.00; the 8 night hours are one night shift (no D15); the June
        payslip stops naming D26. ``con_aumento``: DO_NOCT 8 × 250.00 × 0.15 =
        300.00; ``sin_aumento``: only Wednesday's 2 hours, 75.00."""
        sheet = self.sheet(self.eva, D(2026, 6, 1), INTO_THE_HOLIDAY)
        self.assertEqual(sheet.pending_decisions, "D26")
        self.assertEqual(
            self.hours_by_code(sheet),
            {"DO_FERIADO": 6.0, "DO_NOCT": 2.0},
            "without an answer, the holiday hours show no night increase",
        )
        self.use("D16", "doble")
        slip = self.payslip(self.eva, 2026, 6, compute=False)
        error = self.compute_error(slip)
        self.assertIn("D26", error)
        self.assertNotIn("D15", error)
        self.use("D26", "con_aumento")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_FERIADO": 3000.00, "DO_NOCT": 300.00})
        self.assertEqual(
            slip.l10n_do_decision_ids.filtered(lambda d: d.code == "D26").option_code,
            "con_aumento",
        )
        self.use("D26", "sin_aumento")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_FERIADO": 3000.00, "DO_NOCT": 75.00})
        sheet.action_draft()
        sheet.action_approve()
        self.assertFalse(sheet.pending_decisions)
        self.assertEqual(
            self.hours_by_code(sheet), {"DO_FERIADO": 6.0, "DO_NOCT": 2.0}
        )

    def test_c19_rest_night_needs_d26(self):
        """C19 (R44, R46, D26): Sunday 2026-03-15 21:00-24:00 on the weekly
        rest, choice ``pago``, D17 ``doble``: DO_DESCANSO 3 × 250.00 × 2 =
        1,500.00; the March payslip stops naming D26 (and not D15);
        ``con_aumento`` adds DO_NOCT 3 × 250.00 × 0.15 = 112.50, ``sin_aumento``
        nothing."""
        self.sheet(self.eva, D(2026, 3, 9), SUNDAY_NIGHT, choices={6: "pago"})
        self.use("D17", "doble")
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        error = self.compute_error(slip)
        self.assertIn("D26", error)
        self.assertNotIn("D15", error)
        self.use("D26", "con_aumento")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_DESCANSO": 1500.00, "DO_NOCT": 112.50})
        self.use("D26", "sin_aumento")
        slip.compute_sheet()
        self.assertAmounts(slip, {"DO_DESCANSO": 1500.00, "DO_NOCT": None})

    def test_c19_compensated_rest_needs_no_d26(self):
        """C19 (R44, R46): with ``descanso_compensatorio`` nothing of Sunday is
        paid and D26 is not needed."""
        sheet = self.sheet(
            self.eva,
            D(2026, 3, 9),
            SUNDAY_NIGHT,
            choices={6: "descanso_compensatorio"},
        )
        self.assertFalse(sheet.pending_decisions)
        slip = self.payslip(self.eva, 2026, 3)
        self.assertAmounts(slip, {"DO_DESCANSO": None, "DO_NOCT": None})
        self.assertNotIn("D26", slip.l10n_do_decision_ids.mapped("code"))
        self.assertTrue(self.checks(slip, "H-I1"))

    def test_r44_day_holiday_needs_no_d26(self):
        """R44: holiday hours in the day (C6) get no night increase by D15, so
        D26 is not needed."""
        self.sheet(self.eva, D(2026, 6, 1), REGULAR_WEEK)
        self.use("D16", "doble")
        slip = self.payslip(self.eva, 2026, 6)
        self.assertAmounts(slip, {"DO_FERIADO": 4000.00, "DO_NOCT": None})
        self.assertNotIn("D26", slip.l10n_do_decision_ids.mapped("code"))

    def test_r10_d26_has_no_default(self):
        """R10, Appendix A: D26 ships with its two options, each with its basis
        in the Labour Code, in Appendix A's order, and no answer."""
        decision = self.env["l10n_do.payroll.decision"].search([("code", "=", "D26")])
        self.assertEqual(
            decision.option_ids.mapped("code"), ["con_aumento", "sin_aumento"]
        )
        self.assertFalse(decision.answer_ids)
        for option in decision.option_ids:
            self.assertIn("Labour Code", option.with_context(lang="en_US").basis)
