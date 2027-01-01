# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models

from .res_company import LOCATION_MODES, SIGNER_ID_MODES

DAY_LEGAL_FIELDS = ("fsm_day_location_mode", "fsm_day_signer_id_mode")


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R104, R106: legal choices L2 and L3, written to the company with L1 so
    # that each change is kept as a decision (R34).
    fsm_day_location_mode = fields.Selection(
        LOCATION_MODES,
        string="Technician location",
        compute="_compute_fsm_legal_choices",
        readonly=False,
        store=True,
    )
    fsm_day_signer_id_mode = fields.Selection(
        SIGNER_ID_MODES,
        string="Data of the on-site signer",
        compute="_compute_fsm_legal_choices",
        readonly=False,
        store=True,
    )
    fsm_day_directions_app = fields.Selection(
        related="company_id.fsm_day_directions_app", readonly=False
    )
    fsm_day_signature_statement = fields.Text(
        related="company_id.fsm_day_signature_statement", readonly=False
    )

    def _fsm_legal_fields(self):
        return super()._fsm_legal_fields() + list(DAY_LEGAL_FIELDS)
