# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class MailWhatsAppTemplate(models.Model):
    _inherit = "mail.whatsapp.template"

    def _whatsapp_record(self, rec_id=None):
        self.ensure_one()
        if rec_id is None:
            rec_id = self.env.context.get("default_res_id")
        if rec_id is None:
            rec_id = self.env.context.get("res_id")
        if rec_id is None:
            rec_ids = self.env.context.get("default_res_ids")
            if isinstance(rec_ids, list) and rec_ids:
                rec_id = rec_ids[0]
        # `model` (stored) and not `model_id.model`: agents cannot read ir.model
        if not rec_id or not self.model:
            return None
        return self.env[self.model].browse(int(rec_id))

    def _body_variables(self):
        """R27: body variables in the numeric order of their placeholders."""
        return self.variable_ids.filtered(lambda v: v.line_type == "body").sorted(
            lambda v: (v._extract_variable_index() or 0, v.id)
        )

    def _prepare_body_components(self, variable_ids_value):
        if not self.variable_ids:
            return None
        return {
            "type": "body",
            "parameters": [
                {
                    "type": "text",
                    "text": variable_ids_value.get(f"body-{variable.name}") or " ",
                }
                for variable in self._body_variables()
            ],
        }

    def render_body_message(self):
        """Body and header with each placeholder replaced by its own variable's
        value (R27; OCA matches placeholders by position in text order)."""
        self.ensure_one()
        record = self._whatsapp_record()
        values = self.variable_ids._get_variables_value(record)
        header = self.header or ""
        for variable in self.variable_ids.filtered(lambda v: v.line_type == "header"):
            header = header.replace(
                variable.name, values.get(f"header-{variable.name}", "")
            )
        body = self.body or ""
        for variable in self._body_variables():
            body = body.replace(variable.name, values.get(f"body-{variable.name}", ""))
        return f"*{header}*\n\n{body}" if header else body


class MailWhatsAppTemplateVariable(models.Model):
    _inherit = "mail.whatsapp.template.variable"

    value_kind = fields.Selection(
        [("field", "Field"), ("document_link", "Document link")],
        string="Value",
        default="field",
        required=True,
        help="Document link: the address of the document on the customer portal, "
        "with its access token.",
    )

    @api.constrains("field_name", "value_kind")
    def _check_field_name(self):
        # R25: document links take no field
        return super(
            MailWhatsAppTemplateVariable,
            self.filtered(lambda variable: variable.value_kind != "document_link"),
        )._check_field_name()

    @api.constrains("value_kind", "template_id")
    def _check_document_link(self):
        for variable in self.filtered(lambda v: v.value_kind == "document_link"):
            model = variable.template_id.model
            if not model or not hasattr(self.env[model], "get_portal_url"):
                raise ValidationError(
                    self.env._("This model has no customer portal page.")
                )

    @api.onchange("value_kind")
    def _onchange_value_kind(self):
        if self.value_kind == "document_link":
            self.field_name = False

    def _get_variables_value(self, record):
        result = super(
            MailWhatsAppTemplateVariable,
            self.filtered(lambda variable: variable.value_kind != "document_link"),
        )._get_variables_value(record)
        for variable in self.filtered(lambda v: v.value_kind == "document_link"):
            value = ""
            if record and hasattr(record, "get_portal_url"):
                record.ensure_one()
                value = record.get_base_url() + record.get_portal_url()
            result[f"{variable.line_type}-{variable.name}"] = value
        return result
