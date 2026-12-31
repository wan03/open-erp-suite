# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64
from datetime import timedelta

from werkzeug.urls import url_encode

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare, float_is_zero
from odoo.tools.misc import formatLang

MANAGER_GROUP = "rental_return.group_rental_charge_manager"
INVOICE_GROUP = "account.group_account_invoice"
COUNTED_PAYMENT_STATES = ("in_process", "paid")


class RentalDeposit(models.Model):
    """R89: the refundable security deposit of a rental order."""

    _name = "rental.deposit"
    _description = "Security deposit"
    _inherit = ["portal.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "id desc"
    _check_company_auto = True

    name = fields.Char(
        string="Number", required=True, readonly=True, copy=False, default="/"
    )
    order_id = fields.Many2one(
        "sale.order",
        string="Order",
        required=True,
        readonly=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="order_id.company_id",
        store=True,
        index=True,
        precompute=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        compute="_compute_partner_id",
        store=True,
        precompute=True,
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        related="order_id.currency_id",
        store=True,
        precompute=True,
    )
    user_id = fields.Many2one(
        "res.users", string="Salesperson", related="order_id.user_id"
    )
    tax_treatment = fields.Selection(
        [
            ("guarantee", "Refundable guarantee"),
            ("fiscal_document", "Collection backed by a fiscal document"),
        ],
        string="Treatment when collected",
        required=True,
        readonly=True,
        default=lambda self: self.env.company.rental_tax_treatment_deposit,
        help="The legal setting the deposit was created under.",
    )
    amount_required = fields.Monetary(
        string="Required",
        compute="_compute_amount_required",
        store=True,
    )
    amount_required_settled = fields.Monetary(readonly=True, copy=False)
    amount_received = fields.Monetary(
        string="Received", compute="_compute_amounts", store=True
    )
    amount_outstanding = fields.Monetary(
        string="Outstanding", compute="_compute_amounts", store=True
    )
    amount_applied = fields.Monetary(
        string="Applied", compute="_compute_amounts", store=True
    )
    amount_refunded = fields.Monetary(
        string="Refunded", compute="_compute_amounts", store=True
    )
    amount_held = fields.Monetary(string="Held", compute="_compute_amounts", store=True)
    amount_difference = fields.Monetary(
        string="Difference borne by the company",
        readonly=True,
        copy=False,
        help="Part of the deposit that the settlement credit note did not give "
        "back, posted as an expense of the company.",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("requested", "Requested"),
            ("partial", "Partly collected"),
            ("paid", "Collected"),
            ("settled", "Settled"),
            ("cancel", "Cancelled"),
        ],
        string="Status",
        compute="_compute_amounts",
        store=True,
        index=True,
        tracking=True,
    )
    requested_at = fields.Datetime(string="Requested on", readonly=True, copy=False)
    settled_at = fields.Datetime(string="Settled on", readonly=True, copy=False)
    settle_date = fields.Date(string="Settlement date", readonly=True, copy=False)
    settle_note = fields.Text(string="Settlement note", readonly=True, copy=False)
    cancelled = fields.Boolean(readonly=True, copy=False)
    lock_count = fields.Integer(
        readonly=True,
        copy=False,
        help="Technical: written each time money is registered or settled, so "
        "that two concurrent operations on the deposit cannot both succeed.",
    )
    payment_ids = fields.One2many(
        "account.payment", "rental_deposit_id", string="Payments", readonly=True
    )
    move_ids = fields.One2many(
        "account.move", "rental_deposit_id", string="Documents", readonly=True
    )
    move_line_ids = fields.One2many(
        "account.move.line",
        "rental_deposit_id",
        string="Journal items",
        readonly=True,
    )
    transaction_ids = fields.One2many(
        "payment.transaction",
        "rental_deposit_id",
        string="Transactions",
        readonly=True,
    )
    application_ids = fields.One2many(
        "rental.deposit.application",
        "deposit_id",
        string="Applications",
        readonly=True,
    )
    receipt_payment_ids = fields.One2many(
        "account.payment",
        compute="_compute_receipts",
        string="Receipts",
    )
    receipt_count = fields.Integer(compute="_compute_receipts")
    invoice_count = fields.Integer(compute="_compute_invoice_count")
    settlement_attachment_id = fields.Many2one(
        "ir.attachment", string="Settlement statement", readonly=True, copy=False
    )
    payment_url = fields.Char(
        string="Payment link", compute="_compute_payment_url", compute_sudo=True
    )
    rental_ids = fields.Many2many(
        "sale.rental", string="Rentals", compute="_compute_rental_ids"
    )

    _order_uniq = models.Constraint(
        "UNIQUE(order_id)", "An order has only one security deposit."
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends("order_id.partner_invoice_id", "order_id.partner_id")
    def _compute_partner_id(self):
        for deposit in self:
            partner = deposit.order_id.partner_invoice_id or deposit.order_id.partner_id
            deposit.partner_id = partner.commercial_partner_id

    @api.depends(
        "order_id.rental_deposit_required", "settled_at", "amount_required_settled"
    )
    def _compute_amount_required(self):
        for deposit in self:
            deposit.amount_required = (
                deposit.amount_required_settled
                if deposit.settled_at
                else deposit.order_id.rental_deposit_required
            )

    def _rental_deposit_payment_amount(self, payment):
        """A payment's amount in the deposit's currency (R107)."""
        self.ensure_one()
        if payment.currency_id == self.currency_id:
            return payment.amount
        return payment.currency_id._convert(
            payment.amount, self.currency_id, self.company_id, payment.date
        )

    @api.depends(
        "amount_required",
        "tax_treatment",
        "requested_at",
        "settled_at",
        "cancelled",
        "payment_ids.state",
        "payment_ids.amount",
        "payment_ids.payment_type",
        "move_ids.state",
        "move_ids.amount_residual",
        "move_ids.amount_total",
        "application_ids.amount",
    )
    def _compute_amounts(self):
        """R89: received, outstanding, applied, refunded, held and the
        state."""
        for deposit in self:
            payments = deposit.payment_ids.filtered(
                lambda p: p.state in COUNTED_PAYMENT_STATES
            )
            inbound = sum(
                deposit._rental_deposit_payment_amount(p)
                for p in payments
                if p.payment_type == "inbound"
            )
            refunded = sum(
                deposit._rental_deposit_payment_amount(p)
                for p in payments
                if p.payment_type == "outbound"
            )
            if deposit.tax_treatment == "fiscal_document":
                # R89: the paid part of the deposit invoice(s)
                received = sum(
                    move.amount_total - move.amount_residual
                    for move in deposit.move_ids
                    if move.state == "posted" and move.rental_deposit_role == "invoice"
                ) - sum(
                    move.amount_total - move.amount_residual
                    for move in deposit.move_ids
                    if move.state == "posted" and move.rental_deposit_role == "decrease"
                )
            else:
                received = inbound
            applied = sum(deposit.application_ids.mapped("amount"))
            currency = deposit.currency_id
            rounding = currency.rounding if currency else 0.01
            held = received - applied - refunded
            if float_is_zero(held, precision_rounding=rounding):
                held = 0.0
            outstanding = max(deposit.amount_required - received, 0.0)
            if float_is_zero(outstanding, precision_rounding=rounding):
                outstanding = 0.0
            if deposit.cancelled:
                state = "cancel"
            elif deposit.settled_at:
                state = "settled"
            elif not deposit.requested_at:
                state = "draft"
            elif float_is_zero(received, precision_rounding=rounding):
                state = "requested"
            elif outstanding:
                state = "partial"
            else:
                state = "paid"
            if state in ("draft", "settled", "cancel"):
                outstanding = 0.0
            deposit.update(
                {
                    "amount_received": received,
                    "amount_refunded": refunded,
                    "amount_applied": applied,
                    "amount_held": held,
                    "amount_outstanding": outstanding,
                    "state": state,
                }
            )

    @api.depends("payment_ids.rental_deposit_receipt_seq")
    def _compute_receipts(self):
        for deposit in self:
            receipts = deposit.payment_ids.filtered(
                "rental_deposit_receipt_seq"
            ).sorted("rental_deposit_receipt_seq")
            deposit.receipt_payment_ids = receipts
            deposit.receipt_count = len(receipts)

    @api.depends("move_ids")
    def _compute_invoice_count(self):
        for deposit in self:
            deposit.invoice_count = len(deposit.move_ids)

    @api.depends("amount_outstanding", "access_token")
    def _compute_payment_url(self):
        for deposit in self:
            if deposit.id and deposit.amount_outstanding > 0:
                deposit.payment_url = deposit._rental_deposit_payment_link(
                    deposit.amount_outstanding
                )
            else:
                deposit.payment_url = False

    def _compute_rental_ids(self):
        for deposit in self:
            deposit.rental_ids = deposit.order_id._rental_return_rentals()

    def _compute_access_url(self):
        super()._compute_access_url()
        for deposit in self:
            deposit.access_url = deposit.order_id.access_url or "/my/orders"

    def _get_report_base_filename(self):
        self.ensure_one()
        return self.env._("Deposit %(name)s", name=self.name.replace("/", "-"))

    # ------------------------------------------------------------------
    # Create, lock, rights
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        orders = self.env["sale.order"].browse([v["order_id"] for v in vals_list])
        for vals, order in zip(vals_list, orders, strict=True):
            company = order.company_id
            if "tax_treatment" not in vals:
                company._rental_check_legal_setting("deposit")
                vals["tax_treatment"] = company.rental_tax_treatment_deposit
            if vals.get("name", "/") == "/":
                sequence = company.sudo().rental_deposit_sequence_id
                if not sequence:
                    company._rental_deposit_setup()
                    sequence = company.sudo().rental_deposit_sequence_id
                vals["name"] = sequence.with_company(company).next_by_id(
                    sequence_date=fields.Date.context_today(self)
                )
        return super().create(vals_list)

    def unlink(self):
        for deposit in self:
            if deposit.payment_ids or deposit.move_ids or deposit.requested_at:
                raise UserError(
                    self.env._(
                        "A requested deposit cannot be deleted. Cancel its "
                        "order instead."
                    )
                )
        return super().unlink()

    def _rental_deposit_lock(self):
        """Serialise operations that move money on the same deposit.

        The row is locked and written: a concurrent transaction that read the
        deposit before this one commits fails with a serialisation error
        (and is retried) instead of working on old amounts."""
        if not self.ids:
            return
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT id FROM rental_deposit WHERE id IN %s FOR NO KEY UPDATE",
            [tuple(self.ids)],
        )
        for deposit in self.sudo():
            deposit.lock_count += 1
        self.env.flush_all()
        self.invalidate_recordset()
        self.payment_ids.invalidate_recordset()
        self.move_ids.invalidate_recordset()

    def _rental_deposit_check_invoice_rights(self):
        if not self.env.su and not self.env.user.has_group(INVOICE_GROUP):
            raise AccessError(
                self.env._(
                    "Only users who can invoice can register or settle a deposit."
                )
            )

    def _rental_deposit_check_settle_rights(self):
        self._rental_deposit_check_invoice_rights()
        if not self.env.su and not self.env.user.has_group(MANAGER_GROUP):
            raise AccessError(
                self.env._(
                    "Only a charges and deposits manager of rentals can settle a "
                    "deposit."
                )
            )

    # ------------------------------------------------------------------
    # Request (R90, R97)
    # ------------------------------------------------------------------

    def _rental_deposit_request(self):
        for deposit in self:
            if deposit.requested_at:
                continue
            deposit.company_id._rental_deposit_account()
            deposit.requested_at = fields.Datetime.now()
            if deposit.tax_treatment == "fiscal_document":
                deposit._rental_deposit_sync_invoices()
            deposit.message_post(
                body=self.env._(
                    "Security deposit of %(amount)s requested for %(order)s.",
                    amount=formatLang(
                        self.env,
                        deposit.amount_required,
                        currency_obj=deposit.currency_id,
                    ),
                    order=deposit.order_id.name,
                )
            )
            if deposit.company_id.rental_deposit_send_request:
                deposit._rental_deposit_send(
                    "rental_deposit.mail_template_rental_deposit_request"
                )

    def _rental_deposit_send(self, template_xmlid, attachments=None):
        """Email the customer, logged in the deposit's chatter."""
        self.ensure_one()
        template = self.env.ref(template_xmlid, raise_if_not_found=False)
        if not template or not self.partner_id:
            return
        deposit = self.sudo()
        subject = template._render_field("subject", deposit.ids, compute_lang=True)[
            deposit.id
        ]
        body = template._render_field("body_html", deposit.ids, compute_lang=True)[
            deposit.id
        ]
        deposit.message_post(
            subject=subject,
            body=body,
            partner_ids=deposit.partner_id.ids,
            attachment_ids=(attachments or self.env["ir.attachment"]).ids,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )

    def _rental_deposit_line_name(self):
        self.ensure_one()
        return self.env._(
            "Security deposit %(deposit)s — %(order)s",
            deposit=self.name,
            order=self.order_id.name,
        )

    def _rental_deposit_create_document(self, amount, move_type, role):
        """R97: a deposit invoice (or a credit note of a decrease), its line
        on the deposit account, posted."""
        # TODO(.fleet/questions.md, question 1): posted at once, so the
        # deposit account holds the invoice before it is paid.
        self.ensure_one()
        company = self.company_id
        account = company._rental_deposit_account()
        product = company.rental_deposit_product_id
        if not product:
            company._rental_deposit_setup()
            product = company.rental_deposit_product_id
        order = self.order_id
        fiscal_position = order.fiscal_position_id
        taxes = product.taxes_id.filtered(
            lambda t: t.company_id == company or company in t.company_id.child_ids
        )
        taxes = fiscal_position.map_tax(taxes) if fiscal_position else taxes
        journal = (
            self.env["account.journal"]
            .sudo()
            .search(
                [("company_id", "=", company.id), ("type", "=", "sale")],
                order="sequence, id",
                limit=1,
            )
        )
        move = (
            self.env["account.move"]
            .sudo()
            .with_company(company)
            .create(
                {
                    "move_type": move_type,
                    "partner_id": self.partner_id.id,
                    "currency_id": self.currency_id.id,
                    "company_id": company.id,
                    "journal_id": journal.id,
                    "fiscal_position_id": fiscal_position.id,
                    "invoice_origin": order.name,
                    "ref": self.name,
                    "invoice_date": fields.Date.context_today(self),
                    "rental_deposit_id": self.id,
                    "rental_deposit_role": role,
                    "invoice_line_ids": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "name": self._rental_deposit_line_name(),
                                "quantity": 1.0,
                                "price_unit": amount,
                                "tax_ids": [Command.set(taxes.ids)],
                                "account_id": account.id,
                                "rental_deposit_id": self.id,
                            }
                        )
                    ],
                }
            )
        )
        self._rental_deposit_set_total(move, amount)
        move.action_post()
        return move

    @api.model
    def _rental_deposit_set_total(self, move, total):
        """R97: set the unit price of the deposit line so that the document's
        total is ``total``, its taxes computed as included."""
        line = move.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )[:1]
        currency = move.currency_id
        rate = sum(
            tax.amount
            for tax in line.tax_ids.flatten_taxes_hierarchy()
            if tax.amount_type == "percent" and not tax.price_include
        )
        price = currency.round(total / (1.0 + rate / 100.0))
        line.price_unit = price
        for _attempt in range(3):
            difference = total - move.amount_total
            if float_is_zero(difference, precision_rounding=currency.rounding):
                break
            line.price_unit = (
                currency.round(line.price_unit + difference / (1.0 + rate / 100.0))
                or line.price_unit + difference
            )

    def _rental_deposit_invoiced(self):
        self.ensure_one()
        posted = self.move_ids.filtered(lambda m: m.state == "posted")
        return sum(
            posted.filtered(lambda m: m.rental_deposit_role == "invoice").mapped(
                "amount_total"
            )
        ) - sum(
            posted.filtered(lambda m: m.rental_deposit_role == "decrease").mapped(
                "amount_total"
            )
        )

    def _rental_deposit_sync_invoices(self):
        """R97: under "fiscal document", the deposit invoices follow the
        required amount: a new invoice for an increase, a credit note for a
        decrease."""
        for deposit in self:
            if (
                deposit.tax_treatment != "fiscal_document"
                or not deposit.requested_at
                or deposit.state in ("settled", "cancel")
            ):
                continue
            difference = deposit.amount_required - deposit._rental_deposit_invoiced()
            compare = float_compare(
                difference, 0.0, precision_rounding=deposit.currency_id.rounding
            )
            if compare > 0:
                deposit._rental_deposit_create_document(
                    difference, "out_invoice", "invoice"
                )
            elif compare < 0:
                credit = deposit._rental_deposit_create_document(
                    -difference, "out_refund", "decrease"
                )
                deposit._rental_deposit_reconcile_open(credit)

    def _rental_deposit_reconcile_open(self, credit):
        """Reconcile a decrease credit note with the open deposit invoices."""
        self.ensure_one()
        invoices = self.move_ids.filtered(
            lambda m: m.state == "posted"
            and m.rental_deposit_role == "invoice"
            and m.amount_residual > 0
        )
        lines = (credit | invoices).line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
            and not line.reconciled
        )
        for account in lines.account_id:
            lines.filtered(lambda line, a=account: line.account_id == a).reconcile()

    # ------------------------------------------------------------------
    # Payments and receipts (R91, R95, R98)
    # ------------------------------------------------------------------

    def _rental_deposit_open_invoices(self):
        self.ensure_one()
        return self.move_ids.filtered(
            lambda m: m.state == "posted"
            and m.rental_deposit_role == "invoice"
            and m.amount_residual > 0
        )

    def _rental_deposit_check_can_receive(self):
        self.ensure_one()
        if self.state in ("draft", "settled", "cancel"):
            raise UserError(
                self.env._(
                    "The deposit %(deposit)s cannot receive payments in its "
                    "current state.",
                    deposit=self.name,
                )
            )

    def _rental_deposit_register_payment(
        self, journal, method_line, amount, date, memo=False
    ):
        """R91, R99: a staff payment of the deposit, posted."""
        self.ensure_one()
        self._rental_deposit_check_invoice_rights()
        self._rental_deposit_lock()
        self._rental_deposit_check_can_receive()
        if (
            float_compare(amount, 0.0, precision_rounding=self.currency_id.rounding)
            <= 0
        ):
            raise UserError(self.env._("The amount must be above 0."))
        memo = memo or self.env._(
            "Deposit %(deposit)s — %(order)s",
            deposit=self.name,
            order=self.order_id.name,
        )
        if self.tax_treatment == "fiscal_document":
            payments = self._rental_deposit_pay_invoices(
                journal, method_line, amount, date, memo
            )
        else:
            account = self.company_id._rental_deposit_account()
            payments = (
                self.env["account.payment"]
                .sudo()
                .with_context(force_payment_move=True)
                .create(
                    {
                        "payment_type": "inbound",
                        "partner_type": "customer",
                        "partner_id": self.partner_id.id,
                        "amount": amount,
                        "currency_id": self.currency_id.id,
                        "date": date,
                        "journal_id": journal.id,
                        "payment_method_line_id": method_line.id,
                        "memo": memo,
                        "destination_account_id": account.id,
                        "company_id": self.company_id.id,
                        "rental_deposit_id": self.id,
                    }
                )
            )
            payments.action_post()
        self._rental_deposit_on_payment(payments)
        return payments

    def _rental_deposit_pay_invoices(self, journal, method_line, amount, date, memo):
        """R91 under "fiscal document": Community's "Register Payment" on the
        deposit invoice(s)."""
        invoices = self._rental_deposit_open_invoices()
        if not invoices:
            raise UserError(
                self.env._(
                    "The deposit %(deposit)s has no open invoice to pay.",
                    deposit=self.name,
                )
            )
        wizard = (
            self.env["account.payment.register"]
            .sudo()
            .with_context(active_model="account.move", active_ids=invoices.ids)
            .create(
                {
                    "journal_id": journal.id,
                    "payment_method_line_id": method_line.id,
                    "amount": amount,
                    "currency_id": self.currency_id.id,
                    "payment_date": date,
                    "communication": memo,
                    "group_payment": True,
                    "payment_difference_handling": "open",
                }
            )
        )
        payments = wizard.with_context(force_payment_move=True)._create_payments()
        payments.rental_deposit_id = self
        return payments

    def _rental_deposit_on_payment(self, payments):
        """R98: number the receipt of each payment received, attach it to the
        deposit and email it."""
        self.ensure_one()
        payments = payments.filtered(
            lambda p: p.payment_type == "inbound" and not p.rental_deposit_receipt_seq
        )
        if not payments:
            return
        self._rental_deposit_lock()
        last = max(self.payment_ids.mapped("rental_deposit_receipt_seq") or [0])
        for payment in payments.sorted("id"):
            last += 1
            payment.sudo().write(
                {
                    "rental_deposit_receipt_seq": last,
                    "rental_deposit_receipt_number": f"{self.name}-{last}",
                }
            )
        attachments = self.env["ir.attachment"]
        for payment in payments:
            attachments |= self._rental_deposit_attach_report(
                "rental_deposit.action_report_rental_deposit_receipt",
                payment,
                self.env._(
                    "Deposit receipt %(number)s",
                    number=payment.rental_deposit_receipt_number,
                ),
            )
            payment.sudo().rental_deposit_receipt_attachment_id = attachments[-1:]
        self.message_post(
            body=self.env._(
                "Deposit payment received: %(amounts)s.",
                amounts=", ".join(
                    formatLang(self.env, p.amount, currency_obj=p.currency_id)
                    for p in payments
                ),
            )
        )
        if self.company_id.rental_deposit_send_receipt:
            self._rental_deposit_send(
                "rental_deposit.mail_template_rental_deposit_receipt", attachments
            )

    def _rental_deposit_attach_report(self, report_xmlid, records, name):
        self.ensure_one()
        report = self.env.ref(report_xmlid).sudo()
        content, report_format = report._render(report_xmlid, records.ids)
        extension = "pdf" if report_format == "pdf" else "html"
        filename = "{}.{}".format(name.replace("/", "-"), extension)
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": filename,
                    "type": "binary",
                    "datas": base64.b64encode(content),
                    "res_model": self._name,
                    "res_id": self.id,
                    "mimetype": "application/pdf"
                    if extension == "pdf"
                    else "text/html",
                }
            )
        )
        attachment.generate_access_token()
        return attachment

    # ------------------------------------------------------------------
    # Online payment (R94)
    # ------------------------------------------------------------------

    def _rental_deposit_payment_query(self, amount):
        self.ensure_one()
        return {
            "rental_deposit_id": self.id,
            "amount": amount,
            "access_token": self._portal_ensure_token(),
            "currency_id": self.currency_id.id,
            "partner_id": self.partner_id.id,
            "company_id": self.company_id.id,
        }

    def _rental_deposit_payment_link(self, amount):
        self.ensure_one()
        base_url = self.get_base_url()
        query = url_encode(self._rental_deposit_payment_query(amount))
        return f"{base_url}/payment/pay?{query}"

    def _get_default_payment_link_values(self):
        """R94: the payment link asks for the outstanding amount, at most."""
        self.ensure_one()
        return {
            "currency_id": self.currency_id.id,
            "partner_id": self.partner_id.id,
            "amount": self.amount_outstanding,
            "amount_max": self.amount_outstanding,
        }

    def action_payment_link(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Generate a payment link"),
            "res_model": "payment.link.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"active_model": self._name, "active_id": self.id},
        }

    # ------------------------------------------------------------------
    # Settlement (R100 to R105)
    # ------------------------------------------------------------------

    def _rental_deposit_pending_rentals(self):
        self.ensure_one()
        order = self.order_id
        if order.state == "cancel":
            return self.env["sale.rental"]
        return order._rental_return_rentals().filtered(lambda r: r.qty_pending > 0)

    def _rental_deposit_check_settle(self):
        """R100, R101: when a deposit can be settled."""
        self.ensure_one()
        self._rental_deposit_check_settle_rights()
        if self.state in ("settled", "cancel", "draft") or self.amount_held <= 0:
            raise UserError(
                self.env._(
                    "The deposit %(deposit)s holds nothing to settle.",
                    deposit=self.name,
                )
            )
        order = self.order_id
        if self._rental_deposit_pending_rentals():
            raise UserError(
                self.env._(
                    "Some rented items of %(order)s have not been returned yet.",
                    order=order.name,
                )
            )
        if order.sudo().rental_charge_ids.filtered(lambda c: c.state == "draft"):
            raise UserError(
                self.env._(
                    "Review the pending charges of %(order)s before settling the "
                    "deposit.",
                    order=order.name,
                )
            )

    def _rental_deposit_uninvoiced_charges(self):
        self.ensure_one()
        return self.order_id.sudo().rental_charge_ids.filtered(
            lambda c: c.state == "confirmed" and c.amount > 0
        )

    def _rental_deposit_open_documents(self):
        """R101: the open customer documents of the same customer and
        company: the charge invoices of the order and its own invoices,
        oldest first."""
        self.ensure_one()
        order = self.order_id.sudo()
        moves = order.rental_charge_ids.invoice_line_id.move_id | order.invoice_ids
        moves = moves.filtered(
            lambda m: m.state == "posted"
            and m.move_type == "out_invoice"
            and m.company_id == self.company_id
            and m.commercial_partner_id == self.partner_id
            and m.currency_id == self.currency_id
            and m.amount_residual > 0
            and m.rental_deposit_id != self
        )
        return moves.sorted(lambda m: (m.invoice_date or m.date, m.id))

    def _rental_deposit_refund_transaction(self):
        """R101, R104: the transaction of the first deposit payment, when its
        provider can refund it."""
        self.ensure_one()
        payment = (
            self.payment_ids.filtered(
                lambda p: p.payment_type == "inbound"
                and p.state in COUNTED_PAYMENT_STATES
            )
            .sorted("id")[:1]
            .sudo()
        )
        tx = payment.payment_transaction_id
        if (
            tx
            and tx.state == "done"
            and tx.provider_id.support_refund
            in (
                "partial",
                "full_only",
            )
        ):
            return tx
        return self.env["payment.transaction"]

    def _rental_deposit_settlement_difference(self, date):
        """R103.4: the part of the amount held that the settlement credit
        note is expected not to give back. A localisation that removes taxes
        from late credit notes (l10n_do_ecf) overrides it, so that the
        wizard can show it before confirming."""
        self.ensure_one()
        return 0.0

    def _rental_deposit_settle(
        self,
        date,
        applications,
        journal=None,
        method_line=None,
        note=False,
        via_provider=False,
    ):
        """R101 to R104: apply the deposit to documents and return the rest.

        ``applications``: list of (move, amount)."""
        self.ensure_one()
        self._rental_deposit_check_settle_rights()
        self._rental_deposit_lock()
        self._rental_deposit_check_settle()
        currency = self.currency_id
        applications = [
            (move, currency.round(amount))
            for move, amount in applications
            if not float_is_zero(amount, precision_rounding=currency.rounding)
        ]
        allowed = self._rental_deposit_open_documents()
        for move, amount in applications:
            if move not in allowed:
                raise UserError(
                    self.env._(
                        "%(document)s is not an open document of this customer.",
                        document=move.display_name,
                    )
                )
            if amount < 0 or (
                float_compare(
                    amount, move.amount_residual, precision_rounding=currency.rounding
                )
                > 0
            ):
                raise UserError(
                    self.env._(
                        "The amount applied to %(document)s must be between 0 "
                        "and its amount due.",
                        document=move.display_name,
                    )
                )
        applied = sum(amount for _move, amount in applications)
        held = self.amount_held
        if float_compare(applied, held, precision_rounding=currency.rounding) > 0:
            raise UserError(self.env._("The amounts applied exceed the amount held."))
        refund = currency.round(held - applied)
        if refund > 0 and not via_provider and not (journal and method_line):
            raise UserError(self.env._("Choose how the rest is returned."))
        self.sudo().write({"settle_date": date, "settle_note": note})
        if self.tax_treatment == "fiscal_document":
            self._rental_deposit_settle_fiscal(date, applications)
        else:
            self._rental_deposit_settle_guarantee(date, applications)
        if refund > 0:
            if via_provider:
                self._rental_deposit_refund_by_provider(refund)
            else:
                self._rental_deposit_refund_payment(refund, date, journal, method_line)
        self._rental_deposit_try_close()
        return True

    def _rental_deposit_receivable_lines(self, moves):
        return moves.line_ids.filtered(
            lambda line: line.account_id.account_type == "asset_receivable"
            and not line.reconciled
            and line.parent_state == "posted"
        )

    def _rental_deposit_balance(self, amount, date):
        """An amount of the deposit's currency in the company's currency."""
        self.ensure_one()
        return self.currency_id._convert(
            amount, self.company_id.currency_id, self.company_id, date
        )

    def _rental_deposit_settle_guarantee(self, date, applications):
        """R102.1: Dr deposit account / Cr receivable for each amount
        applied, reconciled with its document."""
        self.ensure_one()
        if not applications:
            return
        account = self.company_id._rental_deposit_account()
        total = sum(amount for _move, amount in applications)
        lines = [
            Command.create(
                {
                    "name": self.env._(
                        "Deposit %(deposit)s applied", deposit=self.name
                    ),
                    "account_id": account.id,
                    "partner_id": self.partner_id.id,
                    "currency_id": self.currency_id.id,
                    "amount_currency": total,
                    "balance": self._rental_deposit_balance(total, date),
                    "rental_deposit_id": self.id,
                }
            )
        ]
        receivables = []
        for move, amount in applications:
            receivable = self._rental_deposit_receivable_lines(move)[:1]
            receivables.append(receivable)
            lines.append(
                Command.create(
                    {
                        "name": self.env._(
                            "Deposit %(deposit)s applied to %(document)s",
                            deposit=self.name,
                            document=move.name,
                        ),
                        "account_id": receivable.account_id.id,
                        "partner_id": self.partner_id.id,
                        "currency_id": self.currency_id.id,
                        "amount_currency": -amount,
                        "balance": -self._rental_deposit_balance(amount, date),
                    }
                )
            )
        entry = (
            self.env["account.move"]
            .sudo()
            .with_company(self.company_id)
            .create(
                {
                    "move_type": "entry",
                    "journal_id": self.company_id._rental_deposit_apply_journal().id,
                    "date": date,
                    "ref": self.env._(
                        "Deposit %(deposit)s — %(order)s",
                        deposit=self.name,
                        order=self.order_id.name,
                    ),
                    "company_id": self.company_id.id,
                    "rental_deposit_id": self.id,
                    "rental_deposit_role": "apply",
                    "line_ids": lines,
                }
            )
        )
        # The balance of the first line must equal the others exactly.
        entry.line_ids[0].balance = -sum(entry.line_ids[1:].mapped("balance"))
        entry.action_post()
        credit_lines = entry.line_ids[1:]
        for (move, amount), receivable, credit in zip(
            applications, receivables, credit_lines, strict=True
        ):
            (
                credit
                | self._rental_deposit_receivable_lines(move).filtered(
                    lambda line, a=receivable.account_id: line.account_id == a
                )
            ).reconcile()
            self._rental_deposit_record_application(move, amount, date, entry, True)

    def _rental_deposit_record_application(self, move, amount, date, entry, done):
        self.env["rental.deposit.application"].sudo().create(
            {
                "deposit_id": self.id,
                "move_id": move.id,
                "amount": amount,
                "date": date,
                "entry_id": entry.id,
                "reconciled": done,
            }
        )

    def _rental_deposit_settle_fiscal(self, date, applications):
        """R103: a credit note of the deposit invoice for the amount held,
        reconciled with each document applied; a company expense for what it
        does not give back."""
        self.ensure_one()
        partials = [
            (move, amount)
            for move, amount in applications
            if float_compare(
                amount,
                move.amount_residual,
                precision_rounding=self.currency_id.rounding,
            )
            < 0
        ]
        # TODO(.fleet/questions.md, question 2): one credit note cannot be
        # split at will between several partly applied documents; confirm
        # the limit or make one credit note per document.
        if len(partials) > 1:
            raise UserError(
                self.env._(
                    "With deposits backed by a fiscal document, only one "
                    "document can receive part of its amount due."
                )
            )
        held = self.amount_held
        invoice = self.move_ids.filtered(
            lambda m: m.state == "posted" and m.rental_deposit_role == "invoice"
        ).sorted("id")[:1]
        credit_note = invoice.sudo()._reverse_moves(
            [
                {
                    "date": date,
                    "invoice_date": date,
                    "ref": self.env._(
                        "Settlement of deposit %(deposit)s", deposit=self.name
                    ),
                    "rental_deposit_id": self.id,
                    "rental_deposit_role": "settlement",
                }
            ]
        )
        credit_note.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        ).rental_deposit_id = self
        if float_compare(
            credit_note.amount_total, held, precision_rounding=self.currency_id.rounding
        ):
            self._rental_deposit_set_total(credit_note, held)
        credit_note = self._rental_deposit_prepare_credit_note(credit_note, date)
        credit_note.action_post()
        difference = self.currency_id.round(held - credit_note.amount_total)
        sources = credit_note
        if difference > 0:
            sources |= self._rental_deposit_post_difference(difference, date)
        self.sudo().amount_difference = max(difference, 0.0)
        for move, amount in applications:
            done = (move, amount) not in partials
            if done:
                (
                    self._rental_deposit_receivable_lines(sources)
                    | self._rental_deposit_receivable_lines(move)
                ).reconcile()
            self._rental_deposit_record_application(
                move, amount, date, credit_note, done
            )

    def _rental_deposit_prepare_credit_note(self, credit_note, date):
        """Hook: a localisation may adapt the draft settlement credit note
        (R103.4, R124)."""
        return credit_note

    def _rental_deposit_post_difference(self, difference, date):
        """R103.4: Dr the differences account / Cr receivable."""
        self.ensure_one()
        company = self.company_id
        account = company.rental_deposit_difference_account_id
        if not account:
            raise UserError(
                self.env._(
                    "Choose the deposit settlement differences account in the "
                    "rental settings of %(company)s first.",
                    company=company.name,
                )
            )
        partner = self.partner_id.with_company(company)
        receivable = partner.property_account_receivable_id
        balance = self._rental_deposit_balance(difference, date)
        entry = (
            self.env["account.move"]
            .sudo()
            .with_company(company)
            .create(
                {
                    "move_type": "entry",
                    "journal_id": company._rental_deposit_apply_journal().id,
                    "date": date,
                    "ref": self.env._(
                        "Deposit %(deposit)s: difference borne by the company",
                        deposit=self.name,
                    ),
                    "company_id": company.id,
                    "rental_deposit_id": self.id,
                    "rental_deposit_role": "difference",
                    "line_ids": [
                        Command.create(
                            {
                                "name": self.env._(
                                    "Deposit %(deposit)s: difference", deposit=self.name
                                ),
                                "account_id": account.id,
                                "currency_id": self.currency_id.id,
                                "amount_currency": difference,
                                "balance": balance,
                            }
                        ),
                        Command.create(
                            {
                                "name": self.env._(
                                    "Deposit %(deposit)s: difference", deposit=self.name
                                ),
                                "account_id": receivable.id,
                                "partner_id": self.partner_id.id,
                                "currency_id": self.currency_id.id,
                                "amount_currency": -difference,
                                "balance": -balance,
                            }
                        ),
                    ],
                }
            )
        )
        entry.action_post()
        return entry

    def _rental_deposit_refund_payment(self, amount, date, journal, method_line):
        """R102.2, R103.3: an outbound customer payment of the rest."""
        self.ensure_one()
        values = {
            "payment_type": "outbound",
            "partner_type": "customer",
            "partner_id": self.partner_id.id,
            "amount": amount,
            "currency_id": self.currency_id.id,
            "date": date,
            "journal_id": journal.id,
            "payment_method_line_id": method_line.id,
            "memo": self.env._(
                "Deposit %(deposit)s returned — %(order)s",
                deposit=self.name,
                order=self.order_id.name,
            ),
            "company_id": self.company_id.id,
            "rental_deposit_id": self.id,
        }
        if self.tax_treatment != "fiscal_document":
            values["destination_account_id"] = (
                self.company_id._rental_deposit_account().id
            )
        payment = (
            self.env["account.payment"]
            .sudo()
            .with_context(force_payment_move=True)
            .create(values)
        )
        payment.action_post()
        return payment

    def _rental_deposit_refund_by_provider(self, amount):
        """R104: Community's refund of the original transaction. An error of
        the provider stops the settlement."""
        self.ensure_one()
        tx = self._rental_deposit_refund_transaction().sudo()
        if not tx:
            raise UserError(
                self.env._("The deposit was not paid through a provider that refunds.")
            )
        if float_compare(
            amount, tx.amount, precision_rounding=self.currency_id.rounding
        ) > 0 or (
            tx.provider_id.support_refund == "full_only"
            and float_compare(
                amount, tx.amount, precision_rounding=self.currency_id.rounding
            )
        ):
            raise UserError(self.env._("The provider cannot refund this amount."))
        refund_tx = tx.with_context(payment_backend_action=True)._refund(
            amount_to_refund=amount
        )
        if not refund_tx or refund_tx.state == "error":
            raise UserError(
                self.env._(
                    "The provider refused the refund: %(message)s",
                    message=refund_tx.state_message or "",
                )
            )
        if refund_tx.state == "done" and not refund_tx.is_post_processed:
            refund_tx._post_process()
        return refund_tx

    def _rental_deposit_try_close(self):
        """R102.3, R103: once nothing is held, reconcile the deposit's lines
        and mark it settled."""
        for deposit in self:
            deposit.invalidate_recordset()
            if deposit.state in ("settled", "cancel") or not deposit.settle_date:
                continue
            if deposit.amount_held > 0:
                continue
            if deposit.tax_treatment == "fiscal_document":
                deposit._rental_deposit_close_fiscal()
            else:
                account = deposit.company_id._rental_deposit_account()
                lines = deposit.move_line_ids.filtered(
                    lambda line, a=account: line.account_id == a
                    and line.parent_state == "posted"
                    and not line.reconciled
                )
                if lines:
                    lines.reconcile()
            deposit.sudo().write(
                {
                    "settled_at": fields.Datetime.now(),
                    "amount_required_settled": deposit.amount_required,
                }
            )
            deposit._rental_deposit_on_settled()

    def _rental_deposit_close_fiscal(self):
        """R103.3: the refund, then the document applied in part, are
        reconciled with the rest of the credit note."""
        self.ensure_one()
        sources = self.move_ids.filtered(
            lambda m: m.rental_deposit_role in ("settlement", "difference")
            and m.state == "posted"
        )
        refunds = self.payment_ids.filtered(
            lambda p: p.payment_type == "outbound" and p.state in COUNTED_PAYMENT_STATES
        ).move_id
        if refunds:
            (
                self._rental_deposit_receivable_lines(sources)
                | self._rental_deposit_receivable_lines(refunds)
            ).reconcile()
        for application in self.application_ids.filtered(lambda a: not a.reconciled):
            (
                self._rental_deposit_receivable_lines(sources)
                | self._rental_deposit_receivable_lines(application.move_id)
            ).reconcile()
            application.sudo().reconciled = True

    def _rental_deposit_on_settled(self):
        """R105: the settlement statement, attached and emailed."""
        self.ensure_one()
        attachment = self._rental_deposit_attach_report(
            "rental_deposit.action_report_rental_deposit_settlement",
            self,
            self.env._("Deposit settlement %(deposit)s", deposit=self.name),
        )
        self.sudo().settlement_attachment_id = attachment
        self.activity_ids.filtered(
            lambda a: a.summary == self._rental_deposit_activity_summary()
        ).sudo().action_feedback()
        self.message_post(
            body=self.env._(
                "Deposit settled: %(applied)s applied, %(refunded)s returned.",
                applied=formatLang(
                    self.env, self.amount_applied, currency_obj=self.currency_id
                ),
                refunded=formatLang(
                    self.env, self.amount_refunded, currency_obj=self.currency_id
                ),
            )
        )
        if self.company_id.rental_deposit_send_settlement:
            self._rental_deposit_send(
                "rental_deposit.mail_template_rental_deposit_settlement", attachment
            )

    # ------------------------------------------------------------------
    # Cancellation (R106)
    # ------------------------------------------------------------------

    def _rental_deposit_on_order_cancel(self):
        for deposit in self:
            if deposit.amount_received > 0:
                continue
            for move in deposit.move_ids.filtered(
                lambda m: m.rental_deposit_role in ("invoice", "decrease")
                and m.state != "cancel"
            ):
                if move.state == "posted":
                    move.button_draft()
                move.button_cancel()
            deposit.write({"cancelled": True})

    # ------------------------------------------------------------------
    # Reminder to settle (R100)
    # ------------------------------------------------------------------

    def _rental_deposit_activity_summary(self):
        return self.env._("Settle deposit")

    def _rental_deposit_last_return(self):
        """The date of the last return or loss of the order's rentals."""
        self.ensure_one()
        moments = []
        for rental in self.order_id._rental_return_rentals():
            moments += (
                rental._rental_return_moves()
                .filtered(lambda m: m.state == "done")
                .mapped("date")
            )
            moments += rental.loss_ids.mapped("moment")
        return max(moments) if moments else False

    @api.model
    def _cron_settle_reminder(self):
        """R100: a "To Do" activity for the salesperson when a deposit is
        still held some days after the last return."""
        today = fields.Date.context_today(self)
        deposits = self.search(
            [("state", "in", ("partial", "paid")), ("amount_held", ">", 0)]
        )
        summary = self._rental_deposit_activity_summary()
        for deposit in deposits:
            if deposit._rental_deposit_pending_rentals():
                continue
            last = deposit._rental_deposit_last_return()
            if not last and deposit.order_id.state != "cancel":
                continue
            days = deposit.company_id.rental_deposit_settle_days
            if last and fields.Date.to_date(last) + timedelta(days=days) > today:
                continue
            if deposit.activity_ids.filtered(lambda a: a.summary == summary):
                continue
            deposit.activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=today,
                summary=summary,
                user_id=(deposit.order_id.user_id or self.env.user).id,
            )

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_register(self):
        """R91: "Register deposit"."""
        self.ensure_one()
        self._rental_deposit_check_invoice_rights()
        self._rental_deposit_check_can_receive()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Register deposit"),
            "res_model": "rental.deposit.register.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_deposit_id": self.id},
        }

    def action_settle(self):
        """R100: "Settle deposit"."""
        self.ensure_one()
        self._rental_deposit_check_settle()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Settle deposit"),
            "res_model": "rental.deposit.settle.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_deposit_id": self.id},
        }

    def action_view_order(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "sale.order",
            "view_mode": "form",
            "res_id": self.order_id.id,
        }

    def action_view_documents(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_journal_line"
        )
        action["domain"] = [("id", "in", self.move_ids.ids)]
        action["context"] = {"create": False}
        return action

    def action_view_receipts(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Deposit payments"),
            "res_model": "account.payment",
            "view_mode": "list,form",
            "domain": [("rental_deposit_id", "=", self.id)],
            "context": {"create": False},
        }

    def action_print_request(self):
        self.ensure_one()
        return self.env.ref(
            "rental_deposit.action_report_rental_deposit_request"
        ).report_action(self)
