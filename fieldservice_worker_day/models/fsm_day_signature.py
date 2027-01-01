# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64

from pytz import timezone, utc

from odoo import api, fields, models

SIGNATURE_STATES = [("valid", "Valid"), ("superseded", "Superseded")]


class FsmDaySignature(models.Model):
    """R71-R74: a signature collected on site, with the summary the
    customer saw and its SHA-256."""

    _name = "fsm.day.signature"
    _inherit = ["fsm.worksheet.retention.mixin"]
    _description = "On-site Signature"
    _order = "received_at desc, id desc"
    _rec_name = "signer_name"

    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True, readonly=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    signer_name = fields.Char(string="Signed by", readonly=True)
    signer_id_number = fields.Char(
        string="Identity card or passport", readonly=True
    )
    image = fields.Binary(string="Signature", attachment=True, readonly=True)
    summary_json = fields.Text(string="Signed Summary", readonly=True)
    summary_sha256 = fields.Char(string="Summary SHA-256", readonly=True)
    summary_file = fields.Binary(
        string="Summary File", compute="_compute_summary_file"
    )
    summary_filename = fields.Char(compute="_compute_summary_file")
    captured_at = fields.Datetime(string="Signed on", readonly=True)
    captured_device_time = fields.Datetime(
        string="Signed on (phone time)", readonly=True
    )
    received_at = fields.Datetime(readonly=True)
    device_id = fields.Char(string="Device", readonly=True)
    device_seq = fields.Integer(string="Device Sequence", readonly=True)
    user_id = fields.Many2one("res.users", string="Technician", readonly=True)
    state = fields.Selection(
        SIGNATURE_STATES, required=True, default="valid", readonly=True, index=True
    )
    superseded_reason = fields.Char(readonly=True)

    @api.depends("summary_json")
    def _compute_summary_file(self):
        """R102: a download of the summary JSON."""
        for signature in self:
            text = signature.summary_json or ""
            signature.summary_file = base64.b64encode(text.encode()) if text else False
            signature.summary_filename = (
                f"{signature.order_id.name or 'orden'}-firma-{signature.id}.json"
            )

    def _fsm_day_captured_text(self):
        """R2, R72: the date and time of the signature, «DD/MM/AAAA HH:MM»,
        in the time zone of the order's company."""
        self.ensure_one()
        if not self.captured_at:
            return ""
        tz = timezone(
            self.order_id.company_id.partner_id.tz or self.env.user.tz or "UTC"
        )
        return (
            utc.localize(self.captured_at).astimezone(tz).strftime("%d/%m/%Y %H:%M")
        )
