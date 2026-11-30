# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models


class WhatsappComposer(models.TransientModel):
    _inherit = "whatsapp.composer"

    @api.depends("res_model", "res_id", "partner_id")
    def _compute_will_create_partner(self):
        """R62: a lead without contact gets one at send time."""
        for wizard in self:
            record = wizard._whatsapp_record()
            wizard.will_create_partner = bool(
                record
                and record._name == "crm.lead"
                and not record.partner_id
                and not wizard.partner_id
            )

    def _whatsapp_prepare_partner(self, record):
        if record._name == "crm.lead" and not record.partner_id and not self.partner_id:
            # R62: Community creates the contact from the lead and sets it
            record._handle_partner_assignment(create_missing=True)
            return record.partner_id
        return super()._whatsapp_prepare_partner(record)
