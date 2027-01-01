# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class MailGatewayLegalChoice(models.Model):
    """R71: one line each time a legal choice of a WhatsApp gateway gets a
    value. Lines are written by the gateway and never changed or deleted:
    the access rules give no write, create or unlink right to anyone (R62)."""

    _name = "mail.gateway.legal.choice"
    _description = "Legal choice of a WhatsApp number"
    _order = "date desc, id desc"
    _rec_name = "value_label"

    gateway_id = fields.Many2one(
        "mail.gateway",
        string="WhatsApp number",
        required=True,
        readonly=True,
        index=True,
        # R71: lines are never deleted, so neither is a gateway that has some
        ondelete="restrict",
    )
    company_id = fields.Many2one(
        related="gateway_id.company_id", store=True, readonly=True
    )
    setting = fields.Selection(
        [
            ("update_consent_basis", "Basis for ticket notices"),
            ("privacy_notice_mode", "Privacy notice"),
            ("complaint_notice_mode", "Complaint period"),
        ],
        string="Decision",
        required=True,
        readonly=True,
    )
    value = fields.Char(readonly=True)
    value_label = fields.Char(string="Choice", readonly=True)
    source = fields.Char(readonly=True)
    user_id = fields.Many2one("res.users", string="Chosen by", readonly=True)
    date = fields.Datetime(string="Chosen on", readonly=True)
