# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

WHATSAPP_FORM = "automation_oca_whatsapp.mailing_mailing_view_form_whatsapp"


class MailingMailing(models.Model):
    _inherit = "mailing.mailing"

    # R82 (Q16)
    mailing_type = fields.Selection(
        selection_add=[("whatsapp", "WhatsApp")], ondelete={"whatsapp": "set default"}
    )
    # R95, for the reduced form of WhatsApp step mailings
    whatsapp_sent_count = fields.Integer(
        string="WhatsApp sent", compute="_compute_whatsapp_figures"
    )
    whatsapp_delivered_count = fields.Integer(
        string="WhatsApp delivered", compute="_compute_whatsapp_figures"
    )
    whatsapp_read_count = fields.Integer(
        string="WhatsApp read", compute="_compute_whatsapp_figures"
    )
    whatsapp_replied_count = fields.Integer(
        string="WhatsApp replied", compute="_compute_whatsapp_figures"
    )
    whatsapp_failed_count = fields.Integer(
        string="WhatsApp failed", compute="_compute_whatsapp_figures"
    )
    whatsapp_blocked_count = fields.Integer(
        string="WhatsApp blocked", compute="_compute_whatsapp_figures"
    )
    whatsapp_delivered_rate = fields.Float(
        string="WhatsApp delivered rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_read_rate = fields.Float(
        string="WhatsApp read rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_replied_rate = fields.Float(
        string="WhatsApp replied rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_failed_rate = fields.Float(
        string="WhatsApp failed rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )

    @api.depends("mailing_type")
    def _compute_whatsapp_figures(self):
        figures = self.env["automation.configuration"]._get_whatsapp_figures(
            {mailing: mailing._origin for mailing in self}
        )
        for mailing in self:
            mailing.update(figures[mailing])

    def get_formview_id(self, access_uid=None):
        """R82 (Q16): WhatsApp step mailings open in their reduced form."""
        if len(self) == 1 and self.mailing_type == "whatsapp":
            view = self.env.ref(WHATSAPP_FORM, raise_if_not_found=False)
            if view:
                return view.id
        return super().get_formview_id(access_uid=access_uid)

    def action_view_whatsapp_traces(self):
        """R95: the traces of one WhatsApp figure of this mailing."""
        self.ensure_one()
        return self.env["automation.configuration"]._action_view_traces(
            self, self.env.context.get("automation_figure")
        )
