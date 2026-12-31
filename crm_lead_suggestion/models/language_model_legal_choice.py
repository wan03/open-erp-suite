# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, models

DISCLOSURE_CODE = "crm_lead_suggestion_disclosure"


class LanguageModelLegalChoice(models.Model):
    _inherit = "language.model.legal.choice"

    @api.model
    def _registered_settings(self):
        """R125: the notice on draft replies is a legal choice (R32)."""
        settings = super()._registered_settings()
        settings[DISCLOSURE_CODE] = (
            "lead_suggestion_disclosure",
            {
                "none": self.env._("Decision of the business"),
                "footer": self.env._("Decision of the business"),
            },
        )
        return settings
