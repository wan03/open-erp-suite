# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R47 of specs/l10n_do_payroll_statutory_pay.md (issue #347): a regular
payslip and a settlement read the hours sheets; any other off-cycle payslip
never does. Acceptance test C14; money is compared to the cent."""

from odoo import Command
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import DoOvertimeCase
from .test_overtime import C1

SHEET_CHECKS = ("H-W1", "H-W2", "H-W3", "H-W4")


@tagged("post_install", "-at_install")
class TestOffCycle(DoOvertimeCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # C1's week, approved, and a draft sheet of the next week: a payslip
        # that read the sheets would pay the first and warn H-W3 for the
        # second.
        cls.approved = cls.Sheet.create(
            {
                "employee_id": cls.eva.id,
                "week_start": D(2026, 3, 2),
                "line_ids": [
                    Command.create(values) for values in cls.week_lines(D(2026, 3, 2))
                ],
            }
        )
        cls.approved.action_approve()
        cls.draft = cls.Sheet.create(
            {
                "employee_id": cls.eva.id,
                "week_start": D(2026, 3, 9),
                "line_ids": [
                    Command.create(values) for values in cls.week_lines(D(2026, 3, 9))
                ],
            }
        )

    @classmethod
    def week_lines(cls, monday):
        return DoOvertimeCase.lines(cls, monday, C1)

    def assertNoSheetChecks(self, slip):
        self.assertFalse(
            slip.l10n_do_check_ids.filtered(lambda c: c.code in SHEET_CHECKS),
            "an off-cycle payslip does not read the hours sheets",
        )

    def test_c14_complement_reads_no_sheet(self):
        """C14 (R47): an off-cycle complement paid on 2026-03-10 for the whole
        of March pays no DO_HEX35, links no interval and gives no H-W1, H-W3 or
        H-W4; typed DO_HEX35 of 2 hours is paid as typed, 2 × 250.00 × 1.35 =
        675.00, without H-W2."""
        off = self.offcycle(
            self.eva,
            D(2026, 3, 10),
            period=(D(2026, 3, 1), D(2026, 3, 31)),
            inputs={"DO_COM": 1000.0},
        )
        self.assertEqual(off.l10n_do_payslip_kind, "complement")
        self.assertAmounts(off, {"DO_COM": 1000.00, "DO_HEX35": None})
        self.assertFalse(off.l10n_do_hours_line_ids)
        self.assertFalse(off.l10n_do_hours_detail_ids)
        self.assertNoSheetChecks(off)
        typed = self.offcycle(
            self.eva,
            D(2026, 3, 10),
            period=(D(2026, 3, 1), D(2026, 3, 31)),
            inputs={"DO_HEX35": 2.0},
        )
        self.assertAmounts(typed, {"DO_HEX35": 675.00})
        self.assertFalse(typed.l10n_do_hours_line_ids)
        self.assertNoSheetChecks(typed)

    def test_c14_vacation_and_christmas_read_no_sheet(self):
        """R47: vacation pay and Christmas salary are off-cycle payslips too:
        neither pays the sheet's hours."""
        for kind in ("vacation", "christmas"):
            with self.subTest(kind=kind):
                slip = self.offcycle(
                    self.eva,
                    D(2026, 3, 10),
                    period=(D(2026, 3, 1), D(2026, 3, 31)),
                    kind=kind,
                    inputs={"DO_COM": 1000.0},
                )
                self.assertEqual(slip.l10n_do_payslip_kind, kind)
                self.assertAmounts(slip, {"DO_HEX35": None})
                self.assertFalse(slip.l10n_do_hours_line_ids)
                self.assertNoSheetChecks(slip)

    def test_c14_settlement_reads_the_sheets(self):
        """C14 (R47): a settlement of Eva with T 2026-03-04 pays the overtime of
        2 to 4 March, Monday to Wednesday 17:00-19:00: 6 hours = 2,025.00, and
        warns H-W3 for nothing (the draft week is after T)."""
        settlement = self.offcycle(
            self.eva,
            D(2026, 3, 4),
            period=(D(2026, 3, 1), D(2026, 3, 4)),
            kind="settlement",
        )
        self.assertAmounts(settlement, {"DO_HEX35": 2025.00})
        self.assertEqual(
            set(settlement.l10n_do_hours_line_ids.mapped("date")),
            {D(2026, 3, 2), D(2026, 3, 3), D(2026, 3, 4)},
        )
        self.assertFalse(self.checks(settlement, "H-W3"))

    def test_r47_hours_paid_once_by_settlements(self):
        """R47 (issue #351): hours a confirmed payslip paid are not paid again
        by a settlement; a settlement reversed frees them for the one made
        again, and the regular payslip then pays none of them (C1's week of
        the fixtures)."""
        period = (D(2026, 3, 1), D(2026, 3, 31))

        def settlement():
            return self.offcycle(
                self.eva, D(2026, 3, 31), period=period, kind="settlement"
            )

        first = settlement()
        self.assertAmounts(first, {"DO_HEX35": 2025.00})
        first.action_payslip_done()
        self.assertAmounts(settlement(), {"DO_HEX35": None})
        self.assertAmounts(self.payslip(self.eva, 2026, 3), {"DO_HEX35": None})
        first.with_user(self.manager).with_context(
            l10n_do_reversal_reason="Liquidación de prueba corregida"
        ).refund_sheet()
        self.assertTrue(first.l10n_do_reversed)
        again = settlement()
        self.assertAmounts(again, {"DO_HEX35": 2025.00})
        again.action_payslip_done()
        self.assertAmounts(self.payslip(self.eva, 2026, 3), {"DO_HEX35": None})

    def test_c14_regular_payslip_still_reads_them(self):
        """C14 (R47): next to an off-cycle payslip, the regular March payslip
        pays C1's week, 2,025.00, and warns H-W3 for the draft sheet."""
        off = self.offcycle(self.eva, D(2026, 3, 10), inputs={"DO_COM": 1000.0})
        off.action_payslip_done()
        slip = self.payslip(self.eva, 2026, 3)
        self.assertAmounts(slip, {"DO_HEX35": 2025.00})
        self.assertTrue(self.checks(slip, "H-W3"))
