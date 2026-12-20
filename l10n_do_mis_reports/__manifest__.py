# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
{
    "name": "Dominican Republic - Financial statements on MIS Builder",
    "summary": "NIIF for SMEs statements and IR-2 annexes A-1/B-1 as MIS Builder "
    "templates for the Dominican chart of accounts",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations/Reporting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": [
        "l10n_do",
        "mis_builder",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/mis_report_style.xml",
        "data/account_account_tag.xml",
        "data/mis_report_bs.xml",
        "data/mis_report_pl.xml",
        "data/mis_report_cf.xml",
        "data/mis_report_a1.xml",
        "data/mis_report_b1.xml",
        "views/account_journal_views.xml",
        "views/account_account_tag_views.xml",
        "wizards/l10n_do_financial_statement_wizard_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_mis_reports/static/src/js/tours/l10n_do_mis_reports_tour.esm.js",
        ],
    },
    "installable": True,
}
