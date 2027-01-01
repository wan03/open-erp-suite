# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Activities on a termination go only to people who may read it (R90): an
activity shows its document's name to the person it is assigned to, and makes
them a follower."""

from odoo import api, models
from odoo.exceptions import ValidationError

TERMINATION = "l10n_do.payroll.termination"


class MailActivity(models.Model):
    _inherit = "mail.activity"

    @api.constrains("res_model", "res_id", "user_id")
    def _check_l10n_do_termination_assignee(self):
        for activity in self.filtered(
            lambda a: a.res_model == TERMINATION and a.user_id
        ):
            termination = self.env[TERMINATION].browse(activity.res_id).exists()
            if termination and not termination._l10n_do_readable_by(activity.user_id):
                raise ValidationError(
                    self.env._(
                        "%(user)s cannot read this termination, so an activity "
                        "on it cannot be assigned to them.",
                        user=activity.user_id.name,
                    )
                )
