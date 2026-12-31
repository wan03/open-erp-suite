# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Paying a vendor bill and refunding a customer credit note in coins
(spec R36-R38, R47)."""

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.crypto_tools import (
    CONTEXT,
    quantize_atomic,
    quantize_money,
    to_decimal,
)


class AccountCryptoPayWizard(models.TransientModel):
    _name = "account.crypto.pay.wizard"
    _inherit = "account.crypto.operation.mixin"
    _description = "Pay or refund with crypto assets"

    invoice_id = fields.Many2one("account.move", required=True, readonly=True)
    mode = fields.Selection(
        [("pay", "Pay a vendor bill"), ("refund", "Refund a credit note")],
        required=True,
        default="pay",
    )
    invoice_currency_id = fields.Many2one(
        related="invoice_id.currency_id", string="Document currency"
    )
    amount_due = fields.Monetary(
        related="invoice_id.amount_residual", currency_field="invoice_currency_id"
    )
    partner_id = fields.Many2one(related="invoice_id.partner_id")
    invoice_company_id = fields.Many2one(
        related="invoice_id.company_id", string="Company of the document"
    )
    refund_mode = fields.Selection(
        [
            ("document_amount", "Document amount at today's price"),
            ("same_quantity", "Same quantity of crypto asset"),
        ],
        string="Refund",
        default="document_amount",
    )
    receipt_movement_id = fields.Many2one(
        "account.crypto.movement",
        string="Original receipt",
        domain="[('kind', '=', 'receipt'), ('state', '=', 'posted'), "
        "('partner_id', '=', partner_id), ('place_id', '=', place_id)]",
    )
    amount = fields.Monetary(
        string="Amount to pay",
        currency_field="invoice_currency_id",
        help="Leave the quantity empty to compute it from this amount at the price.",
    )
    quantity_text = fields.Char(
        string="Quantity",
        compute="_compute_quantity_text",
        store=True,
        readonly=False,
    )
    fee_text = fields.Char(string="Network fee")
    movement_ids = fields.Many2many(
        "account.crypto.movement", string="Movements posted", readonly=True
    )
    settle_in_full = fields.Boolean(
        string="Consider the credit note settled",
        help="Write off what stays open on the credit note to the crypto refund "
        "difference account (R47).",
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        invoice = self.env["account.move"].browse(
            values.get("invoice_id") or self.env.context.get("default_invoice_id")
        )
        if invoice and "amount" in fields_list:
            values["amount"] = invoice.amount_residual
        if invoice and "price_currency_id" in fields_list:
            values["price_currency_id"] = invoice.currency_id.id
        return values

    @api.depends(
        "amount", "price_id", "price_text", "refund_mode", "receipt_movement_id", "mode"
    )
    def _compute_quantity_text(self):
        for wizard in self:
            if wizard.mode == "refund" and wizard.refund_mode == "same_quantity":
                receipt = wizard.receipt_movement_id
                wizard.quantity_text = (
                    receipt.place_id.coin_id._crypto_format(receipt._crypto_atomic())
                    if receipt
                    else wizard.quantity_text
                )
                continue
            if not (wizard.place_id and wizard.amount):
                continue
            try:
                price = wizard._crypto_price_record(wizard.coin_id, new=True)
            except UserError:
                price = None
            if not price:
                continue
            wizard.quantity_text = wizard.coin_id._crypto_format(
                wizard._crypto_quantity_for(wizard.amount, price)
            )

    def _crypto_quantity_for(self, amount, price):
        """Atomic quantity worth ``amount`` in the document's currency."""
        Movement = self.env["account.crypto.movement"]
        date = self._crypto_local_date()
        company = self.company_id
        in_quote = to_decimal(amount)
        if price.quote_currency_id != self.invoice_currency_id:
            in_company = CONTEXT.multiply(
                in_quote, Movement._crypto_rate(self.invoice_currency_id, company, date)
            )
            in_quote = CONTEXT.divide(
                in_company,
                Movement._crypto_rate(price.quote_currency_id, company, date),
            )
        units = CONTEXT.divide(in_quote, price._crypto_value())
        return quantize_atomic(units.scaleb(self.coin_id.decimals))

    @api.depends(
        "place_id",
        "time",
        "amount",
        "quantity_text",
        "fee_text",
        "price_id",
        "price_text",
        "price_currency_id",
        "refund_mode",
        "settle_in_full",
    )
    def _compute_preview_html(self):
        return super()._compute_preview_html()

    def _crypto_ready(self):
        return bool(
            self.place_id
            and self.invoice_id
            and self.quantity_text
            and (self.price_id or self.price_text)
        )

    def _crypto_check_invoice(self):
        invoice = self.invoice_id
        expected = "in_invoice" if self.mode == "pay" else "out_refund"
        if (
            invoice.move_type != expected
            or invoice.state != "posted"
            or invoice.currency_id.is_zero(invoice.amount_residual)
        ):
            raise UserError(
                self.env._("This document is not open for a crypto payment or refund.")
            )
        if self.place_id.company_id != invoice.company_id:
            raise UserError(
                self.env._("The place belongs to another company than the document.")
            )

    def _crypto_amounts(self, new):
        """(price, atomic, fair value in the document's currency, fair value
        in the company currency, payment amount)."""
        coin = self.coin_id
        price = self._crypto_price_record(coin, new)
        if not price:
            raise UserError(self.env._("Choose or type a price."))
        atomic = coin._crypto_parse(self.quantity_text)
        if atomic <= 0:
            raise UserError(self.env._("The quantity must be positive."))
        if self.mode == "refund" and self.refund_mode == "same_quantity":
            receipt = self.receipt_movement_id
            if receipt and atomic > receipt._crypto_atomic():
                raise UserError(
                    self.env._("The quantity cannot exceed the original receipt's.")
                )
        Movement = self.env["account.crypto.movement"]
        date = self._crypto_local_date()
        fair_doc = Movement._crypto_value(
            coin,
            atomic,
            price,
            self.company_id,
            date,
            currency=self.invoice_currency_id,
        )
        fair_company = Movement._crypto_value(
            coin, atomic, price, self.company_id, date
        )
        due = quantize_money(self.invoice_id.amount_residual, self.invoice_currency_id)
        return price, atomic, fair_doc, fair_company, min(fair_doc, due)

    def _crypto_movement_vals(self, price, atomic, fair_company, new):
        return {
            "kind": "supplier_payment" if self.mode == "pay" else "refund",
            "place_id": self.place_id.id,
            "quantity_atomic": str(-atomic),
            "price_id": price if new else price.id,
            "fair_value": float(fair_company),
            "partner_id": self.invoice_id.partner_id.commercial_partner_id.id,
            "document_ref": f"account.move,{self.invoice_id.id}",
        }

    def _crypto_groups(self, new):
        """Preview: the movement's entry against the outstanding account the
        payment will use."""
        self._crypto_check_invoice()
        price, atomic, __, fair_company, pay_amount = self._crypto_amounts(new)
        journal = self.company_id._crypto_payment_journal() if not new else None
        account = (
            journal and journal.outbound_payment_method_line_ids[:1].payment_account_id
        ) or self.company_id._crypto_outstanding_accounts()[1]
        company_amount = self.invoice_currency_id._convert(
            float(pay_amount),
            self.company_id.currency_id,
            self.company_id,
            self._crypto_local_date(),
        )
        movement = self._crypto_new_movement(
            new,
            proceeds=company_amount,
            **self._crypto_movement_vals(price, atomic, fair_company, new),
        )
        lines = [
            {
                "account": account,
                "balance": to_decimal(company_amount),
                "currency": self.invoice_currency_id,
                "amount_currency": pay_amount,
                "partner": self.invoice_id.partner_id.commercial_partner_id,
                "name": self.invoice_id.name,
            }
        ]
        groups = [(movement, lines, None)]
        return groups + self._crypto_fee_group(new, self.fee_text)

    def action_post(self):
        """Create the Community payment with the register-payment wizard,
        then post the movement that clears its outstanding line (R36,
        R37)."""
        self.ensure_one()
        if not self.env.user.has_group("account_crypto_ledger.group_crypto_manager"):
            raise UserError(
                self.env._("Only crypto treasury managers record crypto operations.")
            )
        self._crypto_check_invoice()
        this = self.with_context(crypto_operation=self._description)
        price, atomic, __, fair_company, pay_amount = this._crypto_amounts(new=False)
        if not pay_amount:
            raise UserError(self.env._("The amount to pay is zero."))
        company = self.company_id
        journal = company._crypto_payment_journal()
        method_line = journal.outbound_payment_method_line_ids[:1]
        register_vals = {
            "journal_id": journal.id,
            "payment_method_line_id": method_line.id,
            "amount": float(pay_amount),
            "currency_id": self.invoice_currency_id.id,
            "payment_date": self._crypto_local_date(),
            "communication": self.invoice_id.name,
            "payment_difference_handling": "open",
        }
        if self.mode == "refund" and self.settle_in_full:
            policy = self.env["account.crypto.policy"]._crypto_policy_at(
                company, self._crypto_local_date()
            )
            register_vals.update(
                {
                    "payment_difference_handling": "reconcile",
                    "writeoff_account_id": policy.refund_difference_account_id.id,
                    "writeoff_label": self.env._("Crypto refund difference"),
                }
            )
        register = (
            self.env["account.payment.register"]
            .with_context(active_model="account.move", active_ids=self.invoice_id.ids)
            .create(register_vals)
        )
        payment = register._create_payments()
        outstanding = payment.move_id.line_ids.filtered(
            lambda line: line.account_id == payment.outstanding_account_id
        )
        if len(outstanding) != 1:
            raise UserError(
                self.env._("The payment has no single outstanding line to clear.")
            )
        movement = this._crypto_new_movement(
            False,
            proceeds=-outstanding.balance,
            **this._crypto_movement_vals(price, atomic, fair_company, False),
        )
        lines = [
            {
                "account": outstanding.account_id,
                "balance": to_decimal(-outstanding.balance),
                "currency": outstanding.currency_id,
                "amount_currency": to_decimal(-outstanding.amount_currency),
                "partner": outstanding.partner_id,
                "name": payment.name,
                "reconcile": outstanding,
            }
        ]
        movement.document_ref = f"account.move,{self.invoice_id.id}"
        movement._crypto_post(lines)
        movements = movement
        for fee, fee_lines, picks in this._crypto_fee_group(False, self.fee_text):
            fee.paired_movement_id = movement
            fee._crypto_post(fee_lines, picks)
            movements |= fee
        fee_movement = (movements - movement)[:1]
        movement.write(
            {
                "fee_quantity_atomic": fee_movement.quantity_atomic.lstrip("-")
                if fee_movement
                else False,
                "fee_asset": self.coin_id.code if fee_movement else False,
            }
        )
        self.movement_ids = movements
        # back to the document, which now shows its payment
        return {"type": "ir.actions.act_window_close"}
