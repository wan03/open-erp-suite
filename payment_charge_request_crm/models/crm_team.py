# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError


class CrmTeam(models.Model):
    _inherit = "crm.team"

    charge_paid_stage_id = fields.Many2one(
        "crm.stage",
        string="Stage on payment",
        domain="['|', ('team_ids', '=', False), ('team_ids', 'in', id)]",
        help="When a charge of an opportunity of this team is paid, the "
        "opportunity moves forward to this stage. Empty: it does not move.",
    )

    @api.constrains("charge_paid_stage_id")
    def _check_charge_paid_stage(self):
        for team in self:
            stage = team.charge_paid_stage_id
            if stage and stage.team_ids and team not in stage.team_ids:
                raise ValidationError(
                    self.env._(
                        "The stage on payment must be a stage of the team or of "
                        "no team."
                    )
                )

    def write(self, vals):
        """R92: only sales administrators set the stage on payment."""
        if (
            "charge_paid_stage_id" in vals
            and not self.env.su
            and not self.env.user.has_group("sales_team.group_sale_manager")
        ):
            raise AccessError(
                self.env._("Only sales administrators can set the stage on payment.")
            )
        return super().write(vals)
