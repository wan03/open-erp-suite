# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
{
    "name": "DMS File Content Search",
    "summary": "Search the files of the document management system by the text "
    "inside them, for the database, file and attachment storage types",
    "version": "19.0.1.0.0",
    "category": "Document Management",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "LGPL-3",
    "development_status": "Beta",
    "depends": ["dms", "attachment_indexation"],
    "external_dependencies": {"python": ["pdfminer.six"]},
    "data": ["views/dms_file_views.xml"],
    "assets": {
        "web.assets_backend": [
            "dms_file_search/static/src/**/*",
        ],
        "web.assets_tests": [
            "dms_file_search/static/tests/tours/*",
        ],
    },
    "installable": True,
}
