# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import ValidationError

LEAD_TYPES = [("lead", "Lead"), ("opportunity", "Opportunity")]


class ResourceBookingType(models.Model):
    _inherit = "resource.booking.type"

    # R67
    create_lead = fields.Boolean(
        string="Create a lead",
        help="When a booking of this type gets its time, a lead or an "
        "opportunity is created for it in CRM, or an open one of the same "
        "customer is reused.",
    )
    lead_type = fields.Selection(
        selection=LEAD_TYPES,
        string="Create as",
        default="opportunity",
        required=True,
        help="Leads are only created when leads are in use in CRM; "
        "otherwise an opportunity is created.",
    )
    lead_team_id = fields.Many2one(
        comodel_name="crm.team",
        string="Sales team",
        domain="[('company_id', 'in', (company_id, False))]",
    )
    lead_user_id = fields.Many2one(
        comodel_name="res.users",
        string="Salesperson",
        domain="[('share', '=', False)]",
        help="Leave empty to give the lead to the first person booked who is "
        "a salesperson.",
    )
    lead_tag_ids = fields.Many2many(
        comodel_name="crm.tag",
        string="Lead tags",
    )
    lead_reuse = fields.Boolean(
        string="Reuse an open lead",
        default=True,
        help="Link the booking to the newest open lead or opportunity of the "
        "same customer instead of creating one.",
    )

    @api.constrains("lead_team_id", "company_id")
    def _check_lead_team_company(self):
        """R67: the sales team belongs to the type's company."""
        for booking_type in self:
            team_company = booking_type.lead_team_id.sudo().company_id
            if team_company and team_company != booking_type.company_id:
                raise ValidationError(
                    self.env._(
                        "The sales team “%(team)s” belongs to another company "
                        "than the booking type “%(type)s”.",
                        team=booking_type.lead_team_id.sudo().display_name,
                        type=booking_type.display_name,
                    )
                )

    def _crm_lead_kind(self):
        """R70: a lead only when asked for and leads are in use."""
        self.ensure_one()
        if self.lead_type != "lead":
            return "opportunity"
        use_lead = self.env.ref("crm.group_use_lead", raise_if_not_found=False)
        internal = self.env.ref("base.group_user").sudo()
        if use_lead and use_lead in internal.all_implied_ids:
            return "lead"
        return "opportunity"
