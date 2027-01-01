# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R72, R77 and R79, with acceptance test E12: the fields a reason needs, the
payees of a worker's death and the checks before confirming. Messages are
compared with the Spanish texts of Appendix C."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import D, DoTerminationCase

T_E2 = (
    "El desahucio no surte efecto durante las vacaciones del trabajador (CT art. "
    "75, ordinal 3): vacaciones del 20/07/2026 al 05/08/2026."
)
T_E3 = (
    "El desahucio no surte efecto mientras el contrato está suspendido por una "
    "causa del trabajador (CT art. 75, ordinal 2): {leave} del 01/09/2026 al "
    "10/09/2026."
)
T_E4 = (
    "Falta la referencia de la aprobación del cierre o de la reducción de "
    "personal (CT art. 82, ordinal 5)."
)
T_E5 = (
    "Indique quién recibe los pagos por el fallecimiento del trabajador (CT art. "
    "82, ordinal 2)."
)
T_W1 = (
    "No consta la comunicación al Ministerio de Trabajo dentro de las 48 horas "
    "(CT arts. 77, 91 y 100). Un despido no comunicado en ese plazo se reputa "
    "sin justa causa (CT art. 93)."
)
T_I2 = (
    "La pensión del régimen contributivo libera al empleador de la cesantía por "
    "jubilación (Ley 87-01 art. 58)."
)


class DoChecksMixin:
    def confirm_error(self, record):
        """The message that stops the officer's confirmation, in Spanish."""
        with self.assertRaises(UserError) as error:
            self.spanish(record.with_user(self.officer)).action_confirm()
        self.assertEqual(record.state, "borrador")
        return str(error.exception)

    def codes(self, record):
        return [check["code"] for check in self.spanish(record)._l10n_do_checks()]


@tagged("post_install", "-at_install")
class TestChecks(DoChecksMixin, DoTerminationCase):
    def test_e12_vacation(self):
        """E12 (R79 a): Tomás on vacation from 2026-07-20 to 2026-08-05, a
        termination with notice by the employer communicated on 2026-07-27:
        confirming fails with T-E2 naming the vacation."""
        vacation = self.leave_type("Vacaciones de prueba", "VC")
        self.leave(self.tomas, vacation, D(2026, 7, 20), D(2026, 8, 5))
        record = self.termination(self.tomas, D(2026, 8, 31), D(2026, 7, 27))
        self.choose(record, "desahucio_empleador")
        self.assertEqual(self.confirm_error(record), T_E2)
        # Communicated after the vacation, it is confirmed.
        record.date_communicated = D(2026, 8, 6)
        record.with_user(self.officer).action_confirm()
        self.assertEqual(record.state, "confirmada")

    def test_e12_sick_leave(self):
        """E12 (R79 b): a sick leave from 2026-09-01 to 2026-09-10 and the
        communication on 2026-09-05: T-E3 naming the leave."""
        sick = self.env.ref("l10n_do_payroll.leave_type_sick")
        self.leave(self.tomas, sick, D(2026, 9, 1), D(2026, 9, 10))
        record = self.termination(self.tomas, D(2026, 9, 30), D(2026, 9, 5))
        self.choose(record, "desahucio_empleador")
        leave_name = self.spanish(sick).name
        self.assertEqual(self.confirm_error(record), T_E3.format(leave=leave_name))

    def test_r79_maternity_leave(self):
        """R79 b: maternity leave stops it too."""
        maternity = self.env.ref("l10n_do_payroll.leave_type_maternity")
        self.leave(self.ana, maternity, D(2026, 9, 1), D(2026, 9, 10))
        record = self.termination(self.ana, D(2026, 9, 30), D(2026, 9, 10))
        self.choose(record, "desahucio_empleador")
        self.assertIn("T-E3", self.codes(record))

    def test_r79_leave_checks_only_for_the_employer_notice(self):
        """R79 a, b: the checks are for a termination with notice by the
        employer; other reasons, or leaves of other people, don't stop it."""
        vacation = self.leave_type("Vacaciones de prueba", "VC")
        self.leave(self.tomas, vacation, D(2026, 7, 20), D(2026, 8, 5))
        self.leave(self.ana, vacation, D(2026, 7, 20), D(2026, 8, 5))
        record = self.termination(self.tomas, D(2026, 8, 31), D(2026, 7, 27))
        self.choose(record, "mutuo_consentimiento")
        self.assertNotIn("T-E2", self.codes(record))
        record.with_user(self.officer).action_confirm()
        self.assertEqual(record.state, "confirmada")
        other = self.termination(
            self.bruno, D(2026, 8, 31), D(2026, 7, 27), user=self.manager
        )
        self.choose(other, "desahucio_empleador", user=self.manager)
        self.assertNotIn("T-E2", self.codes(other))
        unpaid = self.env.ref("l10n_do_payroll.leave_type_unpaid")
        self.leave(self.bruno, unpaid, D(2026, 7, 27), D(2026, 7, 28))
        self.assertNotIn("T-E3", self.codes(other))

    def test_r79_ministry_within_48_hours(self):
        """R79 c: a dismissal, a termination with notice by the employer or a
        resignation for cause with the Ministry date empty or more than two
        days after the communication warns T-W1; it can still be confirmed."""
        for day, reason in (
            (13, "despido"),
            (14, "desahucio_empleador"),
            (15, "dimision"),
        ):
            with self.subTest(reason=reason):
                record = self.termination(self.ana, D(2026, 4, day), D(2026, 4, 1))
                self.choose(record, reason)
                self.assertEqual(self.spanish(record).warning_text, T_W1)
                record.date_ministry = D(2026, 4, 3)
                self.assertFalse(record.warning_text)
                record.date_ministry = D(2026, 4, 4)
                self.assertEqual(self.spanish(record).warning_text, T_W1)
                record.with_user(self.officer).action_confirm()
                self.assertEqual(record.state, "confirmada")
                self.assertEqual(self.spanish(record).warning_text, T_W1)
        record = self.termination(self.ana, D(2026, 4, 16), D(2026, 4, 16))
        self.choose(record, "mutuo_consentimiento")
        self.assertFalse(record.warning_text)

    def test_r79_closure_needs_the_approval(self):
        """R79 d (test E8): art. 82 ordinal 5 without the approval reference
        fails with T-E4; with "Resolución de prueba 001" it is confirmed."""
        record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(record, "art82", art82_ordinal="5")
        self.assertEqual(self.confirm_error(record), T_E4)
        record.resolution_reference = "Resolución de prueba 001"
        record.with_user(self.officer).action_confirm()
        self.assertEqual(record.state, "confirmada")

    def test_r79_checks_whatever_confirms(self):
        """R79: a direct write of the state passes the same checks as the
        button."""
        record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(record, "art82", art82_ordinal="5")
        with self.assertRaises(UserError) as error:
            self.spanish(record.with_user(self.officer)).write({"state": "confirmada"})
        self.assertEqual(str(error.exception), T_E4)
        self.assertEqual(record.state, "borrador")

    def test_r72_art82_needs_the_ordinal(self):
        """R72: art. 82 needs its ordinal, chosen by the person."""
        record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(record, "art82")
        self.assertIn("ordinal", self.confirm_error(record))
        self.choose(record, "art82", art82_ordinal="1")
        record.with_user(self.officer).action_confirm()
        self.assertEqual(
            (record.reason, record.art82_ordinal, record.state),
            ("art82", "1", "confirmada"),
        )

    def test_r72_judgment_reference(self):
        """R72: a dismissal declared unjustified and a resignation declared
        justified need the judgment or agreement reference."""
        for day, reason in (
            (29, "despido_injustificado"),
            (30, "dimision_justificada"),
        ):
            with self.subTest(reason=reason):
                record = self.termination(self.ana, D(2026, 9, day))
                self.choose(record, reason)
                self.assertIn("sentencia", self.confirm_error(record))
                record.resolution_reference = "Sentencia de prueba 002"
                record.with_user(self.officer).action_confirm()
                self.assertEqual(record.state, "confirmada")

    def test_r72_retirement(self):
        """R72: retirement needs the pension answer, which has no default;
        with "yes", information T-I2."""
        record = self.termination(self.ana, D(2026, 9, 30))
        self.choose(record, "jubilacion")
        self.assertFalse(record.contributory_pension)
        self.assertIn("pensión", self.confirm_error(record))
        self.choose(record, "jubilacion", contributory_pension="no")
        self.assertFalse(record.information_text)
        self.choose(record, "jubilacion", contributory_pension="si")
        self.assertEqual(self.spanish(record).information_text, T_I2)
        record.with_user(self.officer).action_confirm()
        self.assertEqual(record.state, "confirmada")

    def test_r70_contract_on_t(self):
        """R70: T is a day of the employee's contract."""
        record = self.termination(self.ana, D(2020, 12, 31))
        self.choose(record, "mutuo_consentimiento")
        self.assertIn("31/12/2020", self.confirm_error(record))


@tagged("post_install", "-at_install")
class TestPayees(DoChecksMixin, DoTerminationCase):
    """R77 and test E9: the payees of a worker's death."""

    def setUp(self):
        super().setUp()
        self.lucia = self.env["res.partner"].create({"name": "Lucía Vidal Ejemplo"})

    def test_e9_payee_needed(self):
        """E9 (R77): art. 82 ordinal 2 without a payee fails with T-E5; with
        Lucía Vidal Ejemplo (cédula 99900000219, 100 %) it is confirmed."""
        record = self.termination(self.ana, D(2026, 5, 31))
        self.choose(record, "art82", art82_ordinal="2")
        self.assertEqual(self.confirm_error(record), T_E5)
        with self.form(record) as form, form.payee_ids.new() as payee:
            payee.partner_id = self.lucia
            payee.identification = "99900000219"
            payee.basis = "designado"
            payee.share = 100.0
        self.assertEqual(record.payee_ids.partner_id, self.lucia)
        record.with_user(self.officer).action_confirm()
        self.assertEqual(record.state, "confirmada")
        with self.assertRaises(UserError):
            record.payee_ids.with_user(self.officer).write({"share": 50.0})
        with self.assertRaises(UserError):
            record.payee_ids.with_user(self.officer).unlink()

    def test_r77_shares(self):
        """R77: the shares add up to 100 %; each is above 0 and at most 100."""
        record = self.termination(self.ana, D(2026, 5, 31))
        self.choose(record, "art82", art82_ordinal="2")
        Payee = self.env["l10n_do.payroll.termination.payee"].with_user(self.officer)
        values = {
            "termination_id": record.id,
            "partner_id": self.lucia.id,
            "identification": "99900000219",
            "basis": "orden_legal",
        }
        with self.assertRaises(ValidationError):
            Payee.create(dict(values, share=0.0))
        Payee.create(dict(values, share=50.0))
        self.assertIn("100", self.confirm_error(record))
        Payee.create(dict(values, share=50.0))
        record.with_user(self.officer).action_confirm()
        self.assertEqual(record.state, "confirmada")

    def test_r77_payees_only_for_a_death(self):
        """R77: payees belong only to a termination by the worker's death."""
        record = self.termination(self.ana, D(2026, 5, 31))
        self.choose(record, "art82", art82_ordinal="2")
        self.env["l10n_do.payroll.termination.payee"].create(
            {
                "termination_id": record.id,
                "partner_id": self.lucia.id,
                "identification": "99900000219",
                "basis": "designado",
                "share": 100.0,
            }
        )
        self.choose(record, "art82", art82_ordinal="3")
        self.assertIn("fallecimiento", self.confirm_error(record))
