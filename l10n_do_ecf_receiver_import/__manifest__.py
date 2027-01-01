{
    "name": "Dominican Republic - Import suppliers' e-CF files",
    "summary": "Turn suppliers' e-CF XML files (uploaded, zipped or e-mailed) into "
    "draft bills after the receiver's checks, without sending any receipt",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations/EDI",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": ["l10n_do_ecf_receiver"],
    "data": [
        "security/ir.model.access.csv",
        "security/l10n_do_ecf_receiver_import_security.xml",
        "data/ir_config_parameter_data.xml",
        "data/ir_cron_data.xml",
        "views/l10n_do_ecf_import_batch_views.xml",
        "views/l10n_do_ecf_received_views.xml",
        "views/account_move_views.xml",
        "wizard/l10n_do_ecf_import_settings_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "post_init_hook": "_post_init_hook",
    "assets": {
        "web.assets_tests": [
            "l10n_do_ecf_receiver_import/static/src/js/tours/*.esm.js",
        ],
    },
    "installable": True,
}
