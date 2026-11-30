# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, models

from ..const import LEAD_SIGNED_FIELDS


class Website(models.Model):
    _inherit = "website"

    @api.model
    def _get_website_form_signature_fields(self, model_name):
        """R70: a lead form signs its tags, source, campaign and consent list,
        so Community's signature check refuses a submission that alters them."""
        signed_fields = super()._get_website_form_signature_fields(model_name)
        if model_name == "crm.lead":
            signed_fields = tuple(signed_fields) + tuple(
                name for name in LEAD_SIGNED_FIELDS if name not in signed_fields
            )
        return signed_fields
