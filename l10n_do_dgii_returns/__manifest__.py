{
    "name": "Dominican Republic - DGII monthly returns (IT-1 and IR-17)",
    "summary": "Compute the IT-1 (ITBIS) and IR-17 (ISR withholdings) returns from "
    "posted entries, and post their closing entries",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations/Reporting",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": [
        "account",
        "l10n_do_dgii_formats",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/l10n_do_dgii_returns_security.xml",
        "views/l10n_do_dgii_return_views.xml",
        "views/account_tax_views.xml",
        "views/res_config_settings_views.xml",
        "report/l10n_do_dgii_return_report.xml",
    ],
    "post_init_hook": "_post_init_hook",
    "assets": {
        "web.assets_tests": [
            "l10n_do_dgii_returns/static/src/js/tours/l10n_do_dgii_returns_tour.esm.js",
        ],
    },
    "installable": True,
}
