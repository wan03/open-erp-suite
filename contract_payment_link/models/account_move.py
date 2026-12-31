# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = "account.move"

    contract_link_attempt_id = fields.Many2one(
        comodel_name="contract.charge.attempt",
        compute="_compute_contract_link",
        compute_sudo=True,
        string="Payment link attempt",
    )
    contract_link_url = fields.Char(
        compute="_compute_contract_link",
        compute_sudo=True,
        string="Contract payment link",
    )
    contract_link_queued = fields.Boolean(
        compute="_compute_contract_link",
        compute_sudo=True,
        string="Payment link queued",
    )

    @api.depends("contract_charge_last_attempt_id")
    def _compute_contract_link(self):
        """The newest link attempt of the invoice and its link (R122, R125)."""
        attempt_model = self.env["contract.charge.attempt"]
        for move in self:
            attempt = (
                attempt_model.search(
                    [("invoice_id", "=", move.id), ("charge_mode", "=", "link")],
                    limit=1,
                )
                if move.id
                else attempt_model
            )
            move.contract_link_attempt_id = attempt
            move.contract_link_url = attempt.payment_link
            move.contract_link_queued = (
                attempt.outcome == "queued"
                and attempt == move.contract_charge_last_attempt_id
            )

    @api.depends(
        "state",
        "amount_residual",
        "invoice_line_ids.contract_line_id",
        "transaction_ids.state",
    )
    def _compute_contract_charge(self):
        """A queued link is not a queued charge of the saved method."""
        res = super()._compute_contract_charge()
        for move in self:
            last = move.contract_charge_last_attempt_id
            if last.charge_mode == "link" and last.outcome == "queued":
                move.contract_charge_queued = False
        return res
