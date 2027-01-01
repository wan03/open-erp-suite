# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Step F11 of specs/l10n_do_payroll_filings.md: the setup fields, the DGT-3
staff list and its checks (R81, R82, R85-R88); acceptance tests 43 and 46."""

import hashlib

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .common import D, LabourCase

E1_HEADERS = [
    "Tipo de novedad",
    "Tipo de documento",
    "Número de documento",
    "Nombre",
    "Nacionalidad",
    "Sexo",
    "Nivel educativo",
    "Discapacidad",
    "Salario",
    "Fecha de ingreso",
    "Ocupación",
    "Descripción de la ocupación",
    "Vacaciones desde",
    "Vacaciones hasta",
    "ID del turno",
    "ID del establecimiento",
]


class Dgt3Case(LabourCase):
    def setup_ana(self, user=None):
        """Test 43's setup, typed by ``user`` (the payroll manager)."""
        env = self.env(user=user) if user else self.env
        job = env["hr.job"].create(
            {
                "name": "Vendedora",
                "company_id": self.company.id,
                "l10n_do_occupation_code": "999901",
            }
        )
        location = env["hr.work.location"].create(
            {
                "name": "Sede de prueba",
                "address_id": self.company.partner_id.id,
                "company_id": self.company.id,
                "l10n_do_establishment_id": "0001",
            }
        )
        env["resource.calendar"].browse(self.calendar.id).l10n_do_shift_id = "1"
        env["hr.version"].browse(self.ana.version_id.id).write(
            {
                "job_id": job.id,
                "work_location_id": location.id,
                "country_id": self.env.ref("base.do").id,
                "sex": "female",
            }
        )
        env["hr.employee"].browse(self.ana.id).certificate = "bachelor"
        return job, location


@tagged("post_install", "-at_install")
class TestDgt3(Dgt3Case):
    def test_43_dgt3_example(self):
        """Test 43 (R81, R82): Ana's DGT-3 row for 2027 is Appendix E.1's
        example; Jorge (Temporal, class fijo) is listed, an employee on
        Ocasional is not."""
        self.setup_ana(user=self.manager)
        self.vacation(self.ana, D(2027, 7, 5), D(2027, 7, 23))
        oscar = self._employee(
            "Oscar Ocasional Ramos", 20000.0, "99900000136", start=D(2026, 12, 1)
        )
        oscar.version_id.contract_type_id = self.ocasional
        filing = self.dgt("DGT3", year=2027)
        self.assertEqual(
            (filing.name, filing.dgt_reference_date, filing.l10n_do_due_date),
            ("DGT3 2027", D(2027, 1, 1), D(2027, 1, 15)),
        )
        rows = self.rows(filing)
        certificate = dict(
            self.env["hr.employee"]
            ._fields["certificate"]
            ._description_selection(self.env(context={"lang": "es_DO"}))
        )["bachelor"]
        ana = self.row_of(rows, "Ana Ficticia Pérez")
        self.assertEqual(list(ana), E1_HEADERS)
        self.assertEqual(
            ana,
            {
                "Tipo de novedad": "Ingreso",
                "Tipo de documento": "C",
                "Número de documento": "99900000011",
                "Nombre": "Ana Ficticia Pérez",
                "Nacionalidad": "República Dominicana",
                "Sexo": "F",
                "Nivel educativo": certificate,
                "Discapacidad": "Ninguna",
                "Salario": "60000",
                "Fecha de ingreso": "01/01/2025",
                "Ocupación": "999901",
                "Descripción de la ocupación": "Vendedora",
                "Vacaciones desde": "05/07/2027",
                "Vacaciones hasta": "23/07/2027",
                "ID del turno": "1",
                "ID del establecimiento": "0001",
            },
        )
        names = [row["Nombre"] for row in rows]
        self.assertIn("Jorge Temporal Cruz", names)
        self.assertNotIn("Oscar Ocasional Ramos", names)
        self.assertNotIn("Darío Muestra Peña", names)
        self.assertEqual(
            self.row_of(rows, "Frank Extranjero Lima")["Tipo de documento"], "P"
        )

    def test_r82_reference_date(self):
        """R82: the rows are the versions in force on the reference date."""
        self.jorge.version_id.contract_date_end = D(2026, 6, 30)
        filing = self.dgt("DGT3", year=2026, compute=False)
        self.assertEqual(filing.dgt_reference_date, D(2026, 1, 1))
        filing.action_compute()
        self.assertIn("Jorge Temporal Cruz", [r["Nombre"] for r in self.rows(filing)])
        filing.dgt_reference_date = D(2026, 7, 1)
        filing.action_compute()
        self.assertNotIn(
            "Jorge Temporal Cruz", [r["Nombre"] for r in self.rows(filing)]
        )

    def test_r87_document_types(self):
        """R87: cédula C, else NSS N, else passport P; never M or I."""
        karen = self._employee(
            "Karen Residente Gil",
            40000.0,
            nss="199000106",
            passport_id="Y0000002",
            start=D(2025, 5, 1),
        )
        karen.version_id.contract_type_id = self.indefinido
        rows = self.rows(self.dgt("DGT3", year=2026))
        self.assertEqual(
            (
                self.row_of(rows, "Karen Residente Gil")["Tipo de documento"],
                self.row_of(rows, "Karen Residente Gil")["Número de documento"],
            ),
            ("N", "199000106"),
        )
        self.assertEqual({row["Tipo de documento"] for row in rows}, {"C", "N", "P"})

    def test_r85_rows_excluded_added_edited(self):
        """R85 (as R39): in Borrador an officer excludes, adds and edits
        rows; an added row takes the employee's values; each change records
        who made it."""
        filing = self.dgt("DGT3", year=2026, user=self.officer)
        bruno = filing.dgt_line_ids.filtered(
            lambda line: line.employee_id == self.bruno
        )
        bruno.excluded = True
        self.assertEqual(bruno.changed_by_id, self.officer)
        self.assertNotIn(
            "Bruno Inventado Gómez", [r["Nombre"] for r in self.rows(filing)]
        )
        carla = filing.dgt_line_ids.filtered(
            lambda line: line.employee_id == self.carla
        )
        carla.disability = "Visual"
        self.assertEqual(
            self.row_of(self.rows(filing), "Carla Ejemplo Díaz")["Discapacidad"],
            "Visual",
        )
        self.assertEqual(carla.changed_by_id, self.officer)
        carla.unlink()
        added = (
            self.env["l10n_do.payroll.dgt.line"]
            .with_user(self.officer)
            .create({"filing_id": filing.id, "employee_id": self.carla.id})
        )
        self.assertEqual(
            (added.id_type, added.id_number, added.wage, added.changed_by_id),
            ("C", "99900000037", 25000.0, self.officer),
        )
        self.assertFalse(filing.dgt_line_ids.filtered("changed_by_id") - bruno - added)

    def test_r85_generate_pdf_and_xlsx(self):
        """R85: Generar archivo stores a PDF and an XLSX, both hashed, named
        DGT3_<RNC>_<AAAA>; excluded rows are in neither."""
        self.setup_ana()
        filing = self.dgt("DGT3", year=2026, user=self.officer)
        filing.dgt_line_ids.filtered(
            lambda line: line.employee_id == self.bruno
        ).excluded = True
        filing.with_user(self.officer).action_generate()
        self.assertEqual(filing.state, "generated")
        self.assertEqual(
            filing.output_ids.mapped("name"),
            ["DGT3_199000013_2026.xlsx", "DGT3_199000013_2026.pdf"],
        )
        for output in filing.output_ids:
            self.assertEqual(
                output.sha256, hashlib.sha256(output._l10n_do_bytes()).hexdigest()
            )
        xlsx, pdf = (output._l10n_do_bytes() for output in filing.output_ids)
        self.assertTrue(pdf.startswith(b"%PDF"))
        sheet = self.xlsx_rows(xlsx)
        headers = next(row for row in sheet if row and row[0] == "Tipo de novedad")
        self.assertEqual(headers, E1_HEADERS)
        text = str(sheet)
        self.assertIn("Ana Ficticia Pérez", text)
        self.assertIn("Vendedora", text)
        self.assertNotIn("Bruno", text)
        self.assertIn("15/01/2026", text)
        with self.assertRaises(UserError):
            filing.dgt_line_ids[:1].with_user(self.officer).wage = 1.0

    def test_r81_setup_by_payroll_manager(self):
        """R81: the payroll manager sets every setup field, the vacation
        leave types on the payroll's setup page."""
        job, location = self.setup_ana(user=self.manager)
        self.assertEqual(
            (
                job.l10n_do_occupation_code,
                location.l10n_do_establishment_id,
                self.calendar.l10n_do_shift_id,
            ),
            ("999901", "0001", "1"),
        )
        self.env["hr.employee"].with_user(self.manager).browse(
            self.ana.id
        ).l10n_do_disability = "Auditiva"
        self.env["hr.contract.type"].with_user(self.manager).browse(
            self.temporal.id
        ).l10n_do_dgt_class = "estacional"
        self.company.l10n_do_dgt_vacation_leave_type_ids = False
        action = (
            self.env["l10n_do.payroll.setup"]
            .with_user(self.manager)
            .with_company(self.company)
            .action_open()
        )
        setup = (
            self.env["l10n_do.payroll.setup"]
            .with_user(self.manager)
            .browse(action["res_id"])
        )
        setup.dgt_vacation_leave_type_ids = self.vacation_type
        setup.action_apply()
        self.assertEqual(
            self.company.l10n_do_dgt_vacation_leave_type_ids, self.vacation_type
        )
        es = self.env(context={"lang": "es_DO"})
        labels = {
            (model, field): es[model]._fields[field].get_description(es)["string"]
            for model, field in (
                ("hr.contract.type", "l10n_do_dgt_class"),
                ("hr.job", "l10n_do_occupation_code"),
                ("resource.calendar", "l10n_do_shift_id"),
                ("hr.work.location", "l10n_do_establishment_id"),
                ("hr.employee", "l10n_do_disability"),
                ("res.company", "l10n_do_dgt_vacation_leave_type_ids"),
            )
        }
        self.assertEqual(
            list(labels.values()),
            [
                "Clase para formularios DGT",
                "Código de ocupación (Ministerio de Trabajo)",
                "ID de turno (OVI)",
                "ID del establecimiento (RNL)",
                "Discapacidad",
                "Tipos de ausencia de vacaciones",
            ],
        )

    def test_r13_who_reads_the_lists(self):
        """R13: payroll users only; other users read no list and no row."""
        filing = self.dgt("DGT3", year=2026)
        for user in (self.hr_user, self.accountant):
            with self.assertRaises(AccessError):
                self.env["l10n_do.payroll.dgt.line"].with_user(user).search(
                    [("filing_id", "=", filing.id)]
                )
        self.assertTrue(
            self.env["l10n_do.payroll.dgt.line"]
            .with_user(self.officer)
            .search([("filing_id", "=", filing.id)])
        )

    def test_r2_dominican_companies_only(self):
        """R2: a list for a company outside the Dominican Republic is refused
        (D-E1)."""
        other = self._other_company(
            "Otra Empresa de Prueba",
            country_id=self.env.ref("base.us").id,
            currency_id=self.env.ref("base.USD").id,
        )
        self.env.user.company_ids |= other
        filing = self.Filing.with_context(
            allowed_company_ids=[self.company.id, other.id]
        ).create({"kind": "DGT3", "company_id": other.id, "period_year": 2026})
        with self.assertRaises(UserError):
            filing.action_compute()

    def test_r88_nothing_else(self):
        """R88: the module makes only DGT-3, DGT-4 and DGT-5 lists, and no
        upload file."""
        kinds = dict(self.Filing._fields["kind"]._description_selection(self.env))
        self.assertEqual(
            [kind for kind in kinds if kind.startswith("DGT")], ["DGT3", "DGT4", "DGT5"]
        )


@tagged("post_install", "-at_install")
class TestChecks(Dgt3Case):
    def test_46_checks(self):
        """Test 46 (R86): Ana's job without occupation code: L-W1; Frank
        without passport: L-E1, which stops Generar archivo; a wage of
        27,489.60: L-W4."""
        job, _location = self.setup_ana()
        job.l10n_do_occupation_code = False
        self.frank.passport_id = False
        self.carla.version_id.wage = 27489.60
        filing = self.dgt("DGT3", year=2026)
        self.assertEqual(
            self.checks_of(filing, "L-W1").mapped("message"),
            [
                "El puesto Vendedora de Ana Ficticia Pérez no tiene código de "
                "ocupación del Ministerio de Trabajo."
            ],
        )
        self.assertEqual(self.checks_of(filing, "L-W1").severity, "warning")
        self.assertEqual(
            self.checks_of(filing, "L-E1").mapped("message"),
            ["Frank Extranjero Lima no tiene cédula, NSS ni pasaporte."],
        )
        self.assertEqual(self.checks_of(filing, "L-E1").severity, "error")
        self.assertEqual(
            self.checks_of(filing, "L-W4").mapped("message"),
            [
                "El salario de Carla Ejemplo Díaz tiene centavos; el portal pide el "
                "salario sin puntos ni comas."
            ],
        )
        self.assertEqual(
            self.row_of(self.rows(filing), "Carla Ejemplo Díaz")["Salario"], "27489.60"
        )
        with self.assertRaises(UserError) as error:
            filing.action_generate()
        self.assertIn("L-E1", str(error.exception))
        self.assertEqual(filing.state, "draft")
        # Leaving Frank out lets the list be made, with its warnings.
        filing.dgt_line_ids.filtered(
            lambda line: line.employee_id == self.frank
        ).excluded = True
        filing.action_generate()
        self.assertEqual(filing.state, "generated")
        self.assertFalse(self.checks_of(filing, "L-E1"))

    def test_r86_other_checks(self):
        """R86: L-E2 a salary not above zero; L-W2 a schedule without shift
        ID; L-W3 an establishment ID that is not 4 digits; L-W5 two vacation
        periods in the year, of which only the first is listed."""
        _job, location = self.setup_ana()
        location.l10n_do_establishment_id = "12"
        self.calendar.l10n_do_shift_id = False
        self.jorge.version_id.wage = 0.0
        self.vacation(self.ana, D(2026, 3, 2), D(2026, 3, 6))
        self.vacation(self.ana, D(2026, 8, 3), D(2026, 8, 7))
        filing = self.dgt("DGT3", year=2026)
        messages = {
            code: self.checks_of(filing, code).mapped("message")
            for code in ("L-E2", "L-W2", "L-W3", "L-W5")
        }
        self.assertEqual(
            messages,
            {
                "L-E2": ["El salario de Jorge Temporal Cruz debe ser mayor que cero."],
                "L-W2": [
                    f"El horario {self.calendar.name} no tiene ID de turno del "
                    "portal del Ministerio."
                ],
                "L-W3": [
                    "El ID del establecimiento de Sede de prueba debe tener 4 dígitos."
                ],
                "L-W5": [
                    "Ana Ficticia Pérez tiene más de un período de vacaciones en el "
                    "año; solo se lista el primero."
                ],
            },
        )
        self.assertEqual(self.checks_of(filing, "L-E2").severity, "error")
        ana = self.row_of(self.rows(filing), "Ana Ficticia Pérez")
        self.assertEqual(
            (ana["Vacaciones desde"], ana["Vacaciones hasta"]),
            ("02/03/2026", "06/03/2026"),
        )

    def test_r85_presented_never_changes(self):
        """R85, R6, R8: a presented list refuses every change (G-E1)."""
        self.setup_ana()
        filing = self.dgt("DGT3", year=2026)
        filing.action_generate()
        action = filing.with_user(self.manager).action_mark_presented()
        wizard = Form(
            self.env[action["res_model"]]
            .with_user(self.manager)
            .with_context(**action["context"])
        )
        wizard.date = D(2026, 1, 10)
        wizard.reference = "OVI-2026"
        wizard.save().action_confirm()
        self.assertEqual(filing.state, "presented")
        for change in (
            lambda: filing.dgt_line_ids[:1].write({"wage": 1.0}),
            lambda: filing.write({"dgt_reference_date": D(2026, 2, 1)}),
            lambda: filing.dgt_line_ids[:1].unlink(),
        ):
            with self.assertRaises(UserError):
                change()
