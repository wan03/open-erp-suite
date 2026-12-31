# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from datetime import timedelta
from decimal import ROUND_DOWN, Decimal

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .libs import addresses

BASES = [
    ("document_amount", "The document amount at the day's rate"),
    ("crypto_amount", "The same crypto amount the customer paid"),
]
OPEN_STATES = ("waiting_address", "ready")
STAFF_FIELDS = {"address", "note"}
REMINDERS = (timedelta(days=3), timedelta(days=10))
OVERDUE = timedelta(days=30)


class PaymentBtcpayRefundTask(models.Model):
    """A crypto refund that a person sends by hand from the business's own
    wallet (R84)."""

    _name = "payment.btcpay.refund.task"
    _inherit = ["portal.mixin", "mail.thread", "mail.activity.mixin"]
    _description = "Crypto refund sent by hand"
    _order = "create_date desc, id desc"

    name = fields.Char(string="Number", readonly=True, copy=False, default="/")
    company_id = fields.Many2one("res.company", required=True, readonly=True)
    payment_method_id = fields.Many2one(
        "payment.method", string="Coin", required=True, readonly=True
    )
    network = fields.Char(related="payment_method_id.btcpay_network")
    address_rule = fields.Selection(related="payment_method_id.btcpay_address_rule")
    crypto_code = fields.Char(
        related="payment_method_id.btcpay_crypto_code", string="Crypto"
    )
    partner_id = fields.Many2one("res.partner", string="Customer", readonly=True)
    partner_email = fields.Char(string="Customer email", readonly=True)
    source_transaction_id = fields.Many2one(
        "payment.transaction",
        string="Refunded payment",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    refund_transaction_id = fields.Many2one(
        "payment.transaction",
        string="Refund transaction",
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    review_id = fields.Many2one(
        "payment.btcpay.review",
        string="Review",
        readonly=True,
        index=True,
        ondelete="restrict",
    )
    provider_id = fields.Many2one(
        related="source_transaction_id.provider_id", string="Provider"
    )
    currency_id = fields.Many2one("res.currency", required=True, readonly=True)
    amount = fields.Monetary(string="Amount", readonly=True)
    basis = fields.Selection(BASES, readonly=True)
    crypto_amount_fixed = fields.Float(
        string="Crypto amount to return",
        digits=(16, 12),
        readonly=True,
        help="The crypto received, or the excess, for money that was not "
        "accepted. It cannot be changed.",
    )
    suggested_crypto_amount = fields.Float(
        string="Suggested crypto amount",
        digits=(16, 12),
        compute="_compute_suggestion",
    )
    suggested_rate = fields.Float(
        string="Rate used", digits=(16, 8), compute="_compute_suggestion"
    )
    suggested_rate_time = fields.Datetime(
        string="Rate read on", compute="_compute_suggestion"
    )
    address = fields.Char(tracking=True, copy=False)
    address_user_id = fields.Many2one(
        "res.users", string="Address entered by", readonly=True, copy=False
    )
    address_date = fields.Datetime(
        string="Address entered on", readonly=True, copy=False
    )
    masked_address = fields.Char(
        string="Address (masked)", compute="_compute_masked_address"
    )
    address_unchecked = fields.Boolean(
        string="Address cannot be checked", compute="_compute_address_unchecked"
    )
    is_monero = fields.Boolean(compute="_compute_is_monero")
    crypto_amount_sent = fields.Float(
        string="Crypto amount sent", digits=(16, 12), readonly=True, copy=False
    )
    network_txid = fields.Char(
        string="Network transaction id", readonly=True, copy=False
    )
    monero_tx_key = fields.Char(
        string="Transaction key",
        readonly=True,
        copy=False,
        help="If your wallet shows it, the transaction key lets the customer check "
        "the transfer.",
    )
    proof = fields.Binary(string="Proof", attachment=True, readonly=True, copy=False)
    proof_filename = fields.Char(string="Proof file name", readonly=True, copy=False)
    crypto_amount_sent_display = fields.Char(
        string="Crypto sent", compute="_compute_crypto_amount_sent_display"
    )
    btcpay_portal_link = fields.Char(
        string="Address page", compute="_compute_btcpay_portal_link"
    )
    sent_by_id = fields.Many2one(
        "res.users", string="Sent by", readonly=True, copy=False
    )
    sent_date = fields.Datetime(string="Sent on", readonly=True, copy=False)
    state = fields.Selection(
        selection=[
            ("waiting_address", "Waiting for the address"),
            ("ready", "Ready to send"),
            ("done", "Sent"),
            ("cancelled", "Cancelled"),
        ],
        default="waiting_address",
        required=True,
        readonly=True,
        tracking=True,
        copy=False,
    )
    note = fields.Text()
    waiting_since = fields.Datetime(readonly=True, copy=False)
    reminders_sent = fields.Integer(readonly=True, copy=False)
    overdue_activity_done = fields.Boolean(readonly=True, copy=False)

    _one_task_per_refund = models.UniqueIndex(
        "(refund_transaction_id) WHERE refund_transaction_id IS NOT NULL",
        "A refund transaction has one refund task only.",
    )
    _one_open_task_per_review = models.UniqueIndex(
        "(review_id) WHERE review_id IS NOT NULL "
        "AND state IN ('waiting_address', 'ready')",
        "A review has one open refund task only.",
    )
    _one_open_task_per_payment = models.UniqueIndex(
        "(source_transaction_id) WHERE state IN ('waiting_address', 'ready')",
        "There is already a refund in progress for this payment.",
    )
    _txid_once_per_coin = models.UniqueIndex(
        "(payment_method_id, network_txid) WHERE network_txid IS NOT NULL",
        "This network transaction was already recorded for this coin.",
    )

    # === COMPUTE === #

    def _compute_access_url(self):
        super()._compute_access_url()
        for task in self:
            task.access_url = f"/my/crypto-refund/{task.id}"

    @api.depends("access_token")
    def _compute_btcpay_portal_link(self):
        for task in self:
            task.btcpay_portal_link = (
                f"{task.get_base_url()}{task.access_url}"
                f"?access_token={task.access_token}"
                if task.id and task.access_token
                else False
            )

    @api.depends("crypto_amount_sent", "crypto_code")
    def _compute_crypto_amount_sent_display(self):
        for task in self:
            task.crypto_amount_sent_display = (
                task._btcpay_crypto_text(task.crypto_amount_sent)
                if task.crypto_amount_sent
                else False
            )

    def _compute_suggestion(self):
        """R85: the crypto amount to send, as a suggestion. Basis
        document_amount: the amount at BTCPay's current rate, read when the
        form is opened; basis crypto_amount: the share of the crypto paid.
        A task for money that was not accepted has its amount fixed (R88)."""
        Cache = self.env["payment.btcpay.rate.cache"].sudo()
        for task in self:
            task.suggested_rate = 0.0
            task.suggested_rate_time = False
            if task.crypto_amount_fixed:
                task.suggested_crypto_amount = task.crypto_amount_fixed
                continue
            source = task.source_transaction_id.sudo()
            amount = Decimal(str(task.amount or 0.0))
            if task.basis == "crypto_amount":
                if source.amount:
                    share = (
                        Decimal(str(source.btcpay_crypto_paid or 0.0))
                        * amount
                        / Decimal(str(source.amount))
                    )
                    task.suggested_crypto_amount = task._btcpay_round_down(share)
                else:
                    task.suggested_crypto_amount = 0.0
                continue
            provider = source.provider_id
            info = None
            if provider and task.crypto_code and task.currency_id:
                info = provider._btcpay_rate_info(task.crypto_code, task.currency_id.name)
            if not info or info.get("error") or not info.get("rate"):
                task.suggested_crypto_amount = 0.0
                continue
            task.suggested_rate = info["rate"]
            task.suggested_rate_time = Cache.search(
                [
                    ("provider_id", "=", provider.id),
                    ("pair", "=", f"{task.crypto_code}_{task.currency_id.name}"),
                ],
                limit=1,
            ).read_at
            task.suggested_crypto_amount = task._btcpay_round_down(
                amount / Decimal(str(info["rate"]))
            )

    @api.depends("address")
    def _compute_masked_address(self):
        for task in self:
            task.masked_address = addresses.mask_address(task.address) or False

    @api.depends("address", "address_rule")
    def _compute_address_unchecked(self):
        for task in self:
            task.address_unchecked = bool(task.address) and (
                addresses.check_address(task.address_rule, task.address, True)
                == "unchecked"
            )

    @api.depends("crypto_code")
    def _compute_is_monero(self):
        for task in self:
            task.is_monero = task.crypto_code == "XMR"

    # === HELPERS === #

    @api.model
    def _btcpay_decimals_for(self, coin):
        """R85: 12 decimals for Monero (the plugin's divisibility), else 8."""
        return 12 if coin.btcpay_crypto_code == "XMR" else 8

    @api.model
    def _btcpay_round_down_for(self, coin, value):
        places = self._btcpay_decimals_for(coin)
        quantum = Decimal(1).scaleb(-places)
        return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_DOWN))

    def _btcpay_round_down(self, value):
        self.ensure_one()
        return self._btcpay_round_down_for(self.payment_method_id, value)

    def _btcpay_crypto_text(self, value):
        self.ensure_one()
        places = self._btcpay_decimals_for(self.payment_method_id)
        return f"{value:.{places}f} {self.crypto_code or ''}".strip()

    def _btcpay_lock(self):
        self.flush_recordset()
        self.env.cr.execute(
            "SELECT id FROM payment_btcpay_refund_task WHERE id IN %s FOR UPDATE",
            [tuple(self.ids)],
        )
        self.invalidate_recordset()

    def _btcpay_check_manager(self):
        """R89: only billing administrators record or cancel refunds."""
        if self.env.su:
            return
        if not self.env.user.has_group("account.group_account_manager"):
            raise AccessError(
                self.env._("Only billing administrators can send crypto refunds.")
            )

    def _btcpay_staff_lang(self):
        self.ensure_one()
        return self.source_transaction_id.sudo()._btcpay_staff_lang()

    def _btcpay_address_error(self, address):
        """R81: the message refusing ``address``, or False."""
        self.ensure_one()
        provider = self.source_transaction_id.sudo().provider_id
        result = addresses.check_address(
            self.address_rule, address, provider._btcpay_test_mode()
        )
        if result == "testnet":
            return self.env._("This address belongs to a test network.")
        if result == "invalid":
            return self.env._(
                "The address is not valid for %(coin)s.",
                coin=self.payment_method_id.name,
            )
        return False

    def _btcpay_send_mail(self, xmlid):
        template = self.env.ref(xmlid, raise_if_not_found=False)
        if not template:
            return
        for task in self:
            if task.partner_id.email:
                template.sudo().send_mail(task.id)
            elif task.partner_email:
                template.sudo().send_mail(
                    task.id,
                    email_values={"email_to": task.partner_email, "recipient_ids": []},
                )

    # === CRUD === #

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        for vals in vals_list:
            if vals.get("name", "/") == "/":
                vals["name"] = (
                    self.env["ir.sequence"]
                    .sudo()
                    .next_by_code("payment.btcpay.refund.task")
                    or "/"
                )
            vals.setdefault("waiting_since", now)
            if vals.get("address"):
                vals.setdefault("state", "ready")
                vals.setdefault("address_user_id", self.env.uid)
                vals.setdefault("address_date", now)
        tasks = super().create(vals_list)
        for task in tasks:
            task._portal_ensure_token()
        return tasks

    @api.constrains("address")
    def _check_address(self):
        """R81: wherever an address is entered."""
        for task in self.filtered("address"):
            error = task._btcpay_address_error(task.address)
            if error:
                raise ValidationError(error)

    def write(self, vals):
        """R83, R84: staff change the address and the note only; the address
        is kept while the task is open, with who entered it and when. Every
        other field is set by the task's actions."""
        if not self.env.su:
            protected = set(vals) - STAFF_FIELDS
            if protected:
                raise UserError(
                    self.env._("These fields are set by the refund's actions.")
                )
        if "address" in vals:
            if self.filtered(lambda t: t.state not in OPEN_STATES):
                raise UserError(
                    self.env._(
                        "The address of a refund that was sent or cancelled cannot "
                        "change."
                    )
                )
            vals = dict(vals)
            vals["address"] = (vals["address"] or "").strip() or False
            vals.setdefault("address_user_id", self.env.uid)
            vals.setdefault("address_date", fields.Datetime.now())
            if vals["address"]:
                waiting = self.filtered(lambda t: t.state == "waiting_address")
                others = self - waiting
                res = True
                if waiting:
                    res = super(PaymentBtcpayRefundTask, waiting).write(
                        dict(vals, state="ready")
                    )
                if others:
                    res = super(PaymentBtcpayRefundTask, others).write(vals)
                return res
        return super().write(vals)

    # === CUSTOMER'S ADDRESS (R82) === #

    def _btcpay_set_address(self, address, user):
        """The customer's address from the portal page: accepted only while
        the task waits for it. Returns whether it was taken."""
        self.ensure_one()
        task = self.sudo()
        task._btcpay_lock()
        if task.state != "waiting_address":
            return False
        task.write(
            {
                "address": address,
                "address_user_id": user.id,
                "address_date": fields.Datetime.now(),
            }
        )
        return True

    # === «Registrar envío» (R86, R87) === #

    def action_open_record_send(self):
        self.ensure_one()
        self._btcpay_check_manager()
        self._btcpay_check_ready()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Record the transfer"),
            "res_model": "payment.btcpay.refund.send",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_task_id": self.id,
                "default_crypto_amount_sent": self.suggested_crypto_amount,
            },
        }

    def _btcpay_check_ready(self):
        self.ensure_one()
        if self.state == "done":
            raise UserError(self.env._("This refund was already recorded as sent."))
        if self.state == "cancelled":
            raise UserError(self.env._("This refund was cancelled."))
        if self.state != "ready":
            raise UserError(
                self.env._(
                    "This refund is not ready to be sent: it needs the customer's "
                    "address."
                )
            )

    def _btcpay_record_send(
        self, amount, txid, tx_key=None, proof=None, filename=None
    ):
        """R86: record the transfer. The task row is locked and the task must
        be ready, so a second call fails (R87 3); a network transaction id
        serves once per coin (R87 4)."""
        self.ensure_one()
        self._btcpay_check_manager()
        task = self.sudo()
        task._btcpay_lock()
        task._btcpay_check_ready()
        if not amount or amount <= 0:
            raise UserError(self.env._("The crypto amount sent must be greater than zero."))
        txid = addresses.normalize_txid(txid)
        if not addresses.check_txid(task.address_rule, txid):
            raise UserError(
                self.env._(
                    "The network transaction id does not have the form of %(coin)s.",
                    coin=task.payment_method_id.name,
                )
            )
        tx_key = addresses.normalize_txid(tx_key) or False
        if tx_key and not (task.is_monero and addresses.check_tx_key(tx_key)):
            raise UserError(
                self.env._(
                    "The transaction key must be 64 hexadecimal characters (Monero "
                    "only)."
                )
            )
        used = task.search(
            [
                ("payment_method_id", "=", task.payment_method_id.id),
                ("network_txid", "=", txid),
                ("id", "!=", task.id),
            ],
            limit=1,
        )
        if used:
            raise UserError(
                self.env._(
                    "That transaction was already recorded in refund %(number)s.",
                    number=used.name,
                )
            )
        task.write(
            {
                "state": "done",
                "crypto_amount_sent": amount,
                "network_txid": txid,
                "monero_tx_key": tx_key,
                "proof": proof or False,
                "proof_filename": filename or False,
                "sent_by_id": self.env.uid,
                "sent_date": fields.Datetime.now(),
            }
        )
        refund = task.refund_transaction_id
        if refund:
            refund._set_done(
                state_message=refund.env._(
                    "Refund sent by hand: %(txid)s.", txid=txid
                )
            )
            refund._btcpay_trigger_post_processing()
        task.review_id._btcpay_task_done()
        task._btcpay_send_mail("payment_btcpay_refund.mail_template_refund_sent")
        return True

    # === CANCEL (R87 6) === #

    def action_cancel(self):
        self._btcpay_check_manager()
        for task in self.sudo():
            task._btcpay_lock()
            task._btcpay_check_ready_or_waiting()
            if not (task.note or "").strip():
                raise UserError(self.env._("Write a note before cancelling the refund."))
            task.write({"state": "cancelled"})
            if task.refund_transaction_id:
                task.refund_transaction_id._set_canceled(
                    state_message=task.note.strip()
                )
                task.refund_transaction_id._btcpay_trigger_post_processing()
            task.review_id._btcpay_task_cancelled()
        return True

    def _btcpay_check_ready_or_waiting(self):
        self.ensure_one()
        if self.state not in OPEN_STATES:
            self._btcpay_check_ready()

    # === REMINDERS (R90) === #

    @api.model
    def _cron_btcpay_reminders(self):
        now = fields.Datetime.now()
        tasks = self.sudo().search(
            [("state", "=", "waiting_address"), ("waiting_since", "!=", False)],
            limit=5000,
        )
        for task in tasks:
            age = now - task.waiting_since
            if task.reminders_sent < 1 and age >= REMINDERS[0]:
                task._btcpay_remind()
            elif task.reminders_sent < 2 and age >= REMINDERS[1]:
                task._btcpay_remind()
            if not task.overdue_activity_done and age >= OVERDUE:
                user = task.provider_id.btcpay_review_user_id or self.env.ref(
                    "base.user_admin", raise_if_not_found=False
                )
                lang = (user and user.lang) or task._btcpay_staff_lang()
                task.activity_schedule(
                    "mail.mail_activity_data_todo",
                    summary=task.with_context(lang=lang).env._(
                        "The customer has not said where to return the money"
                    ),
                    user_id=(user or self.env.user).id,
                )
                task.overdue_activity_done = True

    def _btcpay_remind(self):
        self.ensure_one()
        self._btcpay_send_mail(
            "payment_btcpay_refund.mail_template_refund_address_reminder"
        )
        self.reminders_sent += 1
