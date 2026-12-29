# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class ContractChargeWizard(models.TransientModel):
    """Hold, resume (R32) and choice of the payment method (R20, R49) for
    billing users, who may not write contracts directly."""

    _name = "contract.charge.wizard"
    _description = "Automatic charges of a contract"

    contract_id = fields.Many2one(
        comodel_name="contract.contract", required=True, ondelete="cascade"
    )
    mode = fields.Selection(
        selection=[
            ("hold", "Put on hold"),
            ("resume", "Resume"),
            ("token", "Payment method"),
        ],
        required=True,
    )
    reason = fields.Char()
    payment_token_id = fields.Many2one(
        comodel_name="payment.token",
        string="Payment method",
        domain="[('id', 'in', allowed_token_ids)]",
    )
    allowed_token_ids = fields.Many2many(
        comodel_name="payment.token", compute="_compute_allowed_token_ids"
    )
    message = fields.Html(compute="_compute_message", sanitize=False)

    @api.depends("contract_id")
    def _compute_allowed_token_ids(self):
        for wizard in self:
            wizard.allowed_token_ids = (
                wizard.contract_id.sudo()._charge_usable_tokens()
                if wizard.contract_id
                else False
            )

    @api.depends("mode", "contract_id")
    def _compute_message(self):
        for wizard in self:
            if wizard.mode == "resume":
                # R32 (our design, issue #191): what the user confirms.
                wizard.message = self.env._(
                    "By confirming, you state that you checked at the payment "
                    "provider every charge of this contract whose outcome is "
                    "unknown. For any charge where money was taken, register "
                    "the payment on the invoice first, so that it is not "
                    "charged twice. The unknown charges are then cancelled, and "
                    "the invoices that are still open are charged again."
                )
            else:
                wizard.message = False

    def action_confirm(self):
        self.ensure_one()
        contract = self.contract_id
        contract._charge_check_billing_user()
        if self.mode == "hold":
            if not self.reason:
                raise UserError(self.env._("Give a reason for the hold."))
            contract._charge_put_on_hold(self.reason)
        elif self.mode == "resume":
            if contract.charge_on_hold:
                contract._charge_resume()
        else:
            token = self.payment_token_id
            if token:
                problem = contract.sudo()._charge_token_problem(token)
                if problem:
                    raise ValidationError(problem)
            contract.sudo().payment_token_id = token
            if token:
                self.env.ref(
                    "contract_payment_token.ir_cron_contract_charge"
                )._trigger()
        return {"type": "ir.actions.act_window_close"}
