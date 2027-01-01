# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
{
    "name": "BTCPay refunds per coin",
    "summary": "Crypto refunds in the coin the customer used: BTCPay claim links, "
    "refunds sent by hand with the customer's address, proof and no double refund",
    "version": "19.0.1.0.0",
    "category": "Accounting/Payment Providers",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "GPL-3",
    "development_status": "Alpha",
    "depends": ["payment_btcpay_coins", "portal"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/ir_sequence_data.xml",
        "data/ir_cron_data.xml",
        "data/mail_template_data.xml",
        "views/payment_btcpay_refund_task_views.xml",
        "views/payment_btcpay_review_views.xml",
        "views/payment_transaction_views.xml",
        "views/portal_templates.xml",
        "wizards/payment_refund_wizard_views.xml",
        "wizards/payment_btcpay_refund_send_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "payment_btcpay_refund/static/tests/tours/*.js",
        ],
    },
    "installable": True,
}
