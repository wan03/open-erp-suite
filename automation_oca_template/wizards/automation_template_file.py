# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class AutomationTemplateFile(models.TransientModel):
    """R75: download a campaign template as a JSON file, or upload one."""

    _name = "automation.template.file"
    _description = "Campaign template file"

    template_id = fields.Many2one("automation.template", ondelete="cascade")
    file_name = fields.Char()
    file_content = fields.Binary(string="File")

    def action_upload(self):
        self.ensure_one()
        template = self.env["automation.template"]._create_from_file(
            self.file_content
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "automation.template",
            "res_id": template.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }
