# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Places `contract` and `donation` of specs/payment_btcpay_coins.md
(acceptance tests 10 and 21). The data is the fictional data of
`payment_btcpay_coins`' tests; no test reaches the network."""

from freezegun import freeze_time

from odoo import Command
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment_btcpay_coins.tests.common import NOW, BTCPayCoinsHttpCommon

_LOGGERS = (
    "odoo.addons.payment_btcpayserver.controllers.main",
    "odoo.addons.payment_btcpay_coins.controllers.main",
    "odoo.addons.payment_btcpay_coins.models.payment_transaction",
    "odoo.addons.payment.models.payment_transaction",
)

DONOR_EMAIL = "donante@ejemplo.test"


@tagged("post_install", "-at_install")
@freeze_time(NOW)
class TestPlaces(BTCPayCoinsHttpCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["website_payment"], ["es_DO"], overwrite=True
        )
        cls.k1 = cls.env["contract.contract"].create(
            {
                "name": "Contrato K1",
                "partner_id": cls.p1.id,
                "company_id": cls.c1.id,
                "contract_type": "sale",
                "line_recurrence": True,
                "contract_line_ids": [
                    Command.create(
                        {
                            "product_id": cls.product.id,
                            "name": "Servicio mensual",
                            "quantity": 1,
                            "uom_id": cls.product.uom_id.id,
                            "price_unit": 1000.0,
                            "recurring_rule_type": "monthly",
                            "recurring_interval": 1,
                            "date_start": "2026-12-01",
                            "recurring_next_date": "2026-12-01",
                        }
                    )
                ],
            }
        )
        cls.fk = cls.k1.recurring_create_invoice()
        if cls.fk.state == "draft":
            cls.fk.action_post()
        # A website of the test company, answering at the test server's
        # address, for the donation pages.
        es_do = cls.env["res.lang"]._lang_get("es_DO")
        cls.website = cls.env["website"].create(
            {
                "name": "Sitio de prueba",
                "company_id": cls.c1.id,
                "domain": cls.base_url(),
                "sequence": 1,
                "language_ids": [Command.set(es_do.ids)],
                "default_lang_id": es_do.id,
            }
        )

    def setUp(self):
        super().setUp()
        # Keep sent emails, so that the test can read them.
        self.patch(self.registry["mail.mail"], "unlink", lambda mails: True)

    # === Test 10, place `contract` === #

    @mute_logger(*_LOGGERS, "odoo.http")
    def test_10_contract_invoice(self):
        """Test 10 (R16, R14, R17): an invoice whose line comes from a
        contract line is placed `contract`; its portal page offers the coins
        of place `contract`, and its transaction is placed `contract`."""
        self.assertEqual(len(self.fk), 1)
        self.assertTrue(self.fk.invoice_line_ids.contract_line_id)
        Tx = self.env["payment.transaction"]
        self.assertEqual(Tx._btcpay_place_for(invoices=self.fk), "contract")
        self.assertEqual(Tx._btcpay_place_for(invoices=self.f1), "invoice")
        self.assertEqual(Tx._btcpay_place_for(invoices=self.fk | self.f1), "contract")
        # Lightning is not offered for contract invoices; Bitcoin is.
        self.remove_place(self.coin_ln, "contract")
        offered = self.offered_coins(self.fk)
        self.assertIn(self.coin_btc, offered)
        self.assertNotIn(self.coin_ln, offered)
        self.assertIn(self.coin_ln, self.offered_coins(self.f1))
        values = self.create_tx(self.fk, self.coin_btc)
        tx = Tx.search([("reference", "=", values["reference"])])
        self.assertEqual(tx.btcpay_place_id.code, "contract")
        # R17: a page open before the change cannot pay with Lightning.
        answer = self.create_tx(self.fk, self.coin_ln, raw=True)
        self.assertIn("error", answer)
        self.assertIn(
            "Esta moneda no está disponible para este pago.",
            str(answer["error"]),
        )

    # === Test 21, place `donation` === #

    def donation_page(self):
        self.authenticate(None, None)
        response = self.url_open(
            f"/donation/pay?amount=500&currency_id={self.dop.id}"
            f"&company_id={self.c1.id}"
        )
        self.assertEqual(response.status_code, 200)
        return response

    def donate(self, coin):
        self.donation_page()
        return self.make_jsonrpc_request(
            self._build_url("/donation/transaction/0"),
            {
                "provider_id": self.b1.id,
                "payment_method_id": coin.id,
                "token_id": None,
                "amount": 500.0,
                "currency_id": self.dop.id,
                "partner_id": False,
                "access_token": "",
                "flow": "redirect",
                "tokenization_requested": False,
                "landing_route": "/donation/pay",
                "partner_details": {
                    "name": "Donante de prueba",
                    "email": DONOR_EMAIL,
                    "country_id": self.env.ref("base.do").id,
                },
                "donation_comment": "",
                "donation_recipient_email": "avisos@ejemplo.test",
            },
        )

    def donor_mails(self, subject):
        return self.env["mail.mail"].search(
            [("email_to", "ilike", DONOR_EMAIL), ("subject", "ilike", subject)]
        )

    def test_21_donation_page(self):
        """Test 21 (R14, R16): /donation/pay offers the coins of place
        `donation`."""
        self.remove_place(self.coin_ln, "donation")
        context = self._get_payment_context(self.donation_page())
        offered = self.env["payment.method"].browse(context["payment_method_ids"])
        self.assertIn(self.coin_btc, offered)
        self.assertNotIn(self.coin_ln, offered)
        self.availability(self.coin_ln).place_ids |= self.place["donation"]
        context = self._get_payment_context(self.donation_page())
        offered = self.env["payment.method"].browse(context["payment_method_ids"])
        self.assertIn(self.coin_ln, offered)

    @mute_logger(*_LOGGERS)
    def test_21b_donation_confirmed(self):
        """Test 21 (R16, R43): a donation transaction is placed `donation`;
        from pending to done, the donor gets Community's thank-you email and
        «Pago confirmado»."""
        # The coin is offered for donations only, as the place is computed
        # when the transaction is created.
        self.remove_place(self.coin_btc, "link")
        values = self.donate(self.coin_btc)
        tx = self.env["payment.transaction"].search(
            [("reference", "=", values["reference"])]
        )
        self.assertTrue(tx.is_donation)
        self.assertEqual(tx.partner_lang, "es_DO")
        self.assertEqual(tx.btcpay_place_id.code, "donation")
        response = self.checkout(values)
        self.assertEqual(response.status_code, 303, response.text[:500])
        self.env.invalidate_all()
        self.assertEqual(tx.btcpay_invoiceId, "INV1")
        self.processing(tx)
        self.assertEqual(tx.state, "pending")
        self.assertFalse(self.donor_mails("Pago confirmado"))
        self.settle(tx)
        self.assertEqual(tx.state, "done")
        tx._post_process()
        self.env.invalidate_all()
        self.assertEqual(len(self.donor_mails("Pago confirmado")), 1)
        self.assertEqual(len(self.donor_mails("donaci")), 1)

    def test_21c_flagged_after_creation(self):
        """Test 21 (R16): a transaction flagged as a donation after its
        creation, as Community's donation route does, is placed `donation`."""
        tx = self.env["payment.transaction"].create(
            {
                "provider_id": self.b1.id,
                "payment_method_id": self.coin_btc.id,
                "amount": 500.0,
                "currency_id": self.dop.id,
                "partner_id": self.p1.id,
                "reference": "DON-PRUEBA-1",
            }
        )
        self.assertEqual(tx.btcpay_place_id.code, "link")
        tx.is_donation = True
        self.assertEqual(tx.btcpay_place_id.code, "donation")

    @mute_logger(*_LOGGERS)
    def test_21d_donation_underpaid(self):
        """R34, R57: a donor who pays too little is told at the address they
        gave, as the donation is made by the website's public partner."""
        values = self.donate(self.coin_btc)
        tx = self.env["payment.transaction"].search(
            [("reference", "=", values["reference"])]
        )
        self.assertFalse(tx.partner_id.email)
        response = self.checkout(values)
        self.assertEqual(response.status_code, 303, response.text[:500])
        self.env.invalidate_all()
        self.fake.paid[tx.btcpay_invoiceId] = {"BTC-CHAIN": "0.00005"}
        self.fake.set_invoice(
            tx.btcpay_invoiceId,
            status="Expired",
            additionalStatus="PaidPartial",
            paidAmount="295.00",
        )
        self.W("InvoiceExpired", tx.btcpay_invoiceId)
        self.assertEqual(tx.state, "cancel")
        self.assertEqual(len(self.donor_mails("Estamos revisando su pago")), 1)
