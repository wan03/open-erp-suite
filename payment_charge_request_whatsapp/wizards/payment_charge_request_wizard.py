# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class PaymentChargeRequestWizard(models.TransientModel):
    _inherit = "payment.charge.request.wizard"

    whatsapp_charge_available = fields.Boolean(
        string="WhatsApp available", compute="_compute_whatsapp_charge_available"
    )

    @api.depends_context("uid")
    @api.depends("charge_id")
    def _compute_whatsapp_charge_available(self):
        for wizard in self:
            wizard.whatsapp_charge_available = bool(
                wizard.charge_id and wizard.charge_id.whatsapp_charge_available
            )

    def action_send_whatsapp(self):
        """R20.3, R97: "Send by WhatsApp" on the "Share" step."""
        self.ensure_one()
        return self.charge_id.action_send_whatsapp()
