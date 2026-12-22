# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

from .resource_booking import KEEP_PARTNER_KEY


class CrmLead(models.Model):
    _inherit = "crm.lead"

    # R73, R77
    resource_booking_ids = fields.One2many(
        comodel_name="resource.booking",
        inverse_name="lead_id",
        string="Bookings",
        groups="resource_booking.group_user",
    )
    resource_booking_count = fields.Integer(
        string="Bookings count",
        compute="_compute_resource_booking_count",
        groups="resource_booking.group_user",
    )

    def _compute_resource_booking_count(self):
        counts = dict(
            self.env["resource.booking"]._read_group(
                [("lead_id", "in", self.ids)], ["lead_id"], ["__count"]
            )
        )
        for lead in self:
            lead.resource_booking_count = counts.get(lead, 0)

    def _inverse_email_from(self):
        """A lead made from a booking never changes the customer's contact."""
        if self.env.context.get(KEEP_PARTNER_KEY):
            return
        return super()._inverse_email_from()

    def _inverse_phone(self):
        """A lead made from a booking never changes the customer's contact."""
        if self.env.context.get(KEEP_PARTNER_KEY):
            return
        return super()._inverse_phone()

    def log_meeting(self, meeting):
        """The meeting of a booking is logged on its lead by the system: the
        person who schedules a booking need not be a salesperson (R77)."""
        if meeting.sudo().resource_booking_ids:
            return super(CrmLead, self.sudo()).log_meeting(meeting)
        return super().log_meeting(meeting)

    def action_view_resource_bookings(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Bookings"),
            "res_model": "resource.booking",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("lead_id", "=", self.id)],
            "context": {"default_lead_id": self.id, "create": False},
        }
