# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

from .automation_configuration_step import EXPORT_FIELDS


class AutomationConfiguration(models.Model):
    _inherit = "automation.configuration"

    def _create_step_vals(self, step_data, parent=False):
        """R67, R4: the timing settings of an exported step are imported. A
        file without them gives the defaults, "any time" (phase 1)."""
        vals = super()._create_step_vals(step_data, parent=parent)
        for name in EXPORT_FIELDS:
            if name in step_data:
                vals[name] = step_data[name]
        return vals
