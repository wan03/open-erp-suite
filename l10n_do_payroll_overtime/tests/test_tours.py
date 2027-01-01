# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys F2 and F4 of specs/l10n_do_payroll_statutory_pay.md, in
Spanish. The test browser runs in UTC, as the Odoo server that starts it."""

from odoo import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .common import REGULAR_WEEK, DoOvertimeData, utc_of
from .test_overtime import C1


class DoOvertimeTourCase(DoOvertimeData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls._setup_overtime()
        cls._officer_manages_ventas()
        # Read the Spanish translations of the web client once, before the
        # browser asks for them (as l10n_do_payroll's tours do).
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        readonly = cls.env.ref("account.group_account_readonly", False)
        for user in (cls.manager, cls.officer):
            user.write({"lang": "es_DO", "tz": "America/Santo_Domingo"})
            if readonly:
                user.group_ids = [Command.link(readonly.id)]


@tagged("post_install", "-at_install")
class TestTours(DoOvertimeTourCase):
    def test_f2_sheet_to_payslip(self):
        """F2 (R40, R46): the payroll officer opens Eva's sheet of the week of
        2026-03-09, records "Pago" for the Sunday row, approves it and sees the
        hours on her March payslip (D17 ``doble``: 4 × 250.00 × 2 =
        2,000.00)."""
        self._answer("D17", "doble", D(2025, 1, 1))
        sheet = self.sheet(
            self.eva,
            D(2026, 3, 9),
            REGULAR_WEEK + [(6, "08:00", "12:00")],
            approve=False,
        )
        slip = self.payslip(self.eva, 2026, 3, compute=False)
        self.start_tour(
            "/odoo/action-l10n_do_payroll_overtime.action_hours_sheets",
            "l10n_do_payroll_overtime_sheet_tour",
            login="nomina_oficial",
        )
        self.assertEqual(sheet.state, "aprobada")
        self.assertEqual(sheet.approved_by_id, self.officer)
        sunday = sheet.line_ids.filtered(lambda line: line.date == D(2026, 3, 15))
        self.assertEqual(sunday.rest_choice, "pago")
        self.assertEqual(slip.state, "verify")
        self.assertAmounts(slip, {"DO_DESCANSO": 2000.00})


class DoZoneTourCase(DoOvertimeTourCase):
    """F4 (R40, R49): Eva's week of 2026-03-02 (C1) loaded from attendances,
    paid by the confirmed March payslip, and Wednesday's 13:00-19:00 changed
    to 13:00-20:00 afterwards (C17)."""

    def _run_zone_tour(self, tour="l10n_do_payroll_overtime_zone_tour", zone=None):
        """Pay the week, change Wednesday's attendance, then move the company
        to ``zone`` when given, and run ``tour`` as the payroll officer."""
        sheet, _slip, attendances = self.paid_week(self.eva, D(2026, 3, 2), C1)
        attendances[5].check_out = utc_of(D(2026, 3, 4), "20:00")
        self.assertEqual(sheet.state, "pagada")
        self.assertEqual(len(sheet.correction_ids), 1)
        if zone:
            self.company.partner_id.tz = zone
        self.start_tour(
            "/odoo/action-l10n_do_payroll_overtime.action_hours_sheets",
            tour,
            login="nomina_oficial",
        )


@tagged("post_install", "-at_install")
class TestZoneTour(DoZoneTourCase):
    def test_f4_paid_sheet_in_another_zone(self):
        """F4 (R40, R49): with the browser in UTC and the company in Santo
        Domingo, the sheet says the browser is in another zone, the intervals
        read 08:00 in the text columns, and the change is listed with 6 hours
        before and 7 after."""
        self._run_zone_tour()

    def test_f4_same_zone(self):
        """F4 (R40): with the company on UTC, as the browser, the sheet says
        nothing about the time zone, and the text columns read 12:00."""
        self._run_zone_tour("l10n_do_payroll_overtime_same_zone_tour", zone="UTC")


@tagged("post_install", "-at_install")
class TestZoneTourPhone(DoZoneTourCase):
    browser_size = "375x667"
    touch_enabled = True

    def test_f4_paid_sheet_in_another_zone_phone(self):
        """F4 (R40, R49): the same on a phone-sized screen."""
        self._run_zone_tour()
