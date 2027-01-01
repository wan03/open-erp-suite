# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Helpers shared by the models and wizards of the module."""

import calendar

from odoo.tools.misc import formatLang

PAYROLL_GROUPS = "payroll.group_payroll_user"
MANAGER_GROUP = "payroll.group_payroll_manager"
PAYMENT_GROUP = "account_payment_batch_oca.group_account_payment"
PAYMENT_GROUPS_OR_PAYROLL = f"{PAYROLL_GROUPS},{PAYMENT_GROUP}"
APPROVER_GROUP = "payroll_payment_batch.group_payroll_payment_approver"


def amount_text(env, amount, currency):
    """An amount in the number format of the user's language, without symbol."""
    return formatLang(env, amount, digits=currency.decimal_places)


def period_text(date_from, date_to):
    """R13: the period of a payslip, ``AAAA-MM`` for a whole calendar month,
    otherwise ``AAAA-MM-DD a AAAA-MM-DD`` (the joining word is translated by the
    caller)."""
    last_day = calendar.monthrange(date_from.year, date_from.month)[1]
    if (
        date_from.day == 1
        and date_to.year == date_from.year
        and date_to.month == date_from.month
        and date_to.day == last_day
    ):
        return date_from.strftime("%Y-%m"), None
    return date_from.strftime("%Y-%m-%d"), date_to.strftime("%Y-%m-%d")
