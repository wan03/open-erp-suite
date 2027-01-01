# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step F3 of specs/l10n_do_payroll_filings.md: the monthly and retroactive
self-declarations AM and AR (R25-R34); acceptance tests 1, 2, 4, 5, 6, 11,
12, 13 and 19, the test of open question 3 (fortnightly payslips), and the
rule that a generated file never changes, whatever happens afterwards to the
payslips, the employees or the decisions."""

import calendar

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import D, TssCase, example, sha256

B2_SHA256 = "ac084040921ac2f1ac66a1f7b90b6cb8c29b0e815867f1e8d6d578ed8a18d681"
T_E2 = "Hay nóminas de este período sin confirmar: "
# Positions of Appendix A.1, 0-based slices of a detail record.
SALARY_SS = slice(169, 185)
SALARY_ISR = slice(201, 217)
OTHER_PAY = slice(217, 233)
BALANCE = slice(276, 292)
INFOTEP = slice(292, 308)
INCOME_TYPE = slice(308, 312)


def records(content):
    """The records of a file with the default line end, without it."""
    assert content.endswith(b"\r\n")
    return content[:-2].split(b"\r\n")


def record_of(content, number, start=5):
    """The detail record of the document number ``number``, which starts at
    ``start`` (0-based: 5 in AM and AR, 3 in RT)."""
    return next(
        record
        for record in records(content)
        if record[start : start + 25].strip() == number
    )


class AmArCase(TssCase):
    def filing(self, kind="AM", month=3, year=2026, user=None, compute=True):
        """A document computed and checked in Spanish, as its users see it."""
        filing = self.spanish(
            super().filing(kind, month, year, user=user, compute=False)
        )
        if compute:
            filing.action_compute()
        return filing

    def reverse(self, payslip):
        """H3's «Reversar» (R79), by the payroll manager, in place of OCA's
        refund."""
        wizard = (
            self.env["l10n_do.payroll.payslip.reverse"]
            .with_user(self.manager)
            .with_context(active_model="hr.payslip", active_id=payslip.id)
            .create({"reason": "Comisión omitida"})
        )
        wizard.action_reverse()
        return payslip.refunded_id

    def credit(self, employee, credit_type):
        """H3's test 27 and 28 credit: 5,000.00 notified on 2026-03-05."""
        return self.env["l10n_do.payroll.isr.credit"].create(
            {
                "employee_id": employee.id,
                "credit_type": credit_type,
                "amount": 5000.0,
                "date_notified": D(2026, 3, 5),
                "dgii_reference": "PRUEBA-1",
            }
        )

    def assertMessage(self, filing, code, *parts, employee=None, severity=None):
        """``filing`` has one check ``code`` whose Spanish message has every
        part."""
        check = self.checks(filing, code)
        self.assertEqual(len(check), 1, f"{code}: {check.mapped('message')}")
        for part in parts:
            self.assertIn(part, check.message)
        if employee:
            self.assertEqual(check.employee_id, employee)
        if severity:
            self.assertEqual(check.severity, severity)
        return check


@tagged("post_install", "-at_install")
class TestExampleFiles(AmArCase):
    def test_01_example_b1(self):
        """Test 1 (R21-R33, R50-R53, DT2 ceros, DT4 ss_cero): the bytes are
        Appendix B.1."""
        self.march()
        self.answers()
        filing = self.generated()
        content = self.content(filing)
        self.assertEqual(content, example("B1_AM_032026.txt"))
        self.assertEqual(len(content), 1305)
        self.assertEqual(
            sha256(content),
            "6c88ec1ca61f2e716a4c674102997ecc83582a9a03a1692dcb84b459f97d647a",
        )
        self.assertEqual(filing.file_sha256, sha256(content))
        self.assertEqual(filing.file_name, "AM_199000013_032026.txt")
        self.assertEqual(filing.state, "generated")
        state = dict(
            self.Filing.with_context(lang="es_DO")
            ._fields["state"]
            ._description_selection(self.env(context={"lang": "es_DO"}))
        )
        self.assertEqual(state[filing.state], "Generado")
        lengths = {
            record[5:30].strip().decode(): len(record)
            for record in records(content)[1:-1]
        }
        self.assertEqual(
            lengths,
            {
                "99900000011": 312,
                "99900000029": 312,
                "99900000037": 330,
                "X0000001": 312,
            },
        )
        self.assertFalse(self.checks(filing, severity="error"))

    def test_02_example_b2(self):
        """Test 2 (DT2 monto, DT4 ss_reportado): Appendix B.2."""
        self.march()
        self.answers(DT2="monto", DT4="ss_reportado")
        content = self.content(self.generated())
        self.assertEqual(content, example("B2_AM_032026.txt"))
        self.assertEqual(sha256(content), B2_SHA256)

    def test_q3_fortnightly_proportional(self):
        """Open question 3 (R22, H3 I7), D10 proporcional: Ana paid by
        fortnights, her incentive in the second one; the file is still
        Appendix B.1."""
        self._fortnightly_is_b1("proporcional")

    def test_q3_fortnightly_second(self):
        """Open question 3 (R22, H3 I7), D10 segunda_quincena: the first
        fortnight stores no contribution, the second the whole month; the
        file is still Appendix B.1."""
        self._fortnightly_is_b1("segunda_quincena")

    def _fortnightly_is_b1(self, option):
        self._record_answer("D10", option, D(2025, 1, 1))
        self.ana.create_version(
            {
                "date_version": D(2026, 1, 1),
                "struct_id": self.company.l10n_do_payroll_structure("fortnightly").id,
                "schedule_pay": "bi-monthly",
            }
        )
        self.march(without=self.ana)
        last = calendar.monthrange(2026, 3)[1]
        first = self.payslip_for(self.ana, D(2026, 3, 1), D(2026, 3, 15))
        first.action_payslip_done()
        second = self.payslip_for(
            self.ana, D(2026, 3, 16), D(2026, 3, last), {"DO_INC": 10000.0}
        )
        second.action_payslip_done()
        self.answers()
        filing = self.generated()
        self.assertEqual(self.line_of(filing, self.ana).payslip_ids, first | second)
        self.assertEqual(self.content(filing), example("B1_AM_032026.txt"))


@tagged("post_install", "-at_install")
class TestWhoIsInTheFile(AmArCase):
    def test_04_income_type_and_dt1(self):
        """Test 4 (R17, DT1, T-E19): Carla's income type 0003 needs DT1; with
        instructivo her line ends 0003 before the block; with plantilla,
        T-E19 naming 0003; 0009 with instructivo, T-E19."""
        self.carla.version_id.l10n_do_tss_income_type = "0003"
        self.march()
        self.answers(DT1=None)
        filing = self.spanish(self.filing())
        self.assertMessage(filing, "T-E16", "DT1", severity="error")

        self._record_answer("DT1", "instructivo", D(2025, 1, 1))
        filing.action_check()
        self.assertFalse(self.checks(filing, severity="error"))
        filing.action_generate()
        carla = record_of(self.content(filing), b"99900000037")
        self.assertEqual(carla[INCOME_TYPE], b"0003")
        self.assertEqual(carla[312:], b"020000000005000.00")

        self._record_answer("DT1", "plantilla", D(2026, 1, 1))
        other = self.spanish(self.filing())
        self.assertMessage(
            other,
            "T-E19",
            "El tipo de ingreso 0003 de Carla Ejemplo Díaz no está en la lista",
            employee=self.carla,
            severity="error",
        )
        with self.assertRaises(UserError):
            other.action_generate()

        self._record_answer("DT1", "instructivo", D(2026, 2, 1))
        self.carla.version_id.l10n_do_tss_income_type = "0009"
        third = self.spanish(self.filing())
        self.assertMessage(third, "T-E19", "0009", employee=self.carla)

    def test_r47_period_without_payslips(self):
        """R47, T-E3: a period with no payslip in force gives a document with
        no line, an error, and no file."""
        self.march()
        self.answers()
        filing = self.filing(month=5)
        self.assertFalse(filing.line_ids)
        self.assertMessage(
            filing, "T-E3", "El documento no tiene ninguna línea.", severity="error"
        )
        with self.assertRaises(UserError):
            filing.action_generate()
        self.assertFalse(filing.output_ids)

    def test_05_draft_payslip_stops_compute(self):
        """Test 5 (R26, T-E2): Bruno's March payslip in draft stops Calcular
        with T-E2 naming it; a payslip waiting for verification does too."""
        self.march(without=self.bruno)
        self.answers()
        draft = self.payslip(self.bruno, 2026, 3)
        filing = self.spanish(self.filing(compute=False))
        with self.assertRaises(UserError) as error:
            filing.action_compute()
        message = str(error.exception)
        self.assertTrue(message.startswith(T_E2), message)
        self.assertIn("Bruno Inventado Gómez", message)
        self.assertIn("Confírmelas o elimínelas antes de preparar el archivo.", message)
        self.assertFalse(filing.line_ids)
        # Comprobar reports the same error, and Generar archivo stops on it.
        filing.action_check()
        self.assertMessage(filing, "T-E2", "Bruno Inventado Gómez", severity="error")
        with self.assertRaises(UserError):
            filing.action_generate()

        draft.state = "verify"
        with self.assertRaises(UserError) as error:
            filing.action_compute()
        self.assertIn("Bruno Inventado Gómez", str(error.exception))

        draft.action_payslip_done()
        filing.action_compute()
        self.assertEqual(len(filing.line_ids), 4)
        self.assertFalse(self.checks(filing, "T-E2"))

    def test_06_version_without_payslip(self):
        """Test 6 (R27, T-W1): Carla has no March payslip: a warning names
        her; the file has 3 detail lines and summary S000005."""
        self.march(without=self.carla)
        self.answers()
        filing = self.spanish(self.filing())
        self.assertMessage(
            filing,
            "T-W1",
            "Carla Ejemplo Díaz tiene contrato vigente en el período pero ninguna "
            "nómina confirmada",
            employee=self.carla,
            severity="warning",
        )
        filing.action_generate()
        content = self.content(filing)
        self.assertEqual(len(records(content)), 5)
        self.assertEqual(records(content)[-1], b"S000005")
        self.assertNotIn(b"99900000037", content)

    def test_06_version_outside_the_period(self):
        """R27: versions that do not touch the period give no warning: one
        that ended before it (Darío, archived), one starting after it."""
        self.march()
        self.answers()
        self._employee(
            "Irene Reciente Vega", 36000.0, "99900000102", start=D(2026, 7, 1)
        )
        filing = self.filing()
        self.assertFalse(self.checks(filing, "T-W1"))
        self.dario.version_id.contract_date_end = D(2026, 3, 1)
        filing.action_compute()
        self.assertMessage(filing, "T-W1", employee=self.dario)

    def test_r25_dt5_payees_without_version(self):
        """R25, DT5, T-W7: a March payment to Olga, whose version ended in
        February, needs DT5; incluir writes her with Salario_SS 0.00;
        excluir leaves her out with a warning, and the file is B.1."""
        olga = self._employee("Olga Pasada Ríos", 30000.0, "99900000136")
        self.march()
        slip = self.confirm(olga, 2026, 3)
        # Her contract is then ended at the end of February (entered late).
        olga.version_id.contract_date_end = D(2026, 2, 28)
        self.answers(DT5=None)
        filing = self.spanish(self.filing())
        self.assertMessage(filing, "T-E16", "DT5", severity="error")
        line = self.line_of(filing, olga)
        self.assertEqual(line.payslip_ids, slip)
        self.assertTrue(line.no_version)

        self._record_answer("DT5", "incluir", D(2025, 1, 1))
        filing.action_check()
        self.assertFalse(self.checks(filing, severity="error"))
        filing.action_generate()
        content = self.content(filing)
        self.assertEqual(len(records(content)), 7)
        olga_record = record_of(content, b"99900000136")
        self.assertEqual(olga_record[SALARY_SS], b"0000000000000.00")
        self.assertEqual(olga_record[SALARY_ISR], b"0000000030000.00")
        self.assertEqual(olga_record[INFOTEP], b"0000000030000.00")

        self._record_answer("DT5", "excluir", D(2026, 1, 1))
        other = self.spanish(self.filing())
        self.assertMessage(
            other,
            "T-W7",
            "No se incluyen pagos a personas sin contrato vigente: Olga Pasada Ríos.",
            severity="warning",
        )
        other.action_generate()
        self.assertEqual(self.content(other), example("B1_AM_032026.txt"))

    def test_11_reversed_payslip(self):
        """Test 11 (R21): after the AM, Ana's March payslip is reversed and a
        new one with a commission and an incentive confirmed: the AR counts
        only the new one."""
        old = self.march().filtered(lambda p: p.employee_id == self.ana)
        self.answers()
        am = self.generated()
        am_content = self.content(am)
        refund = self.reverse(old)
        self.assertTrue(refund.credit_note)
        new = self.confirm(self.ana, 2026, 3, {"DO_COM": 10000.0, "DO_INC": 10000.0})
        ar = self.generated("AR")
        self.assertEqual(self.line_of(ar, self.ana).payslip_ids, new)
        self.assertEqual(ar.file_name, "AR_199000013_032026.txt")
        ana = record_of(self.content(ar), b"99900000011")
        self.assertEqual(ana[:5], b"D001C")
        self.assertEqual(ana[SALARY_SS], b"0000000070000.00")
        self.assertEqual(ana[SALARY_ISR], b"0000000000000.00")
        self.assertEqual(ana[OTHER_PAY], b"0000000010000.00")
        self.assertEqual(ana[INFOTEP], b"0000000000000.00")
        self.assertTrue(self.content(ar).startswith(b"EAR  199000013032026\r\n"))
        self.assertEqual(self.content(am), am_content)


@tagged("post_install", "-at_install")
class TestWindow(AmArCase):
    def test_12_kind_proposed_from_today(self):
        """Test 12 (R29, T-W2): on 2026-04-10 the new document proposes AR
        for 032026, and an AM then gets T-W2; on 2026-03-20 it proposes AM
        for March, and an AR then gets the other T-W2."""
        self.march()
        self.answers()
        with freeze_time("2026-04-10"):
            form = Form(self.Filing)
            self.assertEqual(
                (form.period_month, form.period_year, form.kind), ("3", 2026, "AR")
            )
            filing = self.spanish(self.filing("AM"))
            end = filing._l10n_do_window()[1]
            self.assertMessage(
                filing,
                "T-W2",
                "La autodeterminación mensual de 03/2026 se envía hasta el "
                f"{end:%d/%m/%Y}; después se usa la retroactiva.",
                severity="warning",
            )
            self.assertFalse(self.checks(self.filing("AR"), "T-W2"))
        with freeze_time("2026-03-20"):
            form = Form(self.Filing)
            form.period_month = "3"
            form.period_year = 2026
            self.assertEqual(form.kind, "AM")
            filing = self.spanish(self.filing("AR"))
            end = filing._l10n_do_window()[1]
            self.assertMessage(
                filing,
                "T-W2",
                "El período 03/2026 aún está en plazo para la autodeterminación "
                f"mensual (hasta el {end:%d/%m/%Y}).",
                severity="warning",
            )
            self.assertFalse(self.checks(self.filing("AM"), "T-W2"))

    def test_r34_replaces_earlier_file(self):
        """R34, T-W6: a new AM or AR of a period that already has a
        generated or presented one warns that it replaces it; a discarded
        one does not count."""
        self.march()
        self.answers()
        first = self.generated()
        second = self.spanish(self.filing("AR"))
        self.assertMessage(
            second,
            "T-W6",
            "Ya existe AM 032026 para este período; al cargar este archivo, la TSS "
            "lo reemplazará por completo.",
            severity="warning",
        )
        self.assertFalse(self.checks(first, "T-W6"))
        first.with_user(self.manager)._l10n_do_discard("Generado por error")
        second.action_check()
        self.assertFalse(self.checks(second, "T-W6"))


@tagged("post_install", "-at_install")
class TestCredits(AmArCase):
    def test_13_balance_in_favour(self):
        """Test 13 (R32, DT3): Ana's IR-13 balance of 5,000.00 notified on
        2026-03-05: March 3,486.65 applied or 5,000.00 available; April
        1,513.35 either way."""
        self.credit(self.ana, "saldo_favor_ir13")
        self.confirm(self.ana, 2026, 3)
        self.answers()
        march = self.generated()
        self.assertEqual(
            {d.code: d.option_code for d in march.decision_ids}["DT3"], "aplicado"
        )
        ana = record_of(self.content(march), b"99900000011")
        self.assertEqual(ana[BALANCE], b"0000000003486.65")

        self._record_answer("DT3", "disponible", D(2026, 3, 1))
        ana = record_of(self.content(self.generated()), b"99900000011")
        self.assertEqual(ana[BALANCE], b"0000000005000.00")

        self.confirm(self.ana, 2026, 4)
        ana = record_of(self.content(self.generated(month=4)), b"99900000011")
        self.assertEqual(ana[BALANCE], b"0000000001513.35")
        self._record_answer("DT3", "aplicado", D(2026, 4, 1))
        ana = record_of(self.content(self.generated(month=4)), b"99900000011")
        self.assertEqual(ana[BALANCE], b"0000000001513.35")

    def test_r32_available_balance_needs_dt3(self):
        """DT3 is needed when an employee has an IR-13 balance available in
        the period even if the payslip applied none of it."""
        self.march()
        # Notified after Frank's March payslip was confirmed: none of it used.
        self.credit(self.frank, "saldo_favor_ir13").date_notified = D(2026, 3, 31)
        self.answers(DT3=None)
        filing = self.filing()
        self.assertEqual(self.line_of(filing, self.frank).balance_available, 5000.0)
        self.assertMessage(filing, "T-E16", "DT3")

    def test_19_education_credit_warning(self):
        """Test 19 (T-W5): with D8 compensar, Ana's IR-18 credit applied in
        March gives a warning naming her and 3,486.65; the file is still
        made."""
        self._record_answer("D8", "compensar", D(2026, 1, 1))
        self.credit(self.ana, "gastos_educativos_ir18")
        self.confirm(self.ana, 2026, 3)
        self.answers()
        filing = self.spanish(self.filing())
        self.assertMessage(
            filing,
            "T-W5",
            "Ana Ficticia Pérez recibió en este período un crédito educativo (IR-18) "
            "de 3,486.65.",
            employee=self.ana,
            severity="warning",
        )
        filing.action_generate()
        self.assertEqual(filing.state, "generated")


@tagged("post_install", "-at_install")
class TestFileNeverChanges(AmArCase):
    """Issue rule: a generated file never changes afterwards, whatever
    happens to the payslips, the employees or the decisions."""

    def setUp(self):
        super().setUp()
        self.slips = self.march()
        self.answers()
        self.filing_ = self.generated()
        self.kept = self._state(self.filing_)

    def _state(self, filing):
        filing.invalidate_recordset()
        lines = filing.line_ids.read(
            load=None,
            fields=[
                "employee_id",
                "payslip_ids",
                "id_type",
                "id_number",
                "first_names",
                "last_name1",
                "last_name2",
                "sex",
                "birthday",
                "income_type",
                "salary_ss",
                "salary_isr",
                "other_pay",
                "salary_infotep",
                "balance_applied",
                "exempt_income",
            ],
        )
        decisions = filing.decision_ids.read(
            ["code", "option_code", "option_name", "date_from", "user_id"],
            load=None,
        )
        output = filing.output_ids
        return {
            "bytes": self.content(filing),
            "sha256": filing.file_sha256,
            "name": filing.file_name,
            "size": output.size,
            "state": filing.state,
            "lines": lines,
            "decisions": decisions,
        }

    def assertUnchanged(self):
        filing = self.filing_
        self.assertEqual(self._state(filing), self.kept)
        self.assertEqual(self.kept["bytes"], example("B1_AM_032026.txt"))
        self.assertTrue(filing.output_ids._l10n_do_intact())
        self.assertEqual(filing.action_download()["type"], "ir.actions.act_url")
        with self.assertRaises(UserError):
            filing.action_compute()

    def test_after_payslips_change(self):
        ana = self.slips.filtered(lambda p: p.employee_id == self.ana)
        self.reverse(ana)
        self.assertUnchanged()
        self.confirm(self.ana, 2026, 3, {"DO_COM": 10000.0})
        self.assertUnchanged()
        self.payslip(self.carla, 2026, 4)
        self.assertUnchanged()

    def test_after_employees_change(self):
        self.frank.write(
            {
                "l10n_do_tss_first_names": "Francisco",
                "l10n_do_tss_last_name1": "Otro",
                "birthday": D(1991, 1, 1),
                "passport_id": "X0000009",
            }
        )
        self.assertUnchanged()
        self.ana.name = "Ana Cambiada Pérez"
        self.carla.version_id.l10n_do_tss_income_type = "0003"
        self.assertUnchanged()
        self.bruno.version_id.contract_date_end = D(2026, 3, 31)
        self.bruno.action_archive()
        self.assertUnchanged()

    def test_after_decisions_change(self):
        self.answers(D(2026, 1, 1), DT2="monto", DT4="ss_reportado")
        self.assertUnchanged()
        # A new computation with the new answers gives B.2, in a new document.
        self.assertEqual(self.content(self.generated()), example("B2_AM_032026.txt"))
        self.assertUnchanged()
        self.answers(D(2026, 2, 1), DT2="ceros", DT4=None, DT1="plantilla")
        self.assertUnchanged()

    def test_after_lines_are_relinked(self):
        """The lines keep their payslips: nothing the payslip side does
        empties the link."""
        slip = self.slips.filtered(lambda p: p.employee_id == self.carla)
        self.assertIn(slip, self.filing_.line_ids.payslip_ids)
        with self.assertRaises(UserError):
            self.line_of(self.filing_, self.carla).write(
                {"payslip_ids": [Command.clear()]}
            )
        self.assertUnchanged()
