# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import UserError

from .contract_contract import OPEN_TX_STATES


class AccountMove(models.Model):
    _inherit = "account.move"

    contract_charge_contract_id = fields.Many2one(
        comodel_name="contract.contract",
        compute="_compute_contract_charge",
        compute_sudo=True,
        string="Charged contract",
    )
    contract_charge_last_attempt_id = fields.Many2one(
        comodel_name="contract.charge.attempt",
        compute="_compute_contract_charge",
        compute_sudo=True,
    )
    contract_charge_queued = fields.Boolean(
        compute="_compute_contract_charge",
        compute_sudo=True,
        string="Charge queued",
    )
    contract_charge_available = fields.Boolean(
        compute="_compute_contract_charge",
        compute_sudo=True,
    )

    @api.depends(
        "state",
        "amount_residual",
        "invoice_line_ids.contract_line_id",
        "transaction_ids.state",
    )
    def _compute_contract_charge(self):
        attempt_model = self.env["contract.charge.attempt"]
        for move in self:
            contract = move.invoice_line_ids.contract_line_id.contract_id[:1]
            last = (
                attempt_model.search([("invoice_id", "=", move.id)], limit=1)
                if move.id and contract
                else attempt_model
            )
            queued = last.outcome == "queued"
            move.contract_charge_contract_id = contract
            move.contract_charge_last_attempt_id = last
            move.contract_charge_queued = queued
            # R31: the "Charge saved payment method" button.
            move.contract_charge_available = bool(
                contract
                and contract.contract_type == "sale"
                and move.move_type == "out_invoice"
                and move.state == "posted"
                and not move.currency_id.is_zero(move.amount_residual)
                and not queued
                and not contract.charge_on_hold
                and contract._charge_token_usable()
                and not move.transaction_ids.filtered(
                    lambda tx: tx.state in OPEN_TX_STATES
                )
            )

    def action_contract_charge(self):
        """R31: queue a charge of the contract's saved payment method."""
        self.ensure_one()
        contract = self.contract_charge_contract_id
        contract._charge_check_billing_user()
        if not self.contract_charge_available:
            raise UserError(
                self.env._(
                    "This invoice cannot be charged to the contract's payment "
                    "method now."
                )
            )
        contract.sudo()._charge_queue(self, "manual")
        self.invalidate_recordset(
            [
                "contract_charge_last_attempt_id",
                "contract_charge_queued",
                "contract_charge_available",
            ]
        )
        self.env.ref("contract_payment_token.ir_cron_contract_charge")._trigger()
        return True
