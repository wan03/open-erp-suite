# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Which coins a payment page offers, and the checkout of a coin (spec
sections 3.2, 4 and 5.2; acceptance tests 5-18, 20 and 46)."""

from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment import utils as payment_utils

from .common import NOW, STORE, BTCPayCoinsHttpCommon

_LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.addons.payment.models.payment_transaction",
    "odoo.http",
)


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestPaymentForm(BTCPayCoinsHttpCommon):
    def test_05_places(self):
        """Test 5 (R11, R14): the invoice page offers the coins of place
        'invoice'; a coin without that place is not offered."""
        all_four = self.coin_btc | self.coin_ln | self.coin_tron | self.coin_xmr
        self.assertEqual(self.offered_coins(self.f1), all_four)
        self.remove_place(self.coin_xmr, "invoice")
        self.assertEqual(self.offered_coins(self.f1), all_four - self.coin_xmr)

    def test_05b_no_coin_no_provider(self):
        """R11: where no coin is offered, the provider is not shown."""
        for coin in self.coin_btc | self.coin_ln | self.coin_tron | self.coin_xmr:
            self.remove_place(coin, "invoice")
        self.authenticate("u1", "u1u1u1u1")
        response = self.url_open(self.f1.get_portal_url())
        self.assertNotIn(f'data-provider-id="{self.b1.id}"', response.text)

    def test_06_store_snapshot(self):
        """Test 6 (R4): a coin the store does not have is not offered; with a
        stale snapshot the coins are offered as configured and the provider
        form warns."""
        self._set_snapshot(["BTC-CHAIN", "BTC-LN", "USDT-TRON"], "2026-12-01 11:30:00")
        self.assertNotIn(self.coin_xmr, self.offered_coins(self.f1))
        self._set_snapshot(["BTC-CHAIN", "BTC-LN", "USDT-TRON"], "2026-12-01 09:00:00")
        self.assertIn(self.coin_xmr, self.offered_coins(self.f1))
        self.b1.invalidate_recordset()
        self.assertEqual(
            self.b1.with_user(self.admin)
            .with_context(lang="es_DO", tz="America/Santo_Domingo")
            .btcpay_snapshot_warning,
            "La lista de monedas activas en BTCPay no se ha actualizado desde "
            "01/12/2026 05:00.",
        )

    def test_07_rates(self):
        """Test 7 (R5): no rate, no coin, per currency; answers are cached 10
        minutes."""
        del self.fake.rates["XMR_DOP"]
        self.assertNotIn(self.coin_xmr, self.offered_coins(self.f1))
        self.assertIn(self.coin_xmr, self.offered_coins(self.f2))
        self.assertEqual(
            self.b1.with_context(lang="es_DO").btcpay_rate_warning,
            "BTCPay no tiene tipo de cambio para XMR_DOP. Revise las reglas de "
            "cambio de la tienda en BTCPay.",
        )
        with freeze_time("2026-12-01 12:05:00"):
            count = len(self.fake.calls_to("GET", "/rates"))
            self.offered_coins(self.f1)
            self.assertEqual(len(self.fake.calls_to("GET", "/rates")), count)
        with freeze_time("2026-12-01 12:11:00"):
            self.offered_coins(self.f1)
            self.assertGreater(len(self.fake.calls_to("GET", "/rates")), count)

    @mute_logger("odoo.addons.payment_btcpay_coins.models.payment_provider")
    def test_07b_rates_unreachable(self):
        """R5: when BTCPay cannot be reached the last answer up to 24 hours
        old is used; with no answer at all the coin is offered."""
        del self.fake.rates["XMR_DOP"]
        self.offered_coins(self.f1)
        self.fake.failures[("GET", "/rates")] = 503
        with freeze_time("2026-12-01 20:00:00"):
            self.assertNotIn(self.coin_xmr, self.offered_coins(self.f1))
        with freeze_time("2026-12-02 13:00:00"):
            self.assertIn(self.coin_xmr, self.offered_coins(self.f1))

    def test_08_bounds(self):
        """Test 8 (R6): minimum and maximum in the company currency."""
        row = self.availability(self.coin_btc)
        row.minimum_amount = 1000.0
        self.assertIn(self.coin_btc, self.offered_coins(self.f1))
        self.assertNotIn(self.coin_btc, self.offered_coins(self.f3))
        self.assertIn(self.coin_btc, self.offered_coins(self.f2))  # USD 100 = 6,000
        row.maximum_amount = 5000.0
        self.assertNotIn(self.coin_btc, self.offered_coins(self.f2))

    def test_09_coin_lines(self):
        """Test 9 (R10): each coin shows how long it takes and how long the
        rate is held."""
        html = self.invoice_page(self.f1)
        self.assertIn(
            "Se confirma en la red de Bitcoin (normalmente entre 10 y 60 minutos). "
            "El tipo de cambio se mantiene 15 minutos.",
            html,
        )
        self.assertIn("USDT en la red Tron. Envíe solo desde esa red.", html)
        self.assertIn("Pago instantáneo con una billetera Lightning.", html)
        self.assertIn(
            "Se confirma en la red de Monero (normalmente entre 2 y 20 minutos).",
            html,
        )

    def test_10_places_of_transactions(self):
        """Test 10 (R15, R16): an invoice payment is placed 'invoice', a bare
        payment link 'link'; with no document the place is 'link'."""
        tx = self.pay(self.f1, self.coin_btc)
        self.assertEqual(tx.btcpay_place_id.code, "invoice")
        Tx = self.env["payment.transaction"]
        self.assertEqual(Tx._btcpay_place_for(), "link")
        self.assertEqual(Tx._btcpay_place_for(is_donation=True), "donation")
        self.assertEqual(Tx._btcpay_place_for(invoices=self.f1), "invoice")
        # A payment link for P1, DOP 100.00, without document.
        self.authenticate("u1", "u1u1u1u1")
        values = self.make_jsonrpc_request(
            self._build_url("/payment/transaction"),
            {
                "provider_id": self.b1.id,
                "payment_method_id": self.coin_ln.id,
                "token_id": None,
                "amount": 100.0,
                "currency_id": self.dop.id,
                "partner_id": self.p1.id,
                "flow": "redirect",
                "tokenization_requested": False,
                "landing_route": "/payment/confirmation",
                "reference_prefix": "enlace",
                "is_validation": False,
                "access_token": payment_utils.generate_access_token(
                    self.p1.id, 100.0, self.dop.id, env=self.env
                ),
            },
        )
        link_tx = Tx.search([("reference", "=", values["reference"])])
        self.assertEqual(link_tx.btcpay_place_id.code, "link")

    def test_11_refused_at_creation(self):
        """Test 11 (R17): a coin that lost the place cannot start a payment."""
        self.remove_place(self.coin_xmr, "invoice")
        with mute_logger(*_LOGGERS):
            answer = self.create_tx(self.f1, self.coin_xmr, raw=True)
        self.assertEqual(
            answer["error"]["data"]["message"],
            "Esta moneda no está disponible para este pago.",
        )
        self.assertFalse(
            self.env["payment.transaction"].search([("invoice_ids", "in", self.f1.ids)])
        )

    def test_12_invoice_request(self):
        """Test 12 (R8, R26-R29, R75): the BTCPay invoice is quoted in the
        document's currency and offers only the chosen coin."""
        tx = self.pay(self.f1, self.coin_btc)
        posts = self.fake.calls_to("POST", f"/stores/{STORE}/invoices")
        self.assertEqual(len(posts), 1)
        body = posts[0]["json"]
        self.assertEqual(body["amount"], "2360.00")
        self.assertEqual(body["currency"], "DOP")
        self.assertEqual(
            body["metadata"], {"orderId": tx.reference, "itemDesc": "INV/2026/00001"}
        )
        self.assertEqual(
            body["checkout"],
            {
                "paymentMethods": ["BTC-CHAIN"],
                "defaultPaymentMethod": "BTC-CHAIN",
                "expirationMinutes": 15,
                "monitoringMinutes": 1440,
                "speedPolicy": "MediumSpeed",
                "paymentTolerance": 0,
                "redirectURL": f"{self.b1.get_base_url()}/payment/btcpay/return",
                "redirectAutomatically": True,
            },
        )
        self.assertNotIn("posData", body["metadata"])

    def test_13_lightning_ids(self):
        """Test 13 (R8): only the coin's ids that the store has are sent."""
        self.pay(self.f1, self.coin_ln)
        body = self.fake.calls_to("POST", "/invoices")[-1]["json"]
        self.assertEqual(body["checkout"]["paymentMethods"], ["BTC-LN"])
        self._set_snapshot(
            ["BTC-CHAIN", "BTC-LN", "BTC-LNURL", "USDT-TRON", "XMR-CHAIN"]
        )
        self.pay(self.f4, self.coin_ln)
        body = self.fake.calls_to("POST", "/invoices")[-1]["json"]
        self.assertEqual(body["checkout"]["paymentMethods"], ["BTC-LN", "BTC-LNURL"])

    def test_14_buyer_data(self):
        """Test 14 (R25): buyer name and email only when the setting is on."""
        self.b1.btcpay_send_buyer_data = True
        self.pay(self.f1, self.coin_btc)
        metadata = self.fake.calls_to("POST", "/invoices")[-1]["json"]["metadata"]
        self.assertEqual(metadata["buyerName"], "Ana Pérez")
        self.assertEqual(metadata["buyerEmail"], "ana@ejemplo.test")

    def test_15_recheck_at_checkout(self):
        """Test 15 (R9): the coin is checked again before BTCPay is called."""
        values = self.create_tx(self.f1, self.coin_xmr)
        self.remove_place(self.coin_xmr, "invoice")
        with mute_logger(*_LOGGERS):
            response = self.checkout(values)
        self.assertIn(
            "Esta moneda ya no está disponible para este pago. Vuelva atrás y "
            "elija otra forma de pago.",
            response.text,
        )
        self.assertFalse(self.fake.calls_to("POST", "/invoices"))
        self.env.invalidate_all()
        tx = self.env["payment.transaction"].search(
            [("reference", "=", values["reference"])]
        )
        self.assertEqual(tx.state, "error")
        self.assertEqual(
            tx.state_message,
            "Esta moneda ya no está disponible para este pago. Vuelva atrás y "
            "elija otra forma de pago.",
        )

    def test_16_reuse(self):
        """Test 16 (R30): a payable invoice is reused only while it offers the
        same coins."""
        values = self.create_tx(self.f1, self.coin_btc)
        self.assertEqual(self.checkout(values).status_code, 303)
        self.assertEqual(len(self.fake.calls_to("POST", "/invoices")), 1)
        response = self.checkout(values)
        self.assertEqual(
            response.headers["Location"], self.fake.invoices["INV1"]["checkoutLink"]
        )
        self.assertEqual(len(self.fake.calls_to("POST", "/invoices")), 1)
        self.fake.invoices["INV1"]["checkout"]["paymentMethods"] = [
            "BTC-CHAIN",
            "BTC-LN",
        ]
        response = self.checkout(values)
        self.assertEqual(len(self.fake.calls_to("POST", "/invoices")), 2)
        self.assertEqual(
            response.headers["Location"], self.fake.invoices["INV2"]["checkoutLink"]
        )

    def test_17_generic_method(self):
        """Test 17 (R7, R8, R10, R47): the generic method offers the union of
        the coins of the place; with two coins paid the largest is kept and
        the refund is manual."""
        self.b1.payment_method_ids += self.generic
        self.generic.active = True
        html = self.invoice_page(self.f1)
        self.assertIn(
            "Monedas aceptadas: Bitcoin, Bitcoin Lightning, USDT (Tron), Monero.", html
        )
        tx = self.pay(self.f1, self.generic)
        body = self.fake.calls_to("POST", "/invoices")[-1]["json"]
        self.assertEqual(
            body["checkout"]["paymentMethods"],
            ["BTC-CHAIN", "BTC-LN", "USDT-TRON", "XMR-CHAIN"],
        )
        self.fake.paid["INV1"] = {"BTC-CHAIN": "0.0003", "XMR-CHAIN": "0.05"}
        self.fake.set_invoice(
            "INV1", status="Settled", additionalStatus="None", paidAmount="2360.00"
        )
        self.W("InvoiceSettled", "INV1")
        self.assertEqual(tx.state, "done")
        self.assertEqual(tx.btcpay_method_code, "BTC-CHAIN")
        self.assertIn("XMR-CHAIN", tx.btcpay_other_methods)
        self.assertEqual(tx.btcpay_refund_route, "manual")

    def test_18_other_providers(self):
        """Test 18 (R20): another provider is offered whatever the coin
        places are."""
        other = self.env["payment.provider"].create(
            {
                "name": "Otro",
                "code": "none",
                "state": "test",
                "is_published": True,
                "company_id": self.c1.id,
                "journal_id": self.banco.id,
                "payment_method_ids": [
                    (6, 0, self.env.ref("payment.payment_method_card").ids)
                ],
            }
        )
        self.env.ref("payment.payment_method_card").active = True
        for coin in self.coin_btc | self.coin_ln | self.coin_tron | self.coin_xmr:
            self.remove_place(coin, "invoice")
        self.authenticate("u1", "u1u1u1u1")
        response = self.url_open(self.f1.get_portal_url())
        context = self._get_payment_context(response)
        self.assertIn(
            self.env.ref("payment.payment_method_card").id,
            context["payment_method_ids"],
        )
        self.assertIn(f'data-provider-id="{other.id}"', response.text)

    def test_20_payment_links(self):
        """Test 20 (R14, R16): a link for an invoice offers the coins of place
        'invoice'; a link without document those of place 'link'."""
        self.remove_place(self.coin_xmr, "link")
        self.remove_place(self.coin_tron, "invoice")
        wizard = (
            self.env["payment.link.wizard"]
            .with_context(active_model="account.move", active_id=self.f1.id)
            .create({})
        )
        self.authenticate(None, None)
        response = self.url_open(wizard.link)
        self.assertEqual(response.status_code, 200)
        offered = self.env["payment.method"].browse(
            self._get_payment_context(response)["payment_method_ids"]
        )
        self.assertNotIn(self.coin_tron, offered)
        self.assertIn(self.coin_xmr, offered)
        url = "/payment/pay?" + "&".join(
            f"{k}={v}"
            for k, v in {
                "amount": 100.0,
                "currency_id": self.dop.id,
                "partner_id": self.p1.id,
                "company_id": self.c1.id,
                "access_token": payment_utils.generate_access_token(
                    self.p1.id, 100.0, self.dop.id, env=self.env
                ),
            }.items()
        )
        response = self.url_open(url)
        offered = self.env["payment.method"].browse(
            self._get_payment_context(response)["payment_method_ids"]
        )
        self.assertNotIn(self.coin_xmr, offered)
        self.assertIn(self.coin_tron, offered)

    def test_46_stale_checkout(self):
        """Test 46 (R70): a checkout older than 24 hours is refused."""
        values = self.create_tx(self.f1, self.coin_btc)
        tx = self.env["payment.transaction"].search(
            [("reference", "=", values["reference"])]
        )
        self.env.cr.execute(
            "UPDATE payment_transaction SET create_date = %s WHERE id = %s",
            [fields.Datetime.now() - timedelta(hours=24, minutes=1), tx.id],
        )
        self.env.invalidate_all()
        with mute_logger(*_LOGGERS):
            response = self.checkout(values)
        self.assertIn(
            "Este intento de pago venció. Vuelva a la página de pago.", response.text
        )
        self.assertFalse(self.fake.calls_to("POST", "/invoices"))

    def test_r42_trigger_is_used(self):
        """R42 helper: the post-processing cron exists for the trigger."""
        cron = self.env.ref("payment.cron_post_process_payment_tx")
        with patch.object(type(cron), "_trigger") as trigger:
            tx = self.pay(self.f1, self.coin_ln)
            self.settle(tx, method="BTC-LN")
        self.assertTrue(trigger.called)
