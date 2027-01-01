# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Project Document Folders",
    "summary": "A tab with the project's folder of the document management system "
    "on the project form",
    "version": "19.0.1.0.1",
    "category": "Services/Project",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["project", "dms_field"],
    "data": ["views/project_project_views.xml"],
    "assets": {
        "web.assets_tests": [
            "project_dms_field/static/tests/tours/*",
        ],
    },
    "installable": True,
}
