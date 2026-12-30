# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class AutomationTemplateUse(models.TransientModel):
    """R73: create an automation from a campaign template."""

    _name = "automation.template.use"
    _description = "Create an automation from a campaign template"

    template_id = fields.Many2one(
        "automation.template", required=True, ondelete="cascade"
    )
    description = fields.Text(related="template_id.description")
    name = fields.Char(string="Automation Name", required=True)

    def action_create(self):
        self.ensure_one()
        automation = self.template_id._create_automation(self.name)
        return {
            "type": "ir.actions.act_window",
            "res_model": "automation.configuration",
            "res_id": automation.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }
