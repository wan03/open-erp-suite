from odoo import api, fields, models
from odoo.exceptions import ValidationError

from ..const import MISMATCH_REASON_MAX


class L10nDoEcfReceivedMismatchClear(models.TransientModel):
    """R31: an accounting manager clears a DGII data mismatch with a written
    reason of 1 to 500 characters."""

    _name = "l10n_do_ecf.received.mismatch.clear"
    _description = "Clear the DGII mismatch of a received e-CF"

    received_id = fields.Many2one(
        "l10n_do_ecf.received", string="Received e-CF", required=True
    )
    mismatch_text = fields.Text(
        string="Mismatched values", compute="_compute_mismatch_text"
    )
    reason = fields.Text(required=True)

    @api.depends("received_id")
    def _compute_mismatch_text(self):
        for wizard in self:
            wizard.mismatch_text = "\n".join(
                wizard.received_id.reason_ids.filtered(
                    lambda r: r.is_open and r.code == "dgii_data_mismatch"
                ).mapped("message")
            )

    @api.constrains("reason")
    def _check_reason(self):
        for wizard in self:
            if not 1 <= len((wizard.reason or "").strip()) <= MISMATCH_REASON_MAX:
                raise ValidationError(
                    self.env._(
                        "Clearing a DGII mismatch needs a reason of 1 to %s "
                        "characters.",
                        MISMATCH_REASON_MAX,
                    )
                )

    def action_clear(self):
        self.ensure_one()
        self.received_id._clear_dgii_mismatch(self.reason)
        return {"type": "ir.actions.act_window_close"}
