# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class SignOcaWorkflowLegalDecision(models.Model):
    """R107: who chose each legal setting, when, and with which sources."""

    _name = "sign.oca.workflow.legal.decision"
    _description = "Legal choice of the signing workflow"
    _order = "at desc, id desc"

    company_id = fields.Many2one(
        "res.company", required=True, readonly=True, ondelete="cascade", index=True
    )
    setting = fields.Selection(
        [
            ("agreement_basis", "Agreement of the parties to sign electronically"),
            ("technical_data", "Technical data of the signer that are kept"),
            (
                "certificate_party_data",
                "Data of the other signers in the certificate signers receive",
            ),
            ("retention", "Minimum retention period"),
            ("statement", "Certificate statement"),
        ],
        required=True,
        readonly=True,
    )
    old_value = fields.Char(readonly=True)
    new_value = fields.Char(readonly=True)
    source_text = fields.Text(string="Sources shown", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Chosen by",
        required=True,
        readonly=True,
        ondelete="restrict",
        default=lambda self: self.env.user,
    )
    at = fields.Datetime(
        string="Chosen on", required=True, readonly=True, default=fields.Datetime.now
    )
    note = fields.Text(readonly=True)
