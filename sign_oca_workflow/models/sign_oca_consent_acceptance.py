# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError

from .internal import is_internal


class SignOcaConsentAcceptance(models.Model):
    """R34: what a signer accepted, exactly as it was shown to them."""

    _name = "sign.oca.consent.acceptance"
    _description = "Consent accepted by a signer"
    _order = "accepted_on, id"

    signer_id = fields.Many2one(
        "sign.oca.request.signer", required=True, ondelete="cascade", index=True
    )
    request_id = fields.Many2one(
        "sign.oca.request", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="request_id.company_id", store=True)
    text_id = fields.Many2one(
        "sign.oca.consent.text", string="Consent text", required=True
    )
    version = fields.Integer(related="text_id.version")
    lang = fields.Char(string="Language", required=True)
    rendered_html = fields.Text(string="Text shown", required=True)
    rendered_sha256 = fields.Char(string="SHA-256 of the text shown", required=True)
    checkbox_label = fields.Char(required=True)
    accepted_on = fields.Datetime(required=True)
    ip = fields.Char(string="IP address")
    user_agent = fields.Char()
    doc_sha256 = fields.Char(string="SHA-256 of the document shown")

    _sign_workflow_one_per_signer = models.Constraint(
        "UNIQUE(signer_id)", "A signer accepts the consent once."
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not is_internal(self):
            raise AccessError(self.env._("Only the signer's page records a consent."))
        return super().create(vals_list)

    def write(self, vals):
        if self:
            raise AccessError(self.env._("A recorded consent cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_recorded(self):
        if not is_internal(self):
            raise AccessError(self.env._("A recorded consent cannot be deleted."))
