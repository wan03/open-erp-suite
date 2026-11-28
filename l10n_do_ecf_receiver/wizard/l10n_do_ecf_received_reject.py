from odoo import api, fields, models
from odoo.exceptions import ValidationError

MAX_REASON = 250


class L10nDoEcfReceivedReject(models.TransientModel):
    """R53: rejecting commercially asks for a reason of 1 to 250 characters."""

    _name = "l10n_do_ecf.received.reject"
    _description = "Reject a received e-CF commercially"

    received_id = fields.Many2one(
        "l10n_do_ecf.received", string="Received e-CF", required=True
    )
    reason = fields.Text(string="Rejection reason", required=True)

    @api.constrains("reason")
    def _check_reason(self):
        for wizard in self:
            if not 1 <= len((wizard.reason or "").strip()) <= MAX_REASON:
                raise ValidationError(
                    self.env._("The rejection reason must have 1 to 250 characters.")
                )

    def action_confirm(self):
        self.ensure_one()
        self.received_id._decide("rejected", self.reason.strip())
        return {"type": "ir.actions.act_window_close"}
