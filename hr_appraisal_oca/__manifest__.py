# Copyright 2025 Fundacion Esment - Estefanía Bauzá
# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "Appraisal Oca",
    "version": "19.0.1.0.0",
    "category": "Human Resources/Employees",
    "website": "https://github.com/wan03/open-erp-suite",
    "author": "Fundación Esment, Odoo Community Association (OCA), "
    "open-erp-suite contributors",
    "maintainers": ["ebauza", "pedrobaeza"],
    "images": ["static/description/banner.png"],
    "summary": "Module for managing employee appraisals",
    "license": "AGPL-3",
    "development_status": "Beta",
    "depends": ["base", "hr", "mail"],
    "installable": True,
    "data": [
        "security/hr_appraisal_security.xml",
        "security/ir.model.access.csv",
        "data/mail_template_data.xml",
        "data/mail_activity_type_data.xml",
        "views/hr_appraisal_form_view.xml",
        "views/hr_employee_form_view.xml",
        "views/hr_appraisal_template_form_view.xml",
        "views/hr_appraisal_tag_form_view.xml",
        "wizards/hr_appraisal_wizard_form_view.xml",
        "wizards/hr_appraisal_request_wizard_view.xml",
        "wizards/res_config_settings_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "hr_appraisal_oca/static/tests/tours/*.esm.js",
        ],
    },
}
