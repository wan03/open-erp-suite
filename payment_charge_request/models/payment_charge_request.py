# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The charge (specs/payment_charge_request.md, sections A to M).

Extension points for the later steps of the spec (section 0.5) are the methods
whose name starts with `_charge_` or `_get_`; each one says which step uses it.
"""

import base64
import logging
import secrets
from datetime import timedelta

import pytz

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import format_amount, html_escape

_logger = logging.getLogger(__name__)

STATES = [
    ("issued", "Created"),
    ("sent", "Sent"),
    ("opened", "Opened"),
    ("partial", "Partly paid"),
    ("paid", "Paid"),
    ("partly_refunded", "Partly refunded"),
    ("refunded", "Refunded"),
    ("expired", "Expired"),
    ("cancelled", "Cancelled"),
]
# R50: states that end the request for money.
PAID_STATES = ("paid", "partly_refunded", "refunded")
CLOSED_STATES = PAID_STATES + ("cancelled",)
# R5: other open charges of a document.
OPEN_STATES = ("issued", "sent", "opened", "partial")
# R11: what a user may still change once the charge exists.
WRITABLE_FIELDS = {"expiry_date", "user_id", "no_reminders"}
SUBTYPES = {
    "opened": "payment_charge_request.mt_charge_opened",
    "in_progress": "payment_charge_request.mt_charge_in_progress",
    "received": "payment_charge_request.mt_charge_received",
    "paid": "payment_charge_request.mt_charge_paid",
    "failed": "payment_charge_request.mt_charge_failed",
    "expired": "payment_charge_request.mt_charge_expired",
    "refund": "payment_charge_request.mt_charge_refund",
}
KEY_BYTES = 32


def new_access_key():
    """R30: 32 random bytes, 43 URL-safe characters."""
    return secrets.token_urlsafe(KEY_BYTES)


class PaymentChargeRequest(models.Model):
    _name = "payment.charge.request"
    _description = "Charge"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Reference", readonly=True, copy=False, default="/", index="trigram"
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        readonly=True,
        index=True,
        default=lambda self: self.env.company,
    )
    company_currency_id = fields.Many2one(
        related="company_id.currency_id", string="Company currency"
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        required=True,
        readonly=True,
        index=True,
        check_company=True,
    )
    commercial_partner_id = fields.Many2one(
        related="partner_id.commercial_partner_id", store=True, index=True
    )
    user_id = fields.Many2one(
        "res.users",
        string="Salesperson",
        index=True,
        tracking=True,
        default=lambda self: self.env.user,
        domain="[('share', '=', False)]",
    )
    description = fields.Char(string="Concept", required=True, readonly=True)
    amount = fields.Monetary(required=True, readonly=True)
    currency_id = fields.Many2one("res.currency", required=True, readonly=True)
    expiry_date = fields.Datetime(string="Expires", tracking=True)
    tz = fields.Char(string="Time zone", readonly=True)
    allow_partial = fields.Boolean(string="Allow partial payments", readonly=True)
    min_partial_amount = fields.Monetary(string="Minimum payment", readonly=True)
    provider_ids = fields.Many2many(
        "payment.provider",
        string="Payment methods",
        readonly=True,
        help="Empty: every compatible payment method is offered.",
    )
    no_reminders = fields.Boolean(string="No reminders")

    # Source of the charge.
    source_model = fields.Char(readonly=True, index=True)
    source_id = fields.Many2oneReference(
        string="Source record", model_field="source_model", readonly=True, index=True
    )
    source_display = fields.Char(string="Source", compute="_compute_source_display")
    invoice_id = fields.Many2one("account.move", readonly=True, index="btree_not_null")

    # Link.
    access_key = fields.Char(readonly=True, copy=False, index=True)
    base_url = fields.Char(readonly=True)
    public_url = fields.Char(string="Payment link", compute="_compute_public_url")
    qr_image = fields.Binary(string="QR code", compute="_compute_qr_image")
    partner_has_email = fields.Boolean(compute="_compute_partner_has_email")

    # Payments.
    transaction_ids = fields.One2many(
        "payment.transaction", "charge_request_id", string="Transactions", readonly=True
    )
    payment_ids = fields.Many2many(
        "account.payment",
        string="Payments",
        compute="_compute_payment_ids",
        groups="account.group_account_invoice",
    )
    refundable_payment_ids = fields.Many2many(
        "account.payment",
        string="Refundable payments",
        compute="_compute_payment_ids",
        groups="account.group_account_invoice",
    )
    refund_line_ids = fields.One2many(
        "payment.charge.refund", "charge_id", string="External refunds", readonly=True
    )
    charge_invoice_ids = fields.Many2many(
        "account.move",
        "payment_charge_request_invoice_rel",
        "charge_id",
        "move_id",
        string="Invoices",
        readonly=True,
        copy=False,
    )
    charge_invoice_count = fields.Integer(compute="_compute_invoice_amounts")
    amount_invoiced = fields.Monetary(
        compute="_compute_invoice_amounts",
        help="Total of the charge's invoices that are not cancelled.",
    )
    is_uninvoiced = fields.Boolean(
        string="Collected without invoice",
        compute="_compute_is_uninvoiced",
        store=True,
    )
    can_create_invoice = fields.Boolean(compute="_compute_invoice_amounts")

    # R51: amounts.
    amount_collected = fields.Monetary(
        string="Collected", compute="_compute_amounts", store=True
    )
    amount_in_progress = fields.Monetary(
        string="In progress", compute="_compute_amounts", store=True
    )
    amount_refunded = fields.Monetary(
        string="Refunded", compute="_compute_amounts", store=True
    )
    amount_net = fields.Monetary(string="Net", compute="_compute_amounts", store=True)
    amount_payable = fields.Monetary(
        string="Pending", compute="_compute_amounts", store=True
    )
    amount_net_company = fields.Monetary(
        string="Net (company currency)",
        currency_field="company_currency_id",
        compute="_compute_amounts",
        store=True,
    )
    amount_display = fields.Char(string="Amount (text)", compute="_compute_display")
    expiry_display = fields.Char(string="Expiry (text)", compute="_compute_display")

    # R50: state and flags.
    state = fields.Selection(
        STATES,
        compute="_compute_state",
        store=True,
        index=True,
        tracking=True,
        default="issued",
    )
    is_cancelled = fields.Boolean(readonly=True, copy=False)
    is_expired = fields.Boolean(
        string="Expired (flag)",
        compute="_compute_is_expired",
        search="_search_is_expired",
    )
    is_in_progress = fields.Boolean(
        string="Payment in progress", compute="_compute_amounts", store=True
    )
    is_overpaid = fields.Boolean(
        string="Overpaid", compute="_compute_amounts", store=True
    )
    paid_after_cancel = fields.Boolean(
        string="Paid after cancelling", readonly=True, copy=False
    )

    # R52: dates.
    shared_date = fields.Datetime(string="First shared", readonly=True, copy=False)
    share_channel_ids = fields.Many2many(
        "payment.charge.share.channel",
        string="Shared by",
        readonly=True,
        copy=False,
    )
    first_open_date = fields.Datetime(string="First opened", readonly=True, copy=False)
    last_open_date = fields.Datetime(string="Last opened", readonly=True, copy=False)
    open_count = fields.Integer(string="Openings", readonly=True, copy=False)
    first_payment_date = fields.Datetime(
        string="First payment", readonly=True, copy=False
    )
    paid_date = fields.Datetime(string="Paid in full", readonly=True, copy=False)
    cancel_date = fields.Datetime(string="Cancelled on", readonly=True, copy=False)
    cancel_user_id = fields.Many2one(
        "res.users", string="Cancelled by", readonly=True, copy=False
    )
    cancel_reason = fields.Char(string="Cancellation reason", readonly=True, copy=False)
    last_reminder_date = fields.Datetime(
        string="Last reminder", readonly=True, copy=False
    )
    reminder_count = fields.Integer(string="Reminders", readonly=True, copy=False)
    reminders_used = fields.Char(readonly=True, copy=False)
    expired_notified = fields.Boolean(readonly=True, copy=False)

    _access_key_unique = models.Constraint(
        "UNIQUE(access_key)", "The key of a payment link must be unique."
    )
    _amount_positive = models.Constraint(
        "CHECK(amount > 0)", "The amount of a charge must be above zero."
    )

    # ------------------------------------------------------------------ computes

    @api.depends("source_model", "source_id")
    def _compute_source_display(self):
        for charge in self:
            record = charge._get_source_record()
            charge.source_display = record.sudo().display_name if record else False

    @api.depends("access_key", "base_url")
    def _compute_public_url(self):
        for charge in self:
            if charge.access_key:
                base = (charge.base_url or charge.get_base_url()).rstrip("/")
                charge.public_url = f"{base}/cobro/{charge.access_key}"
            else:
                charge.public_url = False

    @api.depends("public_url")
    def _compute_qr_image(self):
        """R20.2: a 300 x 300 QR code of the link, made by Community."""
        for charge in self:
            charge.qr_image = (
                charge._get_qr_png(charge.public_url, 300)
                if charge.public_url
                else False
            )

    @api.model
    def _get_qr_png(self, value, size):
        png = self.env["ir.actions.report"].barcode(
            "QR", value, width=size, height=size
        )
        return base64.b64encode(png)

    @api.depends("partner_id.email")
    def _compute_partner_has_email(self):
        for charge in self:
            charge.partner_has_email = bool(charge.partner_id.email)

    @api.depends("transaction_ids.payment_id", "transaction_ids.state")
    def _compute_payment_ids(self):
        for charge in self:
            txs = charge.sudo().transaction_ids.filtered(
                lambda tx: tx.state == "done" and tx.operation != "refund"
            )
            payments = txs.payment_id.sudo(False)
            charge.payment_ids = payments
            refundable = self.env["account.payment"]
            for tx in txs.filtered("payment_id"):
                if tx._charge_support_refund() == "none":
                    continue
                if tx.payment_id.amount_available_for_refund > 0:
                    refundable |= tx.payment_id
            charge.refundable_payment_ids = refundable.sudo(False)

    @api.depends(
        "transaction_ids.state",
        "transaction_ids.amount",
        "transaction_ids.operation",
        "transaction_ids.payment_id.date",
        "refund_line_ids.amount",
        "amount",
        "currency_id",
    )
    def _compute_amounts(self):
        for charge in self:
            currency = charge.currency_id
            company = charge.company_id
            counted = charge.sudo().transaction_ids._charge_counted()
            payments = counted.filtered(lambda tx: tx.operation != "refund")
            refunds = counted.filtered(lambda tx: tx.operation == "refund")
            collected = sum(
                payments.filtered(lambda tx: tx.state == "done").mapped("amount")
            )
            in_progress = sum(
                payments.filtered(
                    lambda tx: tx.state in ("pending", "authorized")
                ).mapped("amount")
            )
            refunded = -sum(
                refunds.filtered(lambda tx: tx.state == "done").mapped("amount")
            )
            refunded += sum(charge.refund_line_ids.mapped("amount"))
            net = currency.round(collected - refunded) if currency else 0.0
            charge.amount_collected = collected
            charge.amount_in_progress = in_progress
            charge.amount_refunded = refunded
            charge.amount_net = net
            payable = (charge.amount or 0.0) - net - in_progress
            charge.amount_payable = (
                max(currency.round(payable), 0.0) if currency else 0.0
            )
            charge.is_in_progress = (
                bool(currency) and currency.compare_amounts(in_progress, 0.0) > 0
            )
            charge.is_overpaid = (
                bool(currency) and currency.compare_amounts(net, charge.amount) > 0
            )
            # R51: the net in company currency, each transaction at the rate of
            # its payment's date.
            net_company = 0.0
            if currency and company:
                for tx in counted.filtered(lambda tx: tx.state == "done"):
                    date = (
                        tx.payment_id.date
                        or (tx.last_state_change and tx.last_state_change.date())
                        or fields.Date.context_today(charge)
                    )
                    net_company += tx.currency_id._convert(
                        tx.amount, company.currency_id, company, date
                    )
                for line in charge.refund_line_ids:
                    net_company -= currency._convert(
                        line.amount, company.currency_id, company, line.date
                    )
            charge.amount_net_company = net_company

    @api.depends(
        "amount_collected",
        "amount_refunded",
        "amount_net",
        "amount",
        "is_cancelled",
        "expiry_date",
        "open_count",
        "shared_date",
    )
    def _compute_state(self):
        """R50: the first row that matches wins."""
        now = fields.Datetime.now()
        for charge in self:
            currency = charge.currency_id
            if not currency:
                charge.state = "issued"
                continue
            collected = charge.amount_collected
            refunded = charge.amount_refunded
            net = charge.amount_net
            if (
                currency.compare_amounts(collected, 0) > 0
                and currency.compare_amounts(refunded, collected) >= 0
            ):
                state = "refunded"
            elif (
                currency.compare_amounts(collected, 0) > 0
                and currency.compare_amounts(refunded, 0) > 0
            ):
                state = "partly_refunded"
            elif currency.compare_amounts(net, charge.amount) >= 0:
                state = "paid"
            elif currency.compare_amounts(net, 0) > 0:
                state = "partial"
            elif charge.is_cancelled:
                state = "cancelled"
            elif charge.expiry_date and now > charge.expiry_date:
                state = "expired"
            elif charge.open_count:
                state = "opened"
            elif charge.shared_date:
                state = "sent"
            else:
                state = "issued"
            charge.state = state

    @api.depends("expiry_date")
    def _compute_is_expired(self):
        now = fields.Datetime.now()
        for charge in self:
            charge.is_expired = bool(charge.expiry_date and now > charge.expiry_date)

    def _search_is_expired(self, operator, value):
        if operator not in ("=", "!="):
            raise UserError(self.env._("Unsupported search on the expiry flag."))
        expired = (operator == "=") == bool(value)
        now = fields.Datetime.now()
        if expired:
            return [("expiry_date", "!=", False), ("expiry_date", "<", now)]
        return ["|", ("expiry_date", "=", False), ("expiry_date", ">=", now)]

    @api.depends(
        "charge_invoice_ids.state",
        "charge_invoice_ids.amount_total",
        "amount_net",
        "invoice_id",
    )
    def _compute_invoice_amounts(self):
        for charge in self:
            invoices = charge.sudo().charge_invoice_ids.filtered(
                lambda move: move.state != "cancel"
            )
            currency = charge.currency_id
            invoiced = sum(charge._amount_in_charge_currency(inv) for inv in invoices)
            charge.charge_invoice_count = len(charge.charge_invoice_ids)
            charge.amount_invoiced = invoiced
            charge.can_create_invoice = bool(
                charge._charge_is_without_order()
                and currency
                and currency.compare_amounts(charge.amount_net, invoiced) > 0
            )

    @api.depends(
        "charge_invoice_ids.state",
        "charge_invoice_ids.amount_total",
        "amount_net",
        "invoice_id",
    )
    def _compute_is_uninvoiced(self):
        """R53: "Collected without invoice": net above what posted invoices
        cover, on charges without order."""
        for charge in self:
            posted = charge.sudo().charge_invoice_ids.filtered(
                lambda move: move.state == "posted"
            )
            currency = charge.currency_id
            invoiced = sum(charge._amount_in_charge_currency(inv) for inv in posted)
            charge.is_uninvoiced = bool(
                charge._charge_is_without_order()
                and currency
                and currency.compare_amounts(charge.amount_net, 0) > 0
                and currency.compare_amounts(charge.amount_net, invoiced) > 0
            )

    def _amount_in_charge_currency(self, invoice):
        if invoice.currency_id == self.currency_id:
            return invoice.amount_total
        return invoice.currency_id._convert(
            invoice.amount_total,
            self.currency_id,
            self.company_id,
            invoice.invoice_date or fields.Date.context_today(self),
        )

    @api.depends("amount", "currency_id", "expiry_date", "tz")
    def _compute_display(self):
        for charge in self:
            charge.amount_display = (
                charge._format_amount(charge.amount) if charge.currency_id else False
            )
            charge.expiry_display = charge._format_expiry()

    # ------------------------------------------------------------------ helpers

    def _format_amount(self, amount, currency=None):
        currency = currency or self.currency_id
        return format_amount(self.env, amount, currency)

    def _format_expiry(self, with_time=True):
        """R42.4: the expiry in the charge's time zone."""
        self.ensure_one()
        if not self.expiry_date:
            return False
        tz = self._charge_tz()
        local = pytz.utc.localize(self.expiry_date).astimezone(tz)
        lang = self.env["res.lang"]._get_data(code=self.env.lang or "en_US")
        date_format = (lang and lang.date_format) or "%m/%d/%Y"
        if not with_time:
            return local.strftime(date_format)
        return self.env._(
            "Expires on %(date)s at %(time)s (%(tz)s time)",
            date=local.strftime(date_format),
            time=local.strftime("%H:%M"),
            tz=tz.zone,
        )

    def _charge_tz(self):
        try:
            return pytz.timezone(self.tz or self.user_id.tz or "UTC")
        except pytz.UnknownTimeZoneError:
            return pytz.utc

    def _get_source_record(self):
        """The record the charge was started from (a contact or an invoice
        here; orders and opportunities in steps 2 and 3)."""
        self.ensure_one()
        if not self.source_model or not self.source_id:
            return None
        if self.source_model not in self.env:
            return None
        return self.env[self.source_model].sudo().browse(self.source_id).exists()

    def _charge_is_invoice_charge(self):
        """A charge whose transactions pay an invoice (section 0.3)."""
        self.ensure_one()
        return bool(self.invoice_id)

    def _charge_is_document_charge(self):
        """Document charge (Terms): an invoice here; orders in step 2."""
        self.ensure_one()
        return self._charge_is_invoice_charge()

    def _charge_is_without_order(self):
        """Charge without order (Terms): no invoice; step 2 adds orders."""
        self.ensure_one()
        return not self._charge_is_document_charge()

    def _get_document_label(self):
        """R42.2: the document's number, for document charges."""
        self.ensure_one()
        if self.invoice_id:
            return self.env._("Invoice %(number)s", number=self.invoice_id.sudo().name)
        return False

    def _get_note_records(self):
        """The records that get the notes "on the source" (R10, R71). Step 3
        adds the opportunity."""
        self.ensure_one()
        records = []
        source = self._get_source_record()
        if source is not None and source and hasattr(source, "message_post"):
            records.append(source)
        return records

    def _get_accounting_user(self):
        """R101: the accounting contact."""
        self.ensure_one()
        return self.company_id.charge_accounting_user_id or self.user_id

    def _internal_lang(self):
        self.ensure_one()
        return self.user_id.lang or self.company_id.partner_id.lang or self.env.lang

    def _in_internal_lang(self):
        return self.with_context(lang=self._internal_lang())

    def _invoice_lang(self, partner=None):
        """The language in which the charge's invoices are made and posted:
        the customer's, as Community writes an invoice made by hand, else
        the company's. Whoever processes the payment (a salesperson, a
        provider's notification, a scheduled action) does not change it.
        The charge's own messages and tasks use `_internal_lang`."""
        self.ensure_one()
        partner = (partner or self.partner_id).sudo()
        return partner.lang or self.company_id.partner_id.lang or self._internal_lang()

    def _write_internal(self, vals):
        """Write fields that users may not change themselves (R11)."""
        return self.sudo().with_context(charge_internal_write=True).write(vals)

    def _get_charge_sequence(self):
        """R10: a per-company sequence COB/<year>/<5 digits>."""
        self.ensure_one()
        sequence_model = self.env["ir.sequence"].sudo()
        sequence = sequence_model.search(
            [
                ("code", "=", "payment.charge.request"),
                ("company_id", "=", self.company_id.id),
            ],
            limit=1,
        )
        if not sequence:
            sequence = sequence_model.create(
                {
                    "name": f"Charges ({self.company_id.name})",
                    "code": "payment.charge.request",
                    "prefix": "COB/%(range_year)s/",
                    "padding": 5,
                    "use_date_range": True,
                    "company_id": self.company_id.id,
                }
            )
        return sequence

    # ------------------------------------------------------------------ ORM

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals.setdefault("access_key", new_access_key())
        charges = super().create(vals_list)
        for charge in charges:
            if charge.name in (False, "/"):
                charge.sudo().name = charge._get_charge_sequence().next_by_id()
            if charge.invoice_id and charge.invoice_id not in charge.charge_invoice_ids:
                charge.sudo().charge_invoice_ids = [(4, charge.invoice_id.id)]
            if charge.user_id:
                charge.message_subscribe(partner_ids=charge.user_id.partner_id.ids)
        return charges

    def write(self, vals):
        if not self.env.su and not self.env.context.get("charge_internal_write"):
            forbidden = {
                name
                for name in vals
                if name not in WRITABLE_FIELDS
                and not name.startswith(("message_", "activity_", "website_message"))
            }
            if forbidden:
                raise UserError(
                    self.env._(
                        "Only the expiry, the salesperson and the reminders of a "
                        "charge can be changed. Create a new charge to ask for "
                        "something else."
                    )
                )
        if "expiry_date" in vals:
            self._check_expiry_change(vals["expiry_date"])
            old = {charge.id: charge.expiry_date for charge in self}
        res = super().write(vals)
        if "expiry_date" in vals:
            for charge in self:
                if old[charge.id] != charge.expiry_date:
                    charge._after_expiry_change(old[charge.id])
        if vals.get("user_id"):
            # R70: a new salesperson follows the charge.
            self.message_subscribe(partner_ids=self.user_id.partner_id.ids)
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_superuser(self):
        if not self.env.su:
            raise UserError(
                self.env._("Charges cannot be deleted; cancel them instead.")
            )

    def _check_expiry_change(self, value):
        """R26, R7.5."""
        value = fields.Datetime.to_datetime(value)
        for charge in self:
            if charge.state in CLOSED_STATES:
                raise UserError(
                    self.env._(
                        "The expiry of a paid, refunded or cancelled charge cannot "
                        "be changed."
                    )
                )
        if value and value <= fields.Datetime.now():
            raise ValidationError(self.env._("The expiry date has already passed."))

    def _after_expiry_change(self, old_value):
        self.ensure_one()
        charge = self._in_internal_lang()
        none = charge.env._("none")
        old_text = none
        if old_value:
            old_text = charge._format_dt(old_value)
        new_text = charge._format_dt(self.expiry_date) if self.expiry_date else none
        self._write_internal({"expired_notified": False})
        self.message_post(
            body=charge.env._(
                "Expiry changed from %(old)s to %(new)s.", old=old_text, new=new_text
            ),
            subtype_xmlid="mail.mt_note",
        )

    def _format_dt(self, value):
        tz = self._charge_tz()
        local = pytz.utc.localize(value).astimezone(tz)
        lang = self.env["res.lang"]._get_data(code=self.env.lang or "en_US")
        date_format = (lang and lang.date_format) or "%m/%d/%Y"
        return f"{local.strftime(date_format)} {local.strftime('%H:%M')}"

    # ------------------------------------------------------------------ notes

    def _post_event(self, text, subtype_key=None, note_on_source=False):
        """R71: post an event on the charge, and as a note on the source."""
        self.ensure_one()
        subtype = SUBTYPES.get(subtype_key) if subtype_key else "mail.mt_note"
        message = self.sudo().message_post(
            body=text, subtype_xmlid=subtype, message_type="notification"
        )
        if note_on_source:
            self._post_source_note(text)
        return message

    def _post_source_note(self, text):
        self.ensure_one()
        body = f"{self.name} — {text}"
        author = self.env.user.partner_id if not self.env.user._is_public() else None
        for record in self._get_note_records():
            record.sudo().message_post(
                body=body,
                subtype_xmlid="mail.mt_note",
                message_type="comment",
                author_id=author.id if author else None,
            )

    def _schedule_todo(self, user, summary, record=None):
        """A Community "To-Do" activity due today."""
        self.ensure_one()
        record = (record or self).sudo()
        if self.env.user.share:
            # A signed-out customer's payment runs as Community's public
            # user; users of other companies cannot read it as the
            # activity's author, so the superuser makes the activity.
            record = record.with_user(SUPERUSER_ID)
        return record.with_context(mail_activity_quick_update=True).activity_schedule(
            "mail.mail_activity_data_todo",
            date_deadline=fields.Date.context_today(self),
            summary=summary,
            user_id=(user or self.user_id or self.env.user).id,
        )

    def _schedule_accounting_todo(self, summary):
        """R101: an activity for the accounting contact."""
        self.ensure_one()
        return self._schedule_todo(self._get_accounting_user(), summary)

    # ------------------------------------------------------------------ sharing

    def _mark_shared(self, channel_code):
        """R20: shared sets the first share time, adds the channel, and turns
        "Created" into "Sent". Step 4 calls it with `whatsapp`."""
        channel = (
            self.env["payment.charge.share.channel"]
            .sudo()
            .search([("code", "=", channel_code)], limit=1)
        )
        for charge in self:
            vals = {}
            if not charge.shared_date:
                vals["shared_date"] = fields.Datetime.now()
            if channel and channel not in charge.share_channel_ids:
                vals["share_channel_ids"] = [(4, channel.id)]
            if vals:
                charge._write_internal(vals)
        return True

    def action_link_copied(self):
        """R20: copying the link counts as sharing it (channel "Link")."""
        self.check_access("write")
        self._mark_shared("link")
        return True

    def action_show_qr(self):
        """R20.2: the QR code alone, full screen."""
        self.ensure_one()
        self.check_access("write")
        self._mark_shared("link")
        return {
            "type": "ir.actions.act_url",
            "url": f"/payment_charge_request/qr/{self.id}",
            "target": "new",
        }

    def action_share(self):
        """R20: the "Share" dialog for an existing charge."""
        self.ensure_one()
        wizard = self.env["payment.charge.request.wizard"].create(
            {
                "step": "share",
                "charge_id": self.id,
                "partner_id": self.partner_id.id,
                "company_id": self.company_id.id,
                "currency_id": self.currency_id.id,
                "amount": self.amount,
                "description": self.description,
            }
        )
        return wizard._reopen()

    def _mail_composer_action(self, template_xmlid, mode):
        self.ensure_one()
        template = self.env.ref(template_xmlid)
        return {
            "type": "ir.actions.act_window",
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {
                "default_model": self._name,
                "default_res_ids": self.ids,
                "default_template_id": template.id,
                "default_composition_mode": "comment",
                "default_email_layout_xmlid": "mail.mail_notification_light",
                "charge_mail_mode": mode,
                "force_email": True,
            },
        }

    def action_send_email(self):
        """R21: the mail composer with the request template."""
        self.ensure_one()
        self.check_access("write")
        if not self.partner_id.email:
            raise UserError(self.env._("The customer has no email address."))
        return self._mail_composer_action(
            "payment_charge_request.mail_template_charge_request", "share"
        )

    def action_send_reminder(self):
        """R75: the composer with the reminder template."""
        self.ensure_one()
        self.check_access("write")
        if self.state not in ("sent", "opened", "partial", "expired"):
            raise UserError(
                self.env._(
                    "Reminders can only be sent for charges waiting for payment."
                )
            )
        if not self.partner_id.email:
            raise UserError(self.env._("The customer has no email address."))
        return self._mail_composer_action(
            "payment_charge_request.mail_template_charge_reminder", "reminder"
        )

    def message_post(self, **kwargs):
        mode = self.env.context.get("charge_mail_mode")
        message = super().message_post(**kwargs)
        if mode == "share":
            # R21: sending the request by email shares the charge.
            self._mark_shared("email")
        elif mode == "reminder":
            self._count_reminder()
        return message

    def _count_reminder(self):
        for charge in self:
            charge._write_internal(
                {
                    "last_reminder_date": fields.Datetime.now(),
                    "reminder_count": charge.reminder_count + 1,
                }
            )

    def action_regenerate_key(self):
        """R30: a new key; the old link then behaves as unknown."""
        self.check_access("write")
        for charge in self:
            if charge.state in CLOSED_STATES:
                raise UserError(
                    self.env._(
                        "A paid, refunded or cancelled charge cannot get a new link."
                    )
                )
            charge._write_internal({"access_key": new_access_key()})
            charge.message_post(
                body=charge._in_internal_lang().env._(
                    "A new payment link was made; the previous one no longer works."
                ),
                subtype_xmlid="mail.mt_note",
            )
        return True

    # ------------------------------------------------------------------ cancel

    def action_open_cancel(self):
        self.ensure_one()
        self.check_access("write")
        self._check_can_cancel()
        return {
            "type": "ir.actions.act_window",
            "res_model": "payment.charge.cancel.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_charge_id": self.id},
        }

    def _check_can_cancel(self):
        for charge in self:
            currency = charge.currency_id
            if (
                charge.state not in ("issued", "sent", "opened", "expired")
                or currency.compare_amounts(charge.amount_net, 0) != 0
                or currency.compare_amounts(charge.amount_in_progress, 0) != 0
            ):
                raise UserError(
                    self.env._(
                        "A charge with payments received or in progress cannot be "
                        "cancelled."
                    )
                )

    def action_cancel(self, reason=None):
        """R80."""
        self.check_access("write")
        self._check_can_cancel()
        for charge in self:
            charge._do_cancel(reason)
        return True

    def _do_cancel(self, reason=None, user=None):
        self.ensure_one()
        user = user or self.env.user
        self._write_internal(
            {
                "is_cancelled": True,
                "cancel_date": fields.Datetime.now(),
                "cancel_user_id": user.id,
                "cancel_reason": reason or False,
            }
        )
        charge = self._in_internal_lang()
        text = charge.env._(
            "Charge cancelled by %(user)s. Reason: %(reason)s",
            user=user.name,
            reason=reason or "—",
        )
        self._post_event(text, note_on_source=True)

    # ------------------------------------------------------------------ public page

    @api.model
    def _get_by_key(self, key):
        """R30, R100d: the one charge whose key matches, as superuser."""
        if not key or not isinstance(key, str) or len(key) > 64:
            return self.browse()
        return self.sudo().search([("access_key", "=", key)], limit=1)

    def _get_offered_providers(self, amount=None):
        """R41: the providers a visitor is offered, as superuser."""
        self.ensure_one()
        amount = self.amount_payable if amount is None else amount
        return self._get_compatible_providers_for(
            self.company_id,
            self.partner_id,
            amount,
            self.currency_id,
            self.provider_ids,
        )

    @api.model
    def _get_compatible_providers_for(
        self, company, partner, amount, currency, restrict=None
    ):
        public_user = self.env.ref("base.public_user")
        providers = (
            self.env["payment.provider"]
            .with_user(public_user)
            .sudo()
            ._get_compatible_providers(
                company.id, partner.id, amount, currency_id=currency.id
            )
        )
        if restrict:
            providers = providers.filtered(lambda p: p in restrict)
        return providers.sudo().with_user(self.env.user)

    @api.model
    def _get_offered_methods(self, providers, partner, currency):
        public_user = self.env.ref("base.public_user")
        return (
            self.env["payment.method"]
            .with_user(public_user)
            .sudo()
            ._get_compatible_payment_methods(
                providers.ids, partner.id, currency_id=currency.id
            )
        )

    def _get_partial_bounds(self):
        """R43: minimum and maximum a customer may pay now."""
        self.ensure_one()
        payable = self.amount_payable
        currency = self.currency_id
        minimum = self.min_partial_amount or currency.rounding
        if currency.compare_amounts(minimum, payable) > 0:
            minimum = payable
        return minimum, payable

    def _get_page_state(self):
        """R44: the key of the state block shown instead of the form, or
        False when the form is shown."""
        self.ensure_one()
        currency = self.currency_id
        payable_zero = currency.compare_amounts(self.amount_payable, 0) <= 0
        if self.state in PAID_STATES:
            return "paid"
        if payable_zero and currency.compare_amounts(self.amount_in_progress, 0) > 0:
            return "in_progress"
        if self.is_cancelled:
            return "cancelled"
        if self.is_expired and not payable_zero:
            return "expired"
        if payable_zero:
            return "paid"
        if not self._get_offered_providers():
            return "no_provider"
        return False

    def _get_page_state_text(self, page_state):
        self.ensure_one()
        company = self.company_id.name
        texts = {
            "paid": self.env._("This charge is paid. Thank you."),
            "in_progress": self.env._(
                "We received your payment and it is being confirmed. "
                "There is no need to pay again."
            ),
            "cancelled": self.env._(
                "This charge was cancelled. If in doubt, contact %(company)s.",
                company=company,
            ),
            "expired": self.env._(
                "This charge expired on %(date)s. Ask %(company)s for a new link.",
                date=self._format_expiry(with_time=False) or "",
                company=company,
            ),
            "no_provider": self.env._(
                "No payment method is available for this charge. Contact %(company)s.",
                company=company,
            ),
        }
        return texts.get(page_state)

    def _get_summary_values(self, providers=None):
        """R42 items 1-5, shared by the page and the wizard's preview (R9)."""
        self.ensure_one()
        providers = self._get_offered_providers() if providers is None else providers
        return self.env["payment.charge.request.wizard"]._summary_values(
            company=self.company_id,
            reference=self.name,
            description=self.description,
            document=self._get_document_label(),
            amount=self.amount,
            currency=self.currency_id,
            expiry=self._format_expiry(),
            net=self.amount_net
            if self.currency_id.compare_amounts(self.amount_net, 0) > 0
            else None,
            payable=self.amount_payable,
            test_mode=any(p.state == "test" for p in providers),
        )

    def _register_opening(self):
        """R47: count an opening."""
        self.ensure_one()
        now = fields.Datetime.now()
        first = not self.open_count
        vals = {"last_open_date": now, "open_count": self.open_count + 1}
        if first:
            vals["first_open_date"] = now
        self._write_internal(vals)
        if first:
            charge = self._in_internal_lang()
            self._post_event(
                charge.env._("The customer opened the payment link."), "opened"
            )

    def _prepare_transaction_values(self):
        """R46: the links of a new transaction. Step 2 adds the order."""
        self.ensure_one()
        values = {"charge_request_id": self.id}
        if self.invoice_id:
            values["invoice_ids"] = [(6, 0, self.invoice_id.ids)]
        return values

    # ------------------------------------------------------------------ payments

    def _on_transaction_state(self, transactions):
        """R49, R71: messages of transactions that are not (yet) done."""
        self.ensure_one()
        charge = self._in_internal_lang()
        env = charge.env
        for tx in transactions:
            method = tx._charge_method_name()
            amount = self._format_amount(abs(tx.amount), tx.currency_id)
            if tx.operation == "refund":
                continue
            if tx.state in ("pending", "authorized"):
                self._post_event(
                    env._(
                        "Payment of %(amount)s in progress with %(method)s.",
                        amount=amount,
                        method=method,
                    ),
                    "in_progress",
                )
            elif tx.state in ("cancel", "error"):
                self._post_event(
                    env._(
                        "Payment not completed with %(method)s: %(reason)s",
                        method=method,
                        reason=tx.state_message
                        or dict(tx._fields["state"]._description_selection(env)).get(
                            tx.state
                        ),
                    ),
                    "failed",
                )

    def _on_transaction_done(self, tx):
        """R49: after Community's post-processing of a done transaction.

        Runs in a savepoint: a failure never undoes the payment; it is logged
        and turned into an activity for the accounting contact.
        """
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                if tx.operation == "refund":
                    self._after_refund_done(tx)
                else:
                    self._after_payment_done(tx)
        except Exception as error:  # pylint: disable=broad-except
            _logger.exception(
                "Charge %s: processing of %s failed", self.name, tx.reference
            )
            self._schedule_accounting_todo(
                self._in_internal_lang().env._(
                    "Processing of the payment %(tx)s of charge %(ref)s failed: "
                    "%(error)s",
                    tx=tx.reference,
                    ref=self.name,
                    error=str(error),
                )
            )

    def _after_payment_done(self, tx):
        charge = self._in_internal_lang()
        env = charge.env
        self.invalidate_recordset()
        now = fields.Datetime.now()
        vals = {}
        if not self.first_payment_date:
            vals["first_payment_date"] = now
        became_paid = self.state == "paid" and not self.paid_date
        if became_paid:
            vals["paid_date"] = now
        if self.is_cancelled and not self.paid_after_cancel:
            vals["paid_after_cancel"] = True
        if vals:
            self._write_internal(vals)
        method = tx._charge_method_name()
        amount = charge._format_amount(tx.amount, tx.currency_id)
        # R71.
        if self.state == "paid":
            text = env._(
                "Charge paid: %(amount)s with %(method)s.", amount=amount, method=method
            )
            self._post_event(text, "paid", note_on_source=True)
        else:
            text = env._(
                "Payment received: %(amount)s with %(method)s. Pending: %(pending)s.",
                amount=amount,
                method=method,
                pending=charge._format_amount(self.amount_payable),
            )
            self._post_event(text, "received", note_on_source=True)
        # Section E: its invoices are in the customer's language
        # (`_invoice_lang`), its messages in the salesperson's.
        self._apply_invoice_policy(tx)
        # R74.
        if self.company_id.charge_customer_receipt and self._charge_send_receipt():
            self._send_receipt(tx)
        # R76.
        if became_paid and self.company_id.charge_paid_activity:
            self._schedule_todo(
                self.user_id,
                env._("Charge %(ref)s paid: follow up.", ref=self.name),
                record=self._get_paid_activity_record(),
            )
        # R84.
        if self.is_overpaid:
            self._schedule_accounting_todo(
                env._(
                    "Charge %(ref)s overpaid by %(excess)s: check the refund.",
                    ref=self.name,
                    excess=charge._format_amount(self.amount_net - self.amount),
                )
            )
        # R85.
        if self.is_cancelled:
            self._schedule_accounting_todo(
                env._(
                    "Payment received on the cancelled charge %(ref)s.", ref=self.name
                )
            )
        self._charge_after_payment_hooks(tx, became_paid)

    def _charge_after_payment_hooks(self, tx, became_paid):
        """Step 3 (R91, R92) runs here."""
        return

    def _get_paid_activity_record(self):
        """R76: the opportunity when the charge has one (step 3)."""
        self.ensure_one()
        return self

    def _charge_send_receipt(self):
        """R74: order charges (step 2) skip the receipt."""
        self.ensure_one()
        return bool(self.partner_id.email)

    def _send_receipt(self, tx):
        template = self.env.ref("payment_charge_request.mail_template_charge_receipt")
        self.with_context(charge_receipt_tx_id=tx.id).sudo().message_post_with_source(
            template,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

    def _get_receipt_transaction(self):
        """For the receipt template: the transaction being acknowledged."""
        self.ensure_one()
        tx_id = self.env.context.get("charge_receipt_tx_id")
        txs = self.sudo().transaction_ids
        tx = txs.filtered(lambda t: t.id == tx_id) if tx_id else txs.browse()
        if not tx:
            tx = txs.filtered(
                lambda t: t.state == "done" and t.operation != "refund"
            ).sorted("id")[-1:]
        return tx

    def _get_receipt_values(self):
        self.ensure_one()
        tx = self._get_receipt_transaction()
        date = tx.last_state_change or fields.Datetime.now()
        return {
            "amount": self._format_amount(tx.amount, tx.currency_id) if tx else "",
            "method": tx._charge_method_name() if tx else "",
            "date": self._format_dt(date),
            "reference": self.name,
            "pending": self._format_amount(self.amount_payable),
            "has_pending": self.currency_id.compare_amounts(self.amount_payable, 0) > 0,
        }

    def _after_refund_done(self, tx):
        charge = self._in_internal_lang()
        self._post_event(
            charge.env._(
                "Refund of %(amount)s recorded.",
                amount=charge._format_amount(abs(tx.amount), tx.currency_id),
            ),
            "refund",
            note_on_source=True,
        )
        self._notify_refund_on_invoice()

    def _after_external_refund(self, line):
        """R83: an external refund counts like a provider refund."""
        self.ensure_one()
        charge = self._in_internal_lang()
        self._post_event(
            charge.env._(
                "Refund of %(amount)s recorded.",
                amount=charge._format_amount(line.amount),
            ),
            "refund",
            note_on_source=True,
        )
        self._notify_refund_on_invoice()

    def _notify_refund_on_invoice(self):
        """R86."""
        self.ensure_one()
        payments = (
            self.sudo()
            .transaction_ids.filtered(
                lambda t: t.state == "done" and t.operation != "refund"
            )
            .payment_id
        )
        invoices = payments.reconciled_invoice_ids.filtered(
            lambda move: move.state == "posted"
        )
        if invoices:
            self._schedule_accounting_todo(
                self._in_internal_lang().env._(
                    "Refund on charge %(ref)s: check whether a credit note is due.",
                    ref=self.name,
                )
            )

    # ------------------------------------------------------------------ section E

    def _apply_invoice_policy(self, tx):
        """R57-R59 for a done transaction that no invoice covers. Step 2
        overrides it for order charges (R57.2, R57.3)."""
        self.ensure_one()
        if tx.invoice_ids or self._charge_is_invoice_charge():
            return
        if not self._charge_is_without_order():
            return
        policy = self.company_id.charge_invoice_policy
        env = self._in_internal_lang().env
        if policy in ("auto_post", "auto_draft"):
            invoice = self._create_charge_invoice(
                tx.amount, transaction=tx, post=policy == "auto_post"
            )
            if invoice and policy == "auto_draft":
                self._schedule_accounting_todo(
                    env._(
                        "Review and post the invoice of charge %(ref)s.", ref=self.name
                    )
                )
        elif policy == "manual":
            self._schedule_todo(
                self.user_id,
                env._(
                    "Charge %(ref)s received without invoice: invoice it or assign "
                    "it to an order.",
                    ref=self.name,
                ),
            )

    def _create_charge_invoice(self, amount, transaction=None, post=True):
        """R57.1: an invoice whose total is exactly `amount`.

        Returns the invoice, or None when it could not be made (R60, R62).
        """
        self.ensure_one()
        env = self._in_internal_lang().env
        company = self.company_id
        product = company.charge_product_id
        if not product:
            self._schedule_accounting_todo(
                env._("The product of charges without order is missing in Settings.")
            )
            return None
        try:
            with self.env.cr.savepoint():
                invoice = self._build_charge_invoice(amount, product, transaction)
        except Exception as error:  # pylint: disable=broad-except
            _logger.warning("Charge %s: invoice not created: %s", self.name, error)
            self._schedule_accounting_todo(
                env._(
                    "The charge %(ref)s could not be invoiced: %(error)s",
                    ref=self.name,
                    error=self._error_text(error),
                )
            )
            return None
        if post:
            try:
                with self.env.cr.savepoint():
                    invoice.with_context(
                        lang=self._invoice_lang(), charge_skip_reconcile=True
                    ).action_post()
                    if transaction and transaction.payment_id:
                        self._reconcile_invoice_payments(
                            invoice, transaction.payment_id
                        )
            except Exception as error:  # pylint: disable=broad-except
                _logger.warning("Charge %s: invoice not posted: %s", self.name, error)
                self._schedule_accounting_todo(
                    env._(
                        "The charge %(ref)s could not be invoiced: %(error)s",
                        ref=self.name,
                        error=self._error_text(error),
                    )
                )
        return invoice

    @staticmethod
    def _error_text(error):
        return getattr(error, "args", None) and str(error.args[0]) or str(error)

    def _build_charge_invoice(self, amount, product, transaction=None):
        self.ensure_one()
        company = self.company_id
        AccountTax = self.env["account.tax"]
        currency = transaction.currency_id if transaction else self.currency_id
        partner = self.partner_id
        payment = transaction.payment_id if transaction else None
        date = (payment and payment.date) or fields.Date.context_today(self)
        move_model = (
            self.env["account.move"]
            .sudo()
            .with_company(company)
            .with_context(lang=self._invoice_lang())
        )
        fiscal_position = (
            self.env["account.fiscal.position"]
            .sudo()
            .with_company(company)
            ._get_fiscal_position(partner)
        )
        taxes = product.sudo().taxes_id.filtered(
            lambda tax: tax.company_id in company.parent_ids
            or tax.company_id == company
        )
        taxes = fiscal_position.map_tax(taxes) if fiscal_position else taxes
        rate = self.env["res.currency"]._get_conversion_rate(
            company.currency_id, currency, company, date
        )
        base_line = AccountTax._prepare_base_line_for_taxes_computation(
            None,
            product_id=product,
            tax_ids=taxes,
            price_unit=amount,
            quantity=1.0,
            currency_id=currency,
            rate=rate,
        )
        AccountTax._add_tax_details_in_base_lines([base_line], company)
        AccountTax._round_base_lines_tax_details([base_line], company)
        lines = AccountTax._prepare_down_payment_lines(
            [base_line],
            company,
            "fixed",
            amount,
            computation_key=f"charge,{self.id}",
        )
        label = f"{self.description} ({self.name})"
        line_vals = []
        for line in lines:
            line_vals.append(
                (
                    0,
                    0,
                    {
                        "product_id": product.id,
                        "name": label,
                        "quantity": line["quantity"] or 1.0,
                        "price_unit": line["price_unit"],
                        "tax_ids": [(6, 0, line["tax_ids"].ids)],
                        "extra_tax_data": AccountTax._export_base_line_extra_tax_data(
                            line
                        ),
                    },
                )
            )
        invoice = move_model.create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "currency_id": currency.id,
                "invoice_date": date,
                "date": date,
                "company_id": company.id,
                "fiscal_position_id": fiscal_position.id if fiscal_position else False,
                "invoice_origin": self.name,
                "invoice_line_ids": line_vals,
            }
        )
        self._write_internal({"charge_invoice_ids": [(4, invoice.id)]})
        if transaction:
            transaction.sudo().invoice_ids = [(4, invoice.id)]
        return invoice

    def _reconcile_invoice_payments(self, invoice, payments):
        """Reconcile a posted invoice with payments, oldest first (R57, R58)."""
        invoice = invoice.sudo()
        for payment in payments.sudo().sorted(lambda p: (p.date, p.id)):
            if invoice.currency_id.is_zero(invoice.amount_residual):
                break
            lines = (payment.move_id.line_ids + invoice.line_ids).filtered(
                lambda line: line.account_id.account_type == "asset_receivable"
                and not line.reconciled
                and line.parent_state == "posted"
            )
            accounts = lines.account_id
            for account in accounts:
                to_reconcile = lines.filtered(
                    lambda line, a=account: line.account_id == a
                )
                if to_reconcile.filtered(lambda line: line.move_id == invoice) and (
                    to_reconcile.filtered(lambda line: line.move_id != invoice)
                ):
                    to_reconcile.reconcile()

    def _unreconciled_payments(self):
        self.ensure_one()
        return self.sudo().payment_ids.filtered(
            lambda p: p.state != "cancel"
            and p.move_id.line_ids.filtered(
                lambda line: line.account_id.account_type == "asset_receivable"
                and not line.reconciled
            )
        )

    def action_create_invoice(self):
        """R63."""
        self.ensure_one()
        self._check_invoicing_user()
        if not self.can_create_invoice:
            raise UserError(self.env._("This charge has nothing left to invoice."))
        amount = self.currency_id.round(self.amount_net - self.amount_invoiced)
        product = self.company_id.charge_product_id
        if not product:
            raise UserError(
                self.env._(
                    "The product of charges without order is missing in Settings."
                )
            )
        invoice = self._build_charge_invoice(amount, product)
        return {
            "type": "ir.actions.act_window",
            "res_model": "account.move",
            "res_id": invoice.id,
            "view_mode": "form",
            "views": [(False, "form")],
        }

    def _check_invoicing_user(self):
        """R100b."""
        if not self.env.su and not self.env.user.has_group(
            "account.group_account_invoice"
        ):
            raise AccessError(
                self.env._("Only invoicing users can do this on a charge.")
            )
        self.check_access("read")

    # ------------------------------------------------------------------ refunds

    def action_refund(self):
        """R81: Community's refund wizard for one of the charge's payments."""
        self.ensure_one()
        self._check_invoicing_user()
        payments = self.refundable_payment_ids
        if not payments:
            raise UserError(self.env._("No payment of this charge can be refunded."))
        if len(payments) == 1:
            return self._refund_wizard_action(payments)
        return {
            "type": "ir.actions.act_window",
            "res_model": "payment.charge.refund.select",
            "view_mode": "form",
            "target": "new",
            "context": {"default_charge_id": self.id},
        }

    def _refund_wizard_action(self, payment):
        """Community's refund wizard, which reads the payment from the
        active record."""
        action = payment.action_refund_wizard()
        action["context"] = {
            "active_model": "account.payment",
            "active_id": payment.id,
            "active_ids": payment.ids,
        }
        return action

    def action_request_refund(self):
        """R82."""
        self.ensure_one()
        self.check_access("read")
        return {
            "type": "ir.actions.act_window",
            "res_model": "payment.charge.refund.request",
            "view_mode": "form",
            "target": "new",
            "context": {"default_charge_id": self.id},
        }

    def action_external_refund(self):
        """R83."""
        self.ensure_one()
        self._check_invoicing_user()
        return {
            "type": "ir.actions.act_window",
            "res_model": "payment.charge.external.refund",
            "view_mode": "form",
            "target": "new",
            "context": {"default_charge_id": self.id},
        }

    def action_view_invoices(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_out_invoice_type"
        )
        action["domain"] = [("id", "in", self.charge_invoice_ids.ids)]
        action["context"] = {"create": False}
        return action

    # ------------------------------------------------------------------ R87

    def _cancel_paid_elsewhere(self):
        """R87: the document was paid by other means."""
        for charge in self:
            currency = charge.currency_id
            if charge.state in CLOSED_STATES or charge.is_cancelled:
                continue
            if currency.compare_amounts(charge.amount_net, 0) != 0:
                continue
            if currency.compare_amounts(charge.amount_in_progress, 0) != 0:
                continue
            reason = charge._in_internal_lang().env._("Invoice paid by other means.")
            charge._do_cancel(reason, user=self.env.user)

    # ------------------------------------------------------------------ job

    @api.model
    def _cron_expire_and_remind(self):
        """R73: mark expired charges, then send due reminders."""
        now = fields.Datetime.now()
        expiring = self.sudo().search(
            [
                ("expiry_date", "!=", False),
                ("expiry_date", "<", now),
                ("expired_notified", "=", False),
                ("is_cancelled", "=", False),
                ("state", "not in", CLOSED_STATES),
            ]
        )
        if expiring:
            self.env.add_to_compute(self._fields["state"], expiring)
            expiring._recompute_recordset(["state"])
        for charge in expiring:
            charge._notify_expired()
        candidates = self.sudo().search(
            [
                ("state", "in", ("sent", "opened", "partial")),
                ("shared_date", "!=", False),
            ]
        )
        for charge in candidates:
            try:
                with self.env.cr.savepoint():
                    charge._process_reminders()
            except Exception:  # pylint: disable=broad-except
                _logger.exception("Charge %s: reminder failed", charge.name)

    def _notify_expired(self):
        self.ensure_one()
        if not (
            self.state == "expired" or (self.state == "partial" and self.is_expired)
        ):
            return
        self._write_internal({"expired_notified": True})
        env = self._in_internal_lang().env
        self._post_event(
            env._("The charge expired without full payment."),
            "expired",
            note_on_source=True,
        )
        if self.company_id.charge_expired_activity:
            self._schedule_todo(
                self.user_id,
                env._("Charge %(ref)s expired without payment.", ref=self.name),
            )

    def _reminder_offsets(self):
        days = []
        for part in (self.company_id.charge_reminder_days or "").split(","):
            part = part.strip()
            if part.isdigit() and int(part) > 0:
                days.append(int(part))
        return sorted(set(days))

    def _due_reminders(self, now=None):
        """R72: the reminder keys that are due and not used yet."""
        self.ensure_one()
        now = now or fields.Datetime.now()
        used = set(filter(None, (self.reminders_used or "").split(",")))
        due = []
        if self.shared_date:
            for days in self._reminder_offsets():
                if str(days) not in used and now >= self.shared_date + timedelta(
                    days=days
                ):
                    due.append(str(days))
        before = self.company_id.charge_reminder_before_expiry_days
        if (
            before
            and self.expiry_date
            and "before" not in used
            and now >= self.expiry_date - timedelta(days=before)
        ):
            due.append("before")
        return due

    def _mark_reminders_used(self, keys):
        used = [key for key in (self.reminders_used or "").split(",") if key]
        used += [key for key in keys if key not in used]
        self._write_internal({"reminders_used": ",".join(used)})

    def _process_reminders(self):
        self.ensure_one()
        now = fields.Datetime.now()
        due = self._due_reminders(now)
        if not due:
            return False
        # Items 1, 2 and 4 drop the reminder.
        if (
            not self.company_id.charge_reminder_auto
            or self.no_reminders
            or self.state not in ("sent", "opened", "partial")
            or self.is_expired
            or not self._charge_reminder_reachable()
        ):
            self._mark_reminders_used(due)
            return False
        # Items 3 and 5 keep it due.
        if self.currency_id.compare_amounts(self.amount_in_progress, 0) > 0:
            return False
        if self.last_reminder_date and now - self.last_reminder_date < timedelta(
            hours=20
        ):
            return False
        self._send_due_reminder()
        self._mark_reminders_used(due)
        return True

    def _charge_reminder_reachable(self):
        """R72 item 4: the customer can receive a reminder (an email here;
        step 4 adds WhatsApp, R99a)."""
        self.ensure_one()
        return bool(self.partner_id.email)

    def _send_due_reminder(self):
        """R72: one email. Step 4 sends it by WhatsApp too (R99a)."""
        self.ensure_one()
        template = self.env.ref("payment_charge_request.mail_template_charge_reminder")
        self.sudo().message_post_with_source(
            template, message_type="comment", subtype_xmlid="mail.mt_comment"
        )
        self._count_reminder()

    # ------------------------------------------------------------------ misc

    def _compute_display_name(self):
        for charge in self:
            charge.display_name = charge.name or self.env._("New charge")

    def _notify_html_amount(self):
        return html_escape(self.amount_display or "")
