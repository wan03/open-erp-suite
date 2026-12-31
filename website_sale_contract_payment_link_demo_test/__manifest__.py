# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Contracts in the web shop paid by link: tests with wire transfer",
    "summary": "Test-only: runs the checkout tests of "
    "website_sale_contract_payment_link with Community's wire transfer and demo "
    "payment providers",
    "version": "19.0.1.0.0",
    "category": "Hidden",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": [
        "website_sale_contract_payment_link",
        "website_sale_contract_demo_test",
        "payment_custom",
    ],
    "data": [],
    "assets": {
        "web.assets_tests": [
            "website_sale_contract_payment_link_demo_test/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
