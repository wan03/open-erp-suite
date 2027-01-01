# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Recipients and sender of payroll's payslip email (OCA/payroll PR #336)."""

import logging

_logger = logging.getLogger(__name__)

TEMPLATE = "payroll.mail_template_hr_payslip"
# What released payroll ships (wizard/hr_payroll_send_email.xml; use_default_to is
# the mail.template default), and what this module sets instead.
SHIPPED = {
    "use_default_to": True,
    "email_from": "{{user.employee_id.work_email}}",
}
FIXED = {
    # The template's own recipients: the employee's work contact.
    "use_default_to": False,
    # The sender's work email, or the user's own address when there is none.
    "email_from": "{{ user.employee_id.work_email or user.email_formatted }}",
}


def fix_payslip_template(env):
    """Set the fixed values on the payslip email template, field by field, only
    where the template still has the value payroll shipped: a value a user changed
    is kept."""
    template = env.ref(TEMPLATE, raise_if_not_found=False)
    if not template:
        return
    values = {
        field: FIXED[field]
        for field in FIXED
        if (template[field] or False) == SHIPPED[field]
    }
    kept = sorted(set(FIXED) - set(values))
    if kept:
        _logger.info("Payslip email template: kept the customised %s", kept)
    if values:
        template.write(values)


def post_init_hook(env):
    fix_payslip_template(env)


def report_foreign_refunds(env):
    """Issue #340: not written yet (tests first)."""
    return env["hr.payslip"]
