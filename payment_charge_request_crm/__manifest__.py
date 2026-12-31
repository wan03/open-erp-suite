# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "Payment charge requests from opportunities",
    "summary": "Charges from opportunities: a contact made from the lead, the "
    "amount collected, notes and tasks, and a stage on payment",
    "version": "19.0.1.0.0",
    "category": "Sales/CRM",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Alpha",
    "depends": ["payment_charge_request_sale", "sale_crm"],
    "data": [
        "views/crm_lead_views.xml",
        "views/crm_team_views.xml",
        "views/payment_charge_request_views.xml",
        "wizards/payment_charge_request_wizard_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "payment_charge_request_crm/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
