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


def report_foreign_refunds(env):
    """Issue #340: released payroll gave a refund the company the user was
    working in, not the refunded payslip's. Such refunds are listed in the
    server log and left as they are: their number, entry and portal page were
    made in that company, and only people who know why can correct them
    (readme/USAGE.md). Returns them."""
    Payslip = env["hr.payslip"].sudo().with_context(active_test=False)
    refunded = Payslip.search(
        [("refunded_id", "!=", False), ("company_id", "!=", False)], order="id"
    )
    wrong = refunded.filtered(
        lambda payslip: payslip.refunded_id.company_id != payslip.company_id
    )
    if wrong:
        _logger.warning(
            "%s refund(s) belong to another company than the payslip they "
            "refund; they are left as they are (see the module's usage notes). "
            "Payslip -> refund: %s",
            len(wrong),
            "; ".join(
                f"{payslip.number or payslip.id} ({payslip.company_id.name}) -> "
                f"{payslip.refunded_id.number or payslip.refunded_id.id} "
                f"({payslip.refunded_id.company_id.name or '-'})"
                for payslip in wrong
            ),
        )
    return wrong.refunded_id


def post_init_hook(env):
    fix_payslip_template(env)
    report_foreign_refunds(env)
