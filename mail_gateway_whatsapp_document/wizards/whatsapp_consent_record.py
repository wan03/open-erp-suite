# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models

from ..models.mail_whatsapp_consent import SOURCES

# Sources an agent can choose by hand (the others are set by the system).
MANUAL_SOURCES = [
    source
    for source in SOURCES
    if source[0] not in ("customer_message", "whatsapp_setting", "delivery_error")
]


class WhatsappConsentRecord(models.TransientModel):
    """R35: record an opt-in or an opt-out from the composer."""

    _name = "whatsapp.consent.record"
    _description = "Record a WhatsApp consent"

    composer_id = fields.Many2one(
        "whatsapp.composer", required=True, ondelete="cascade"
    )
    state = fields.Selection(
        [("opt_in", "Opt-in"), ("opt_out", "Opt-out")], required=True
    )
    source = fields.Selection(MANUAL_SOURCES, required=True)
    note = fields.Text()

    def action_confirm(self):
        self.ensure_one()
        composer = self.composer_id
        composer._whatsapp_check_agent()
        phone, bsuid = composer._whatsapp_identity()
        self.env["mail.whatsapp.consent"]._whatsapp_record(
            composer.gateway_id.sudo().company_id,
            phone,
            bsuid,
            {
                "state": self.state,
                "source": self.source,
                "note": self.note,
                "change_date": fields.Datetime.now(),
                "change_user_id": self.env.user.id,
            },
        )
        return composer._whatsapp_reopen()
