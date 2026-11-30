# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 2-11 of specs/l10n_do_bank_statement_import.md."""

from datetime import datetime
from io import BytesIO

import openpyxl

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import (
    CRLF,
    FIXTURE_A,
    FIXTURE_B,
    FIXTURE_C,
    HEADER_A,
    ROWS_A,
    DoStatementImportCommon,
    csv_file,
)

PARSER_LOGGER = (
    "odoo.addons.account_statement_import_sheet_file.wizard."
    "account_statement_import_sheet_parser"
)


@tagged("post_install", "-at_install")
class TestImport(DoStatementImportCommon):
    def test_02_debit_credit_csv(self):
        """R9, R11, R13, R14, R15, R16, R19: fixture A with template A."""
        statements = self._import(FIXTURE_A, "plantilla_debito_credito.csv")
        self.assertResultOfTest2(statements)
        self.assertEqual(statements.name, "BFIC: plantilla_debito_credito.csv")

    def test_03_signed_amount_csv(self):
        """R10, R15, R17, R19: fixture B with template B."""
        statements = self._import(
            FIXTURE_B, "plantilla_monto.csv", mapping=self.template_b
        )
        self.assertEqual(len(statements), 1)
        self.assertLines(
            statements,
            [
                ("2026-02-10", "Deposito Cliente Ficticio SRL", "DEP-0010", 1180.00),
                ("2026-02-11", "Comision bancaria", "COM-0011", -150.00),
            ],
        )
        self.assertAlmostEqual(
            sum(statements.line_ids.mapped("amount")), 1030.00, places=2
        )
        self.assertBalances(statements, 0.00, 1030.00, 1030.00)

    def test_04_minus_sign_in_debito(self):
        """R16: a minus sign written in Debito changes nothing.

        The spec's "third field" of rows 2 and 3 is the Debito value
        (150.00 and "2,500.00"), the only values that the new texts replace.
        """
        rows = list(ROWS_A)
        rows[1] = rows[1].replace(b",150.00,", b",-150.00,")
        rows[2] = rows[2].replace(b'"2,500.00"', b'"-2,500.00"')
        self.assertNotEqual(rows, ROWS_A)
        statements = self._import(
            csv_file([HEADER_A] + rows), "plantilla_debito_credito.csv"
        )
        self.assertResultOfTest2(statements)

    def test_05_blank_lines(self):
        """R18: blank lines after the header and between rows are skipped."""
        content = csv_file([HEADER_A, b"", ROWS_A[0], ROWS_A[1], b""] + ROWS_A[2:])
        self.assertEqual(content.count(CRLF + CRLF), 2)
        statements = self._import(content, "plantilla_debito_credito.csv")
        self.assertResultOfTest2(statements)

    def test_06_xlsx(self):
        """R20: the same template reads an XLSX workbook with typed cells."""
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["Fecha", "Descripcion", "Referencia", "Debito", "Credito", "Balance"])
        sheet.append(
            [
                datetime(2026, 2, 2),
                "Deposito Cliente Ficticio SRL",
                "DEP-0001",
                None,
                1180.0,
                11180.0,
            ]
        )
        sheet.append(
            [
                datetime(2026, 2, 3),
                "Comision manejo de cuenta",
                "COM-0001",
                150.0,
                None,
                11030.0,
            ]
        )
        sheet.append(
            [
                datetime(2026, 2, 5),
                "Transferencia a Suplidor Ficticio SRL RNC 199000005",
                "TRF-0002",
                2500.0,
                None,
                8530.0,
            ]
        )
        sheet.append(
            [
                datetime(2026, 2, 5),
                "Deposito cheque 000123",
                "DEP-0003",
                None,
                12345.67,
                20875.67,
            ]
        )
        buffer = BytesIO()
        workbook.save(buffer)
        statements = self._import(buffer.getvalue(), "plantilla_debito_credito.xlsx")
        self.assertResultOfTest2(statements)

    def test_07_accents_utf8_bom(self):
        """R21: a UTF-8 file with a byte-order mark keeps its accents."""
        statements = self._import(FIXTURE_C, "acentos.csv")
        self.assertEqual(len(statements), 1)
        self.assertLines(
            statements,
            [
                ("2026-02-02", "Depósito Cliente Ficticio SRL", "DEP-0001", 1180.00),
                ("2026-02-03", "Comisión por manejo de cuenta", "COM-0001", -150.00),
            ],
        )
        self.assertBalances(statements, 10000.00, 11030.00)

    @mute_logger(PARSER_LOGGER)
    def test_08_wrong_header(self):
        """R22, R40: a missing column stops the import and names the column."""
        header = HEADER_A.replace(b"Fecha,", b"Fecha Transaccion,", 1)
        content = csv_file([header] + ROWS_A)
        with self.assertRaisesRegex(ValueError, "Fecha") as caught:
            self._wizard(
                content, "plantilla_debito_credito.csv", test_key=True
            ).import_file_button()
        self.assertNotIsInstance(caught.exception, UserError)
        self.assertFalse(self._statements())
        with self.assertRaisesRegex(UserError, "Fecha"):
            self._wizard(content, "plantilla_debito_credito.csv").import_file_button()
        self.assertFalse(self._statements())

    def test_09_header_only(self):
        """R23: a file with no data rows creates no statement."""
        with self.assertRaises(UserError):
            self._import(csv_file([HEADER_A]), "plantilla_debito_credito.csv")
        self.assertFalse(self._statements())

    def test_10_default_mapping(self):
        """R11: the journal's default mapping is preselected in the wizard."""
        self.assertTrue(self.template_a)
        self.journal.default_sheet_mapping_id = self.template_a
        wizard = self._wizard(FIXTURE_A, "plantilla_debito_credito.csv", mapping=False)
        self.assertEqual(wizard.sheet_mapping_id, self.template_a)
        wizard.import_file_button()
        self.assertResultOfTest2(self._statements())

    def test_11_adapted_copy(self):
        """R9, R31, R33 item 1: a renamed copy reads another column layout."""
        copy = self.template_a.copy()
        copy.write(
            {
                "name": "Copia de prueba",
                "timestamp_column": "Fecha Valor",
                "description_column": "Concepto",
                "reference_column": "Documento",
                "amount_credit_column": "Retiros",
                "amount_debit_column": "Depositos",
                "balance_column": "Saldo",
            }
        )
        content = csv_file(
            [
                b"Saldo,Fecha Valor,Documento,Concepto,Retiros,Depositos",
                b'"5,000.00",01/03/2026,DEP-0100,Deposito Cliente Ficticio SRL,,'
                b'"5,000.00"',
                b'"4,750.00",02/03/2026,COM-0101,Comision transferencia,250.00,',
            ]
        )
        statements = self._import(content, "copia.csv", mapping=copy)
        self.assertEqual(len(statements), 1)
        self.assertLines(
            statements,
            [
                ("2026-03-01", "Deposito Cliente Ficticio SRL", "DEP-0100", 5000.00),
                ("2026-03-02", "Comision transferencia", "COM-0101", -250.00),
            ],
        )
        self.assertBalances(statements, 0.00, 4750.00)
        self.assertEqual(self.template_a.timestamp_column, "Fecha")
