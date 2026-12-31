# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

from .res_company import RETENTION_CHOICES


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    fsm_worksheet_retention = fields.Selection(
        RETENTION_CHOICES, string="Minimum retention of worksheets"
    )
    fsm_worksheet_retention_years = fields.Integer(string="Retention Years")
    fsm_worksheet_retention_norm = fields.Char(
        string="Rule setting the retention period"
    )
    fsm_photo_notice = fields.Text(
        related="company_id.fsm_photo_notice", readonly=False
    )
    fsm_legal_decision_note = fields.Text(string="Decision Note")
