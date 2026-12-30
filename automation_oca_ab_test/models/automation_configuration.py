# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.exceptions import UserError


class AutomationConfiguration(models.Model):
    _inherit = "automation.configuration"

    # ------------------------------------------------------------
    # Start (R40)
    # ------------------------------------------------------------

    def start_automation(self):
        """R40: every version of an A/B step needs a template."""
        self.ensure_one()
        for step in self.automation_step_ids.filtered("ab_enabled"):
            for variant in step.ab_variant_ids.sorted("sequence"):
                if not variant._get_template():
                    raise UserError(
                        self.env._(
                            "Step %(step)s: version %(version)s of its A/B test has "
                            "no template.",
                            step=step.name,
                            version=variant.code,
                        )
                    )
        return super().start_automation()

    def _get_automation_records_to_create(self):
        """R43: versions are assigned in the order of the participants, so the
        documents are enrolled in the order of their ids. automation_oca's
        query has no order, and the database may return them in any."""
        return super()._get_automation_records_to_create().sorted("id")

    # ------------------------------------------------------------
    # JSON export and import (R58, R4)
    # ------------------------------------------------------------

    def _export_configuration(self):
        data = super()._export_configuration()
        sms_templates = data.setdefault("sms_templates", {})
        variants = self.automation_step_ids.filtered("ab_enabled").ab_variant_ids
        for variant in variants.filtered(
            lambda v: v.code != "A" and v.variant_sms_template_id
        ):
            template = variant.variant_sms_template_id
            xmlid = self._get_external_xmlid(template)
            if xmlid not in sms_templates:
                sms_templates[xmlid] = variant.step_id._export_sms_template_values(
                    template
                )
        return data

    def _create_step_vals(self, step_data, parent=False):
        vals = super()._create_step_vals(step_data, parent=parent)
        vals.update(
            self.env["automation.configuration.step"]._ab_import_values(
                step_data.get("ab_test")
            )
        )
        return vals
