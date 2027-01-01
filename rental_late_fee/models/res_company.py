# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    # R66
    rental_late_fee_policy_id = fields.Many2one(
        "rental.late.fee.policy",
        string="Default late-fee policy",
        check_company=True,
        help="Applies to rented items whose product and categories have no "
        "late-fee policy.",
    )
    # R76
    rental_reminder_show_estimate = fields.Boolean(
        string="Show the estimated charge in reminders",
        help="Overdue reminders state the late-return charge the items still "
        "out would cost if they came back now.",
    )
