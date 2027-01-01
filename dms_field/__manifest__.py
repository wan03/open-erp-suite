# Copyright 2020 Creu Blanca
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

{
    "name": "DMS Field",
    "summary": """
        Create DMS View and allow to use them inside a record""",
    "version": "19.0.1.0.0",
    "license": "AGPL-3",
    "installable": True,
    "author": "Creu Blanca,Odoo Community Association (OCA),"
    "open-erp-suite contributors",
    "development_status": "Beta",
    "website": "https://github.com/wan03/open-erp-suite",
    "depends": ["dms"],
    "data": [
        "views/dms_access_group_views.xml",
        "views/dms_directory.xml",
        "views/dms_field_template_views.xml",
        "views/dms_storage.xml",
        "views/res_partner_views.xml",
        "security/ir.model.access.csv",
        "security/security.xml",
        "data/assets.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "dms_field/static/src/**/*",
            ("remove", "dms_field/static/src/views/fields/x2many/x2many_field.xml"),
        ],
        "web.assets_tests": [
            "dms_field/static/tests/tours/*",
        ],
    },
    "demo": ["demo/partner_dms.xml"],
    "maintainers": ["CarlosRoca13"],
}
