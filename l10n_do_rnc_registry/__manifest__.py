{
    "name": "Dominican Republic - DGII taxpayer list",
    "summary": "Local copy of DGII's taxpayer list: RNC and cédula checks, partner "
    "names and status, supplier-status warnings",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": ["account", "base_vat", "l10n_do"],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_config_parameter.xml",
        "wizards/l10n_do_rnc_upload_views.xml",
        "views/l10n_do_rnc_entry_views.xml",
        "views/l10n_do_rnc_import_views.xml",
        "data/ir_cron.xml",
        "views/menus.xml",
        "views/res_partner_views.xml",
        "views/account_move_views.xml",
        "views/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_rnc_registry/static/src/js/tours/l10n_do_rnc_registry_tour.esm.js",
        ],
    },
    "installable": True,
}
