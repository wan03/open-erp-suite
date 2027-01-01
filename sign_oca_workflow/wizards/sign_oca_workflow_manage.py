# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Wizards of a sent request: change the expiry date (R27), replace a signer
(R62-R64) and cancel (R68-R69)."""

from odoo import api, fields, models
from odoo.exceptions import UserError


class SignOcaWorkflowExpiry(models.TransientModel):
    _name = "sign.oca.workflow.expiry"
    _description = "Change the expiry date of a signature request"

    request_id = fields.Many2one("sign.oca.request", required=True, ondelete="cascade")
    current_expiry_date = fields.Date(related="request_id.expiry_date")
    expiry_date = fields.Date(string="New expiry date")
    reason = fields.Text(required=True)

    def action_apply(self):
        self.ensure_one()
        self.request_id._sign_workflow_change_expiry(self.expiry_date, self.reason)
        return {"type": "ir.actions.act_window_close"}


class SignOcaWorkflowReplace(models.TransientModel):
    _name = "sign.oca.workflow.replace"
    _description = "Replace a signer"

    signer_id = fields.Many2one(
        "sign.oca.request.signer", required=True, ondelete="cascade"
    )
    request_id = fields.Many2one(related="signer_id.request_id")
    role_id = fields.Many2one(related="signer_id.role_id")
    partner_id = fields.Many2one("res.partner", string="New contact", required=True)
    otp_channel = fields.Selection(
        selection=lambda self: self.env[
            "sign.oca.request.signer"
        ]._sign_workflow_channels(),
        string="Verification code",
    )
    reason = fields.Text(required=True)

    @api.model_create_multi
    def create(self, vals_list):
        Signer = self.env["sign.oca.request.signer"]
        for vals in vals_list:
            if not vals.get("otp_channel") and vals.get("signer_id"):
                vals["otp_channel"] = Signer.browse(vals["signer_id"]).otp_channel
        return super().create(vals_list)

    @api.onchange("signer_id")
    def _onchange_signer_id(self):
        if self.signer_id and not self.otp_channel:
            self.otp_channel = self.signer_id.otp_channel

    def action_apply(self):
        self.ensure_one()
        self.signer_id._sign_workflow_replace(
            self.partner_id, self.reason, self.otp_channel
        )
        return {"type": "ir.actions.act_window_close"}


class SignOcaWorkflowCancel(models.TransientModel):
    _name = "sign.oca.workflow.cancel"
    _description = "Cancel a signature request"

    request_id = fields.Many2one("sign.oca.request", required=True, ondelete="cascade")
    reason = fields.Text(required=True)
    include_reason = fields.Boolean(string="Include the reason in the notice")

    def action_apply(self):
        self.ensure_one()
        if not (self.reason or "").strip():
            raise UserError(self.env._("Enter the reason for the cancellation."))
        self.request_id.cancel(reason=self.reason, include_reason=self.include_reason)
        return {"type": "ir.actions.act_window_close"}
