{
    "name": "Dominican Republic - Read vendor bills from PDF text",
    "summary": "Propose a vendor bill's supplier, fiscal number, dates and amounts "
    "from the text of its PDF, on the company's own server, for a person to confirm",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "countries": ["do"],
    "depends": ["l10n_do_ecf_receiver_import"],
    # Where PyPDF2 2.x is missing (Python 3.10, 3.13), Odoo uses pypdf for every
    # PDF once it is installed, and OCA's sign_oca cannot sign with pypdf 7.
    "external_dependencies": {"python": ["pypdf<7"]},
    "data": [
        "security/ir.model.access.csv",
        "security/l10n_do_bill_pdf_text_security.xml",
        "data/ir_config_parameter_data.xml",
        "data/ir_cron_data.xml",
        "views/l10n_do_bill_reading_views.xml",
        "views/l10n_do_bill_layout_views.xml",
        "views/account_move_views.xml",
        "views/wizard_views.xml",
        "views/l10n_do_bill_settings_views.xml",
        "views/menus.xml",
    ],
    "post_init_hook": "_post_init_hook",
    "assets": {
        "web.assets_tests": [
            "l10n_do_bill_pdf_text/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
