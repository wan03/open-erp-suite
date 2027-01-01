# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models

from odoo.addons.rating.models.rating_data import RATING_NEUTRAL_VALUE


class MailWhatsAppTemplateVariable(models.Model):
    _inherit = "mail.whatsapp.template.variable"

    # R45
    value_kind = fields.Selection(
        selection_add=[("rating_link", "Rating link")],
        ondelete={"rating_link": "set default"},
    )

    @api.constrains("field_name", "value_kind")
    def _check_field_name(self):
        # R45: rating links take no field
        return super(
            MailWhatsAppTemplateVariable,
            self.filtered(lambda variable: variable.value_kind != "rating_link"),
        )._check_field_name()

    @api.onchange("value_kind")
    def _onchange_value_kind(self):
        result = super()._onchange_value_kind()
        if self.value_kind == "rating_link":
            self.field_name = False
        return result

    def _get_variables_value(self, record):
        """R45: the address of Community's rating page for the record's
        contact, with the neutral score preselected (Q8); empty without a
        contact (section 8)."""
        result = super(
            MailWhatsAppTemplateVariable,
            self.filtered(lambda variable: variable.value_kind != "rating_link"),
        )._get_variables_value(record)
        for variable in self.filtered(lambda v: v.value_kind == "rating_link"):
            value = ""
            if record and hasattr(record, "_rating_get_access_token"):
                record.ensure_one()
                partner = record._rating_get_partner()
                if partner:
                    token = record._rating_get_access_token(partner)
                    value = (
                        f"{record.get_base_url()}/rate/{token}/{RATING_NEUTRAL_VALUE}"
                    )
            result[f"{variable.line_type}-{variable.name}"] = value
        return result
