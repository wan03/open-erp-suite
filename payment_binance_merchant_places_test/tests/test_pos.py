# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance test 33 (R100), point of sale: the customer pays a point-of-sale
order online with Binance Pay at /pos/pay/<order id>, from the cashier's request
or from the self-ordering kiosk; once Binance confirms, the order gets a
pos.payment."""

import json
import uuid
from urllib.parse import parse_qs, urlencode, urlsplit

from odoo import Command, fields
from odoo.tests import new_test_user, tagged

from .common import PlacesCommon


@tagged("post_install", "-at_install")
class TestPlacesPos(PlacesCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pos_user = new_test_user(
            cls.env,
            login="cajero_ficticio",
            name="Cajero Ficticio",
            groups="base.group_user,point_of_sale.group_pos_user",
            company_id=cls.company.id,
        )
        cls.product.write({"available_in_pos": True})
        cls.cash_method = cls.env["pos.payment.method"].create(
            {
                "name": "Efectivo",
                "journal_id": cls.company_data["default_journal_cash"].id,
                "company_id": cls.company.id,
            }
        )
        cls.online_method = cls.env["pos.payment.method"].create(
            {
                "name": "Binance Pay en línea",
                "is_online_payment": True,
                "online_payment_provider_ids": [Command.set(cls.binance.ids)],
                "company_id": cls.company.id,
            }
        )
        cls.pos_config = cls.env["pos.config"].create(
            {
                "name": "Caja Ficticia",
                "company_id": cls.company.id,
                "payment_method_ids": [
                    Command.set((cls.cash_method | cls.online_method).ids)
                ],
            }
        )

    def _open_session(self):
        self.pos_config.with_user(self.pos_user).open_ui()
        session = self.pos_config.current_session_id
        session.set_opening_control(0, None)
        return session

    def _order_values(self, session):
        """An unpaid order of one dozen bread: 1,000.00 DOP and 180.00 ITBIS."""
        return {
            "uuid": str(uuid.uuid4()),
            "session_id": session.id,
            "amount_paid": 0,
            "amount_return": 0,
            "amount_tax": 180.0,
            "amount_total": 1180.0,
            "date_order": fields.Datetime.to_string(fields.Datetime.now()),
            "lines": [
                [
                    0,
                    0,
                    {
                        "product_id": self.product.id,
                        "qty": 1,
                        "discount": 0,
                        "price_unit": 1000.0,
                        "price_subtotal": 1000.0,
                        "price_subtotal_incl": 1180.0,
                        "tax_ids": [[6, 0, self.tax_itbis.ids]],
                    },
                ]
            ],
            "payment_ids": [],
        }

    def _assert_paid_at_pos(self, order, tx):
        """Test 33: the point-of-sale order gets a pos.payment."""
        self.assertEqual(tx.pos_order_id, order)
        self.assertEqual(tx.amount, 1180.0)
        self.post_webhook(tx)
        payment = order.payment_ids.filtered(
            lambda p: p.payment_method_id == self.online_method
        )
        self.assertEqual(len(payment), 1)
        self.assertEqual(payment.amount, 1180.0)
        self.assertEqual(payment.online_account_payment_id, tx.payment_id)
        self.assertEqual(order.state, "paid")

    def test_33_pos_online_payment(self):
        """Test 33, POS online payment (R100): the cashier asks for an online
        payment; the customer pays it with Binance Pay at /pos/pay/<id>."""
        session = self._open_session()
        values = self._order_values(session)
        values.update(
            {
                "name": "Order 00001-001-0001",
                "user_id": self.pos_user.id,
                "state": "draft",
                "access_token": str(uuid.uuid4()),
            }
        )
        result = self.env["pos.order"].with_user(self.pos_user).sync_from_ui([values])
        order = self.env["pos.order"].browse(result["pos.order"][0]["id"])
        self.assertEqual(order.amount_total, 1180.0)
        order.with_user(self.pos_user).get_and_set_online_payments_data(1180.0)
        url = f"/pos/pay/{order.id}?" + urlencode({"access_token": order.access_token})
        tx = self.pay_in_browser(url, "binance_places_pos")
        self._assert_paid_at_pos(order, tx)

    def test_33_pos_self_order(self):
        """Test 33, POS self-order (R100): the kiosk sends the order through the
        self-ordering route and opens /pos/pay/<id> with its exit route; the
        customer pays with Binance Pay."""
        self.pos_config.write(
            {
                "self_ordering_mode": "kiosk",
                "self_ordering_service_mode": "counter",
                "self_ordering_pay_after": "each",
                "use_presets": False,
                "payment_method_ids": [Command.set(self.online_method.ids)],
            }
        )
        session = self._open_session()
        response = self.url_open(
            "/pos-self-order/process-order/kiosk/",
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "call",
                    "id": 1,
                    "params": {
                        "order": self._order_values(session),
                        "access_token": self.pos_config.access_token,
                        "table_identifier": None,
                    },
                }
            ),
            headers={"Content-Type": "application/json"},
        )
        answer = response.json()
        self.assertNotIn("error", answer, answer.get("error"))
        order = self.env["pos.order"].browse(answer["result"]["pos.order"][0]["id"])
        self.assertEqual(order.source, "kiosk")
        self.assertEqual(order.amount_total, 1180.0)
        self.assertEqual(order.state, "draft")
        exit_route = f"/pos-self/{self.pos_config.id}"
        url = f"/pos/pay/{order.id}?" + urlencode(
            {"access_token": order.access_token, "exit_route": exit_route}
        )
        tx = self.pay_in_browser(url, "binance_places_pos")
        landing = urlsplit(tx.landing_route)
        self.assertEqual(parse_qs(landing.query)["exit_route"], [exit_route])
        self._assert_paid_at_pos(order, tx)
