# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared set-up for specs/l10n_do_bank_statement_import.md (R36-R40).

Every fixture is built here, in code (R36), from fictional data only (R37).
"""

from base64 import b64encode

from odoo.tests import TransactionCase

CRLF = b"\r\n"

HEADER_A = b"Fecha,Descripcion,Referencia,Debito,Credito,Balance"

# Fixture A (plantilla_debito_credito.csv), one entry per data row.
ROWS_A = [
    b'02/02/2026,Deposito Cliente Ficticio SRL,DEP-0001,,"1,180.00","11,180.00"',
    b'03/02/2026,Comision manejo de cuenta,COM-0001,150.00,,"11,030.00"',
    b"05/02/2026,Transferencia a Suplidor Ficticio SRL RNC 199000005,TRF-0002,"
    b'"2,500.00",,"8,530.00"',
    b'05/02/2026,Deposito cheque 000123,DEP-0003,,"12,345.67","20,875.67"',
]


def csv_file(lines):
    """Join lines with CR LF, the last line too (fixture convention)."""
    return CRLF.join(lines) + CRLF


# Fixture B (plantilla_monto.csv).
FIXTURE_B = csv_file(
    [
        b"Fecha,Descripcion,Referencia,Monto,Balance",
        b'10/02/2026,Deposito Cliente Ficticio SRL,DEP-0010,"RD$1,180.00","1,180.00"',
        b'11/02/2026,Comision bancaria,COM-0011,-150.00,"1,030.00"',
    ]
)

# Fixture C (acentos.csv): UTF-8 with a byte-order mark.
FIXTURE_C = b"\xef\xbb\xbf" + csv_file(
    [
        HEADER_A,
        "02/02/2026,Depósito Cliente Ficticio SRL,DEP-0001,,"
        '"1,180.00","11,180.00"'.encode(),
        "03/02/2026,Comisión por manejo de cuenta,COM-0001,150.00,,"
        '"11,030.00"'.encode(),
    ]
)

# Expected lines of acceptance test 2: (date, payment_ref, ref, amount).
EXPECTED_A = [
    ("2026-02-02", "Deposito Cliente Ficticio SRL", "DEP-0001", 1180.00),
    ("2026-02-03", "Comision manejo de cuenta", "COM-0001", -150.00),
    (
        "2026-02-05",
        "Transferencia a Suplidor Ficticio SRL RNC 199000005",
        "TRF-0002",
        -2500.00,
    ),
    ("2026-02-05", "Deposito cheque 000123", "DEP-0003", 12345.67),
]

FIXTURE_A = csv_file([HEADER_A] + ROWS_A)


class DoStatementImportCommon(TransactionCase):
    """R38: the test bank journal, in DOP, with a suspense account."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dop = cls.env.ref("base.DOP")
        cls.dop.active = True
        cls.suspense_account = cls.env["account.account"].create(
            {
                "code": "199901",
                "name": "Cuenta transitoria ficticia",
                "account_type": "asset_current",
            }
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "Banco Ficticio DOP",
                "code": "BFIC",
                "type": "bank",
                "currency_id": cls.dop.id,
                "suspense_account_id": cls.suspense_account.id,
            }
        )
        cls.template_a = cls.env.ref(
            "l10n_do_bank_statement_import.mapping_do_debit_credit",
            raise_if_not_found=False,
        )
        cls.template_b = cls.env.ref(
            "l10n_do_bank_statement_import.mapping_do_signed_amount",
            raise_if_not_found=False,
        )
        cls.Statement = cls.env["account.bank.statement"]

    def _wizard(self, content, filename, mapping=None, test_key=False):
        """An import wizard as a user opens it from the journal (R11, R38, R40).

        ``mapping`` False leaves the wizard's default (the journal's mapping).
        """
        context = {"journal_id": self.journal.id}
        if test_key:
            context["account_statement_import_sheet_file_test"] = True
        vals = {
            "statement_filename": filename,
            "statement_file": b64encode(content),
        }
        if mapping is None:
            mapping = self.template_a
            self.assertTrue(mapping, "mapping_do_debit_credit is missing")
        if mapping:
            vals["sheet_mapping_id"] = mapping.id
        return self.env["account.statement.import"].with_context(**context).create(vals)

    def _import(self, content, filename, mapping=None, test_key=False):
        self._wizard(content, filename, mapping, test_key).import_file_button()
        return self._statements()

    def _statements(self):
        return self.Statement.search([("journal_id", "=", self.journal.id)])

    def _lines(self, statement):
        """Statement lines in creation order (R13).

        Community's default order is newest first, so sort explicitly.
        """
        return statement.line_ids.sorted("sequence")

    def assertLines(self, statement, expected):
        lines = self._lines(statement)
        self.assertEqual(len(lines), len(expected))
        for line, (date, label, ref, amount) in zip(lines, expected, strict=True):
            self.assertEqual(str(line.date), date)
            self.assertEqual(line.payment_ref, label)
            self.assertEqual(line.ref, ref)
            self.assertAlmostEqual(line.amount, amount, places=2)

    def assertBalances(self, statement, start, end_real, end=None):
        self.assertAlmostEqual(statement.balance_start, start, places=2)
        self.assertAlmostEqual(statement.balance_end_real, end_real, places=2)
        if end is not None:
            self.assertAlmostEqual(statement.balance_end, end, places=2)

    def assertResultOfTest2(self, statements):
        """The result of acceptance test 2 (R12, R13, R14, R15, R16, R19)."""
        self.assertEqual(len(statements), 1)
        self.assertEqual(statements.journal_id, self.journal)
        # R12: every line is in the journal's currency (DOP); none is foreign.
        self.assertEqual(statements.line_ids.currency_id, self.dop)
        self.assertFalse(statements.line_ids.foreign_currency_id)
        self.assertEqual(len(statements.line_ids), 4)
        self.assertEqual(self._lines(statements).mapped("sequence"), [1, 2, 3, 4])
        self.assertLines(statements, EXPECTED_A)
        self.assertBalances(statements, 10000.00, 20875.67, 20875.67)
        self.assertAlmostEqual(
            sum(statements.line_ids.mapped("amount")), 10875.67, places=2
        )
