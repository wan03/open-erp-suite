# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

from ..models.automation_template import CATEGORIES


class AutomationTemplateSave(models.TransientModel):
    """R72: save an automation as a campaign template."""

    _name = "automation.template.save"
    _description = "Save an automation as a campaign template"

    configuration_id = fields.Many2one(
        "automation.configuration", required=True, ondelete="cascade"
    )
    name = fields.Char(required=True)
    description = fields.Text()
    category = fields.Selection(CATEGORIES, required=True, default="other")

    def action_save(self):
        self.ensure_one()
        template = self.configuration_id._create_template(
            self.name, description=self.description, category=self.category
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "automation.template",
            "res_id": template.id,
            "view_mode": "form",
            "target": "current",
        }
