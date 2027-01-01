# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step F12 of specs/l10n_do_payroll_filings.md: the monthly lists DGT-4 and
DGT-5 (R83, R84, R85); acceptance tests 44, 45 and 47."""

import hashlib

from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .common import D, LabourCase


class MonthlyCase(LabourCase):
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
        cls.elena.version_id.contract_type_id = cls.indefinido

    def april_changes(self):
        """Test 14's data: Ana's second version from 2026-04-01 at 66,000.00;
        Bruno's version ends on 2026-04-30 with no successor."""
        self.ana.create_version({"date_version": D(2026, 4, 1), "wage": 66000.0})
        self.bruno.version_id.contract_date_end = D(2026, 4, 30)

    @staticmethod
    def moves(filing):
        return [
            (
                row["Tipo de cambio"],
                row["Nombre"],
                row["Fecha del movimiento"],
                row["Dato que cambia"],
                row["Valor anterior"],
                row["Valor nuevo"],
            )
            for row in LabourCase.rows(filing)
        ]


@tagged("post_install", "-at_install")
class TestDgt4(MonthlyCase):
    def test_44_dgt4_april(self):
        """Test 44 (R83): with test 14's data the DGT-4 of April 2026 has
        Elena's hire, Ana's salary change and Bruno's exit, due five days
        after the month."""
        self.april_changes()
        filing = self.dgt("DGT4", month=4)
        self.assertEqual(
            (filing.name, filing.l10n_do_due_date), ("DGT4 042026", D(2026, 5, 5))
        )
        self.assertEqual(
            self.moves(filing),
            [
                ("Ingreso", "Elena Nueva Ruiz", "01/04/2026", "", "", ""),
                (
                    "Modificación",
                    "Ana Ficticia Pérez",
                    "01/04/2026",
                    "Salario",
                    "60000",
                    "66000",
                ),
                ("Salida", "Bruno Inventado Gómez", "30/04/2026", "", "", ""),
            ],
        )
        ana = self.row_of(self.rows(filing), "Ana Ficticia Pérez")
        self.assertEqual(
            (ana["Tipo de novedad"], ana["Salario"], ana["Fecha de ingreso"]),
            ("Modificación", "66000", "01/01/2025"),
        )
        self.assertEqual(list(ana)[:16][0], "Tipo de novedad")
        self.assertEqual(
            list(ana)[16:],
            [
                "Tipo de cambio",
                "Fecha del movimiento",
                "Dato que cambia",
                "Valor anterior",
                "Valor nuevo",
            ],
        )

    def test_r83_each_changed_item(self):
        """R83: a new version that changes the job position, the schedule and
        the work location gives one Modificación row per item, with old and
        new values; a transfer gives the establishment IDs."""
        Job = self.env["hr.job"]
        seller = Job.create({"name": "Vendedora", "l10n_do_occupation_code": "999901"})
        head = Job.create({"name": "Supervisora", "l10n_do_occupation_code": "999902"})
        Location = self.env["hr.work.location"]
        first = Location.create(
            {
                "name": "Sede uno",
                "address_id": self.company.partner_id.id,
                "l10n_do_establishment_id": "0001",
            }
        )
        second = Location.create(
            {
                "name": "Sede dos",
                "address_id": self.company.partner_id.id,
                "l10n_do_establishment_id": "0002",
            }
        )
        self.calendar.l10n_do_shift_id = "1"
        night = self.calendar.copy({"name": "Horario nocturno"})
        night.l10n_do_shift_id = "2"
        self.carla.version_id.write({"job_id": seller.id, "work_location_id": first.id})
        self.carla.create_version(
            {
                "date_version": D(2026, 4, 15),
                "job_id": head.id,
                "resource_calendar_id": night.id,
                "work_location_id": second.id,
            }
        )
        filing = self.dgt("DGT4", month=4)
        carla = [move for move in self.moves(filing) if move[1] == "Carla Ejemplo Díaz"]
        self.assertEqual(
            carla,
            [
                (
                    "Modificación",
                    "Carla Ejemplo Díaz",
                    "15/04/2026",
                    "Ocupación y cargo",
                    "999901 Vendedora",
                    "999902 Supervisora",
                ),
                ("Modificación", "Carla Ejemplo Díaz", "15/04/2026", "Turno", "1", "2"),
                (
                    "Modificación",
                    "Carla Ejemplo Díaz",
                    "15/04/2026",
                    "Traslado",
                    "0001",
                    "0002",
                ),
            ],
        )

    def test_r83_permanent_staff_only(self):
        """R83: the DGT-4 lists permanent staff (class fijo) only."""
        oscar = self._employee(
            "Oscar Ocasional Ramos", 20000.0, "99900000136", start=D(2026, 4, 10)
        )
        oscar.version_id.contract_type_id = self.ocasional
        filing = self.dgt("DGT4", month=4)
        names = [move[1] for move in self.moves(filing)]
        self.assertIn("Elena Nueva Ruiz", names)
        self.assertNotIn("Oscar Ocasional Ramos", names)

    def test_r83_vacation_change_by_hand(self):
        """R83, R85: a change of vacation dates is added by hand."""
        filing = self.dgt("DGT4", month=4, user=self.officer)
        row = (
            self.env["l10n_do.payroll.dgt.line"]
            .with_user(self.officer)
            .with_context(lang="es_DO")
            .create(
                {
                    "filing_id": filing.id,
                    "employee_id": self.carla.id,
                    "change_type": "modificacion",
                    "date_move": D(2026, 4, 20),
                    "vacation_from": D(2026, 8, 3),
                    "vacation_to": D(2026, 8, 14),
                }
            )
        )
        self.assertEqual(row.changed_by_id, self.officer)
        carla = self.row_of(self.rows(filing), "Carla Ejemplo Díaz")
        self.assertEqual(
            (
                carla["Tipo de cambio"],
                carla["Fecha del movimiento"],
                carla["Vacaciones desde"],
                carla["Vacaciones hasta"],
                carla["Número de documento"],
            ),
            ("Modificación", "20/04/2026", "03/08/2026", "14/08/2026", "99900000037"),
        )


@tagged("post_install", "-at_install")
class TestDgt5(MonthlyCase):
    def test_45_dgt5_march(self):
        """Test 45 (R84): Oscar, occasional, worked from 2026-03-10 to
        2026-03-20: the DGT-5 of March 2026 has one row with those dates."""
        oscar = self._employee(
            "Oscar Ocasional Ramos", 20000.0, "99900000136", start=D(2026, 3, 10)
        )
        oscar.version_id.write(
            {"contract_type_id": self.ocasional.id, "contract_date_end": D(2026, 3, 20)}
        )
        filing = self.dgt("DGT5", month=3)
        self.assertEqual(
            (filing.name, filing.l10n_do_due_date), ("DGT5 032026", D(2026, 4, 5))
        )
        rows = self.rows(filing)
        self.assertEqual(
            rows,
            [
                {
                    "Tipo de documento": "C",
                    "Número de documento": "99900000136",
                    "Nombre": "Oscar Ocasional Ramos",
                    "Nacionalidad": "",
                    "Sexo": "",
                    "Ocupación": "",
                    "Descripción de la ocupación": "",
                    "Salario": "20000",
                    "Desde": "10/03/2026",
                    "Hasta": "20/03/2026",
                    "ID del establecimiento": "",
                }
            ],
        )
        self.assertFalse(self.rows(self.dgt("DGT5", month=4)))

    def test_r84_whole_month(self):
        """R84: a worker employed all month is listed from the first to the
        last day."""
        olga = self._employee(
            "Olga Ocasional Peña", 18000.0, "99900000144", start=D(2026, 2, 1)
        )
        olga.version_id.contract_type_id = self.ocasional
        rows = self.rows(self.dgt("DGT5", month=3))
        self.assertEqual(
            [(r["Nombre"], r["Desde"], r["Hasta"]) for r in rows],
            [("Olga Ocasional Peña", "01/03/2026", "31/03/2026")],
        )


@tagged("post_install", "-at_install")
class TestDgt4Filed(MonthlyCase):
    def test_47_dgt4_generated_and_presented(self):
        """Test 47 (R85, R4-R11): the DGT-4 generated keeps a PDF and an
        XLSX with their SHA-256; marked presented with reference
        «OVI-2026-04»; every edit is refused with G-E1."""
        self.april_changes()
        filing = self.dgt("DGT4", month=4, user=self.officer)
        filing.with_user(self.officer).action_generate()
        self.assertEqual(filing.state, "generated")
        self.assertEqual(
            filing.output_ids.mapped("name"),
            ["DGT4_199000013_042026.xlsx", "DGT4_199000013_042026.pdf"],
        )
        for output in filing.output_ids:
            self.assertEqual(
                output.sha256, hashlib.sha256(output._l10n_do_bytes()).hexdigest()
            )
        xlsx, pdf = (output._l10n_do_bytes() for output in filing.output_ids)
        self.assertTrue(pdf.startswith(b"%PDF"))
        sheet = str(self.xlsx_rows(xlsx))
        for text in ("Elena Nueva Ruiz", "Salario", "66000", "Salida", "05/05/2026"):
            self.assertIn(text, sheet)
        action = filing.with_user(self.manager).action_mark_presented()
        wizard = Form(
            self.env[action["res_model"]]
            .with_user(self.manager)
            .with_context(**action["context"])
        )
        wizard.date = D(2026, 5, 4)
        wizard.reference = "OVI-2026-04"
        wizard.save().action_confirm()
        self.assertEqual(
            (filing.state, filing.presented_reference), ("presented", "OVI-2026-04")
        )
        g_e1 = (
            "Este documento ya se generó y no se puede modificar. Para corregirlo, "
            "use «Crear corrección»."
        )
        Line = self.env["l10n_do.payroll.dgt.line"].with_context(lang="es_DO")
        for change in (
            lambda: filing.dgt_line_ids[:1]
            .with_context(lang="es_DO")
            .write({"wage": 1.0}),
            lambda: Line.create({"filing_id": filing.id, "employee_id": self.carla.id}),
            lambda: filing.dgt_line_ids[:1].with_context(lang="es_DO").unlink(),
            lambda: filing.with_context(lang="es_DO").write({"period_month": "5"}),
        ):
            with self.assertRaises(UserError) as error:
                change()
            self.assertEqual(str(error.exception), g_e1)
        self.assertEqual(
            filing.output_ids[0]._l10n_do_bytes(), xlsx, "the files never change"
        )
