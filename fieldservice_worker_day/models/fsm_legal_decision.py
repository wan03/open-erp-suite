# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


def _keep_decisions(records):
    """R34: decisions are never deleted, not even when this module is
    uninstalled; their setting keeps its technical value."""
    return None


class FsmLegalDecision(models.Model):
    _inherit = "fsm.legal.decision"

    setting = fields.Selection(
        selection_add=[
            ("fsm_day_location_mode", "Technician location"),
            ("fsm_day_signer_id_mode", "Data of the on-site signer"),
        ],
        ondelete={
            "fsm_day_location_mode": _keep_decisions,
            "fsm_day_signer_id_mode": _keep_decisions,
        },
    )
