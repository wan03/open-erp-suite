# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

# Context keys of the template flows (R72, R73, R78).
# automation_oca's export and import give every record they describe an
# external id; managers may not create ir.model.data, so the template flows
# create those as superuser.
XMLID_AS_SUPERUSER = "automation_template_xmlid_sudo"
# The messages and server actions of an unchanged built-in template are the
# module's own: they are created as superuser, so that every automation
# manager can use the built-in templates (R78). Anything else is created with
# the user's own rights.
TRUSTED_CONTENT = "automation_template_trusted_content"
# The value of both keys. A client chooses the context of its calls, and
# automation_oca's import is a public method, so a plain True would let any
# manager create server actions as superuser. No client can send this object.
GRANTED = object()


class AutomationConfiguration(models.Model):
    _inherit = "automation.configuration"

    def _get_external_xmlid(self, record, module="__export__", name=None):
        granted = self.env.context.get(XMLID_AS_SUPERUSER) is GRANTED
        if record and granted and not self.env.su:
            return self.sudo()._get_external_xmlid(record, module=module, name=name)
        return super()._get_external_xmlid(record, module=module, name=name)

    def _trusted_or_self(self):
        granted = self.env.context.get(TRUSTED_CONTENT) is GRANTED
        if granted and not self.env.su:
            return self.sudo()
        return self

    def _create_document_add_server_action(self, server_action_id, data, langs):
        return super(
            AutomationConfiguration, self._trusted_or_self()
        )._create_document_add_server_action(server_action_id, data, langs)

    def _create_document_add_sms_template(self, xmlid, template_data, langs):
        return super(
            AutomationConfiguration, self._trusted_or_self()
        )._create_document_add_sms_template(xmlid, template_data, langs)

    def _create_document_add_activity_type(self, activity_type_id, data, langs):
        return super(
            AutomationConfiguration, self._trusted_or_self()
        )._create_document_add_activity_type(activity_type_id, data, langs)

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
                "content": self.with_context(
                    **{XMLID_AS_SUPERUSER: GRANTED}
                )._export_configuration(),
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
        step_type_field = (
            self.env["ir.model.fields"]
            .sudo()
            ._get("automation.configuration.step", "step_type")
        )
        # Technical metadata, read as superuser: managers may not read it.
        step_kinds = (
            self.env["ir.model.fields.selection"]
            .sudo()
            .search(
                [
                    ("field_id", "=", step_type_field.id),
                    ("value", "in", list(set(steps.mapped("step_type")))),
                ]
            )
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
