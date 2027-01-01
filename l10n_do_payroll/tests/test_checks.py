# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Sections I and J of specs/l10n_do_payroll.md: the checks of a payslip
(R69-R75) and confirmed payslips, their fingerprint, reversal and correction
(R76-R81), with the acceptance tests 30-35."""

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger
from odoo.tools.safe_eval import safe_eval

from .common import D
from .test_monthly import EXAMPLE_A, DoMonthlyCase

D_E6 = (
    "Esta nómina está confirmada y no se puede modificar. Para corregirla, use "
    "«Reversar» y cree una nómina corregida."
)


class DoChecksCase(DoMonthlyCase):
    def codes(self, slip, severity):
        return self.checks(slip, severity).mapped("code")

    def confirm_error(self, slip):
        """The message that stops the confirmation of ``slip``, in Spanish."""
        with self.assertRaises(UserError) as error:
            slip.with_context(lang="es_DO").action_payslip_done()
        self.assertNotEqual(slip.state, "done")
        return str(error.exception)

    def message(self, slip, code):
        """The message of a check, as computed in Spanish."""
        if slip.state in ("draft", "verify"):
            slip.with_context(lang="es_DO").compute_sheet()
        return self.checks(slip).filtered(lambda c: c.code == code).message


@tagged("post_install", "-at_install")
class TestChecks(DoChecksCase):
    """Acceptance tests 30-32 and the pay run of R75."""

    def test_30_identity(self):
        """Test 30 (R70): no identity document stops the confirmation (D-C1); a
        cédula whose check digit fails is a warning naming the employee (D-C10,
        issue #333) and the payslip is confirmed; a cédula without NSS is a
        warning (D-C3)."""
        employee = self._employee("Eva Sinpapeles Cruz", 60000.0)
        slip = self.payslip(employee, 2026, 3)
        self.assertEqual(self.codes(slip, "error"), ["D-C1"])
        self.assertEqual(
            self.message(slip.with_context(lang="es_DO"), "D-C1"),
            "Falta la cédula, el NSS o el pasaporte de Eva Sinpapeles Cruz.",
        )
        self.assertIn("D-C1", self.confirm_error(slip))
        self.assertIn("Eva Sinpapeles Cruz", self.confirm_error(slip))
        employee.identification_id = "99900000012"
        slip.compute_sheet()
        self.assertFalse(self.codes(slip, "error"))
        self.assertEqual(sorted(self.codes(slip, "warning")), ["D-C10", "D-C3"])
        self.assertEqual(
            self.message(slip.with_context(lang="es_DO"), "D-C10"),
            "El dígito verificador de la cédula 99900000012 de Eva Sinpapeles Cruz "
            "no es el esperado. Compare el número con el documento de identidad.",
        )
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
        self.assertEqual(slip.l10n_do_id_number, "99900000012")
        employee.identification_id = "99900000078"
        second = self.payslip(employee, 2026, 4)
        self.assertFalse(self.codes(second, "error"))
        self.assertEqual(self.codes(second, "warning"), ["D-C3"])
        second.action_payslip_done()
        self.assertEqual(second.state, "done")

    def test_30_cedula_wrong_digit_with_nss(self):
        """R70 (issue #333): with an NSS, a cédula whose check digit fails gives
        only the warning D-C10 and is computed as with a valid one (test 1)."""
        employee = self._employee(
            "Eva Sinpapeles Cruz", 60000.0, "99900000012", "199000021"
        )
        slip = self.payslip(employee, 2026, 3)
        self.assertFalse(self.codes(slip, "error"))
        self.assertEqual(self.codes(slip, "warning"), ["D-C10"])
        self.assertAmounts(slip, EXAMPLE_A)
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")

    def test_30_cedula_format_errors(self):
        """R70 (issue #333): a cédula that is not 11 digits, or has letters, still
        stops the confirmation with D-C2; a check-digit warning is not added."""
        employee = self._employee("Eva Sinpapeles Cruz", 60000.0, nss="199000021")
        slip = self.payslip(employee, 2026, 3, compute=False)
        for cedula in ("9990000001", "999000000111", "9990000AB01", "ABC-1234567"):
            with self.subTest(cedula=cedula):
                employee.identification_id = cedula
                slip.compute_sheet()
                self.assertEqual(self.codes(slip, "error"), ["D-C2"])
                self.assertNotIn("D-C10", self.codes(slip, "warning"))
                message = self.confirm_error(slip)
                self.assertIn(
                    f"La cédula {cedula} de Eva Sinpapeles Cruz no es válida.",
                    message,
                )

    def test_30_passport_only(self):
        """R70: only a passport and "cotiza" = yes is a warning (D-C4); a worker
        who does not contribute has no identity check (test 29)."""
        employee = self._employee(
            "Frank Extranjero Lima", 60000.0, passport_id="X0000001"
        )
        slip = self.payslip(employee, 2026, 3)
        self.assertEqual(self.codes(slip, "warning"), ["D-C4"])
        self.assertFalse(self.codes(slip, "error"))
        employee.l10n_do_contributes = False
        slip.compute_sheet()
        self.assertFalse(self.codes(slip, "warning") + self.codes(slip, "error"))
        self.assertEqual(self.codes(slip, "info"), ["D-I1"])

    def test_31_minimum_wage(self):
        """Test 31 (R71): a wage below the minimum in force shows a banner on the
        version and stops the payslip (D-C5), unless the payroll manager records
        an exception (D-C6)."""
        self.answer("D2", "ninguno", D(2026, 1, 1))
        march = self._employee(
            "Irma Mínimo Ruiz", 27000.0, "99900000086", start=D(2026, 3, 1)
        )
        version = march.version_id
        self.assertIn("27,000.00", version.l10n_do_min_wage_warning)
        self.assertIn("27,489.60", version.l10n_do_min_wage_warning)
        slip = self.payslip(march, 2026, 3)
        self.assertEqual(self.codes(slip, "error"), ["D-C5"])
        self.assertEqual(
            self.message(slip.with_context(lang="es_DO"), "D-C5"),
            "El salario de Irma Mínimo Ruiz (27,000.00) es inferior al mínimo de "
            "27,489.60 vigente el 01/03/2026 para tamaño de empresa: Mediana.",
        )
        self.assertIn("D-C5", self.confirm_error(slip))
        january = self._employee(
            "Julio Enero Paz", 27000.0, "99900000094", start=D(2026, 1, 15)
        )
        self.assertFalse(
            january.version_id.l10n_do_min_wage_warning,
            "the minimum on 2026-01-15 is 25,656.96",
        )
        february = self.payslip(january, 2026, 2)
        self.assertEqual(self.codes(february, "error"), ["D-C5"])
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            version.with_user(
                self.officer
            ).l10n_do_min_wage_exception = "Contrato de aprendizaje"
        version.with_user(
            self.manager
        ).l10n_do_min_wage_exception = "Contrato de aprendizaje"
        slip.compute_sheet()
        self.assertFalse(self.codes(slip, "error"))
        self.assertEqual(self.codes(slip, "info"), ["D-C6"])
        self.assertEqual(
            self.message(slip.with_context(lang="es_DO"), "D-C6"),
            "Salario inferior al mínimo con excepción registrada: Contrato de "
            "aprendizaje.",
        )
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")

    def test_31_part_time_minimum(self):
        """Test 31 (R71): Pedro's 20-hour version with a wage of 12,000.00 is
        below the part-time minimum of 12,497.02."""
        self.answer("D2", "ninguno", D(2026, 1, 1))
        part_time = self.env["resource.calendar"].create(
            {
                "name": "Medio tiempo de prueba (20 horas)",
                "company_id": self.company.id,
                "attendance_ids": [
                    Command.create(
                        {
                            "name": f"Día {day}",
                            "dayofweek": str(day),
                            "hour_from": 8.0,
                            "hour_to": 12.0,
                            "day_period": "morning",
                        }
                    )
                    for day in range(5)
                ],
            }
        )
        pedro = self._employee(
            "Pedro Parcial Soto",
            12000.0,
            "99900000060",
            "199000099",
            calendar=part_time,
        )
        slip = self.payslip(pedro, 2026, 3)
        self.assertEqual(self.codes(slip, "error"), ["D-C5"])
        self.assertIn("12,497.02", self.message(slip, "D-C5"))
        pedro.version_id.wage = 12500.0
        slip.compute_sheet()
        self.assertFalse(self.codes(slip, "error"))

    def test_32_negative_net(self):
        """Test 32 (R72): Carla with an advance of 30,000.00: net -6,477.50 and
        the confirmation fails (D-C7)."""
        self.answer("D2", "ninguno", D(2026, 1, 1))
        slip = self.payslip(self.carla, 2026, 3, inputs={"DO_ANT": 30000.0})
        self.assertAmounts(slip, {"DO_NETO": -6477.50})
        # Carla's wage is also below the minimum (R71, D-C5).
        self.assertEqual(self.codes(slip, "error"), ["D-C5", "D-C7"])
        self.assertEqual(
            self.message(slip.with_context(lang="es_DO"), "D-C7"),
            "El neto a pagar de Carla Ejemplo Díaz es negativo (-6,477.50). "
            "Reduzca los descuentos.",
        )
        self.assertIn("D-C7", self.confirm_error(slip))

    def test_r69_checks_refreshed(self):
        """R69, section I: the checks are refreshed on every computation."""
        self.answer("D2", "ninguno", D(2026, 1, 1))
        slip = self.payslip(self.carla, 2026, 3, inputs={"DO_ANT": 30000.0})
        self.assertIn("D-C7", self.codes(slip, "error"))
        slip.input_line_ids.filtered(lambda i: i.code == "DO_ANT").amount = 1000.0
        slip.compute_sheet()
        self.assertNotIn("D-C7", self.codes(slip, "error"))

    def test_r75_pay_run(self):
        """R75 (test 44's run): the pay run counts the payslips with errors and
        warnings and lists them; confirming it confirms the payslips without
        errors and lists the others."""
        self.answer("D2", "ninguno", D(2026, 1, 1))
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Nómina marzo 2026",
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        ana = self.payslip(self.ana, 2026, 3, compute=False)
        carla = self.payslip(
            self.carla, 2026, 3, inputs={"DO_ANT": 30000.0}, compute=False
        )
        dario = self.payslip(self.dario, 2026, 3, compute=False)
        (ana | carla | dario).payslip_run_id = run
        (ana | carla | dario).compute_sheet()
        self.dario.ssnid = False
        dario.compute_sheet()
        self.assertEqual((run.l10n_do_error_count, run.l10n_do_warning_count), (1, 1))
        listed = run.action_l10n_do_checks()
        self.assertEqual(
            set(self.env["hr.payslip"].search(listed["domain"]).ids),
            {carla.id, dario.id},
        )
        result = run.action_l10n_do_confirm()
        self.assertEqual((ana.state, dario.state), ("done", "done"))
        self.assertEqual(carla.state, "verify")
        self.assertIn("D-C7", self.codes(carla, "error"))
        self.assertEqual(
            self.env["hr.payslip"].search(result["domain"]), carla, "lists the others"
        )


class DoCorrectionsCase(DoChecksCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The fixtures' company has the l10n_do chart; the rules find their
        # accounts in it (R82).
        cls.accounts = {
            code: cls._account(code)
            for code in ("61010100", "21030401", "21030402", "21030403", "21010600")
        }
        cls.bank = cls.env["account.journal"].search(
            [("type", "=", "bank"), ("company_id", "=", cls.company.id)], limit=1
        )

    def confirmed_with_wrong_wage(self):
        """Test 33: Ana's March 2026 payslip with a wrong wage of 50,000.00,
        confirmed."""
        self.ana.version_id.wage = 50000.0
        slip = self.payslip(self.ana, 2026, 3, inputs={"DO_COM": 0.0})
        self.assertAmounts(
            slip,
            {
                "DO_SFS": 1520.00,
                "DO_AFP": 1435.00,
                "DO_ISR": 1854.00,
                "DO_NETO": 45191.00,
            },
        )
        slip.action_payslip_done()
        self.assertEqual(slip.state, "done")
        return slip

    def net_line(self, slip):
        return slip.move_id.line_ids.filtered(
            lambda line: line.account_id == self.accounts["21010600"]
        )

    def pay(self, slip):
        """The bank payment of the net pay, reconciled with it."""
        payable = self.accounts["21010600"]
        payment = self.env["account.move"].create(
            {
                "journal_id": self.bank.id,
                "date": D(2026, 3, 31),
                "line_ids": [
                    Command.create(
                        {"account_id": payable.id, "debit": 45191.0, "name": "Pago"}
                    ),
                    Command.create(
                        {
                            "account_id": self.bank.default_account_id.id,
                            "credit": 45191.0,
                            "name": "Pago",
                        }
                    ),
                ],
            }
        )
        payment.action_post()
        (
            self.net_line(slip)
            | payment.line_ids.filtered(lambda line: line.account_id == payable)
        ).reconcile()
        self.assertTrue(self.net_line(slip).reconciled)

    def reverse(self, slip, user=None, reason="Salario incorrecto"):
        wizard = (
            self.env["l10n_do.payroll.payslip.reverse"]
            .with_user(user or self.manager)
            .with_context(active_model="hr.payslip", active_id=slip.id)
            .create({"reason": reason})
        )
        wizard.action_reverse()
        return slip.refunded_id

    def balance(self, code):
        lines = self.env["account.move.line"].search(
            [
                ("account_id", "=", self.accounts[code].id),
                ("parent_state", "=", "posted"),
            ]
        )
        return round(sum(lines.mapped("balance")), 2)


@tagged("post_install", "-at_install")
class TestCorrections(DoCorrectionsCase):
    """Acceptance tests 33-35 (R73, R76-R81)."""

    def test_33_reverse_and_correct(self):
        """Test 33 (R76-R81): a paid payslip cannot change; it is reversed with
        a reason and corrected; the balances net out."""
        slip = self.confirmed_with_wrong_wage()
        self.pay(slip)
        self.set_param("payroll.allow_cancel_payslips", True)
        self.assertTrue(slip.input_line_ids)
        for attempt in ("input", "draft", "cancel"):
            with self.subTest(attempt=attempt), self.assertRaises(UserError) as error:
                if attempt == "input":
                    slip.input_line_ids[:1].write({"amount": 1.0})
                elif attempt == "draft":
                    slip.action_payslip_draft()
                else:
                    slip.action_payslip_cancel()
            self.assertEqual(
                str(error.exception),
                "This payslip is confirmed and cannot be changed. To correct it, "
                "use «Reverse» and create a corrected payslip.",
            )
        with self.assertRaises(UserError) as error:
            slip.with_context(lang="es_DO").action_payslip_draft()
        self.assertEqual(str(error.exception), D_E6)
        self.assertEqual(slip.state, "done")

        refund = self.reverse(slip)
        self.assertTrue(refund.credit_note)
        self.assertEqual(refund.state, "done")
        self.assertTrue(slip.l10n_do_reversed)
        self.assertEqual(slip.l10n_do_reversal_reason, "Salario incorrecto")
        self.assertEqual(refund.l10n_do_reversal_reason, "Salario incorrecto")
        self.assertTrue(refund.move_id, "the refund posts the reversing entry")
        # R81: the refund carries the snapshot and checks of the original.
        self.assertEqual(
            refund.l10n_do_figure_ids.mapped("code"),
            slip.l10n_do_figure_ids.mapped("code"),
        )
        self.assertEqual(
            sorted(refund.line_ids.mapped("total")),
            sorted(slip.line_ids.mapped("total")),
            "OCA's refund: the same lines, read as opposite by credit_note",
        )

        self.ana.version_id.wage = 60000.0
        action = slip.action_l10n_do_create_correction()
        corrected = self.env["hr.payslip"].browse(action["res_id"])
        self.assertEqual(corrected.state, "draft")
        self.assertEqual(corrected.l10n_do_corrects_id, slip)
        self.assertEqual(
            (corrected.employee_id, corrected.date_from, corrected.date_to),
            (self.ana, D(2026, 3, 1), D(2026, 3, 31)),
        )
        self.assertEqual(corrected.struct_id, slip.struct_id)
        corrected.compute_sheet()
        self.assertAmounts(corrected, EXAMPLE_A)
        self.assertFalse(self.codes(corrected, "error"))
        corrected.action_payslip_done()
        # R80: Ana owes nothing more than the corrected net minus what she was
        # paid; the withholdings net to those of the corrected payslip.
        self.assertEqual(self.balance("21010600"), -7776.35)
        self.assertEqual(self.balance("21030401"), -3486.65)
        self.assertEqual(self.balance("21030402"), -1824.00)
        self.assertEqual(self.balance("21030403"), -1722.00)
        with self.assertRaises(UserError):
            slip.action_l10n_do_create_correction()

    def test_34_fingerprint(self):
        """Test 34 (R78): a confirmed payslip whose ISR line is changed by SQL
        fails its integrity check (D-C9), says so in its chatter and is listed
        among the altered payslips."""
        slip = self.payslip(self.ana, 2026, 3)
        slip.action_payslip_done()
        self.assertEqual(len(slip.l10n_do_fingerprint), 64)
        slip.action_l10n_do_verify_integrity()
        self.assertFalse(slip.l10n_do_altered)
        self.assertTrue(slip.l10n_do_integrity_date)
        isr = slip.line_ids.filtered(lambda line: line.code == "DO_ISR")
        self.env.cr.execute(
            "UPDATE hr_payslip_line SET total = 3000.0 WHERE id = %s", [isr.id]
        )
        self.env.invalidate_all()
        slip.with_context(lang="es_DO").action_l10n_do_verify_integrity()
        self.assertTrue(slip.l10n_do_altered)
        self.assertEqual(self.codes(slip, "error"), ["D-C9"])
        self.assertEqual(
            self.message(slip.with_context(lang="es_DO"), "D-C9"),
            "El contenido de esta nómina cambió después de confirmarla.",
        )
        self.assertIn(
            "El contenido de esta nómina cambió después de confirmarla.",
            slip.message_ids[0].body,
        )
        action = self.env.ref("l10n_do_payroll.action_altered_payslips")
        self.assertEqual(
            self.env["hr.payslip"].search(safe_eval(action.domain)),
            slip,
        )
        menu = self.env.ref("l10n_do_payroll.menu_altered_payslips").with_context(
            lang="es_DO"
        )
        self.assertEqual(
            (menu.name, menu.parent_id.name, menu.parent_id.parent_id),
            (
                "Nóminas alteradas",
                "Informes",
                self.env.ref("payroll.payroll_menu_root"),
            ),
        )

    def test_34_daily_check(self):
        """R78: the daily scheduled check looks at the last 13 months."""
        recent = self.payslip(self.ana, 2026, 3)
        recent.action_payslip_done()
        old = self.payslip(self.bruno, 2025, 5)
        old.action_payslip_done()
        lines = (recent | old).line_ids.filtered(lambda line: line.code == "DO_ISR")
        self.env.cr.execute(
            "UPDATE hr_payslip_line SET total = 1.0 WHERE id IN %s", [tuple(lines.ids)]
        )
        self.env.invalidate_all()
        self.env["hr.payslip"].with_context(
            l10n_do_payroll_today=D(2026, 12, 31)
        )._cron_l10n_do_verify_integrity()
        self.assertTrue(recent.l10n_do_altered)
        self.assertFalse(old.l10n_do_altered, "May 2025 is more than 13 months ago")
        cron = self.env.ref("l10n_do_payroll.cron_verify_integrity")
        self.assertEqual((cron.interval_number, cron.interval_type), (1, "days"))

    def test_35_duplicate(self):
        """Test 35 (R73): a second March 2026 payslip of Ana while the first is
        confirmed has D-C8; once the first is reversed, the corrected payslip
        has none."""
        first = self.payslip(self.ana, 2026, 3)
        first.action_payslip_done()
        second = self.payslip(self.ana, 2026, 3)
        self.assertEqual(self.codes(second, "error"), ["D-C8"])
        self.assertEqual(
            self.message(second.with_context(lang="es_DO"), "D-C8"),
            f"Ana Ficticia Pérez ya tiene una nómina confirmada para este período: "
            f"{first.number}.",
        )
        self.assertIn("D-C8", self.confirm_error(second))
        self.reverse(first)
        second.compute_sheet()
        self.assertFalse(self.codes(second, "error"))
        corrected = self.env["hr.payslip"].browse(
            first.action_l10n_do_create_correction()["res_id"]
        )
        corrected.compute_sheet()
        self.assertFalse(self.codes(corrected, "error"))

    def test_r76_locked_records(self):
        """R76: lines, inputs, worked days, dates, employee and structure of a
        confirmed payslip are read-only for everyone, whatever OCA's setting on
        editing lines says; the note, the paid flag and the chatter are not."""
        self.set_param("payroll.allow_edit_payslip_lines", True)
        slip = self.payslip(self.ana, 2026, 3)
        slip.action_payslip_done()
        line = slip.line_ids[:1]
        for attempt in (
            lambda: line.write({"amount": 1.0}),
            lambda: line.unlink(),
            lambda: slip.line_ids.create(
                dict(line.copy_data()[0], slip_id=slip.id, code="X")
            ),
            lambda: slip.worked_days_line_ids[:1].write({"number_of_hours": 1.0}),
            lambda: slip.write({"date_to": D(2026, 3, 30)}),
            lambda: slip.sudo().write({"employee_id": self.bruno.id}),
            lambda: slip.write({"struct_id": False}),
            lambda: slip.compute_sheet(),
        ):
            with self.subTest(attempt=attempt), self.assertRaises(UserError):
                attempt()
        slip.write({"note": "Revisada", "paid": True})
        slip.message_post(body="Comentario")
        self.assertEqual(slip.note, "Revisada")

    def test_r77_cancel(self):
        """R77: an unpaid confirmed payslip can be cancelled only when OCA's
        "allow cancelling payslips" is on; never sent back to draft."""
        slip = self.payslip(self.ana, 2026, 3)
        slip.action_payslip_done()
        self.set_param("payroll.allow_cancel_payslips", False)
        with self.assertRaises(UserError) as error:
            slip.with_context(lang="es_DO").action_payslip_cancel()
        self.assertEqual(str(error.exception), D_E6)
        self.set_param("payroll.allow_cancel_payslips", True)
        slip.action_payslip_cancel()
        self.assertEqual(slip.state, "cancel")
        self.assertFalse(slip.move_id)

    def test_r81_only_managers_reverse(self):
        """R79, R81: only payroll managers reverse, and a reason is required."""
        self._officer_manages_ventas()
        slip = self.payslip(self.ana, 2026, 3)
        slip.action_payslip_done()
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.reverse(slip, user=self.officer)
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            slip.with_user(self.officer).refund_sheet()
        with self.assertRaises(UserError):
            slip.with_user(self.manager).refund_sheet()
        self.assertFalse(slip.refunded_id)

    def set_param(self, key, value):
        self.env["ir.config_parameter"].sudo().set_param(key, value)


@tagged("post_install", "-at_install")
class TestControlTexts(DoChecksCase):
    def test_r105_spanish_labels(self):
        """R105, Appendix D: the buttons and labels of sections I and J read in
        Spanish."""
        arch = (
            self.env.ref("l10n_do_payroll.hr_payslip_view_form_control")
            .with_context(lang="es_DO")
            .arch_db
        )
        for label in ("Reversar", "Crear nómina corregida", "Verificar integridad"):
            self.assertIn(f'string="{label}"', arch)
        fields = self.env["hr.payslip"].with_context(lang="es_DO")._fields
        self.assertEqual(
            fields["l10n_do_corrects_id"]._description_string(
                self.env(context={"lang": "es_DO"})
            ),
            "Corrige a",
        )
        self.assertEqual(
            self.env.ref("l10n_do_payroll.action_altered_payslips")
            .with_context(lang="es_DO")
            .name,
            "Nóminas alteradas",
        )
