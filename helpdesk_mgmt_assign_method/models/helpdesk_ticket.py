# Copyright 2025 - TODAY, Kaynnan Lemes <kaynnan.lemes@escodoo.com.br>
# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class HelpdeskTicket(models.Model):
    _inherit = "helpdesk.ticket"

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        team_id = res.get("team_id") or self.env.context.get("default_team_id")
        if not team_id:
            return res
        if "user_id" in res and "default_user_id" not in self.env.context:
            res.pop("user_id")
        if (not fields_list or "user_id" in fields_list) and "user_id" not in res:
            team = self.env["helpdesk.ticket.team"].browse(team_id)
            if team.assign_method != "manual":
                company = self.env["res.company"].browse(res.get("company_id"))
                res["user_id"] = team.get_new_user(company or None).id
        return res

    @api.onchange("team_id")
    def _onchange_team_id(self):
        """Assign user when team changes if not already set."""
        if self.team_id and not self.user_id:
            self.user_id = self.team_id.get_new_user(self.company_id or None)

    @api.model_create_multi
    def create(self, vals_list):
        """Assign user based on team on creation if not provided.

        A user who is not available (see `_get_available_users`) is replaced
        on a team that assigns automatically. When nobody is available the
        ticket stays unassigned and the team leader is told."""
        unassigned = []
        for index, vals in enumerate(vals_list):
            team_id = vals.get("team_id")
            if not team_id:
                continue
            team = self.env["helpdesk.ticket.team"].browse(team_id)
            company = self.env["res.company"].browse(vals.get("company_id"))
            user_id = vals.get("user_id")
            if team.assign_method == "manual":
                if user_id and user_id not in team.user_ids.ids:
                    vals["user_id"] = False
                continue
            available = team._get_available_users(company or None)
            if user_id and user_id in available.ids:
                continue
            vals["user_id"] = team.get_new_user(company or None).id
            if not vals["user_id"]:
                unassigned.append(index)
        tickets = super().create(vals_list)
        for index in unassigned:
            tickets[index]._notify_nobody_available()
        return tickets

    def _notify_nobody_available(self):
        """Nobody of the team could take the ticket: give the team leader an
        activity on it, which makes the leader a follower, so that the leader
        sees it whatever helpdesk access they have."""
        self.ensure_one()
        leader = self.team_id.user_id
        if not leader.active or self.company_id not in leader.company_ids:
            return
        self.sudo().activity_schedule(
            "mail.mail_activity_data_todo",
            user_id=leader.id,
            summary=self.env._("No team member available"),
            note=self.env._(
                "Nobody of the team could receive this ticket automatically "
                "(on leave, archived or in another company). Assign it by hand."
            ),
        )
