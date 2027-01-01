# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

from .res_company import RETENTION_CHOICES, RETENTION_FIELDS


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R32, R33: legal choice L1. Not related fields: the choice and its
    # details are written to the company together, so that its checks see
    # them all and one decision is kept (R34).
    fsm_worksheet_retention = fields.Selection(
        RETENTION_CHOICES,
        string="Minimum retention of worksheets",
        compute="_compute_fsm_legal_choices",
        readonly=False,
        store=True,
    )
    fsm_worksheet_retention_years = fields.Integer(
        string="Retention Years",
        compute="_compute_fsm_legal_choices",
        readonly=False,
        store=True,
    )
    fsm_worksheet_retention_norm = fields.Char(
        string="Rule setting the retention period",
        compute="_compute_fsm_legal_choices",
        readonly=False,
        store=True,
    )
    fsm_photo_notice = fields.Text(
        related="company_id.fsm_photo_notice", readonly=False
    )
    fsm_legal_decision_note = fields.Text(
        string="Decision Note",
        help="Kept with the decision in the history of legal decisions.",
    )

    def _fsm_legal_fields(self):
        """The company fields of the legal choices shown here;
        ``fieldservice_worker_day`` adds L2 and L3."""
        return list(RETENTION_FIELDS)

    @api.depends("company_id")
    def _compute_fsm_legal_choices(self):
        for settings in self:
            for name in settings._fsm_legal_fields():
                settings[name] = settings.company_id[name]

    def set_values(self):
        result = super().set_values()
        for settings in self:
            company = settings.company_id
            values = {
                name: settings[name]
                for name in settings._fsm_legal_fields()
                if settings[name] != company[name]
            }
            if values:
                company.with_context(
                    fsm_legal_decision_note=settings.fsm_legal_decision_note
                ).write(values)
        return result
