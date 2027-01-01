# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Sale order S1 of the spec's section 15.1 on top of the common data and the
fake BTCPay of `payment_btcpay_coins`. Names and amounts are fictional."""

from odoo import Command

from odoo.addons.payment_btcpay_coins.tests.common import BTCPayCoinsHttpCommon

LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.addons.payment.models.payment_transaction",
    "odoo.addons.sale_payment_btcpay.models.payment_transaction",
    "odoo.http",
)
CONFIRMING_NOTICE = (
    "Ya recibimos un pago en cripto para este pedido y la red lo está "
    "confirmando. No necesita pagar de nuevo."
)
CONFIRMING_REFUSAL = "Este pedido tiene un pago en cripto en confirmación."


class SaleBTCPayCommon(BTCPayCoinsHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["sale", "sale_payment_btcpay"], ["es_DO"], overwrite=True
        )
        # The test user sells; confirming an order also needs manufacturing
        # rights when a module with bills of materials is installed.
        groups = cls.env.ref("sales_team.group_sale_manager")
        if "mrp.bom" in cls.env:
            groups |= cls.env.ref("mrp.group_mrp_user")
        cls.env.user.group_ids |= groups
        cls._speak_spanish_on_websites()
        cls.s1 = cls._create_order()

    @classmethod
    def _speak_spanish_on_websites(cls):
        """When the `website` module is installed, the portal pages follow
        the website's languages; the customers of these tests read Spanish."""
        if "website" not in cls.env:
            return
        spanish = cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["website"].search(
            [("language_ids", "not in", spanish.ids)]
        ).language_ids |= spanish

    @classmethod
    def _create_order(cls, price=5000.0, **values):
        """S1: P1, DOP 5,000.00 + ITBIS = DOP 5,900.00, sent, payment
        required in full, no website."""
        order = cls.env["sale.order"].create(
            {
                "partner_id": cls.p1.id,
                "company_id": cls.c1.id,
                "require_signature": False,
                "require_payment": True,
                "prepayment_percent": 1.0,
                "order_line": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "product_uom_qty": 1,
                            "price_unit": price,
                            "tax_ids": [Command.set(cls.itbis.ids)],
                        }
                    )
                ],
                **values,
            }
        )
        order.action_quotation_sent()
        return order

    # === the order's portal pages === #

    def order_page(self, order, login="u1", **params):
        self.authenticate(login, login * 4)
        response = self.url_open(order.get_portal_url(), params=params or None)
        self.assertEqual(response.status_code, 200)
        return response

    def order_coins(self, order, login="u1", **params):
        """The payment methods the portal page of ``order`` offers."""
        context = self._get_payment_context(self.order_page(order, login, **params))
        return self.env["payment.method"].browse(context["payment_method_ids"])

    def order_form_amount(self, order, login="u1", **params):
        context = self._get_payment_context(self.order_page(order, login, **params))
        return context["amount"]

    def create_order_tx(self, order, coin, amount=None, login="u1", raw=False):
        """Create the transaction through the order's portal route, as the
        customer's browser does."""
        self.authenticate(login, login * 4)
        call = self._jsonrpc_raw if raw else self.make_jsonrpc_request
        return call(
            self._build_url(f"/my/orders/{order.id}/transaction"),
            {
                "provider_id": self.b1.id,
                "payment_method_id": coin.id,
                "token_id": None,
                "amount": order.amount_total if amount is None else amount,
                "flow": "redirect",
                "tokenization_requested": False,
                "landing_route": order.get_portal_url(),
                "access_token": order._portal_ensure_token(),
            },
        )

    def tx_of(self, processing_values):
        self.env.invalidate_all()
        return self.env["payment.transaction"].search(
            [("reference", "=", processing_values["reference"])]
        )

    def pay_order(self, order, coin, amount=None):
        """The spec's ``pay(document, coin)`` for a sale order."""
        values = self.create_order_tx(order, coin, amount=amount)
        response = self.checkout(values)
        self.assertEqual(response.status_code, 303, response.text[:500])
        return self.tx_of(values)

    def post_process(self, txs):
        txs.filtered(lambda t: not t.is_post_processed)._post_process()
        self.env.invalidate_all()

    def expire_partly_paid(self, tx, paid_amount, crypto_paid):
        invoice_id = tx.btcpay_invoiceId
        self.fake.paid[invoice_id] = {"BTC-CHAIN": crypto_paid}
        self.fake.set_invoice(
            invoice_id,
            status="Expired",
            additionalStatus="PaidPartial",
            paidAmount=paid_amount,
        )
        return self.W("InvoiceExpired", invoice_id)
