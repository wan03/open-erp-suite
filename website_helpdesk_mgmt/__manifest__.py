# Copyright 2022 Tecnativa - Víctor Martínez
# Copyright 2024 Nitrokey GmbH
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Website Helpdesk Mgmt",
    "summary": "Public website form that opens helpdesk tickets",
    "version": "19.0.1.0.0",
    "category": "After-Sales",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "Tecnativa, Odoo Community Association (OCA), "
    "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["helpdesk_mgmt", "website"],
    "installable": True,
    "data": [
        "security/ir.model.access.csv",
        "data/ir_model_data.xml",
        "data/ir_config_parameter_data.xml",
        "views/helpdesk_ticket_team_views.xml",
    ],
    "assets": {
        "website.website_builder_assets": [
            "website_helpdesk_mgmt/static/src/js/website_helpdesk_form_editor.esm.js",
        ],
        "web.assets_tests": [
            "website_helpdesk_mgmt/static/tests/tours/*.esm.js",
        ],
    },
    "maintainers": ["victoralmau"],
}
