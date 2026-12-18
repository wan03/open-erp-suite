# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import api, models

TARGET_MODELS_CACHE_KEY = "automation_oca_mass_mailing.target_models"


class AutomationRecord(models.Model):
    _inherit = "automation.record"

    @api.model
    def _selection_target_model(self):
        """The same list as automation_oca's, read once per transaction:
        the ORM reads it each time a participant's document is set (R54)."""
        cache = self.env.cr.cache
        if TARGET_MODELS_CACHE_KEY not in cache:
            cache[TARGET_MODELS_CACHE_KEY] = super()._selection_target_model()
        return list(cache[TARGET_MODELS_CACHE_KEY])

    @api.depends("model", "res_id")
    def _compute_resource_ref(self):
        """The participant's document, or nothing if it no longer exists, as
        in automation_oca, but checked in one query per model rather than one
        per participant (R54)."""
        records_by_model = defaultdict(list)
        for record in self:
            if record.model and record.model in self.env and record.res_id:
                records_by_model[record.model].append(record)
            else:
                record.resource_ref = None
        for model, records in records_by_model.items():
            documents = self.env[model].browse({r.res_id for r in records}).exists()
            existing = set(documents.ids)
            for record in records:
                record.resource_ref = (
                    self.env[model].browse(record.res_id)
                    if record.res_id in existing
                    else None
                )
