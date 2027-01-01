# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "Crypto payments at the point of sale: tests with the setup choices",
    "summary": "Test-only: runs the tests of pos_online_payment_btcpay that need the "
    "legal and tax choices of payment_btcpay_setup",
    "version": "19.0.1.0.0",
    "category": "Hidden",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "GPL-3",
    "development_status": "Alpha",
    "depends": ["pos_online_payment_btcpay", "payment_btcpay_setup"],
    "data": [],
    "assets": {
        "web.assets_tests": [
            "pos_online_payment_btcpay_setup_test/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
