{
    "name": "Payroll Rule Time Parameter",
    "summary": "Date dependent parameters for salary rules",
    "author": "nimarosa, appstogrow, Odoo Community Association (OCA), "
    "open-erp-suite contributors",
    "category": "Payroll",
    "data": [
        "security/ir.model.access.csv",
        "views/base_time_parameter_views.xml",
        "views/hr_salary_rule_views.xml",
    ],
    "depends": [
        "base_time_parameter",
        "payroll",
    ],
    "license": "LGPL-3",
    "maintainers": ["appstogrow", "nimarosa"],
    "version": "19.0.1.0.0",
    "website": "https://github.com/OCA/payroll",
    "development_status": "Beta",
}
