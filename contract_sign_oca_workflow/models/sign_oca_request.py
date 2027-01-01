# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class SignOcaRequest(models.Model):
    _inherit = "sign.oca.request"

    def _sign_workflow_before_send(self):
        """R116, R129: a contract is sent while it is active, and once at a time,
        whatever the path (wizard, template, code)."""
        result = super()._sign_workflow_before_send()
        record = self.sudo().record_ref
        if record and record._name == "contract.contract":
            record._sign_workflow_check_can_send()
        return result
