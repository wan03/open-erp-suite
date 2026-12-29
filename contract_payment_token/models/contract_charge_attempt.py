# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging
from datetime import timedelta

from markupsafe import Markup

from odoo import SUPERUSER_ID, Command, api, fields, models, modules
from odoo.tools import format_amount

from .contract_contract import OPEN_TX_STATES

_logger = logging.getLogger(__name__)

PENDING_REMINDER_DAYS = 5  # R33


class ContractChargeAttempt(models.Model):
    """One try to collect one invoice of a contract with its saved payment
    method (R23). Only the module's own logic writes these records (R49)."""

    _name = "contract.charge.attempt"
    _description = "Contract charge attempt"
    _order = "id desc"
    _check_company_auto = True

    contract_id = fields.Many2one(
        comodel_name="contract.contract",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    invoice_id = fields.Many2one(
        comodel_name="account.move",
        ondelete="set null",
        index=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company", required=True, index=True, readonly=True
    )
    partner_id = fields.Many2one(
        related="contract_id.partner_id", string="Customer", store=True
    )
    attempt_number = fields.Integer(readonly=True, default=1)
    origin = fields.Selection(
        selection=[
            ("scheduled", "Scheduled invoicing"),
            ("retry", "Retry"),
            ("manual", "Manual request"),
            ("resume", "Resumed after hold"),
            ("new_token", "New payment method"),
        ],
        required=True,
        readonly=True,
    )
    date_queued = fields.Datetime(
        string="Queued on", default=fields.Datetime.now, readonly=True
    )
    date_sent = fields.Datetime(string="Request sent on", readonly=True)
    date_outcome = fields.Datetime(string="Outcome on", readonly=True)
    transaction_id = fields.Many2one(
        comodel_name="payment.transaction", readonly=True, index="btree_not_null"
    )
    token_id = fields.Many2one(
        comodel_name="payment.token", string="Payment method", readonly=True
    )
    currency_id = fields.Many2one(comodel_name="res.currency", readonly=True)
    amount = fields.Monetary(readonly=True)
    outcome = fields.Selection(
        selection=[
            ("queued", "Queued"),
            ("paid", "Paid"),
            ("pending", "Pending"),
            ("declined", "Declined"),
            ("not_attempted", "Not attempted"),
            ("unknown", "Unknown"),
            ("cancelled", "Cancelled"),
        ],
        default="queued",
        required=True,
        readonly=True,
    )
    reason = fields.Char(readonly=True)
    reason_code = fields.Selection(
        selection=[
            ("invoice_cancelled", "Invoice cancelled"),
            ("nothing_due", "Nothing to charge"),
            ("in_progress", "Payment in progress"),
            ("on_hold", "On hold"),
            ("no_token", "No usable payment method"),
            ("provider", "Provider set-up"),
            ("posting", "Posting error"),
            ("declined", "Declined"),
            ("unknown", "Unknown outcome"),
            ("error", "Error"),
        ],
        readonly=True,
    )
    next_retry_date = fields.Datetime(string="Next retry", readonly=True)
    retry_queued = fields.Boolean(readonly=True)
    is_last = fields.Boolean(string="Last automatic attempt", readonly=True)
    pending_reminded = fields.Boolean(readonly=True)
    no_token_notified = fields.Boolean(readonly=True)

    _contract_invoice_idx = models.Index("(contract_id, invoice_id)")
    _outcome_retry_idx = models.Index("(outcome, next_retry_date)")

    @api.depends("contract_id", "invoice_id", "attempt_number")
    def _compute_display_name(self):
        for attempt in self:
            attempt.display_name = self.env._(
                "%(invoice)s, attempt %(number)s",
                invoice=attempt.invoice_id.name or attempt.contract_id.name or "",
                number=attempt.attempt_number,
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _charge_failing_attempts(self):
        """Last automatic attempts that were declined on a still-unpaid invoice
        (R29)."""
        return self.filtered(
            lambda a: a.is_last
            and a.outcome == "declined"
            and a.invoice_id.state == "posted"
            and not a.invoice_id.currency_id.is_zero(a.invoice_id.amount_residual)
        )

    @api.model
    def _charge_commit(self):
        """R26: commit what was recorded, except in tests, where each attempt
        runs in its own savepoint instead."""
        if not modules.module.current_test:
            self.env.cr.commit()  # pylint: disable=invalid-commit

    def _charge_activity(self, summary, note):
        self.ensure_one()
        contract = self.contract_id.sudo()
        contract.activity_schedule(
            "mail.mail_activity_data_todo",
            summary=summary,
            note=note,
            user_id=(contract.user_id or self.env.user).id,
        )

    def _charge_send_template(self, xmlid):
        """Send one of the R38 emails to the contract's invoicing contact and log
        it on the contract."""
        self.ensure_one()
        template = self.env.ref(f"contract_payment_token.{xmlid}").sudo()
        invoice = self.invoice_id
        contract = self.contract_id.sudo()
        partner = contract.invoice_partner_id or contract.partner_id
        subject = template._render_field("subject", invoice.ids, compute_lang=True)[
            invoice.id
        ]
        body = template._render_field("body_html", invoice.ids, compute_lang=True)[
            invoice.id
        ]
        contract.message_post(
            body=Markup(body),
            subject=subject,
            partner_ids=partner.ids,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            email_layout_xmlid="mail.mail_notification_light",
        )

    def _charge_set_outcome(self, outcome, reason="", code=False, **values):
        """Record an outcome and post the R36 message on the contract."""
        self.ensure_one()
        self.write(
            {
                "outcome": outcome,
                "reason": reason,
                "reason_code": code,
                "date_outcome": fields.Datetime.now(),
                **values,
            }
        )
        invoice = self.invoice_id
        label = dict(self._fields["outcome"]._description_selection(self.env))[outcome]
        amount = (
            format_amount(self.env, invoice.amount_total, invoice.currency_id)
            if invoice
            else ""
        )
        if self.amount and self.currency_id:
            amount = format_amount(self.env, self.amount, self.currency_id)
        body = self.env._(
            "Automatic charge of invoice %(invoice)s (%(amount)s), attempt "
            "%(number)s: %(outcome)s.",
            invoice=invoice.name or self.env._("(deleted)"),
            amount=amount,
            number=self.attempt_number,
            outcome=label,
        )
        if reason:
            body = f"{body} {reason}"
        self.contract_id.sudo().message_post(body=body)

    # ------------------------------------------------------------------
    # The charge job (R25-R30, R34)
    # ------------------------------------------------------------------

    @api.model
    def _cron_charge(self):
        attempt_model = self.sudo()
        groups = attempt_model._read_group(
            [("outcome", "in", ("queued", "declined", "not_attempted"))],
            ["company_id"],
        )
        for (company,) in groups:
            attempts = attempt_model.with_company(company).with_context(
                allowed_company_ids=company.ids
            )
            attempts._charge_queue_retries(company)
            attempts._charge_queue_new_tokens(company)
            attempt_model._charge_commit()
            queued = attempts.search(
                [("company_id", "=", company.id), ("outcome", "=", "queued")]
            ).sorted(lambda a: (a.invoice_id.invoice_date or fields.Date.today(), a.id))
            for attempt in queued:
                attempt._charge_process()

    @api.model
    def _charge_queue_retries(self, company):
        """R30: queue the next attempt of declined charges whose time has come.
        Contracts on hold run no retries (R32)."""
        due = self.search(
            [
                ("company_id", "=", company.id),
                ("outcome", "=", "declined"),
                ("next_retry_date", "<=", fields.Datetime.now()),
                ("retry_queued", "=", False),
                ("contract_id.charge_on_hold", "=", False),
            ],
            order="id",
        )
        for attempt in due:
            attempt.retry_queued = True
            if attempt.invoice_id:
                attempt.contract_id._charge_queue(attempt.invoice_id, "retry")

    @api.model
    def _charge_queue_new_tokens(self, company):
        """R34: once a usable payment method is set, charge the invoices whose
        latest attempt found none."""
        waiting = self.search(
            [
                ("company_id", "=", company.id),
                ("outcome", "=", "not_attempted"),
                ("reason_code", "=", "no_token"),
                ("contract_id.charge_on_hold", "=", False),
                ("contract_id.payment_token_id", "!=", False),
            ]
        )
        for contract in waiting.contract_id:
            if not contract._charge_token_usable():
                continue
            open_invoices = contract._charge_open_invoices()
            for invoice in open_invoices:
                latest = self.search([("invoice_id", "=", invoice.id)], limit=1)
                if latest.outcome == "not_attempted" and latest.reason_code == (
                    "no_token"
                ):
                    contract._charge_queue(invoice, "new_token")

    def _charge_process(self):
        """Handle one queued attempt (R25), isolated from the others (R26)."""
        self.ensure_one()
        cr = self.env.cr
        try:
            with cr.savepoint():
                tx = self._charge_prepare()
        except Exception as error:
            _logger.exception("Charge attempt %s could not be prepared", self.id)
            with cr.savepoint():
                self._charge_set_outcome("not_attempted", str(error), "error")
            self._charge_commit()
            return
        # The posting and the transaction record are committed before the
        # provider request is sent (R26).
        self._charge_commit()
        if not tx:
            return
        try:
            with cr.savepoint():
                tx._charge_with_token()
                self._charge_handle_state(tx)
        except Exception as error:
            _logger.exception("Charge attempt %s ended in an error", self.id)
            with cr.savepoint():
                self._charge_set_unknown(error)
        self._charge_commit()

    def _charge_prepare(self):
        """R25 steps 1-8 up to the transaction record. Return the transaction to
        send, or nothing when the attempt ended here."""
        self.ensure_one()
        invoice = self.invoice_id
        contract = self.contract_id
        # Step 1
        if not invoice or invoice.state == "cancel":
            self._charge_set_outcome(
                "cancelled", self.env._("invoice cancelled"), "invoice_cancelled"
            )
            return None
        # Step 2
        if invoice.state == "draft":
            try:
                with self.env.cr.savepoint():
                    invoice.action_post()
            except Exception as error:
                message = getattr(error, "args", [str(error)])[0] or str(error)
                self._charge_set_outcome("not_attempted", str(message), "posting")
                self._charge_activity(
                    self.env._("Invoice could not be posted for its automatic charge"),
                    self.env._(
                        "Invoice %(invoice)s of contract %(contract)s: %(error)s",
                        invoice=invoice.display_name,
                        contract=contract.display_name,
                        error=message,
                    ),
                )
                return None
        # Step 3
        if invoice.currency_id.is_zero(invoice.amount_residual):
            self._charge_set_outcome(
                "cancelled", self.env._("nothing to charge"), "nothing_due"
            )
            return None
        # Step 4 (R27)
        if invoice.transaction_ids.filtered(lambda tx: tx.state in OPEN_TX_STATES):
            self._charge_set_outcome(
                "cancelled",
                self.env._("a payment is already in progress"),
                "in_progress",
            )
            return None
        # Step 5
        if contract.charge_on_hold:
            self._charge_set_outcome(
                "not_attempted", self.env._("automatic charges on hold"), "on_hold"
            )
            return None
        # Step 6 (R34)
        if not contract._charge_token_usable():
            notified = self.search_count(
                [("invoice_id", "=", invoice.id), ("no_token_notified", "=", True)]
            )
            self._charge_set_outcome(
                "not_attempted",
                self.env._("no usable payment method"),
                "no_token",
                no_token_notified=True,
            )
            if not notified:
                self._charge_send_template("mail_template_charge_add_method")
            return None
        token = contract.payment_token_id
        provider = token.provider_id
        # Step 7
        problem = ""
        if (
            provider.available_currency_ids
            and invoice.currency_id not in provider.available_currency_ids
        ):
            problem = self.env._(
                "The provider %(provider)s does not accept the currency %(currency)s.",
                provider=provider.name,
                currency=invoice.currency_id.name,
            )
        elif not provider.journal_id:
            problem = self.env._(
                "The provider %(provider)s has no payment journal.",
                provider=provider.name,
            )
        if problem:
            self._charge_set_outcome("not_attempted", problem, "provider")
            self._charge_activity(self.env._("Automatic charge not possible"), problem)
            return None
        # Step 8
        tx = (
            self.env["payment.transaction"]
            .sudo()
            .create(
                {
                    "provider_id": provider.id,
                    "payment_method_id": token.payment_method_id.id,
                    "token_id": token.id,
                    "operation": "offline",
                    "amount": invoice.amount_residual,
                    "currency_id": invoice.currency_id.id,
                    "partner_id": token.partner_id.id,
                    "invoice_ids": [Command.set(invoice.ids)],
                }
            )
        )
        self.write(
            {
                "transaction_id": tx.id,
                "token_id": token.id,
                "amount": tx.amount,
                "currency_id": tx.currency_id.id,
                "date_sent": fields.Datetime.now(),
            }
        )
        return tx

    def _charge_handle_state(self, tx):
        """R28: the transaction's state after the request decides the outcome."""
        self.ensure_one()
        if tx.state == "done":
            if not tx.is_post_processed:
                tx._post_process()
            self._charge_mark_paid()
        elif tx.state in ("pending", "authorized"):
            self._charge_set_outcome("pending")
        elif tx.state in ("error", "cancel"):
            self._charge_mark_declined(tx.state_message or "")
        else:
            self._charge_set_unknown(
                self.env._("the provider gave no answer to the request")
            )

    def _charge_mark_paid(self):
        self.ensure_one()
        self._charge_set_outcome("paid")
        invoice = self.invoice_id
        if self.company_id.contract_charge_send_invoice and invoice:
            try:
                with self.env.cr.savepoint():
                    self.env["account.move.send"]._generate_and_send_invoices(
                        invoice, allow_raising=False
                    )
            except Exception as error:
                _logger.exception("Paid invoice %s could not be sent", invoice.id)
                self.contract_id.sudo().message_post(
                    body=self.env._(
                        "The paid invoice %(invoice)s could not be sent: %(error)s",
                        invoice=invoice.name,
                        error=error,
                    )
                )

    def _charge_mark_declined(self, message):
        """R29: plan a retry, or make this the last automatic attempt."""
        self.ensure_one()
        company = self.company_id
        declined = (
            self.search_count(
                [
                    ("invoice_id", "=", self.invoice_id.id),
                    ("outcome", "=", "declined"),
                    ("id", "!=", self.id),
                ]
            )
            + 1
        )
        if declined <= company.contract_charge_retries:
            next_retry = fields.Datetime.now() + timedelta(
                days=company.contract_charge_retry_days
            )
            self._charge_set_outcome(
                "declined", message, "declined", next_retry_date=next_retry
            )
            self._charge_send_template("mail_template_charge_retry")
            return
        self._charge_set_outcome(
            "declined", message, "declined", is_last=True, next_retry_date=False
        )
        self._charge_send_template("mail_template_charge_pay")
        self._charge_activity(
            self.env._("Automatic charges ran out"),
            self.env._(
                "Invoice %(invoice)s of contract %(contract)s is still unpaid after "
                "its last automatic charge was declined.",
                invoice=self.invoice_id.display_name,
                contract=self.contract_id.display_name,
            ),
        )

    def _charge_set_unknown(self, error):
        """R28 unknown: hold the contract and ask a person to check (R32)."""
        self.ensure_one()
        self._charge_set_outcome("unknown", str(error), "unknown")
        contract = self.contract_id
        if not contract.charge_on_hold:
            contract._charge_put_on_hold(
                self.env._("unknown outcome of a charge request")
            )
        self._charge_activity(
            self.env._("Check an automatic charge at the provider"),
            self.env._(
                "The outcome of the charge of invoice %(invoice)s is unknown. "
                "Check at the provider whether money was taken, register the "
                "payment if it was, then resume automatic charges.",
                invoice=self.invoice_id.display_name,
            ),
        )

    # ------------------------------------------------------------------
    # Later reports of the provider (R28 pending)
    # ------------------------------------------------------------------

    def _charge_follow_transaction(self):
        for attempt in self.filtered(lambda a: a.outcome == "pending"):
            tx = attempt.transaction_id
            if tx.state == "done" and tx.is_post_processed:
                attempt._charge_mark_paid()
            elif tx.state in ("error", "cancel"):
                attempt._charge_mark_declined(tx.state_message or "")

    # ------------------------------------------------------------------
    # Daily jobs (R33, R35)
    # ------------------------------------------------------------------

    @api.model
    def _cron_charge_followup(self):
        self._cron_charge_pending_check()
        self._cron_charge_stop_unpaid()

    @api.model
    def _cron_charge_pending_check(self):
        """R33: one activity for a charge still pending 5 days after its
        request."""
        limit = fields.Datetime.now() - timedelta(days=PENDING_REMINDER_DAYS)
        attempts = self.sudo().search(
            [
                ("outcome", "=", "pending"),
                ("date_sent", "<=", limit),
                ("pending_reminded", "=", False),
            ]
        )
        for attempt in attempts:
            attempt.with_company(attempt.company_id)._charge_activity(
                self.env._("Automatic charge still pending"),
                self.env._(
                    "The charge of invoice %(invoice)s has been pending since "
                    "%(date)s. Check its status with the provider.",
                    invoice=attempt.invoice_id.display_name,
                    date=attempt.date_sent,
                ),
            )
            attempt.pending_reminded = True

    @api.model
    def _cron_charge_stop_unpaid(self):
        """R35: terminate contracts left unpaid N days after their last
        automatic attempt."""
        root = self.with_user(SUPERUSER_ID).sudo()
        today = fields.Date.context_today(self)
        reason = root.env.ref("contract_payment_token.terminate_reason_payment_failed")
        for company in root.env["res.company"].search(
            [("contract_charge_stop_days", ">", 0)]
        ):
            limit = today - timedelta(days=company.contract_charge_stop_days)
            contracts = root.env["contract.contract"].search(
                [
                    ("company_id", "=", company.id),
                    ("charge_failing", "=", True),
                    ("is_terminated", "=", False),
                ]
            )
            for contract in contracts.with_company(company):
                failing = contract.charge_attempt_ids._charge_failing_attempts()
                last = max(failing.mapped("date_outcome"), default=None)
                if not last or fields.Date.context_today(self, last) > limit:
                    continue
                contract._terminate_contract(reason, False, today, True)
                contract.message_post(
                    body=root.env._(
                        "Contract terminated because its automatic charges ran "
                        "out. Unpaid invoices: %(invoices)s",
                        invoices=", ".join(failing.invoice_id.mapped("name")),
                    )
                )
