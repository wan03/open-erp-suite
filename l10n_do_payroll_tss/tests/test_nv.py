# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step F4 of specs/l10n_do_payroll_filings.md: the changes file NV
(R35-R42); acceptance tests 14 to 17, and test 20 for the NV."""

import socket
from unittest.mock import patch

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import D, example, sha256
from .test_am_ar import AmArCase, records

B3_SHA256 = "5ac94db27ba4d55f5d97df8763e583916a449cf69d59ee9a0989d0a6f85553cb"
# Positions of Appendix A.2, 0-based slices of a detail record.
NV_TYPE = slice(4, 6)
NV_START = slice(6, 14)
NV_END = slice(14, 22)
NV_PERSON = slice(22, 48)
NV_NAMES_TO_BIRTH = slice(48, 187)
NV_SALARY_SS = slice(187, 203)
NV_BALANCE = slice(294, 310)


def nv_record_of(content, number, change_type=None):
    """The detail record of an NV for the document ``number``."""
    return next(
        record
        for record in records(content)[1:-1]
        if record[23:48].strip() == number
        and (change_type is None or record[NV_TYPE] == change_type)
    )


class NvCase(AmArCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.elena = cls._employee(
            "Elena Nueva Ruiz",
            45000.0,
            "99900000078",
            department=cls.ventas,
            start=D(2026, 4, 1),
        )

    def april_changes(self):
        """Test 14's data: Ana's second version from 2026-04-01 at 66,000.00;
        Bruno's version ends on 2026-04-30 with no successor."""
        self.ana.create_version({"date_version": D(2026, 4, 1), "wage": 66000.0})
        self.bruno.version_id.contract_date_end = D(2026, 4, 30)

    def april_payslips(self):
        for employee in (self.ana, self.bruno, self.carla, self.frank, self.elena):
            self.confirm(employee, 2026, 4)

    def proposals(self, filing):
        return sorted(
            (line.change_type, line.employee_id.name, line.date_start)
            for line in filing.line_ids
        )


@tagged("post_install", "-at_install")
class TestNvExample(NvCase):
    def test_14_example_b3(self):
        """Test 14 (R35-R37, R40): the NV of April 2026 proposes exactly IN
        for Elena, AD for Ana and SA for Bruno; the file is Appendix B.3."""
        self.april_changes()
        self.april_payslips()
        self.answers()
        filing = self.filing("NV", month=4)
        self.assertEqual(
            self.proposals(filing),
            [
                ("AD", "Ana Ficticia Pérez", D(2026, 4, 1)),
                ("IN", "Elena Nueva Ruiz", D(2026, 4, 1)),
                ("SA", "Bruno Inventado Gómez", D(2026, 4, 30)),
            ],
        )
        self.assertFalse(filing.line_ids.filtered("projected"))
        self.assertFalse(self.checks(filing, severity="error"))
        filing.action_generate()
        content = self.content(filing)
        self.assertEqual(content, example("B3_NV_042026.txt"))
        self.assertEqual(sha256(content), B3_SHA256)
        self.assertEqual(filing.file_name, "NV_199000013_042026.txt")
        self.assertEqual(filing.state, "generated")
        self.assertEqual(
            {line.employee_id for line in filing.line_ids},
            {self.ana, self.elena, self.bruno},
        )
        self.assertEqual(
            dict(
                self.Filing._fields["kind"]._description_selection(
                    self.env(context={"lang": "es_DO"})
                )
            )["NV"],
            "NV: novedades",
        )

    def test_20_no_network_nv(self):
        """Test 20 (R3) for test 14: with outgoing connections blocked, the NV
        is computed, generated and downloaded."""
        self.april_changes()
        self.april_payslips()
        self.answers()
        with patch.object(
            socket.socket, "connect", side_effect=OSError("network blocked")
        ):
            filing = self.filing("NV", month=4)
            filing.action_generate()
            action = filing.action_download()
        self.assertEqual(filing.file_sha256, B3_SHA256)
        self.assertEqual(action["type"], "ir.actions.act_url")

    def test_r35_several_nv_and_no_event(self):
        """R35: several NV may exist for one period; a period without any
        change gives a document with no line (T-E3) and no file."""
        self.april_changes()
        self.april_payslips()
        self.answers()
        first = self.filing("NV", month=4)
        first.action_generate()
        second = self.filing("NV", month=4)
        self.assertEqual(len(second.line_ids), 3)
        self.assertFalse(self.checks(second, "T-W6"))
        may = self.filing("NV", month=5)
        self.assertFalse(may.line_ids)
        self.assertMessage(may, "T-E3", severity="error")
        with self.assertRaises(UserError):
            may.action_generate()

    def test_r35_no_ad_without_wage_change(self):
        """R35 AD: a new version with the same wage is no change for the
        TSS; a departure date earlier than the contract's end is the exit."""
        self.ana.create_version({"date_version": D(2026, 4, 1), "wage": 60000.0})
        self.bruno.version_id.contract_date_end = D(2026, 5, 31)
        self.bruno.departure_date = D(2026, 4, 15)
        self.april_payslips()
        self.answers()
        filing = self.filing("NV", month=4)
        self.assertEqual(
            self.proposals(filing),
            [
                ("IN", "Elena Nueva Ruiz", D(2026, 4, 1)),
                ("SA", "Bruno Inventado Gómez", D(2026, 4, 15)),
            ],
        )

    def test_r30_dt2_and_dt4_on_nv(self):
        """R36 (R30, R31): an NV line follows DT2 like an AM line: with
        monto, Elena's Salario ISR is written; without DT2, T-E16."""
        self.april_changes()
        self.april_payslips()
        self.answers(DT2=None)
        filing = self.filing("NV", month=4)
        self.assertMessage(filing, "T-E16", "DT2", severity="error")
        self._record_answer("DT2", "monto", D(2025, 1, 1))
        filing.action_generate()
        elena = nv_record_of(self.content(filing), b"99900000078")
        self.assertEqual(elena[203:219], b"0000000000000.00")
        self.assertEqual(elena[219:235], b"0000000045000.00")


@tagged("post_install", "-at_install")
class TestNvByHand(NvCase):
    def test_15_projected_and_changed_by_hand(self):
        """Test 15 (R36, T-W3, R39, T-I1): before the April payslips, Elena's
        IN line is projected at 45,000.00 with T-W3; the officer changes it
        to 43,000.00: T-I1 names the officer and the proposal stays."""
        self.april_changes()
        self.confirm(self.ana, 2026, 3)
        self.confirm(self.bruno, 2026, 3)
        self.answers()
        filing = self.filing("NV", month=4, user=self.officer)
        elena = self.line_of(filing, self.elena)
        self.assertTrue(elena.projected)
        self.assertEqual(elena.salary_ss, 45000.0)
        # Ana's data change and Bruno's exit are projected too.
        projected = self.checks(filing, "T-W3", "warning")
        self.assertEqual(projected.employee_id, self.elena | self.ana | self.bruno)
        self.assertIn(
            "Montos proyectados para Elena Nueva Ruiz: todavía no hay nómina "
            "confirmada de este período.",
            projected.mapped("message"),
        )
        self.assertFalse(self.checks(filing, "T-I1"))
        self.assertEqual(
            nv_record_of(self._nv_bytes(filing), b"99900000078")[NV_SALARY_SS],
            b"0000000045000.00",
        )

        elena.with_user(self.officer).salary_ss = 43000.0
        self.assertEqual(elena.changed_by_id, self.officer)
        self.assertEqual(elena.proposed_values["salary_ss"], 45000.0)
        self.assertEqual(
            elena.with_context(lang="es_DO").proposal_summary,
            "Salario_SS: 45,000.00",
        )
        filing.with_user(self.officer).action_check()
        self.assertMessage(
            filing,
            "T-I1",
            "Línea modificada a mano por Oficial de nómina el ",
            employee=self.elena,
            severity="info",
        )
        filing.with_user(self.officer).action_generate()
        self.assertEqual(
            nv_record_of(self.content(filing), b"99900000078")[NV_SALARY_SS],
            b"0000000043000.00",
        )
        # R39: nothing Compute sets is typed.
        other = self.filing("NV", month=4)
        with self.assertRaises(UserError):
            self.line_of(other, self.elena).with_user(self.officer).write(
                {"proposed_values": {"salary_ss": 1.0}}
            )

    def _nv_bytes(self, filing):
        checks, answers, _collector = filing._l10n_do_checks()
        return filing._l10n_do_tss_bytes(answers)

    def test_r39_exclude_and_add(self):
        """R39: the officer excludes Bruno's exit and adds Carla's vacation
        by hand; the file has Elena, Ana and Carla, Carla's line takes her
        identity and April amounts, with her end date and no balance."""
        self.april_changes()
        self.april_payslips()
        self.answers()
        filing = self.filing("NV", month=4, user=self.officer)
        as_officer = filing.with_user(self.officer)
        self.line_of(filing, self.bruno).with_user(self.officer).excluded = True
        as_officer.write(
            {
                "change_line_ids": [
                    (
                        0,
                        0,
                        {
                            "employee_id": self.carla.id,
                            "change_type": "VC",
                            "date_start": D(2026, 4, 13),
                            "date_end": D(2026, 4, 17),
                        },
                    )
                ]
            }
        )
        carla = self.line_of(filing, self.carla)
        self.assertEqual(
            (carla.id_type, carla.id_number, carla.salary_ss, carla.changed_by_id),
            ("C", "99900000037", 25000.0, self.officer),
        )
        self.assertEqual(carla.sudo().payslip_ids.employee_id, self.carla)
        as_officer.action_check()
        self.assertEqual(
            self.checks(filing, "T-I1").employee_id, self.bruno | self.carla
        )
        self.assertFalse(self.checks(filing, severity="error"))
        as_officer.action_generate()
        content = self.content(filing)
        self.assertEqual(len(records(content)), 5)
        self.assertNotIn(b"99900000029", content)
        record = nv_record_of(content, b"99900000037")
        self.assertEqual(record[:22], b"D001VC1304202617042026")
        self.assertEqual(record[NV_SALARY_SS], b"0000000025000.00")
        self.assertEqual(len(record), 330)
        # A generated NV is no longer changed by hand.
        with self.assertRaises(UserError):
            carla.with_user(self.officer).date_end = D(2026, 4, 18)

    def test_16_nss_identity(self):
        """Test 16 (R24, R36): Karen, with no cédula and NSS 199000106, hired
        on 2026-05-01: her IN line begins with her NSS and has spaces where
        names, sex and date of birth go."""
        karen = self._employee(
            "Karen Residente Gil",
            40000.0,
            nss="199000106",
            start=D(2026, 5, 1),
            passport_id="Y0000002",
            sex="female",
            birthday=D(1995, 2, 2),
        )
        self.confirm(karen, 2026, 5)
        self.answers()
        filing = self.filing("NV", month=5)
        filing.action_generate()
        record = nv_record_of(self.content(filing), b"199000106")
        self.assertTrue(record.startswith(b"D001IN01052026        N199000106"))
        self.assertEqual(record[NV_NAMES_TO_BIRTH], b" " * 139)

    def test_r38_dates(self):
        """R38, T-E18: a time off needs an end date not before its start; a
        hire, exit or data change has none."""
        self.april_changes()
        self.april_payslips()
        self.answers()
        filing = self.filing("NV", month=4)
        self.line_of(filing, self.elena).date_end = D(2026, 4, 30)
        filing.write(
            {
                "change_line_ids": [
                    (
                        0,
                        0,
                        {
                            "employee_id": self.carla.id,
                            "change_type": "LV",
                            "date_start": D(2026, 4, 13),
                        },
                    ),
                    (
                        0,
                        0,
                        {
                            "employee_id": self.frank.id,
                            "change_type": "LD",
                            "date_start": D(2026, 4, 13),
                            "date_end": D(2026, 4, 10),
                        },
                    ),
                ]
            }
        )
        filing.action_check()
        messages = sorted(self.checks(filing, "T-E18").mapped("message"))
        self.assertEqual(
            messages,
            [
                "Novedad IN de Elena Nueva Ruiz: una novedad de tipo IN no lleva "
                "fecha de fin.",
                "Novedad LD de Frank Extranjero Lima: la fecha de fin es anterior "
                "a la de inicio.",
                "Novedad LV de Carla Ejemplo Díaz: falta la fecha de fin.",
            ],
        )
        with self.assertRaises(UserError):
            filing.action_generate()

    def test_r37_balance_only_on_in_ad_sa(self):
        """R37: the balance in favour goes on IN, AD and SA lines only; a
        time off line writes zeros."""
        self.april_changes()
        self.april_payslips()
        self.answers()
        filing = self.filing("NV", month=4)
        ana = self.line_of(filing, self.ana)
        ana.balance_applied = 100.0
        filing.write(
            {
                "change_line_ids": [
                    (
                        0,
                        0,
                        {
                            "employee_id": self.ana.id,
                            "change_type": "VC",
                            "date_start": D(2026, 4, 20),
                            "date_end": D(2026, 4, 24),
                            "salary_ss": 66000.0,
                            "balance_applied": 100.0,
                        },
                    )
                ]
            }
        )
        filing.action_generate()
        content = self.content(filing)
        self.assertEqual(
            nv_record_of(content, b"99900000011", b"AD")[NV_BALANCE],
            b"0000000000100.00",
        )
        self.assertEqual(
            nv_record_of(content, b"99900000011", b"VC")[NV_BALANCE],
            b"0000000000000.00",
        )


@tagged("post_install", "-at_install")
class TestNvLeave(NvCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.maria = cls._employee(
            "María Modelo Reyes",
            60000.0,
            "99900000052",
            "199000080",
            cls.ventas,
        )
        for code, option in (("D1", "horas"), ("D3", "completo"), ("D4", "mitad")):
            cls._record_answer(code, option, D(2025, 1, 1))

    def maternity(self):
        leave = (
            self.env["hr.leave"]
            .with_context(leave_fast_create=True)
            .create(
                {
                    "name": "Licencia de prueba",
                    "employee_id": self.maria.id,
                    "holiday_status_id": self.env.ref(
                        "l10n_do_payroll.leave_type_maternity"
                    ).id,
                    "request_date_from": D(2026, 4, 6),
                    "request_date_to": D(2026, 7, 12),
                }
            )
        )
        leave.action_approve()
        return leave

    def test_17_maternity_leave(self):
        """Test 17 (R35, R38): María on maternity leave from 2026-04-06 to
        2026-07-12, her April payslip confirmed: the NV of April proposes an
        LM line from 06042026 to 12072026; on 2026-05-01, T-W4."""
        leave = self.maternity()
        self.confirm(self.maria, 2026, 4)
        self.answers()
        with freeze_time("2026-05-01"):
            filing = self.filing("NV", month=4)
            line = self.line_of(filing, self.maria)
            self.assertEqual(len(line), 1)
            self.assertEqual(
                (line.change_type, line.date_start, line.date_end, line.leave_id),
                ("LM", D(2026, 4, 6), D(2026, 7, 12), leave),
            )
            self.assertMessage(
                filing,
                "T-W4",
                "La fecha 12/07/2026 de María Modelo Reyes es posterior a hoy; la "
                "plantilla de la TSS no admite fechas futuras.",
                employee=self.maria,
                severity="warning",
            )
            self.assertFalse(self.checks(filing, severity="error"))
            filing.action_generate()
        record = nv_record_of(self.content(filing), b"99900000052")
        self.assertEqual(record[:22], b"D001LM0604202612072026")

    def test_r41_reported_leave_not_proposed_again(self):
        """R41: a time off reported in a presented NV is not proposed again;
        one only generated still is."""
        self.maternity()
        self.confirm(self.maria, 2026, 4)
        self.answers()
        first = self.filing("NV", month=4)
        first.action_generate()
        second = self.filing("NV", month=4)
        self.assertEqual(self.line_of(second, self.maria).change_type, "LM")
        with freeze_time("2026-05-05"):
            first.with_user(self.manager)._l10n_do_mark_presented(
                D(2026, 5, 4), "SUIR-NV-1"
            )
        third = self.filing("NV", month=4)
        self.assertFalse(self.line_of(third, self.maria))
        self.assertTrue(self.line_of(third, self.elena))
