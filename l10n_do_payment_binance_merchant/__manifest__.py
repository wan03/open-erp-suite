# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Dominican setup for Binance Pay",
    "summary": "Binance Pay in the Dominican Republic: how the provider's journal is "
    "reported to DGII, and a notice on crypto assets with its official sources",
    "version": "19.0.1.0.0",
    "category": "Accounting/Localizations",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": [
        "account_payment",
        "payment_binance_merchant",
        "l10n_do_dgii_formats",
    ],
    "data": [
        "views/payment_provider_views.xml",
        "data/payment_provider_data.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "l10n_do_payment_binance_merchant/static/tests/tours/*.js",
        ],
    },
    "auto_install": ["payment_binance_merchant", "l10n_do_dgii_formats"],
    "post_init_hook": "post_init_hook",
    "installable": True,
}
