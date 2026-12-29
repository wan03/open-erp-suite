# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

BILLING_GROUP = "account.group_account_invoice"
# Transaction states that mean a payment of the invoice is under way (R25 step 4).
OPEN_TX_STATES = ("draft", "pending", "authorized", "done")


class ContractContract(models.Model):
    _inherit = "contract.contract"

    payment_token_id = fields.Many2one(
        comodel_name="payment.token",
        string="Payment method",
        copy=False,
        tracking=True,
        ondelete="restrict",
        domain="[('partner_id', 'child_of', commercial_partner_id),"
        " ('company_id', '=', company_id),"
        " ('provider_id.allow_tokenization', '=', True),"
        " ('provider_id.capture_manually', '=', False),"
        " ('provider_id.state', 'in', ('enabled', 'test'))]",
        help="The saved card or account that automatic charges of this "
        "contract's invoices use.",
    )
    payment_token_unusable = fields.Boolean(
        compute="_compute_payment_token_unusable",
        help="The payment method was removed, or its provider can no longer charge it.",
    )
    charge_on_hold = fields.Boolean(
        string="Automatic charges on hold", readonly=True, copy=False
    )
    charge_hold_reason = fields.Char(readonly=True, copy=False)
    charge_hold_date = fields.Datetime(readonly=True, copy=False)
    charge_failing = fields.Boolean(
        compute="_compute_charge_failing",
        store=True,
        help="An invoice whose automatic charges have run out is still unpaid.",
    )
    charge_attempt_ids = fields.One2many(
        comodel_name="contract.charge.attempt",
        inverse_name="contract_id",
        string="Charge attempts",
    )
    charge_attempt_count = fields.Integer(compute="_compute_charge_attempt_count")

    # === Compute methods ===

    @api.depends(
        "payment_token_id",
        "payment_token_id.active",
        "payment_token_id.provider_id.state",
        "partner_id",
        "company_id",
    )
    def _compute_payment_token_unusable(self):
        for contract in self:
            token = contract.payment_token_id
            contract.payment_token_unusable = bool(
                token and contract._charge_token_problem(token)
            )

    @api.depends(
        "charge_attempt_ids.outcome",
        "charge_attempt_ids.is_last",
        "charge_attempt_ids.invoice_id.amount_residual",
        "charge_attempt_ids.invoice_id.state",
    )
    def _compute_charge_failing(self):
        for contract in self:
            contract.charge_failing = bool(
                contract.charge_attempt_ids._charge_failing_attempts()
            )

    def _compute_charge_attempt_count(self):
        counts = dict(
            self.env["contract.charge.attempt"]
            .sudo()
            ._read_group(
                [("contract_id", "in", self.ids)], ["contract_id"], ["__count"]
            )
        )
        for contract in self:
            contract.charge_attempt_count = counts.get(contract, 0)

    # === Payment method (R20) ===

    def _charge_token_problem(self, token):
        """Return why ``token`` cannot be charged for this contract (R20), or
        an empty string when it can."""
        self.ensure_one()
        token = token.sudo().with_context(active_test=False)
        provider = token.provider_id
        if not token.active:
            return self.env._(
                "The payment method %(token)s is archived.",
                token=token.display_name,
            )
        if (
            token.partner_id.commercial_partner_id
            != self.partner_id.commercial_partner_id
        ):
            return self.env._(
                "The payment method %(token)s belongs to another customer than "
                "the contract's.",
                token=token.display_name,
            )
        if token.company_id != self.company_id:
            return self.env._(
                "The payment method %(token)s belongs to another company than "
                "the contract's.",
                token=token.display_name,
            )
        if provider.state not in ("enabled", "test") or not provider.allow_tokenization:
            return self.env._(
                "The provider %(provider)s of the payment method %(token)s is "
                "disabled or does not allow saved payment methods.",
                provider=provider.name,
                token=token.display_name,
            )
        if provider.capture_manually:
            return self.env._(
                "The provider %(provider)s of the payment method %(token)s "
                "captures payments manually.",
                provider=provider.name,
                token=token.display_name,
            )
        return ""

    def _charge_token_usable(self):
        self.ensure_one()
        token = self.payment_token_id
        return bool(token) and not self._charge_token_problem(token)

    def _charge_usable_tokens(self):
        """The customer's tokens that this contract may use (R20, R37)."""
        self.ensure_one()
        tokens = (
            self.env["payment.token"]
            .sudo()
            .search(
                [
                    ("partner_id", "child_of", self.commercial_partner_id.id),
                    ("company_id", "=", self.company_id.id),
                ]
            )
        )
        return tokens.filtered(lambda token: not self._charge_token_problem(token))

    def _check_payment_token_ids(self):
        for contract in self.filtered("payment_token_id"):
            problem = contract._charge_token_problem(contract.payment_token_id)
            if problem:
                raise ValidationError(problem)

    @api.model_create_multi
    def create(self, vals_list):
        contracts = super().create(vals_list)
        contracts._check_payment_token_ids()
        return contracts

    def write(self, vals):
        res = super().write(vals)
        if "payment_token_id" in vals:
            self._check_payment_token_ids()
        elif {"partner_id", "company_id"} & set(vals):
            for contract in self.filtered("payment_token_id"):
                token = contract.payment_token_id.sudo()
                if (
                    token.partner_id.commercial_partner_id
                    != contract.partner_id.commercial_partner_id
                    or token.company_id != contract.company_id
                ):
                    raise ValidationError(
                        contract._charge_token_problem(contract.payment_token_id)
                    )
        return res

    # === Access helpers (R49) ===

    def _charge_check_billing_user(self):
        if not self.env.su and not self.env.user.has_group(BILLING_GROUP):
            raise AccessError(
                self.env._("Only billing users can manage automatic charges.")
            )

    # === Scheduled invoicing (R24, R25) ===

    @api.model
    def cron_recurring_create_invoice(self, date_ref=None):
        res = super(
            ContractContract, self.with_context(contract_charge_scheduled=True)
        ).cron_recurring_create_invoice(date_ref)
        # R25: the charge job runs when the invoicing job has finished.
        self.env.ref("contract_payment_token.ir_cron_contract_charge")._trigger()
        return res

    def _recurring_create_invoice(self, date_ref=False):
        moves = super()._recurring_create_invoice(date_ref)
        if self.env.context.get("contract_charge_scheduled"):
            self._charge_queue_scheduled(moves)
        return moves

    def _charge_queue_scheduled(self, moves):
        """R24: one attempt for each invoice of the scheduled invoicing."""
        for move in moves.filtered(lambda m: m.move_type == "out_invoice"):
            contract = move.sudo().invoice_line_ids.contract_line_id.contract_id[:1]
            if (
                contract in self
                and contract.contract_type == "sale"
                and contract.charge_automatically
            ):
                contract._charge_queue(move, "scheduled")

    def _charge_queue(self, invoice, origin):
        self.ensure_one()
        attempt_model = self.env["contract.charge.attempt"].sudo()
        number = attempt_model.search_count([("invoice_id", "=", invoice.id)]) + 1
        return attempt_model.create(
            {
                "contract_id": self.id,
                "invoice_id": invoice.id,
                "company_id": self.company_id.id,
                "attempt_number": number,
                "origin": origin,
            }
        )

    def _charge_open_invoices(self):
        """Posted invoices of the contract with an amount due, no payment under
        way and no attempt waiting (R32, R34)."""
        self.ensure_one()
        invoices = (
            self.sudo()
            ._get_related_invoices()
            .filtered(
                lambda inv: inv.move_type == "out_invoice"
                and inv.state == "posted"
                and not inv.currency_id.is_zero(inv.amount_residual)
                and not inv.transaction_ids.filtered(
                    lambda tx: tx.state in OPEN_TX_STATES
                )
            )
        )
        queued = (
            self.env["contract.charge.attempt"]
            .sudo()
            .search([("invoice_id", "in", invoices.ids), ("outcome", "=", "queued")])
            .invoice_id
        )
        return (invoices - queued).sorted(lambda inv: (inv.invoice_date, inv.id))

    def _charge_open_amount(self):
        self.ensure_one()
        invoices = (
            self.sudo()
            ._get_related_invoices()
            .filtered(
                lambda inv: inv.move_type == "out_invoice" and inv.state == "posted"
            )
        )
        return sum(invoices.mapped("amount_residual"))

    # === Hold and resume (R32) ===

    def _charge_put_on_hold(self, reason):
        for contract in self.sudo():
            contract.write(
                {
                    "charge_on_hold": True,
                    "charge_hold_reason": reason,
                    "charge_hold_date": fields.Datetime.now(),
                }
            )
            contract.message_post(
                body=self.env._(
                    "Automatic charges put on hold by %(user)s. Reason: %(reason)s",
                    user=self.env.user.name,
                    reason=reason,
                )
            )

    def _charge_cancel_unknown_drafts(self):
        """R32 (our design, issue #191): the user confirmed that they checked
        the unknown attempts at the provider and registered any payment taken.
        Their transactions still in draft are cancelled, so that the invoices
        no longer count as having a payment in progress (R25 step 4, R31) and
        can be charged again. The attempts stay unknown."""
        self.ensure_one()
        txs = (
            self.env["contract.charge.attempt"]
            .sudo()
            .search(
                [
                    ("contract_id", "=", self.id),
                    ("outcome", "=", "unknown"),
                    ("transaction_id.state", "=", "draft"),
                ]
            )
            .transaction_id
        )
        if txs:
            txs._set_canceled(
                state_message=self.env._(
                    "Cancelled when %(user)s resumed the automatic charges of "
                    "contract %(contract)s, after checking the charge at the "
                    "provider.",
                    user=self.env.user.name,
                    contract=self.display_name,
                )
            )
        return txs

    def _charge_resume(self):
        attempt_model = self.env["contract.charge.attempt"].sudo()
        for contract in self.sudo():
            contract.write(
                {
                    "charge_on_hold": False,
                    "charge_hold_reason": False,
                    "charge_hold_date": False,
                }
            )
            cancelled = contract._charge_cancel_unknown_drafts()
            # Retries planned before the hold would double the attempts below.
            attempt_model.search(
                [
                    ("contract_id", "=", contract.id),
                    ("outcome", "=", "declined"),
                    ("next_retry_date", "!=", False),
                    ("retry_queued", "=", False),
                ]
            ).write({"retry_queued": True})
            invoices = contract._charge_open_invoices()
            for invoice in invoices:
                contract._charge_queue(invoice, "resume")
            body = self.env._(
                "Automatic charges resumed by %(user)s. Charges queued: %(count)s.",
                user=self.env.user.name,
                count=len(invoices),
            )
            if cancelled:
                body = " ".join(
                    (
                        body,
                        self.env._(
                            "Transactions of charges with an unknown outcome "
                            "cancelled: %(references)s.",
                            references=", ".join(cancelled.mapped("reference")),
                        ),
                    )
                )
            contract.message_post(body=body)
        self.env.ref("contract_payment_token.ir_cron_contract_charge")._trigger()

    def _charge_wizard_action(self, mode, name):
        self.ensure_one()
        self._charge_check_billing_user()
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "contract.charge.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_contract_id": self.id, "default_mode": mode},
        }

    def action_charge_hold(self):
        return self._charge_wizard_action(
            "hold", self.env._("Put automatic charges on hold")
        )

    def action_charge_resume(self):
        return self._charge_wizard_action(
            "resume", self.env._("Resume automatic charges")
        )

    def action_charge_set_token(self):
        return self._charge_wizard_action(
            "token", self.env._("Change the payment method")
        )

    def action_view_charge_attempts(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "contract_payment_token.contract_charge_attempt_action"
        )
        action["domain"] = [("contract_id", "=", self.id)]
        action["context"] = {"create": False}
        return action

    # === Portal (R37) ===

    def _portal_set_payment_token(self, token):
        """Set the token the customer chose on the portal page. The caller has
        checked the customer's access to the contract."""
        self.ensure_one()
        contract = self.sudo()
        problem = contract._charge_token_problem(token)
        if problem:
            raise ValidationError(problem)
        contract.payment_token_id = token
        contract.message_post(
            body=Markup(self.env._("The customer changed the payment method to %s."))
            % token.sudo().display_name
        )
        # R34: the next charge job queues what waited for a payment method.
        self.env.ref("contract_payment_token.ir_cron_contract_charge")._trigger()

    def _charge_portal_status(self):
        """Customer wording of the charge state, for the portal page (R37)."""
        self.ensure_one()
        if self.charge_on_hold:
            return self.env._(
                "Automatic charges are paused. We will contact you before "
                "charging your payment method again."
            )
        if self.charge_failing:
            return self.env._(
                "We could not charge your payment method. Please pay the open "
                "amount or choose another payment method."
            )
        return ""
