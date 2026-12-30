# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
import logging

from markupsafe import Markup

from odoo import Command, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_amount

_logger = logging.getLogger(__name__)


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    def _check_amount_and_confirm_order(self):
        """R43-R45: when the transaction confirms a shop order, create the
        contracts, give them the payment method and invoice their first period."""
        confirmed_orders = self.env["sale.order"]
        for tx in self:
            contracts_before = tx.sale_order_ids.order_line.contract_id
            orders = super(
                PaymentTransaction,
                tx.with_context(website_sale_contract_payment=True),
            )._check_amount_and_confirm_order()
            orders = orders.with_env(self.env)
            confirmed_orders |= orders
            for order in orders.filtered("website_id"):
                contracts = order._website_contracts() - contracts_before
                tx._website_contract_set_token(contracts)
                tx._website_contract_first_invoices(order, contracts)
        return confirmed_orders

    def _website_contract_set_token(self, contracts):
        """R44: the confirming transaction's payment method becomes the payment
        method of each contract that charges automatically, when it is usable
        for that contract (R20)."""
        self.ensure_one()
        token = self.token_id
        for contract in contracts.filtered("charge_automatically"):
            if not token:
                contract.message_post(
                    body=self.env._(
                        "No payment method was saved when the order was paid "
                        "(%(reference)s), so automatic charges have none to "
                        "use yet.",
                        reference=self.reference,
                    )
                )
                continue
            problem = contract._charge_token_problem(token)
            if problem:
                contract.message_post(
                    body=self.env._(
                        "The payment method of the order's payment %(reference)s "
                        "was not kept for automatic charges: %(problem)s",
                        reference=self.reference,
                        problem=problem,
                    )
                )
                continue
            contract.payment_token_id = token

    def _website_contract_first_invoices(self, order, contracts):
        """R45: invoice each contract's first period with the contract's own
        invoicing, dated the confirmation date, post it and add it to the
        transaction's invoices."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        for contract in contracts:
            contract = contract.with_company(contract.company_id)
            try:
                with self.env.cr.savepoint():
                    invoices = contract._recurring_create_invoice(today)
                    invoices.action_post()
            except (UserError, ValidationError) as error:
                # A refusal of the accounting rules (a posting check, for
                # instance): the order and the salesperson are told.
                _logger.info(
                    "First invoice of contract %s could not be made: %s",
                    contract.id,
                    error,
                )
                order._website_contract_report_error(contract, error)
                continue
            except Exception as error:
                _logger.exception(
                    "First invoice of contract %s could not be made", contract.id
                )
                order._website_contract_report_error(contract, error)
                continue
            if invoices:
                self.invoice_ids = [Command.link(invoice.id) for invoice in invoices]

    def _invoice_sale_orders(self):
        """R46: Community replaces the transaction's invoices with the order's
        automatic invoice. The contracts' first invoices stay linked, so that
        the payment is reconciled with them too."""
        kept = {tx: tx.invoice_ids for tx in self}
        res = super()._invoice_sale_orders()
        for tx in self:
            missing = kept[tx] - tx.invoice_ids
            if missing:
                tx.invoice_ids = [Command.link(invoice.id) for invoice in missing]
        return res

    def _post_process(self):
        res = super()._post_process()
        self.filtered(
            lambda tx: tx.state == "done" and tx.operation != "validation"
        )._website_contract_check_amount()
        return res

    def _website_contract_check_amount(self):
        """R47: tell the order when the payment and the invoices linked to it
        differ."""
        for tx in self:
            orders = tx.sale_order_ids.filtered(
                lambda order: order.website_id
                and order.state == "sale"
                and order._website_contracts()
            )
            if not orders:
                continue
            invoices = tx.invoice_ids.filtered(lambda move: move.state == "posted")
            invoiced = sum(invoices.mapped("amount_total"))
            difference = tx.amount - invoiced
            if tx.currency_id.is_zero(difference):
                continue
            body = self.env._(
                "The payment %(reference)s of %(amount)s differs from the invoices "
                "linked to it (%(invoiced)s) by %(difference)s. The difference "
                "stays on the customer's account as %(kind)s.",
                reference=tx.reference,
                amount=format_amount(self.env, tx.amount, tx.currency_id),
                invoiced=format_amount(self.env, invoiced, tx.currency_id),
                difference=format_amount(self.env, abs(difference), tx.currency_id),
                kind=self.env._("credit")
                if difference > 0
                else self.env._("an amount due"),
            )
            for order in orders:
                order.message_post(body=Markup("<p>%s</p>") % body)
