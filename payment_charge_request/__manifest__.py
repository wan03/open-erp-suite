# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Payment charge requests",
    "summary": "Ask a customer to pay from a contact or an invoice: a link, a QR "
    "code, a public page with every enabled payment method, and tracking",
    "version": "19.0.1.0.0",
    "category": "Accounting/Payment Providers",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["account_payment", "sales_team", "portal", "mail"],
    "data": [
        "security/ir.model.access.csv",
        "security/payment_charge_request_security.xml",
        "data/ir_config_parameter_data.xml",
        "data/payment_charge_share_channel_data.xml",
        "data/mail_message_subtype_data.xml",
        "data/product_data.xml",
        "data/mail_template_data.xml",
        "data/ir_cron_data.xml",
        "views/payment_charge_templates.xml",
        "views/payment_charge_request_views.xml",
        "views/payment_charge_policy_change_views.xml",
        "views/res_partner_views.xml",
        "views/account_move_views.xml",
        "views/res_config_settings_views.xml",
        "wizards/payment_charge_request_wizard_views.xml",
        "wizards/payment_charge_cancel_wizard_views.xml",
        "wizards/payment_charge_refund_wizards_views.xml",
        "views/menus.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "payment_charge_request/static/src/js/charge_link_field.esm.js",
            "payment_charge_request/static/src/xml/charge_link_field.xml",
        ],
        "web.assets_frontend": [
            "payment_charge_request/static/src/scss/charge_page.scss",
            "payment_charge_request/static/src/js/charge_page.esm.js",
        ],
        "web.assets_tests": [
            "payment_charge_request/static/tests/tours/*.esm.js",
        ],
    },
    "post_init_hook": "post_init_hook",
    "installable": True,
}
