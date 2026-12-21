# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Dominican bank statement sheet mappings",
    "summary": "Ready-made sheet-import mappings for Dominican bank statement "
    "files (templates now, bank layouts later)",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "account_statement_import_sheet_file",
        "account_statement_import_sheet_file_xlsx",
    ],
    "data": ["data/account_statement_import_sheet_mapping.xml"],
    "assets": {
        "web.assets_tests": [
            "l10n_do_bank_statement_import/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
