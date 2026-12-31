# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Contracts signed with the signing workflow",
    "summary": "Send an OCA contract to sign with its own signature page; on "
    "completion the contract records when it was signed",
    "version": "19.0.1.0.0",
    "category": "Contract Management",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "open-erp-suite contributors",
    "license": "AGPL-3",
    "development_status": "Alpha",
    "depends": ["contract", "sign_oca_workflow"],
    "data": [
        "views/contract_contract_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "contract_sign_oca_workflow/static/tests/tours/"
            "contract_sign_oca_workflow_tour.esm.js",
        ],
    },
    "installable": True,
}
