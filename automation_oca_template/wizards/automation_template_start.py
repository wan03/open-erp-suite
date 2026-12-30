# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class AutomationTemplateStart(models.TransientModel):
    """R73: what "New" offers on the automations: a blank form, or a campaign
    template from the gallery."""

    _name = "automation.template.start"
    _description = "Start a new automation"

    def action_blank(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": "automation.configuration",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    def action_gallery(self):
        return self.env["ir.actions.act_window"]._for_xml_id(
            "automation_oca_template.automation_template_gallery_action"
        )
