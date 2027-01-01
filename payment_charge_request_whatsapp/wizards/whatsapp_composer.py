# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models

CHARGE = "payment.charge.request"


class WhatsappComposer(models.TransientModel):
    _inherit = "whatsapp.composer"

    @api.model
    def default_get(self, fields):
        """R98: on a charge, with the service window open, the free text is
        prefilled in the customer's language. With the window closed a
        template is needed (WA R22), so nothing is prefilled."""
        result = super().default_get(fields)
        model = result.get("res_model") or self.env.context.get("default_res_model")
        res_id = result.get("res_id") or self.env.context.get("default_res_id")
        if model != CHARGE or not res_id or "body" not in fields or result.get("body"):
            return result
        charge = self.env[CHARGE].browse(int(res_id)).exists()
        if not charge:
            return result
        draft = self.new(dict(result, res_model=model, res_id=int(res_id)))
        if draft.window_open and draft.partner_id:
            result["body"] = charge._charge_whatsapp_share_text(draft.partner_id)
        return result
