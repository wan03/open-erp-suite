# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class RentalReminderStep(models.Model):
    """R16: an overdue reminder sent a number of days after the due date."""

    _name = "rental.reminder.step"
    _description = "Overdue rental reminder step"
    _order = "company_id, days"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        default=lambda self: self.env.company,
    )
    days = fields.Integer(
        string="Days after the due date",
        required=True,
        default=1,
    )
    mail_template_id = fields.Many2one(
        "mail.template",
        string="Email template",
        required=True,
        domain="[('model', '=', 'sale.rental')]",
        default=lambda self: self.env.ref(
            "rental_return.mail_template_rental_overdue", raise_if_not_found=False
        ),
    )
    active = fields.Boolean(default=True)
    create_activity = fields.Boolean(
        string="Create an activity for the salesperson",
    )

    _days_company_unique = models.Constraint(
        "UNIQUE(company_id, days)",
        "A company can have only one reminder step for a number of days.",
    )

    @api.constrains("days")
    def _check_days(self):
        if any(step.days < 1 for step in self):
            raise ValidationError(
                self.env._("A reminder step is at least 1 day after the due date.")
            )

    @api.depends("days")
    def _compute_display_name(self):
        for step in self:
            step.display_name = self.env._(
                "%(days)s day(s) after the due date", days=step.days
            )


class RentalReminderLog(models.Model):
    """R16: each reminder step done for a rental and a due moment."""

    _name = "rental.reminder.log"
    _description = "Overdue rental reminder sent"
    _order = "date desc, id desc"

    rental_id = fields.Many2one(
        "sale.rental", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(
        "res.company",
        related="rental_id.company_id",
        store=True,
        index=True,
        precompute=True,
    )
    step_id = fields.Many2one("rental.reminder.step", ondelete="set null")
    due_at = fields.Datetime(string="Due moment", required=True)
    date = fields.Datetime(required=True, default=fields.Datetime.now)
    mail_message_id = fields.Many2one(
        "mail.message", string="Email", ondelete="set null"
    )
    manual = fields.Boolean(string="Sent by hand")
