# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of the vacation screens, in Spanish: the opening balance
and the pending vacations (R52, R60), and "Pagar vacaciones" (R55)."""

from odoo import Command
from odoo.tests import HttpCase, tagged

from odoo.addons.l10n_do_payroll.tests.common import D, DoPayrollData

from .common import MODULE


@tagged("post_install", "-at_install")
class TestVacationTours(DoPayrollData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls._users()
        cls._setup_people()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_payroll", MODULE], ["es_DO"], overwrite=True
        )
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        readonly = cls.env.ref("account.group_account_readonly", False)
        for user in (cls.manager, cls.officer):
            user.write({"lang": "es_DO", "tz": "America/Santo_Domingo"})
            if readonly:
                user.group_ids = [Command.link(readonly.id)]
        cls.vacation_type = cls.env.ref(f"{MODULE}.leave_type_vacation")

    def test_opening_balance_and_pending(self):
        """R52, R60 (a): the payroll manager records Bruno's opening balance of
        5 days from the menu; the payroll officer sees Ana's vacation of
        2026-01-04, untaken, among the pending vacations."""
        self.env["hr.employee"].l10n_do_create_vacation_allocations(
            D(2026, 1, 1), employees=self.ana
        )
        self.start_tour("/odoo", "l10n_do_vacation_opening_tour", login="nomina_admin")
        allocation = self.env["hr.leave.allocation"].search(
            [("employee_id", "=", self.bruno.id)]
        )
        self.assertEqual(
            (
                allocation.number_of_days,
                allocation.l10n_do_vacation_rule,
                allocation.state,
                allocation.l10n_do_vacation_note,
            ),
            (5.0, "opening", "validate", "Saldo al 31/12/2025 del registro anterior"),
        )
        self.start_tour(
            "/odoo", "l10n_do_vacation_pending_tour", login="nomina_oficial"
        )

    def test_pay_vacation(self):
        """R55, R54: the payroll officer opens Lucía's approved vacation of 2
        to 6 March 2026, pays it with "Pagar vacaciones" on an off-cycle
        payslip dated the day before, and the payslip pays 5 days ×
        2,517.834662. Lucía has no department, so OCA's record rules let the
        officer pay her (H3 R92)."""
        # The spec's common answers (statutory pay spec, section 7).
        for code, option in (
            ("D1", "horas"),
            ("D2", "ninguno"),
            ("D6", "anualizar_todo"),
            ("D7", "si"),
        ):
            self.answer(code, option, D(2025, 1, 1))
        lucia = self._employee("Lucía Prueba Mota", 60000.0)
        self.env["hr.employee"].l10n_do_create_vacation_allocations(
            D(2026, 1, 1), employees=lucia
        )
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Vacaciones de prueba",
                    "employee_id": lucia.id,
                    "holiday_status_id": self.vacation_type.id,
                    "request_date_from": D(2026, 3, 2),
                    "request_date_to": D(2026, 3, 6),
                }
            )
        )
        leave.action_approve()
        self.start_tour(
            f"/odoo/hr.leave/{leave.id}",
            "l10n_do_vacation_pay_tour",
            login="nomina_oficial",
        )
        slip = leave.l10n_do_vacation_payslip_id
        self.assertEqual(
            (slip.l10n_do_payslip_kind, slip.l10n_do_pay_date, slip.state),
            ("vacation", D(2026, 3, 1), "verify"),
        )
        vacation = slip.line_ids.filtered(lambda line: line.code == "DO_VAC")
        self.assertAlmostEqual(vacation.total, 12589.17, places=2)
