# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

MAX_DAYS = 3650


class PayrollPortalFormerOption(models.Model):
    """R66, R67, Q8: the options a business may choose for its former
    employees, shipped with their basis as data it may edit. "Undecided" is
    no option: it is the state before any choice."""

    _name = "payroll.portal.former.option"
    _description = "Option for former employees' payslips in the portal"
    _order = "sequence, id"

    code = fields.Char(required=True, readonly=True)
    name = fields.Char(required=True, translate=True)
    basis = fields.Text(translate=True)
    sequence = fields.Integer(default=10)
    needs_days = fields.Boolean(
        readonly=True,
        help="The choice sets how many days after leaving access lasts.",
    )
    has_end = fields.Boolean(
        string="Ends",
        readonly=True,
        help="Access ends on the end date, plus the days of the choice.",
    )

    _code_unique = models.Constraint("UNIQUE(code)", "Each option has its own code.")


class PayrollPortalFormerPolicy(models.Model):
    """R66-R71: a company's choice for its former employees, from a date.
    Never edited or deleted: a new choice replaces it from its own date, and
    the history stays."""

    _name = "payroll.portal.former.policy"
    _description = "Choice for former employees' payslips in the portal"
    _order = "date_from desc, id desc"
    _rec_name = "option_id"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company",
        required=True,
        readonly=True,
        index=True,
        default=lambda self: self.env.company,
    )
    option_id = fields.Many2one(
        "payroll.portal.former.option",
        string="Access of former employees",
        required=True,
        ondelete="restrict",
    )
    option_code = fields.Char(related="option_id.code")
    needs_days = fields.Boolean(related="option_id.needs_days")
    basis = fields.Text(related="option_id.basis")
    days = fields.Integer(
        string="Days after leaving",
        help="How many days after the end date access lasts.",
    )
    date_from = fields.Date(
        string="From",
        required=True,
        default=lambda self: fields.Date.context_today(self),
    )
    adviser = fields.Char(
        string="Adviser (name and role)",
        required=True,
        help="Who advised this choice, and in what role.",
    )
    note = fields.Text()
    attachment = fields.Binary(attachment=True)
    attachment_name = fields.Char()
    user_id = fields.Many2one(
        "res.users",
        string="Chosen by",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    decided_at = fields.Datetime(
        string="Chosen on",
        required=True,
        readonly=True,
        default=lambda self: fields.Datetime.now(),
    )

    @api.model_create_multi
    def create(self, vals_list):
        Option = self.env["payroll.portal.former.option"]
        for vals in vals_list:
            if not (vals.get("adviser") or "").strip():
                raise ValidationError(
                    self.env._("Write the name and role of who advised this choice.")
                )
            option = Option.browse(vals.get("option_id"))
            if not option.needs_days:
                vals["days"] = 0
            # The user and the moment are the real ones, whatever is sent.
            vals["user_id"] = self.env.uid
            vals["decided_at"] = fields.Datetime.now()
        return super().create(vals_list)

    @api.constrains("option_id", "days")
    def _check_days(self):
        for policy in self:
            if policy.option_id.needs_days and not 1 <= policy.days <= MAX_DAYS:
                raise ValidationError(
                    self.env._(
                        "The days after leaving must be between 1 and %(max)s.",
                        max=MAX_DAYS,
                    )
                )

    def write(self, vals):
        if self:
            raise UserError(
                self.env._(
                    "Choices about former employees are not edited. Record a new "
                    "choice from the date it applies."
                )
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(
            self.env._(
                "Choices about former employees are kept as history and cannot "
                "be deleted."
            )
        )

    @api.model
    def _in_force(self, company, day):
        """R70, R71: the choice of ``company`` in force on ``day``: the one
        with the latest start on or before that day (the latest recorded, for
        the same start). None: undecided."""
        return self.sudo().search(
            [("company_id", "=", company.id), ("date_from", "<=", day)],
            order="date_from desc, id desc",
            limit=1,
        )

    def _last_day(self, end_date):
        """R67: the last day of access for a former employee whose end date
        is ``end_date``; None when access has no end."""
        self.ensure_one()
        if not self.option_id.has_end:
            return None
        return end_date + timedelta(days=self.days or 0)
