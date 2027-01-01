# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    """R15: the main TSS payroll of each Dominican company; R23: the ISR salary
    of the payslips computed before the module was installed."""
    for company in env["res.company"].search(
        [("partner_id.country_id.code", "=", "DO")]
    ):
        company._l10n_do_tss_default_payroll()
    env["hr.payslip"].search(
        [("state", "!=", "cancel"), ("line_ids", "!=", False)]
    )._l10n_do_tss_fill_salary_isr()
