# Copyright 2025 - TODAY, Escodoo
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Helpdesk Mgmt Assign Method",
    "summary": """
        Helpdesk Assign Method""",
    "version": "19.0.1.0.0",
    "license": "AGPL-3",
    "author": "Escodoo,Odoo Community Association (OCA),open-erp-suite contributors",
    "website": "https://github.com/wan03/open-erp-suite",
    "development_status": "Beta",
    "depends": [
        "helpdesk_mgmt",
    ],
    "data": [
        "views/helpdesk_ticket_team.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "helpdesk_mgmt_assign_method/static/tests/tours/*.esm.js",
        ],
    },
    "installable": True,
}
