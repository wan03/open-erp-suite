# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step F2 of specs/l10n_do_payroll_filings.md: filed documents and their
lifecycle (R4-R11), the setup data (R15-R18), the decisions (R12, R19), the
ISR salary of each payslip (R23), the identity of a line (R24), the checks
(R47) and how a file is written (R50-R53); acceptance tests 3, 7, 8, 9, 10,
20 and 21."""

import base64
import socket
from unittest.mock import patch

import psycopg2
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged
from odoo.tools import mute_logger

from ..hooks import post_init_hook
from .common import B1_SHA256, G_E1, G_E2, G_E3, D, TssCase, example, sha256


@tagged("post_install", "-at_install")
class TestDecisions(TssCase):
    def test_r19_decisions_shipped(self):
        """R12, R19: DT1-DT5 are shipped with their options and sources, in
        Spanish, and nothing is answered for a company."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        decisions = es["l10n_do.payroll.decision"].search(
            [("code", "in", ("DT1", "DT2", "DT3", "DT4", "DT5"))]
        )
        self.assertEqual(
            {d.code: d.option_ids.mapped("code") for d in decisions},
            {
                "DT1": ["instructivo", "plantilla"],
                "DT2": ["ceros", "monto"],
                "DT3": ["aplicado", "disponible"],
                "DT4": ["ss_cero", "ss_reportado"],
                "DT5": ["incluir", "excluir"],
            },
        )
        self.assertTrue(all(decisions.option_ids.mapped("basis")))
        self.assertTrue(all(decisions.mapped("condition")))
        self.assertFalse(
            self.env["l10n_do.payroll.decision.answer"].search(
                [("decision_id", "in", decisions.ids)]
            )
        )
        by_code = {d.code: d for d in decisions}
        self.assertEqual(
            by_code["DT2"].question,
            "Cuando el salario ISR es igual al salario de la Seguridad Social, ¿qué "
            "se escribe en el campo «Salario ISR»?",
        )
        self.assertEqual(
            by_code["DT1"].option_ids.mapped("name"),
            [
                "Lista del instructivo de la TSS, versión 6.0 (0001 a 0008)",
                "Lista de las plantillas Excel de la TSS (0001, 0006, 0009, 0010 y "
                "0011)",
            ],
        )
        self.assertEqual(
            by_code["DT5"].option_ids.mapped("name"),
            ["Sí, con salario de la Seguridad Social en cero", "No"],
        )

    def test_03_missing_decisions(self):
        """Test 3 (R12, T-E16): without any DT answer, Comprobar lists T-E16
        naming DT2 and DT4 in one message; without Frank's payslip, only
        DT2."""
        self.march()
        filing = self.filing()
        self.spanish(filing).action_check()
        error = self.checks(filing, "T-E16")
        self.assertEqual(len(error), 1)
        self.assertEqual(error.severity, "error")
        self.assertIn("DT2", error.message)
        self.assertIn("DT4", error.message)
        self.assertNotIn("DT1", error.message)
        self.assertTrue(error.message.startswith("Este documento necesita decisiones"))
        with self.assertRaises(UserError) as refusal:
            self.spanish(filing).action_generate()
        self.assertIn("T-E16", str(refusal.exception))
        self.assertEqual(filing.state, "draft")
        self.assertFalse(filing.output_ids)

    def test_03_missing_decisions_without_frank(self):
        """Test 3 (R12, T-E16): without Frank's payslip, only DT2."""
        self.march(without=self.frank)
        filing = self.filing()
        error = self.checks(filing, "T-E16")
        self.assertIn("DT2", error.message)
        self.assertNotIn("DT4", error.message)

    def test_r4_decisions_kept(self):
        """R4, R12: the generated document keeps the answers it used, with
        code, option, start date and who chose them."""
        self.march()
        self.answers()
        filing = self.generated()
        self.assertEqual(
            {
                (d.code, d.option_code, d.date_from, d.user_id)
                for d in filing.decision_ids
            },
            {
                ("DT2", "ceros", D(2025, 1, 1), self.env.user),
                ("DT4", "ss_cero", D(2025, 1, 1), self.env.user),
            },
        )


@tagged("post_install", "-at_install")
class TestChecks(TssCase):
    def test_07_refusals(self):
        """Test 7 (R24, R47): each refusal alone on top of test 1's data."""
        self.march()
        self.answers()
        self.assertFalse(self.checks(self.filing(), severity="error"))

        with self.subTest(check="T-E6"):
            karen = self._employee(
                "Karen Residente Gil",
                40000.0,
                nss="199000106",
                start=D(2026, 3, 1),
                passport_id="Y0000002",
                sex="female",
                birthday=D(1995, 2, 2),
            )
            self.confirm(karen, 2026, 3)
            filing = self.filing()
            line = self.line_of(filing, karen)
            self.assertEqual((line.id_type, line.id_number), ("N", "199000106"))
            self.assertFalse(self.checks(filing, severity="error"))
            karen.ssnid = "199000107"
            filing = self.filing()
            self.spanish(filing).action_check()
            error = self.checks(filing, "T-E6")
            self.assertEqual(
                error.message,
                "El NSS 199000107 de Karen Residente Gil no es válido: debe tener "
                "9 dígitos y un dígito verificador correcto.",
            )
            karen.ssnid = "199000106"

        with self.subTest(check="T-E8"):
            self.frank.birthday = False
            filing = self.filing()
            self.spanish(filing).action_check()
            error = self.checks(filing, "T-E8")
            self.assertEqual(
                error.message,
                "Frank Extranjero Lima está registrado con pasaporte y le falta: "
                "fecha de nacimiento.",
            )
            self.frank.birthday = D(1990, 4, 15)

        for names, char in (("Frank2", "2"), ("Françoise", "ç")):
            with self.subTest(check="T-E9", names=names):
                self.frank.l10n_do_tss_first_names = names
                filing = self.filing()
                self.spanish(filing).action_check()
                error = self.checks(filing, "T-E9")
                self.assertEqual(
                    error.message,
                    f"El campo Nombres (TSS) de Frank Extranjero Lima no es válido "
                    f"para la TSS: caracteres no admitidos: «{char}».",
                )
        self.frank.l10n_do_tss_first_names = "Frank"

        with self.subTest(check="T-E1"):
            # base_vat, when installed, refuses a number with a wrong length
            company = self.company.with_context(no_vat_validation=True)
            company.vat = "19900001"
            filing = self.filing()
            self.spanish(filing).action_check()
            self.assertEqual(
                self.checks(filing, "T-E1").message,
                "El RNC o la cédula de la empresa debe tener 9 u 11 dígitos; tiene "
                "«19900001».",
            )
            with self.assertRaises(UserError):
                filing.action_generate()
            company.vat = "199000013"
        self.assertFalse(self.checks(self.filing(), severity="error"))

    def test_r47_line_checks(self):
        """R47: the checks of a line, all reported at once; errors stop the
        file, with every error in the message."""
        self.march()
        self.answers()
        filing = self.filing()
        ana, bruno, carla, frank = (
            self.line_of(filing, employee)
            for employee in (self.ana, self.bruno, self.carla, self.frank)
        )
        ana.write({"id_number": "9990000001", "salary_isr": -1.0})
        bruno.write({"agent_rnc": "19900004", "payroll_key": "1000"})
        carla.write(
            {
                "salary_ss": 10000000000000.0,
                "exempt_income": {"02": 5000.0, "04": 100.0},
            }
        )
        frank.write({"id_number": "X-0000001", "last_name1": False, "sex": False})
        self.spanish(filing).action_check()
        codes = set(self.checks(filing, severity="error").mapped("code"))
        self.assertEqual(
            codes, {"T-E5", "T-E7", "T-E8", "T-E11", "T-E13", "T-E14", "T-E15", "T-E21"}
        )
        messages = {check.code: check.message for check in filing.check_ids}
        self.assertEqual(
            messages["T-E5"],
            "La cédula 9990000001 de Ana Ficticia Pérez debe tener 11 dígitos.",
        )
        self.assertEqual(
            messages["T-E8"],
            "Frank Extranjero Lima está registrado con pasaporte y le falta: "
            "Primer apellido (TSS), sexo.",
        )
        self.assertEqual(
            messages["T-E15"],
            "Carla Ejemplo Díaz tiene ingresos exentos con el código 04, que el "
            "archivo no admite.",
        )
        self.assertEqual(
            messages["T-E21"],
            "La clave de nómina «1000» no es válida: debe ser un número del 1 al 999.",
        )
        with self.assertRaises(UserError) as refusal:
            self.spanish(filing).action_generate()
        for code in codes:
            self.assertIn(code, str(refusal.exception))
        self.assertEqual(filing.state, "draft")

        # T-E4, T-E10, T-E12, T-E17 on a fresh computation.
        filing = self.filing()
        ana, bruno, carla, frank = (
            self.line_of(filing, employee)
            for employee in (self.ana, self.bruno, self.carla, self.frank)
        )
        ana.write({"id_type": False, "id_number": False})
        carla.write({"id_number": bruno.id_number})
        bruno.write(
            {
                "salary_ss": 0.0,
                "salary_isr": 0.0,
                "salary_infotep": 0.0,
                "other_pay": 0.0,
            }
        )
        frank.write({"last_name2": "Ÿves"})
        self.company.l10n_do_tss_encoding = "iso-8859-1"
        self.spanish(filing).action_check()
        messages = {check.code: check.message for check in filing.check_ids}
        self.assertEqual(
            messages["T-E4"], "Ana Ficticia Pérez no tiene cédula, NSS ni pasaporte."
        )
        self.assertIn("Bruno Inventado Gómez", messages["T-E10"])
        self.assertIn("aparece más de una vez en el documento", messages["T-E10"])
        self.assertEqual(
            messages["T-E12"],
            "La línea de Bruno Inventado Gómez no tiene ningún monto mayor que cero.",
        )
        self.assertEqual(
            messages["T-E17"],
            "El carácter «Ÿ» de Segundo apellido (TSS) de Frank Extranjero Lima no "
            "se puede escribir con la codificación iso-8859-1.",
        )
        self.assertIn("T-E9", filing.check_ids.mapped("code"))

    def test_r24_identity(self):
        """R24: cédula (C); else the NSS padded to 9 digits (N); else the
        passport (P). Names, sex and birth date only on P lines."""
        self.march()
        self.answers()
        filing = self.filing()
        self.assertEqual(
            [(line.id_type, line.id_number) for line in filing.line_ids],
            [
                ("C", "99900000011"),
                ("C", "99900000029"),
                ("C", "99900000037"),
                ("P", "X0000001"),
            ],
        )
        ana = self.line_of(filing, self.ana)
        self.assertFalse(ana.first_names or ana.sex or ana.birthday)
        frank = self.line_of(filing, self.frank)
        self.assertEqual(
            (
                frank.first_names,
                frank.last_name1,
                frank.last_name2,
                frank.sex,
                frank.birthday,
            ),
            ("Frank", "Extranjero", "Lima", "M", D(1990, 4, 15)),
        )
        nadia = self._employee(
            "Nadia Seguro Luna", 40000.0, nss="1990001", start=D(2026, 3, 1)
        )
        self.confirm(nadia, 2026, 3)
        line = self.line_of(self.filing(), nadia)
        self.assertEqual((line.id_type, line.id_number), ("N", "1990001".zfill(9)))

    def test_08_encoding_and_line_end(self):
        """Test 8 (R18, R52): a passport worker's accented names in
        windows-1252 and in ascii; with LF, test 1's file is 1,299 bytes."""
        self.march()
        self.answers()
        self.frank.write(
            {"l10n_do_tss_first_names": "Ñúñez", "l10n_do_tss_last_name1": "Peña"}
        )

        def frank_record(filing):
            return next(
                record
                for record in self.content(filing).split(b"\r\n")
                if record.startswith(b"D001P")
            )

        record = frank_record(self.generated())
        self.assertEqual(record[30:35], bytes.fromhex("D1 FA F1 65 7A"))
        self.assertEqual(record[80:84], bytes.fromhex("50 65 F1 61"))
        self.company.l10n_do_tss_encoding = "ascii"
        record = frank_record(self.generated())
        self.assertEqual(record[30:35], b"Nunez")
        self.assertEqual(record[80:84], b"Pena")

        self.company.l10n_do_tss_encoding = "windows-1252"
        self.frank.write(
            {"l10n_do_tss_first_names": "Frank", "l10n_do_tss_last_name1": "Extranjero"}
        )
        self.company.l10n_do_tss_line_end = "lf"
        content = self.content(self.generated())
        self.assertEqual(len(content), 1299)
        self.assertEqual(content, example("B1_AM_032026.txt").replace(b"\r\n", b"\n"))

    def test_r53_reproducible(self):
        """R50-R53: generating twice from the same data gives the same bytes:
        header, details, summary, each ending CR LF, nothing else."""
        self.march()
        self.answers()
        first = self.content(self.generated())
        second = self.content(self.generated())
        self.assertEqual(sha256(first), sha256(second))
        self.assertEqual(sha256(first), B1_SHA256)
        self.assertTrue(first.endswith(b"\r\nS000006\r\n"))
        self.assertFalse(first.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n\r\n", first)


@tagged("post_install", "-at_install")
class TestLifecycle(TssCase):
    def test_09_presented_never_changes(self):
        """Test 9 (R4-R11, G-E1, G-E2): a presented AM refuses every change,
        for the payroll manager and the superuser alike; its correction on
        2026-04-10 is a draft AR linked to it."""
        self.march()
        self.answers()
        filing = self.generated(user=self.officer)
        content, digest = self.content(filing), filing.file_sha256
        self.assertEqual(
            (filing.state, filing.generated_by_id, filing.file_name),
            ("generated", self.officer, "AM_199000013_032026.txt"),
        )
        self.assertTrue(filing.generated_at)
        action = filing.with_user(self.manager).action_mark_presented()
        wizard = Form(
            self.env[action["res_model"]]
            .with_user(self.manager)
            .with_context(**action["context"])
        )
        wizard.date = D(2026, 4, 2)
        wizard.reference = "SUIR-0001"
        wizard.save().action_confirm()
        self.assertEqual(
            (
                filing.state,
                filing.presented_date,
                filing.presented_reference,
                filing.presented_by_id,
            ),
            ("presented", D(2026, 4, 2), "SUIR-0001", self.manager),
        )
        self.assertTrue(filing.presented_at)

        manager = filing.with_user(self.manager).with_context(lang="es_DO")
        refusals = (
            (G_E1, lambda: manager.line_ids[0].write({"salary_ss": 1.0})),
            (
                G_E1,
                lambda: manager.output_ids.write(
                    {"data": base64.b64encode(b"otro contenido")}
                ),
            ),
            (G_E1, lambda: manager.write({"period_month": "4"})),
            (G_E1, lambda: manager.line_ids[0].unlink()),
            (G_E1, lambda: manager.decision_ids.unlink()),
            (G_E2, lambda: manager.unlink()),
            (G_E2, lambda: manager.action_discard()),
            (G_E2, lambda: manager.write({"state": "draft"})),
            (G_E2, lambda: manager.sudo().write({"state": "draft"})),
            (G_E1, lambda: manager.sudo().output_ids.write({"sha256": "0" * 64})),
        )
        for message, refused in refusals:
            with self.subTest(message=message), self.assertRaises(UserError) as error:
                refused()
            self.assertEqual(str(error.exception), message)
        with self.assertRaises(UserError):
            manager.action_generate()
        with self.assertRaises(UserError):
            manager.action_compute()

        with freeze_time("2026-04-10"):
            action = filing.with_user(self.manager).action_create_correction()
        correction = self.Filing.browse(action["res_id"])
        self.assertEqual(
            (
                correction.kind,
                correction.period_code,
                correction.state,
                correction.corrects_id,
            ),
            ("AR", "032026", "draft", filing),
        )
        self.assertEqual(len(correction.line_ids), 4)
        self.assertEqual(filing.correction_ids, correction)
        self.assertEqual(self.content(filing), content)
        self.assertEqual(filing.file_sha256, digest)
        self.assertEqual(filing.state, "presented")

    def test_r10_correction_in_window_is_am(self):
        """R10, R29: an AM corrected while its window is still open is an
        AM."""
        self.march()
        self.answers()
        filing = self.generated()
        with freeze_time("2026-04-02"):
            action = filing.action_create_correction()
        self.assertEqual(self.Filing.browse(action["res_id"]).kind, "AM")

    def test_r8_r9_r11_discard_and_delete(self):
        """R8, R9, R11: only a draft is deleted; a generated document that was
        not presented is discarded with a reason and stays downloadable; a
        discarded one is not presented; the date presented is not after
        today."""
        self.march()
        self.answers()
        draft = self.filing(compute=False)
        draft.unlink()
        filing = self.generated()
        with self.assertRaises(UserError) as error:
            self.spanish(filing).unlink()
        self.assertEqual(str(error.exception), G_E1)
        with self.assertRaises(UserError):
            filing.with_user(self.manager)._l10n_do_mark_presented(
                D(2027, 1, 2), "SUIR-0002"
            )
        with self.assertRaises(UserError):
            filing.with_user(self.manager)._l10n_do_discard(" ")
        action = filing.with_user(self.manager).action_discard()
        wizard = (
            self.env[action["res_model"]]
            .with_user(self.manager)
            .create(
                {"filing_id": filing.id, "reason": "Cargado con un error de prueba"}
            )
        )
        wizard.action_confirm()
        self.assertEqual(
            (filing.state, filing.discard_reason, filing.discarded_by_id),
            ("discarded", "Cargado con un error de prueba", self.manager),
        )
        self.assertEqual(filing.action_download()["type"], "ir.actions.act_url")
        with self.assertRaises(UserError):
            filing.with_user(self.manager).action_mark_presented()
        with self.assertRaises(UserError):
            filing.with_user(self.manager).action_create_correction()

    def test_10_altered_bytes(self):
        """Test 10 (R7, G-E3): a download is logged in the chatter; once the
        stored bytes are changed by SQL, Descargar is refused with G-E3 and the
        document shows an error check."""
        self.march()
        self.answers()
        filing = self.generated()
        action = filing.with_user(self.officer).action_download()
        output = filing.output_ids
        self.assertEqual(
            action,
            {
                "type": "ir.actions.act_url",
                "url": f"/l10n_do_payroll_tss/download/{output.id}",
                "target": "download",
            },
        )
        log = filing.message_ids.filtered(lambda m: output.sha256 in (m.body or ""))
        self.assertEqual(log.author_id, self.officer.partner_id)
        self.assertIn("AM_199000013_032026.txt", log.body)

        altered = self.content(filing).replace(b"60000.00", b"60001.00", 1)
        self.env.cr.execute(
            "UPDATE l10n_do_payroll_filing_output SET data = %s WHERE id = %s",
            [psycopg2.Binary(base64.b64encode(altered)), output.id],
        )
        output.invalidate_recordset(["data"])
        action = self.spanish(filing).with_user(self.officer).action_download()
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "danger")
        self.assertEqual(action["params"]["message"], G_E3)
        error = self.checks(filing, "G-E3")
        self.assertEqual((error.severity, error.message), ("error", G_E3))
        self.assertEqual(filing.state, "generated")

    def test_20_no_network(self):
        """Test 20 (R3): with outgoing connections blocked, test 1's AM is
        computed, generated and downloaded."""
        self.march()
        self.answers()
        with patch.object(
            socket.socket, "connect", side_effect=OSError("network blocked")
        ):
            filing = self.generated()
            action = filing.action_download()
        self.assertEqual(filing.file_sha256, B1_SHA256)
        self.assertEqual(action["type"], "ir.actions.act_url")

    @mute_logger("odoo.addons.base.models.ir_model", "odoo.addons.base.models.ir_rule")
    def test_21_access(self):
        """Test 21 (R13): the HR user and the accountant cannot read a filed
        document or the TSS payrolls; the payroll officer cannot mark
        presented, discard or answer DT1; other companies' documents are not
        seen."""
        self.march()
        self.answers()
        filing = self.generated(user=self.officer)
        payroll = self.company._l10n_do_tss_default_payroll()
        for user in (self.hr_user, self.accountant):
            for record in (filing, payroll, filing.line_ids[:1], filing.output_ids):
                with (
                    self.subTest(user=user.login, model=record._name),
                    self.assertRaises(AccessError),
                ):
                    record.with_user(user).read(["display_name"])
        officer = filing.with_user(self.officer)
        with self.assertRaises(AccessError):
            officer.action_mark_presented()
        with self.assertRaises(AccessError):
            officer._l10n_do_mark_presented(D(2026, 4, 2), "SUIR-0001")
        with self.assertRaises(AccessError):
            officer.action_discard()
        with self.assertRaises(AccessError):
            officer.action_create_correction()
        with self.assertRaises(AccessError):
            self.env["l10n_do.payroll.decision.answer"].with_user(self.officer).create(
                {
                    "decision_id": self.env.ref("l10n_do_payroll_tss.decision_dt1").id,
                    "option_id": self.env.ref(
                        "l10n_do_payroll_tss.decision_dt1_plantilla"
                    ).id,
                    "date_from": D(2026, 1, 1),
                    "adviser_name": "Contadora de prueba",
                    "company_id": self.company.id,
                }
            )
        with self.assertRaises(AccessError):
            payroll.with_user(self.officer).write({"name": "Otra"})
        other = self._other_company("Segunda Empresa de Prueba SRL", vat="199000056")
        elsewhere = self.Filing.create(
            {
                "kind": "AM",
                "company_id": other.id,
                "period_month": "3",
                "period_year": 2026,
            }
        )
        self.assertNotIn(
            elsewhere, self.Filing.with_user(self.officer).search([("kind", "=", "AM")])
        )


@tagged("post_install", "-at_install")
class TestSetup(TssCase):
    def test_r15_default_payroll(self):
        """R15: each Dominican company gets 001 "Nómina principal", its
        default, at installation or when it first needs it."""
        payroll = self.company._l10n_do_tss_default_payroll()
        self.assertEqual((payroll.key, payroll.name), ("001", "Nómina principal"))
        self.assertEqual(self.company.l10n_do_tss_payroll_id, payroll)
        self.assertEqual(self.company._l10n_do_tss_default_payroll(), payroll)
        other = self._other_company("Tercera Empresa de Prueba SRL")
        post_init_hook(self.env)
        self.assertEqual(other.l10n_do_tss_payroll_id.key, "001")

    def test_r16_payroll_of_the_version(self):
        """R16: a version's TSS payroll gives the line's key; empty means the
        company's default."""
        self.march()
        self.answers()
        second = self.env["l10n_do.payroll.tss.payroll"].create(
            {"company_id": self.company.id, "key": "2", "name": "Nómina de prueba"}
        )
        self.carla.version_id.l10n_do_tss_payroll_id = second
        filing = self.filing()
        self.assertEqual(
            [line.payroll_key for line in filing.line_ids], ["001", "001", "001", "2"]
        )
        self.assertEqual(filing.line_ids[-1].employee_id, self.carla)
        records = self.content(self.generated()).split(b"\r\n")
        self.assertTrue(records[-3].startswith(b"D002C99900000037"))

    def test_r17_income_types(self):
        """R17: the income types of Appendix C.1, each with its code, name and
        list; empty means 0001."""
        es = self.env(context=dict(self.env.context, lang="es_DO"))
        labels = dict(
            es["hr.version"]
            ._fields["l10n_do_tss_income_type"]
            ._description_selection(es)
        )
        self.assertEqual(len(labels), 11)
        self.assertEqual(labels["0001"], "0001 Normal (ambas listas)")
        self.assertEqual(
            labels["0003"],
            "0003 Asalariado por hora o labora tiempo parcial (instructivo de la "
            "TSS v6.0)",
        )
        self.assertEqual(
            labels["0009"], "0009 Entrada de trabajador (plantillas Excel de la TSS)"
        )
        self.march()
        self.answers()
        self.assertEqual(self.filing().line_ids.mapped("income_type"), ["0001"] * 4)

    def test_r18_settings(self):
        """R18: windows-1252 and CRLF by default; the payroll manager changes
        them on the payroll's setup page, and each change is logged."""
        self.assertEqual(
            (self.company.l10n_do_tss_encoding, self.company.l10n_do_tss_line_end),
            ("windows-1252", "crlf"),
        )
        Setup = self.env["l10n_do.payroll.setup"].with_user(self.manager)
        action = Setup.action_open()
        setup = Setup.browse(action["res_id"])
        self.assertEqual(setup.tss_encoding, "windows-1252")
        setup.write({"tss_encoding": "ascii", "tss_line_end": "crlf"})
        setup.action_apply()
        self.assertEqual(self.company.l10n_do_tss_encoding, "ascii")
        log = self.env["l10n_do.payroll.tss.setting.log"].search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(
            (log.setting, log.old_value, log.new_value, log.user_id),
            ("l10n_do_tss_encoding", "windows-1252", "ascii", self.manager),
        )
        self.assertTrue(log.date)
        with self.assertRaises(AccessError):
            self.env["l10n_do.payroll.setup"].with_user(self.officer).action_open()


@tagged("post_install", "-at_install")
class TestSalaryIsr(TssCase):
    def test_r23_salary_isr(self):
        """R23: each payslip stores the sum of its taxable pay items that go
        to the salary field of the TSS file."""
        ana = self.payslip(self.ana, 2026, 3, inputs={"DO_COM": 10000.0})
        self.assertEqual(ana.l10n_do_salary_isr, 70000.0)
        ana = self.payslip(self.ana, 2026, 4, inputs={"DO_INC": 10000.0})
        self.assertEqual(ana.l10n_do_salary_isr, 60000.0)
        carla = self.payslip(self.carla, 2026, 3, inputs={"DO_VIAT": 5000.0})
        self.assertEqual(carla.l10n_do_salary_isr, 25000.0)

    def test_r23_vacation_pay_as_d7_says(self):
        """R23: vacation pay counts as salary only when the payslip's D7 said
        so."""
        self._record_answer("D7", "si", D(2025, 1, 1))
        slip = self.payslip(self.ana, 2026, 3, inputs={"DO_VAC": 5000.0})
        self.assertEqual(slip.l10n_do_salary_isr, 65000.0)
        self._record_answer("D7", "no", D(2026, 3, 1))
        slip.compute_sheet()
        self.assertEqual(slip.l10n_do_salary_isr, 60000.0)

    def test_r23_payslips_before_installation(self):
        """R23: for payslips confirmed before the module was installed, the
        installation computes it from their lines and says so in their
        chatter."""
        slip = self.confirm(self.ana, 2026, 3, {"DO_COM": 10000.0})
        self.env.cr.execute(
            "UPDATE hr_payslip SET l10n_do_salary_isr = 0 WHERE id = %s", [slip.id]
        )
        slip.invalidate_recordset(["l10n_do_salary_isr"])
        post_init_hook(self.env)
        self.assertEqual(slip.l10n_do_salary_isr, 70000.0)
        note = slip.message_ids.filtered(lambda m: "70,000.00" in (m.body or ""))
        self.assertEqual(len(note), 1)
        self.assertEqual(slip.state, "done")

    def test_r22_fields_of_the_line(self):
        """R22: each amount of a line is the sum of the stored values of the
        payslips in force."""
        self.march()
        self.answers()
        filing = self.filing()
        bruno = self.line_of(filing, self.bruno)
        self.assertEqual(
            (bruno.salary_ss, bruno.salary_isr, bruno.agent_rnc),
            (300000.0, 300000.0, "199000048"),
        )
        carla = self.line_of(filing, self.carla)
        self.assertEqual(carla.exempt_income, {"02": 5000.0})
        ana = self.line_of(filing, self.ana)
        self.assertEqual((ana.other_pay, ana.salary_infotep), (10000.0, 60000.0))
        self.assertEqual(
            ana.payslip_ids,
            self.env["hr.payslip"].search(
                [("employee_id", "=", self.ana.id), ("state", "=", "done")]
            ),
        )
        self.assertFalse(self.line_of(filing, self.frank).contributes)
        self.assertEqual(ana.payslip_ids.mapped(lambda p: len(p.line_ids) > 0), [True])
        self.assertEqual(
            filing.line_ids.mapped("employee_id"),
            self.ana | self.bruno | self.carla | self.frank,
        )
