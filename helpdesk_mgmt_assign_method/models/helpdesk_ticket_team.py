# Copyright 2025 - TODAY, Kaynnan Lemes <kaynnan.lemes@escodoo.com.br>
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


import logging

from odoo import api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class HelpdeskTicketTeam(models.Model):
    _inherit = "helpdesk.ticket.team"

    assign_method = fields.Selection(
        [
            ("manual", "Manually"),
            ("randomly", "Randomly"),
            ("balanced", "Balanced"),
            ("sequential", "Sequential"),
        ],
        string="Assignation Method",
        default="manual",
        required=True,
        help=(
            "Automatic assignation method for new tickets:\n"
            "Manually: manual\n"
            "Randomly: randomly but everyone gets the same amount\n"
            "Balanced: to the person with the least amount of open tickets\n"
            "Sequential: ensuring an even distribution among team members"
        ),
    )

    @api.onchange("user_ids")
    def _onchange_user_ids(self):
        """Set assign_method to manual if no users are assigned."""
        if not self.user_ids:
            self.assign_method = "manual"

    @api.constrains("assign_method", "user_ids")
    def _check_user_assignation(self):
        """Prevent non-manual assignation without team members."""
        for team in self:
            if not team.user_ids and team.assign_method != "manual":
                raise ValidationError(
                    self.env._(
                        "You must have team members assigned "
                        "to change the assignation method."
                    )
                )

    def _get_assignment_company(self, company=None):
        """The company of a new ticket of this team: the team's own, else the
        one given, else the current one (as helpdesk_mgmt sets it)."""
        self.ensure_one()
        return self.company_id or company or self.env.company

    def _get_available_users(self, company=None):
        """Members who may receive a new ticket of `company`: active internal
        users who work in that company. Add-ons remove more (people on
        leave)."""
        self.ensure_one()
        company = self._get_assignment_company(company)
        return (
            self.with_context(active_test=False)
            .sudo()
            .user_ids.filtered(
                lambda user: user.active
                and not user.share
                and company in user.company_ids
            )
        )

    def get_new_user(self, company=None):
        """Return the next user for ticket assignment based on assign_method.

        Empty when the method is manual or nobody is available."""
        self.ensure_one()
        if self.assign_method == "manual":
            return self.env["res.users"]
        user_ids = sorted(self._get_available_users(company).ids)
        if not user_ids:
            return self.env["res.users"]
        if self.assign_method == "randomly":
            return self._assign_randomly(user_ids)
        if self.assign_method == "balanced":
            return self._assign_balanced(user_ids)
        if self.assign_method == "sequential":
            return self._assign_sequential(user_ids)
        return self.env["res.users"]

    def _get_last_assigned_user_id(self):
        """The user of the team's newest ticket, whoever may read it: the
        record rules of the person creating the ticket must not change the
        turn."""
        last_ticket = (
            self.env["helpdesk.ticket"]
            .sudo()
            .search(
                [("team_id", "=", self.id)],
                order="create_date desc, id desc",
                limit=1,
            )
        )
        return last_ticket.user_id.id or None

    def _assign_randomly(self, user_ids):
        """Assign ticket to next user in list after previous assignment."""
        previous_user_id = self._get_last_assigned_user_id()
        if previous_user_id in user_ids:
            next_index = (user_ids.index(previous_user_id) + 1) % len(user_ids)
        else:
            next_index = 0
        return self.env["res.users"].browse(user_ids[next_index])

    def _assign_balanced(self, user_ids):
        """Assign ticket to user with least open tickets (counted in every
        team and company, whoever may read them)."""
        groups = (
            self.env["helpdesk.ticket"]
            .sudo()
            ._read_group(
                [("stage_id.closed", "=", False), ("user_id", "in", user_ids)],
                ["user_id"],
                ["__count"],
            )
        )
        count_dict = dict.fromkeys(user_ids, 0)
        count_dict.update({user.id: count for user, count in groups if user})
        min_user_id = min(count_dict, key=count_dict.get)
        return self.env["res.users"].browse(min_user_id)

    def _assign_sequential(self, user_ids):
        """Assign ticket to next user in sequence, cycling through team."""
        _logger.debug("Assigning ticket sequentially. User IDs: %s", user_ids)
        previous_user_id = self._get_last_assigned_user_id()
        if previous_user_id in user_ids:
            previous_index = user_ids.index(previous_user_id)
        else:
            previous_index = -1
        next_index = (previous_index + 1) % len(user_ids)
        next_user = self.env["res.users"].browse(user_ids[next_index])
        _logger.debug("Next assigned user ID: %s", next_user.id)
        return next_user
