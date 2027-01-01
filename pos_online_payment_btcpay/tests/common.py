# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Common data of the spec's section 15.10: the point of sale "Caja 1" of
company C1, with an online payment method linked to the BTCPay provider B1, an
open session, and the order PO1 of DOP 590.00 waiting for an online payment.

Everything else (company C1, provider B1, the fake BTCPay, the webhook helper)
comes from the common data of `payment_btcpay_coins` (section 15.1). Names and
amounts are fictional."""

import uuid
from contextlib import contextmanager
from unittest.mock import patch

from odoo import Command, fields
from odoo.tests import new_test_user

from odoo.addons.payment_btcpay_coins.tests.common import BTCPayCoinsHttpCommon
from odoo.addons.pos_online_payment.controllers.payment_portal import PaymentPortal

PAGE_TIMEOUT = 60
LANG_COOKIE = {"frontend_lang": "es_DO"}


class PosBTCPayCommon(BTCPayCoinsHttpCommon):
    """Caja 1, its open session and PO1 (DOP 500.00 + ITBIS 18 % = 590.00)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["point_of_sale", "pos_online_payment", "pos_online_payment_btcpay"],
            ["es_DO"],
            overwrite=True,
        )
        pos_manager = cls.env.ref("point_of_sale.group_pos_manager")
        cls.admin.group_ids += pos_manager
        groups = "base.group_user,point_of_sale.group_pos_user"
        groups += ",account.group_account_invoice"
        if "mrp.bom" in cls.env:
            # A user who validates orders needs it when mrp is installed.
            groups += ",mrp.group_mrp_user"
        cls.cajero = new_test_user(
            cls.env,
            login="cajero",
            name="Cajero de prueba",
            password="cajerocajero",
            groups=groups,
            tz="America/Santo_Domingo",
            lang="es_DO",
        )
        cls.cash_journal = cls.env["account.journal"].create(
            {
                "name": "Efectivo de caja",
                "type": "cash",
                "code": "CJ1",
                "company_id": cls.c1.id,
            }
        )
        cls.cash_method = cls.env["pos.payment.method"].create(
            {
                "name": "Efectivo",
                "journal_id": cls.cash_journal.id,
                "company_id": cls.c1.id,
            }
        )
        cls.online_method = cls.env["pos.payment.method"].create(
            {
                "name": "Pago en línea",
                "is_online_payment": True,
                "online_payment_provider_ids": [Command.set(cls.b1.ids)],
                "company_id": cls.c1.id,
            }
        )
        cls.caja1 = cls.env["pos.config"].create(
            {
                "name": "Caja 1",
                "company_id": cls.c1.id,
                "payment_method_ids": [
                    Command.set((cls.cash_method | cls.online_method).ids)
                ],
            }
        )
        cls.pos_product = cls.env["product.product"].create(
            {
                "name": "Café de prueba",
                "type": "service",
                "list_price": 500.0,
                "available_in_pos": True,
                "taxes_id": [Command.set(cls.itbis.ids)],
            }
        )
        cls.caja1.open_ui()
        cls.pos_session = cls.caja1.current_session_id
        cls.pos_session.set_opening_control(0, None)
        cls.po1 = cls._create_pos_order("00001-001-0001")

    @classmethod
    def _create_pos_order(cls, uid, session=None, **values):
        """A draft order of one coffee, as the till saves it before asking for
        an online payment."""
        session = session or cls.pos_session
        data = {
            "uuid": uid,
            "name": f"Pedido {uid}",
            "session_id": session.id,
            "user_id": cls.env.user.id,
            "partner_id": False,
            "access_token": str(uuid.uuid4()),
            "amount_paid": 0,
            "amount_return": 0,
            "state": "draft",
            "amount_tax": 90.0,
            "amount_total": 590.0,
            "date_order": fields.Datetime.to_string(fields.Datetime.now()),
            "fiscal_position_id": False,
            "lines": [
                Command.create(
                    {
                        "product_id": cls.pos_product.id,
                        "qty": 1,
                        "discount": 0,
                        "tax_ids": [Command.set(cls.itbis.ids)],
                        "price_unit": 500.0,
                        "price_subtotal": 500.0,
                        "price_subtotal_incl": 590.0,
                        "pack_lot_ids": [],
                    }
                )
            ],
            "payment_ids": [],
            **values,
        }
        result = cls.env["pos.order"].sync_from_ui([data])
        order_id = next(o["id"] for o in result["pos.order"] if o["uuid"] == uid)
        return cls.env["pos.order"].browse(order_id)

    # === the customer's phone === #

    def pay_url(self, order, exit_route=None):
        return PaymentPortal._get_pay_route(order.id, order.access_token, exit_route)

    def confirmation_url(self, order, tx, exit_route=None):
        return PaymentPortal._get_landing_route(
            order.id, order.access_token, exit_route=exit_route, tx_id=tx.id
        )

    def open_phone(self, url):
        """The page as the customer's phone gets it: no login, in Spanish."""
        self.authenticate(None, None)
        self.opener.cookies.update(LANG_COOKIE)
        # The first public page of a test class may wait while Odoo builds the
        # website assets again, which can take longer than url_open's 12 s.
        response = self.url_open(url, timeout=PAGE_TIMEOUT)
        self.assertEqual(response.status_code, 200, response.text[:500])
        return response

    def pos_payment_context(self, order):
        return self._get_payment_context(self.open_phone(self.pay_url(order)))

    def pos_create_tx(self, order, coin, provider=None):
        """Create the transaction through `/pos/pay/transaction`, with the
        values of the pay page, as the phone's browser does."""
        context = self.pos_payment_context(order)
        values = {k: context[k] for k in ("amount", "access_token", "landing_route")}
        values.update(
            {
                "provider_id": (provider or self.b1).id,
                "payment_method_id": coin.id,
                "token_id": None,
                "flow": "redirect",
                "tokenization_requested": False,
            }
        )
        return self.make_jsonrpc_request(
            self._build_url(f"/pos/pay/transaction/{order.id}"), values
        )

    def pos_pay(self, order, coin):
        """The spec's ``pay(document, coin)`` for a POS order."""
        values = self.pos_create_tx(order, coin)
        response = self.checkout(values)
        self.assertEqual(response.status_code, 303, response.text[:500])
        self.env.invalidate_all()
        return self.env["payment.transaction"].search(
            [("reference", "=", values["reference"])]
        )

    def expire(self, tx, additional="None", paid="0.00", method="BTC-LN", crypto="0"):
        """The payment window of the BTCPay invoice ends."""
        invoice_id = tx.btcpay_invoiceId
        self.fake.paid[invoice_id] = {method: crypto}
        self.fake.set_invoice(
            invoice_id, status="Expired", additionalStatus=additional, paidAmount=paid
        )
        return self.W("InvoiceExpired", invoice_id)

    # === the till === #

    def till_data(self, order):
        """What the till reads after a bus notification (Community's
        `get_and_set_online_payments_data`), as the cashier."""
        self.env.invalidate_all()
        order = order.with_user(self.cajero).with_context(lang=self.cajero.lang)
        return order.get_and_set_online_payments_data(False)

    @contextmanager
    def capture_bus(self):
        """Record what is sent on the bus, without changing it."""
        sent = []
        BusBus = type(self.env["bus.bus"])
        original = BusBus._sendone

        def _sendone(bus, target, notification_type, message):
            sent.append((target, notification_type, message))
            return original(bus, target, notification_type, message)

        with patch.object(BusBus, "_sendone", _sendone):
            yield sent

    def bus_messages(self, sent, config, name):
        channel = f"{config.access_token}-{name}"
        return [message for _t, kind, message in sent if kind == channel]

    def post_process(self, tx):
        """What Community's post-processing cron does for a done transaction
        (M1 triggers the cron at once, R42; tests run it by hand)."""
        tx._post_process()
        self.env.invalidate_all()
