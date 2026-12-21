# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 1 of specs/l10n_do_bank_statement_import.md."""

import re

from odoo.modules.module import get_manifest
from odoo.tests import tagged

from .common import DoStatementImportCommon

MODULE = "l10n_do_bank_statement_import"

# R7: the values of each template, field by field.
COMMON_VALUES = {
    "delimiter": "comma",
    "quotechar": '"',
    "file_encoding": "utf-8",
    "float_thousands_sep": "comma",
    "float_decimal_sep": "dot",
    "timestamp_format": "%d/%m/%Y",
    "no_header": False,
    "header_lines_skip_count": 1,
    "footer_lines_skip_count": 0,
    "skip_empty_lines": True,
    "offset_column": 0,
    "timestamp_column": "Fecha",
    "description_column": "Descripcion",
    "reference_column": "Referencia",
    "balance_column": "Balance",
    "amount_inverse_sign": False,
}
TEMPLATE_A_VALUES = dict(
    COMMON_VALUES,
    name="Plantilla RD: columnas Débito y Crédito",
    amount_type="distinct_credit_debit",
    amount_column=False,
    amount_debit_column="Credito",
    amount_credit_column="Debito",
)
TEMPLATE_B_VALUES = dict(
    COMMON_VALUES,
    name="Plantilla RD: monto con signo",
    amount_type="simple_value",
    amount_column="Monto",
    amount_debit_column=False,
    amount_credit_column=False,
)
# R7: "every OCA field not listed keeps OCA's default or stays empty".
UNLISTED_EMPTY = [
    "currency_column",
    "original_currency_column",
    "original_amount_column",
    "debit_credit_column",
    "transaction_id_column",
    "notes_column",
    "partner_name_column",
    "bank_name_column",
    "bank_account_column",
]


@tagged("post_install", "-at_install")
class TestTemplates(DoStatementImportCommon):
    def test_01_manifest(self):
        """R1, R2, R3: manifest values, dependencies, data-only module.

        The licence is AGPL-3, not R1's LGPL-3: both dependencies are AGPL-3
        and standards/licences.md makes such a module AGPL-3.
        """
        manifest = get_manifest(MODULE)
        self.assertEqual(manifest["version"], "19.0.1.0.0")
        self.assertEqual(manifest["license"], "AGPL-3")
        self.assertEqual(manifest["author"], "open-erp-suite contributors")
        self.assertEqual(manifest["development_status"], "Alpha")
        self.assertEqual(manifest["category"], "Accounting/Localizations")
        self.assertEqual(manifest["website"], "https://github.com/wan03/open-erp-suite")
        self.assertEqual(
            sorted(manifest["depends"]),
            [
                "account_statement_import_sheet_file",
                "account_statement_import_sheet_file_xlsx",
            ],
        )
        # R3: one data file, no Python dependency, no model, field or view.
        self.assertEqual(
            manifest["data"], ["data/account_statement_import_sheet_mapping.xml"]
        )
        self.assertFalse(manifest.get("external_dependencies"))
        own_records = self.env["ir.model.data"].search([("module", "=", MODULE)])
        self.assertFalse(
            own_records.filtered(
                lambda d: d.model
                in (
                    "ir.model",
                    "ir.model.fields",
                    "ir.ui.view",
                    "ir.actions.act_window",
                )
            )
        )

    def test_01_mappings_global(self):
        """R5: OCA's mapping model has no company, so mappings are global."""
        self.assertNotIn(
            "company_id", self.env["account.statement.import.sheet.mapping"]._fields
        )

    def test_01_template_values(self):
        """R7: both templates exist with exactly the values of R7's table."""
        self.assertTrue(self.template_a, "mapping_do_debit_credit is missing")
        self.assertTrue(self.template_b, "mapping_do_signed_amount is missing")
        for template, values in (
            (self.template_a, TEMPLATE_A_VALUES),
            (self.template_b, TEMPLATE_B_VALUES),
        ):
            for field, value in values.items():
                with self.subTest(template=template.name, field=field):
                    self.assertEqual(template[field], value)
            for field in UNLISTED_EMPTY:
                with self.subTest(template=template.name, field=field):
                    self.assertFalse(template[field])

    def test_01_only_two_templates_no_bank_mapping(self):
        """R7, R29: the module ships exactly two mappings and no bank mapping."""
        data = self.env["ir.model.data"].search(
            [
                ("module", "=", MODULE),
                ("model", "=", "account.statement.import.sheet.mapping"),
            ]
        )
        self.assertEqual(len(data), 2)
        mappings = self.env["account.statement.import.sheet.mapping"].browse(
            data.mapped("res_id")
        )
        self.assertEqual(mappings, self.template_a | self.template_b)
        bank_names = re.compile(r"banreservas|reservas|popular|bhd", re.IGNORECASE)
        for mapping in mappings:
            self.assertFalse(bank_names.search(mapping.name), mapping.name)

    def test_01_noupdate(self):
        """R4: the templates are loaded with noupdate, so user edits survive."""
        data = self.env["ir.model.data"].search(
            [
                ("module", "=", MODULE),
                ("model", "=", "account.statement.import.sheet.mapping"),
            ]
        )
        self.assertEqual(len(data), 2)
        self.assertTrue(all(data.mapped("noupdate")))
