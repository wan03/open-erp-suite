# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# Transaction states of a payment of the invoice that is under way (R124).
PENDING_TX_STATES = ("pending", "authorized")


class ContractChargeAttempt(models.Model):
    """A link attempt (R122) asks the customer to pay one invoice through a
    signed payment link instead of charging a saved payment method."""

    _inherit = "contract.charge.attempt"

    charge_mode = fields.Selection(
        selection=[
            ("token", "Saved payment method"),
            ("link", "Payment link"),
        ],
        string="Mode",
        default="token",
        required=True,
        readonly=True,
    )
    outcome = fields.Selection(
        selection_add=[
            ("link_sent", "Link sent"),
            ("unpaid", "Unpaid"),
        ],
        ondelete={"link_sent": "set cancelled", "unpaid": "set cancelled"},
    )
    reason_code = fields.Selection(
        selection_add=[
            ("no_email", "No email address"),
            ("link_resent", "Newer link sent"),
        ],
        ondelete={"no_email": "set null", "link_resent": "set null"},
    )
    payment_link = fields.Char(readonly=True)
    link_reminder_1_sent = fields.Boolean(string="First reminder sent", readonly=True)
    link_reminder_2_sent = fields.Boolean(string="Second reminder sent", readonly=True)

    # ------------------------------------------------------------------
    # Stop rule (R126)
    # ------------------------------------------------------------------

    def _charge_failing_attempts(self):
        """R126: last link attempts left unpaid count like last declined
        charges (CRR R29), so that the stop rule of CRR R35 applies."""
        failing = super()._charge_failing_attempts()
        return failing | self.filtered(
            lambda a: a.outcome == "unpaid"
            and a.invoice_id.state == "posted"
            and not a.invoice_id.currency_id.is_zero(a.invoice_id.amount_residual)
        )

    # ------------------------------------------------------------------
    # The charge job (R122)
    # ------------------------------------------------------------------

    @api.model
    def _cron_charge(self):
        self._link_cron_follow_invoices()
        return super()._cron_charge()

    def _charge_process(self):
        """R122: a link attempt sends an email instead of charging a token.
        As for charges (CRR R26), the posting is committed before the email
        is sent, and one failing attempt does not undo another."""
        self.ensure_one()
        if self.charge_mode != "link":
            return super()._charge_process()
        cr = self.env.cr
        try:
            with cr.savepoint():
                ready = self._link_prepare()
        except Exception as error:
            _logger.exception("Payment link attempt %s could not be prepared", self.id)
            with cr.savepoint():
                self._charge_set_outcome("not_attempted", str(error), "error")
            self._charge_commit()
            return
        self._charge_commit()
        if not ready:
            return
        try:
            with cr.savepoint():
                self._link_send()
        except Exception as error:
            _logger.exception("Payment link attempt %s could not be sent", self.id)
            with cr.savepoint():
                self._charge_set_outcome("not_attempted", str(error), "error")
        self._charge_commit()

    def _link_prepare(self):
        """R122: the preparation rules of CRR R25 steps 1 to 5. Return True
        when the link can be sent."""
        self.ensure_one()
        invoice = self.invoice_id
        contract = self.contract_id
        if not invoice or invoice.state == "cancel":
            self._charge_set_outcome(
                "cancelled", self.env._("invoice cancelled"), "invoice_cancelled"
            )
            return False
        if invoice.state == "draft":
            try:
                with self.env.cr.savepoint():
                    invoice.action_post()
            except Exception as error:
                message = getattr(error, "args", [str(error)])[0] or str(error)
                self._charge_set_outcome("not_attempted", str(message), "posting")
                self._charge_activity(
                    self.env._("Invoice could not be posted for its payment link"),
                    self.env._(
                        "Invoice %(invoice)s of contract %(contract)s: %(error)s",
                        invoice=invoice.display_name,
                        contract=contract.display_name,
                        error=message,
                    ),
                )
                return False
        if invoice.currency_id.is_zero(invoice.amount_residual):
            self._charge_set_outcome(
                "cancelled", self.env._("nothing to pay"), "nothing_due"
            )
            return False
        # R124: a payment already under way is followed, not asked again.
        txs = invoice.transaction_ids.sorted("id", reverse=True)
        done = txs.filtered(lambda tx: tx.state == "done")[:1]
        if done:
            self._charge_set_outcome("paid", transaction_id=done.id)
            return False
        pending = txs.filtered(lambda tx: tx.state in PENDING_TX_STATES)[:1]
        if pending:
            self._charge_set_outcome(
                "pending", transaction_id=pending.id, date_sent=fields.Datetime.now()
            )
            return False
        if contract.charge_on_hold:
            self._charge_set_outcome(
                "not_attempted", self.env._("payment links on hold"), "on_hold"
            )
            return False
        if not invoice.partner_id.email:
            problem = self.env._(
                "The customer %(partner)s has no email address.",
                partner=invoice.partner_id.display_name,
            )
            self._charge_set_outcome("not_attempted", problem, "no_email")
            self._charge_activity(
                self.env._("Payment link not sent"),
                self.env._(
                    "Invoice %(invoice)s of contract %(contract)s: %(problem)s",
                    invoice=invoice.display_name,
                    contract=contract.display_name,
                    problem=problem,
                ),
            )
            return False
        return True

    def _link_send(self):
        """R122: email the invoice's customer the invoice PDF and the signed
        payment link of Community (`_get_portal_payment_link`)."""
        self.ensure_one()
        invoice = self.invoice_id.sudo()
        link = invoice.with_company(invoice.company_id)._get_portal_payment_link()
        self.write(
            {
                "payment_link": link,
                "amount": invoice.amount_residual,
                "currency_id": invoice.currency_id.id,
                "date_sent": fields.Datetime.now(),
            }
        )
        # R128: only the newest link of an invoice is followed.
        older = self.search(
            [
                ("invoice_id", "=", invoice.id),
                ("charge_mode", "=", "link"),
                ("outcome", "=", "link_sent"),
                ("id", "!=", self.id),
            ]
        )
        for attempt in older:
            attempt._charge_set_outcome(
                "cancelled",
                self.env._("a newer payment link was sent"),
                "link_resent",
            )
        # The template reads the link through the invoice (R122).
        invoice.invalidate_recordset(["contract_link_attempt_id", "contract_link_url"])
        template = self.env.ref("contract_payment_link.mail_template_link_sent")
        self.env["account.move.send"].with_company(
            invoice.company_id
        )._generate_and_send_invoices(
            invoice,
            sending_methods=["email"],
            mail_template=template,
            mail_partner_ids=invoice.partner_id.ids,
        )
        self._charge_set_outcome("link_sent")

    # ------------------------------------------------------------------
    # Payments of the invoice (R124)
    # ------------------------------------------------------------------

    def _charge_follow_transaction(self):
        """Link attempts follow every transaction of their invoice, not only
        the one they recorded (`_link_follow_transactions`)."""
        return super(
            ContractChargeAttempt, self.filtered(lambda a: a.charge_mode != "link")
        )._charge_follow_transaction()

    @api.model
    def _link_follow_transactions(self, txs):
        """R124: a done transaction of the invoice makes the attempt paid, a
        pending one makes it pending; when the pending payment fails, the
        link waits for the customer again."""
        attempts = self.sudo().search(
            [
                ("charge_mode", "=", "link"),
                ("outcome", "in", ("link_sent", "pending", "unpaid")),
                ("invoice_id", "in", txs.invoice_ids.ids),
            ]
        )
        for attempt in attempts:
            invoice = attempt.invoice_id
            invoice_txs = txs.filtered(lambda tx, inv=invoice: inv in tx.invoice_ids)
            for tx in invoice_txs.sorted("id"):
                attempt._link_follow_transaction(tx)

    def _link_follow_transaction(self, tx):
        self.ensure_one()
        if tx.state == "done":
            self._charge_set_outcome("paid", transaction_id=tx.id)
        elif tx.state in PENDING_TX_STATES and self.outcome != "pending":
            self._charge_set_outcome("pending", transaction_id=tx.id)
        elif (
            tx.state in ("error", "cancel")
            and self.outcome == "pending"
            and self.transaction_id == tx
        ):
            self._charge_set_outcome(
                "link_sent",
                self.env._(
                    "the payment %(reference)s was not completed",
                    reference=tx.reference,
                ),
            )

    @api.model
    def _link_cron_follow_invoices(self):
        """R124: an invoice paid in any way (no residual left) makes its link
        attempt paid; a cancelled invoice cancels it."""
        attempts = self.sudo().search(
            [
                ("charge_mode", "=", "link"),
                ("outcome", "in", ("link_sent", "pending", "unpaid")),
            ]
        )
        for attempt in attempts:
            invoice = attempt.invoice_id
            if not invoice or invoice.state == "cancel":
                attempt._charge_set_outcome(
                    "cancelled", self.env._("invoice cancelled"), "invoice_cancelled"
                )
            elif invoice.currency_id.is_zero(invoice.amount_residual):
                attempt._charge_set_outcome("paid")

    # ------------------------------------------------------------------
    # Daily job: reminders and unpaid invoices (R125-R127)
    # ------------------------------------------------------------------

    @api.model
    def _cron_charge_followup(self):
        self._link_cron_follow_invoices()
        self._cron_link_reminders()
        return super()._cron_charge_followup()

    @api.model
    def _cron_link_reminders(self):
        today = fields.Date.context_today(self)
        attempts = self.sudo().search(
            [("charge_mode", "=", "link"), ("outcome", "=", "link_sent")],
            order="id",
        )
        for attempt in attempts:
            attempt = attempt.with_company(attempt.company_id)
            company = attempt.company_id
            if not attempt.date_sent:
                continue
            sent_on = fields.Date.context_today(self, attempt.date_sent)
            days = (today - sent_on).days
            # R126
            if days >= company.contract_link_unpaid_days:
                attempt._charge_set_outcome("unpaid", is_last=True)
                continue
            # R127, R125
            if attempt.contract_id.charge_on_hold or (
                attempt.invoice_id.transaction_ids.filtered(
                    lambda tx: tx.state in PENDING_TX_STATES
                )
            ):
                continue
            first = company.contract_link_reminder_days_1
            second = company.contract_link_reminder_days_2
            if second and days >= second and not attempt.link_reminder_2_sent:
                # A late job sends one reminder for both days.
                attempt.write(
                    {"link_reminder_1_sent": True, "link_reminder_2_sent": True}
                )
            elif first and days >= first and not attempt.link_reminder_1_sent:
                attempt.link_reminder_1_sent = True
            else:
                continue
            attempt._link_send_reminder()

    def _link_send_reminder(self):
        self.ensure_one()
        template = self.env.ref("contract_payment_link.mail_template_link_reminder")
        invoice = self.invoice_id.sudo()
        invoice.invalidate_recordset(["contract_link_attempt_id", "contract_link_url"])
        invoice.message_post_with_source(
            template,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
