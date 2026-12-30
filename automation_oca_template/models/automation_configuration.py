# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class AutomationConfiguration(models.Model):
    _inherit = "automation.configuration"

    def action_save_as_template(self):
        """R72: ask for the template's name, description and category."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Save as template"),
            "res_model": "automation.template.save",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_configuration_id": self.id,
                "default_name": self.name,
            },
        }

    def _create_template(self, name, description=False, category="other"):
        """R72: store the automation's export as a new campaign template. The
        automation itself is not changed."""
        self.ensure_one()
        return self.env["automation.template"].create(
            {
                "name": name,
                "description": description,
                "category": category,
                "model": self.model,
                "module_names": ",".join(self._get_template_modules()),
                "content": self._export_configuration(),
                "company_id": self.company_id.id,
            }
        )

    def _get_template_modules(self):
        """R72: the modules the automation's content needs: the module that
        defines its model, and the module of each step kind, field and
        setting it uses."""
        self.ensure_one()
        steps = self.automation_step_ids
        modules = [self.env[self.model]._original_module]
        step_type_field = self.env["ir.model.fields"]._get(
            "automation.configuration.step", "step_type")
        step_kinds = self.env["ir.model.fields.selection"].search(
            [
                ("field_id", "=", step_type_field.id),
                ("value", "in", list(set(steps.mapped("step_type")))),
            ]
        )
        used_fields = self.field_id | steps.activity_user_field_id
        if self.goal_kind != "none":
            modules.append("automation_oca_goal")
            if self.goal_kind == "related":
                modules.append(self.env[self.goal_model_id.model]._original_module)
            used_fields |= (
                self.goal_link_field_id
                | self.goal_date_field_id
                | self.goal_amount_field_id
            )
        if steps.filtered("ab_enabled"):
            modules.append("automation_oca_ab_test")
        if steps.filtered(lambda step: step.send_time_mode != "any"):
            modules.append("automation_oca_send_time")
        modules += self._get_defining_modules(step_kinds)
        modules += self._get_defining_modules(used_fields)
        return list(dict.fromkeys(module for module in modules if module))

    def _get_defining_modules(self, records):
        """The module that first defined each record (a field or a selection
        value), from its oldest external id."""
        data = (
            self.env["ir.model.data"]
            .sudo()
            .search(
                [("model", "=", records._name), ("res_id", "in", records.ids)],
                order="id",
            )
        )
        first = {}
        for row in data:
            first.setdefault(row.res_id, row.module)
        return [first[res_id] for res_id in records.ids if res_id in first]
