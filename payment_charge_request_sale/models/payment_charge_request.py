# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Order charges (specs/payment_charge_request.md, step 2: R46, R57.2,
R57.3, R58, R59, R64, R74, R95)."""

import logging

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount

_logger = logging.getLogger(__name__)


class PaymentChargeRequest(models.Model):
    _inherit = "payment.charge.request"

    sale_order_id = fields.Many2one(
        "sale.order",
        string="Order",
        readonly=True,
        index="btree_not_null",
        check_company=True,
    )
    can_assign_order = fields.Boolean(compute="_compute_can_assign_order")

    # ------------------------------------------------------------------ kinds

    def _charge_is_document_charge(self):
        """Document charge (Terms): an order charge, or a charge assigned to
        an order (R64)."""
        self.ensure_one()
        return bool(self.sale_order_id) or super()._charge_is_document_charge()

    def _get_document_label(self):
        """R42.2: "Cotización S00010" or "Pedido S00010"."""
        self.ensure_one()
        if self.sale_order_id and not self.invoice_id:
            return self.sale_order_id.sudo()._charge_document_label()
        return super()._get_document_label()

    def _get_note_records(self):
        """R71, R64: the order also gets the notes of its charges."""
        records = super()._get_note_records()
        order = self.sale_order_id.sudo()
        if order and not any(
            record._name == order._name and record.id == order.id for record in records
        ):
            records.append(order)
        return records

    def _prepare_transaction_values(self):
        """R46: an order charge's transaction is linked to the order, so
        Community confirms and invoices it."""
        values = super()._prepare_transaction_values()
        if self.sale_order_id:
            values["sale_order_ids"] = [Command.set(self.sale_order_id.ids)]
        return values

    def _charge_send_receipt(self):
        """R74: Community's `sale` already emails the customer about order
        payments."""
        return not self.sale_order_id and super()._charge_send_receipt()

    @api.depends("sale_order_id")
    def _compute_invoice_amounts(self):
        return super()._compute_invoice_amounts()

    @api.depends("sale_order_id")
    def _compute_is_uninvoiced(self):
        return super()._compute_is_uninvoiced()

    # ------------------------------------------------------------------ E

    def _apply_invoice_policy(self, tx):
        """R57.2, R57.3, R58, R59 for order charges."""
        self.ensure_one()
        if not self.sale_order_id or self.invoice_id:
            return super()._apply_invoice_policy(tx)
        if tx.invoice_ids:
            # R61: Community's automatic invoicing made the invoice.
            return
        policy = self.company_id.charge_invoice_policy
        if policy not in ("auto_post", "auto_draft"):
            # R59: the order already shows what is to invoice.
            return
        order = self.sale_order_id.sudo()
        if order.state != "sale":
            # R57.3: Community invoices confirmed orders only.
            self._schedule_todo(
                self.user_id,
                self._in_internal_lang().env._(
                    "Payment received on an unconfirmed quotation: confirm the "
                    "order and invoice the advance."
                ),
            )
            return
        if order.invoice_status == "invoiced":
            # TODO: question to the spec, which does not say what R57.2 does
            # here. Our design: an order with nothing left to invoice gets
            # no second invoice; the payment pays its open invoices.
            self._reconcile_order_invoices(order, tx)
            return
        self._invoice_order_payment(order, tx, post=policy == "auto_post")

    def _invoice_order_payment(self, order, tx, post=True):
        """R57.2, R58: the invoice Community's automatic invoicing would make
        for this transaction: a down payment, or the final invoice when the
        order is paid in full. R62: a failure leaves the payment, keeps any
        invoice as a draft and tells the accounting contact."""
        env = self._in_internal_lang().env
        # Made and posted as by hand: Community writes an order's invoices
        # in its customer's language; ours is the fallback for a customer
        # with none, instead of the language of whoever processes the
        # payment.
        lang = self._invoice_lang(order.partner_invoice_id)
        tx = tx.sudo().with_context(lang=lang)
        try:
            with self.env.cr.savepoint():
                tx.with_company(tx.company_id)._invoice_sale_orders()
                invoices = tx.invoice_ids.filtered(lambda move: move.state == "draft")
        except Exception as error:  # pylint: disable=broad-except
            _logger.warning(
                "Charge %s: order invoice not created: %s", self.name, error
            )
            self._schedule_invoice_failure(error)
            return
        if not invoices:
            return
        self._write_internal(
            {"charge_invoice_ids": [Command.link(i.id) for i in invoices]}
        )
        if not post:
            self._schedule_accounting_todo(
                env._("Review and post the invoice of charge %(ref)s.", ref=self.name)
            )
            return
        try:
            with self.env.cr.savepoint():
                invoices.with_context(
                    lang=lang, charge_skip_reconcile=True
                ).action_post()
                if tx.payment_id:
                    for invoice in invoices:
                        self._reconcile_invoice_payments(invoice, tx.payment_id)
        except Exception as error:  # pylint: disable=broad-except
            _logger.warning("Charge %s: order invoice not posted: %s", self.name, error)
            self._schedule_invoice_failure(error)

    def _schedule_invoice_failure(self, error):
        """R62."""
        self._schedule_accounting_todo(
            self._in_internal_lang().env._(
                "The charge %(ref)s could not be invoiced: %(error)s",
                ref=self.name,
                error=self._error_text(error),
            )
        )

    def _reconcile_order_invoices(self, order, tx):
        invoices = order.invoice_ids.filtered(
            lambda move: move.move_type == "out_invoice"
            and move.state == "posted"
            and move.payment_state in ("not_paid", "partial")
        ).sorted(lambda move: (move.invoice_date or move.date, move.id))
        if not tx.payment_id:
            return
        for invoice in invoices:
            self._reconcile_invoice_payments(invoice, tx.payment_id)

    # ------------------------------------------------------------------ R64

    @api.depends(
        "sale_order_id", "invoice_id", "amount_net", "charge_invoice_ids.state"
    )
    def _compute_can_assign_order(self):
        for charge in self:
            currency = charge.currency_id
            charge.can_assign_order = bool(
                currency
                and charge._charge_is_without_order()
                and currency.compare_amounts(charge.amount_net, 0) > 0
                and not charge.sudo().charge_invoice_ids.filtered(
                    lambda move: move.state != "cancel"
                )
            )

    def _get_assignable_orders_domain(self):
        """R64: orders of the same company, commercial customer and currency,
        in state draft, sent or confirmed."""
        self.ensure_one()
        return [
            ("company_id", "=", self.company_id.id),
            ("partner_id.commercial_partner_id", "=", self.commercial_partner_id.id),
            ("currency_id", "=", self.currency_id.id),
            ("state", "in", ("draft", "sent", "sale")),
        ]

    def action_open_assign_order(self):
        """R64: "Asignar a un pedido"."""
        self.ensure_one()
        self.check_access("write")
        if not self.can_assign_order:
            raise UserError(
                self.env._(
                    "Only a charge without order or invoice, with a payment "
                    "received, can be assigned to an order."
                )
            )
        return {
            "type": "ir.actions.act_window",
            "res_model": "payment.charge.assign.order",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_charge_id": self.id},
        }

    def _assign_order(self, order):
        """R64: the charge's done payments count on the order; the payment
        stays on account; nothing is confirmed or invoiced."""
        self.ensure_one()
        self.check_access("write")
        order.check_access("read")
        if not self.can_assign_order:
            raise UserError(
                self.env._(
                    "Only a charge without order or invoice, with a payment "
                    "received, can be assigned to an order."
                )
            )
        if not order.search_count(
            self._get_assignable_orders_domain() + [("id", "=", order.id)]
        ):
            raise UserError(
                self.env._(
                    "The order must be of the same company, customer and currency "
                    "as the charge, and not cancelled."
                )
            )
        txs = self.sudo().transaction_ids.filtered(
            lambda tx: tx.state == "done" and tx.operation != "refund"
        )
        txs.write({"sale_order_ids": [Command.link(order.id)]})
        self._write_internal({"sale_order_id": order.id})
        env = self._in_internal_lang().env
        amount = format_amount(env, self.amount_net, self.currency_id)
        self.message_post(
            body=env._("Charge assigned to order %(order)s.", order=order.name),
            subtype_xmlid="mail.mt_note",
        )
        order.sudo().message_post(
            body=env._(
                "Charge %(ref)s (%(amount)s) assigned to order %(order)s.",
                ref=self.name,
                amount=amount,
                order=order.name,
            ),
            subtype_xmlid="mail.mt_note",
            message_type="comment",
            author_id=self.env.user.partner_id.id,
        )
        order.sudo()._charge_cancel_if_paid()
        return True
