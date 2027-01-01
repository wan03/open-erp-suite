# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Binance Pay at every place that takes online payments: tests",
    "summary": "Test-only: pays with Binance Pay at the shop, events, portal "
    "quotations and invoices, payment links, donations and the point of sale",
    "version": "19.0.1.0.0",
    "category": "Hidden",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "payment_binance_merchant",
        "website_sale",
        "sale",
        "account_payment",
        "website_payment",
        "website_event_sale",
        "pos_online_payment",
        "pos_online_payment_self_order",
        "website_sale_contract",
        "contract_payment_token",
        "l10n_do_ecf_website_sale",
    ],
    "data": [],
    "assets": {
        "web.assets_tests": [
            "payment_binance_merchant_places_test/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
