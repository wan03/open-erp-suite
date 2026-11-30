from odoo import api, fields, models
from odoo.exceptions import UserError

from ..const import REASON_CODES


class L10nDoEcfReceivedReason(models.Model):
    """R60: why the bill of a received e-CF needs a person."""

    _name = "l10n_do_ecf.received.reason"
    _description = "Review reason of a received e-CF"
    _order = "received_id, line_number, id"

    received_id = fields.Many2one(
        "l10n_do_ecf.received",
        string="Received e-CF",
        required=True,
        index=True,
        ondelete="restrict",
        readonly=True,
    )
    company_id = fields.Many2one(related="received_id.company_id", store=True)
    bill_id = fields.Many2one(
        "account.move", index=True, ondelete="set null", readonly=True
    )
    code = fields.Selection(REASON_CODES, required=True, readonly=True)
    line_number = fields.Integer(readonly=True)
    message = fields.Text(readonly=True)
    # Technical: what the re-check of R48 looks for ("itbis", "additional:001").
    check_key = fields.Char(readonly=True)
    is_open = fields.Boolean(string="Open", default=True, readonly=True, index=True)
    closed_by_id = fields.Many2one("res.users", string="Closed by", readonly=True)
    closed_at = fields.Datetime(string="Closed at", readonly=True)
    # R31, R60: why an accounting manager cleared a DGII data mismatch.
    clear_reason = fields.Text(string="Reason for clearing", readonly=True)

    @api.depends("code", "line_number", "message")
    def _compute_display_name(self):
        labels = dict(self._fields["code"]._description_selection(self.env))
        for reason in self:
            reason.display_name = reason.message or labels.get(reason.code, "")

    def _close(self):
        """Close the open reasons, recording who and when (R48, R60)."""
        self.filtered("is_open").sudo().write(
            {
                "is_open": False,
                "closed_by_id": self.env.user.id,
                "closed_at": fields.Datetime.now(),
            }
        )

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        """R57: review history is kept with the received e-CF."""
        raise UserError(self.env._("Review reasons of received e-CF are kept."))
