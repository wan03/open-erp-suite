{
    "name": "Dominican Republic - Receive e-CF from suppliers",
    "summary": "Receive suppliers' e-CF, answer with ARECF, build draft bills, "
    "approve or reject commercially (ACECF)",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations/EDI",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": ["account", "mail", "l10n_do_ecf"],
    "data": [
        "security/ir.model.access.csv",
        "security/l10n_do_ecf_receiver_security.xml",
        "data/ir_config_parameter_data.xml",
        "data/ir_cron_data.xml",
        "views/l10n_do_ecf_received_views.xml",
        "views/l10n_do_ecf_received_tax_map_views.xml",
        "views/l10n_do_ecf_inbound_log_views.xml",
        "views/account_move_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
        "wizard/l10n_do_ecf_received_reject_views.xml",
    ],
    "post_init_hook": "_post_init_hook",
    "assets": {
        "web.assets_tests": [
            "l10n_do_ecf_receiver/static/src/js/tours/l10n_do_ecf_receiver_tour.esm.js",
        ],
    },
    "installable": True,
}
