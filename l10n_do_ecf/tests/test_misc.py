import ssl
from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from ..models.l10n_do_ecf_client import _SESSIONS, _Tls12Adapter
from .common import EcfCommon

START = "2026-06-15 12:00:00"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestEcfMisc(EcfCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.create_range("31", 1, 100, "2026-12-31")

    def _list_buyer(self, url_auth=""):
        # R70a: the buyer's certificate is issued under a trusted CA.
        self.trust_ca()
        key, cert = self.make_buyer_certificate()
        self.fake.buyer_key, self.fake.buyer_certificate = key, cert
        self.fake.directory["199009002"] = (
            200,
            [
                {
                    "nombre": "Comprador Ficticio",
                    "rnc": "199009002",
                    "urlRecepcion": "https://buyer.example/test/",
                    "urlAceptacion": "https://buyer.example/test",
                    "urlOpcional": url_auth,
                }
            ],
        )

    def test_r64_buyer_authentication(self):
        """R64: with urlOpcional, a buyer token is obtained, cached and sent; URLs are
        joined with exactly one slash; a directory list is accepted."""
        with freeze_time(START):
            self._list_buyer(url_auth="https://buyer.example/test/")
            self.fake.buyer_requires_auth = True
            first = self.make_invoice(send=True)
            self.assertEqual(first.l10n_do_ecf_delivery_state, "received")
            self.assertEqual(self.fake.count("buyer_seed"), 1)
            self.assertEqual(self.fake.count("buyer_validate"), 1)
            urls = [
                c["url"] for c in self.fake.calls if c["operation"].startswith("buyer_")
            ]
            self.assertIn(
                "https://buyer.example/test/fe/autenticacion/api/semilla", urls
            )
            self.assertIn("https://buyer.example/test/fe/recepcion/api/ecf", urls)
            reception = next(
                c for c in self.fake.calls if c["operation"] == "buyer_reception"
            )
            self.assertEqual(
                reception["headers"]["Authorization"], "Bearer buyer-token-1"
            )
            second = self.make_invoice(send=True)
            self.assertEqual(second.l10n_do_ecf_delivery_state, "received")
            self.assertEqual(
                self.fake.count("buyer_seed"), 1, "R64: the token is cached"
            )

    def test_r66_delivery_retried_with_backoff(self):
        """R66: a transport failure towards the buyer is retried with back-off."""
        with freeze_time(START) as frozen:
            self._list_buyer()
            self.fake.buyer_down = 1
            move = self.make_invoice(send=True)
            document = move.l10n_do_ecf_document_id
            self.assertEqual(document.delivery_state, "pending")
            self.assertTrue(document.delivery_next_at)
            frozen.tick(timedelta(minutes=2))
            self.env["l10n_do_ecf.document"]._cron_process()
            self.assertEqual(document.delivery_state, "received")

    def test_r66_delivery_gives_up_after_72_hours(self):
        """R66: after 72 hours of transport failures the delivery needs review."""
        with freeze_time(START) as frozen:
            self._list_buyer()
            self.fake.buyer_down = 1000
            move = self.make_invoice(send=True)
            frozen.tick(timedelta(hours=73))
            self.env["l10n_do_ecf.document"]._cron_process()
            self.assertEqual(move.l10n_do_ecf_delivery_state, "delivery_error")
            self.assertTrue(move.l10n_do_ecf_needs_review)

    def test_r51_stop_after_72_hours(self):
        """R51: checks stop after 72 hours without a final state; needs review."""
        with freeze_time(START) as frozen:
            for _i in range(200):
                self.fake.status.append({"codigo": 3, "estado": "En Proceso"})
            move = self.make_invoice(send=True)
            document = move.l10n_do_ecf_document_id
            checks = []
            for _hour in range(75):
                frozen.tick(timedelta(hours=1))
                self.env["l10n_do_ecf.document"]._cron_process()
                checks.append(document.check_count)
            self.assertEqual(move.l10n_do_ecf_state, "sent")
            self.assertTrue(document.needs_review)
            self.assertFalse(document.next_check_at)
            self.assertEqual(checks[-1], checks[-2], "no more checks after the stop")

    def test_r51_backoff_intervals(self):
        """R51: 1, 2, 4, 8, 16, 32 minutes, then every hour."""
        from ..models.l10n_do_ecf_document import backoff_minutes

        self.assertEqual(
            [backoff_minutes(i) for i in range(8)], [1, 2, 4, 8, 16, 32, 60, 60]
        )

    def test_r51_not_found_in_first_hour(self):
        """R51: "not found" within the first hour is treated as in process."""
        with freeze_time(START) as frozen:
            self.fake.status.extend([{"codigo": 0}, {"codigo": 0}])
            move = self.make_invoice(send=True)
            self.assertEqual(move.l10n_do_ecf_state, "sent")
            frozen.tick(timedelta(minutes=90))
            self.env["l10n_do_ecf.document"]._cron_process()
            self.assertEqual(move.l10n_do_ecf_state, "send_failed")
            self.assertTrue(move.l10n_do_ecf_needs_review)

    def test_r92_service_urls(self):
        """R92: the URLs to register, from the public base URL; HTTPS warning."""
        self.company.l10n_do_ecf_public_base_url = "http://erp.example:8069/"
        urls = self.company.l10n_do_ecf_service_urls
        self.assertIn("http://erp.example:8069/fe/aprobacioncomercial/api/ecf", urls)
        self.assertIn("http://erp.example:8069/fe/autenticacion/api/semilla", urls)
        self.assertIn(
            "http://erp.example:8069/fe/autenticacion/api/validacioncertificado", urls
        )
        self.assertTrue(self.company.l10n_do_ecf_service_url_warning)
        self.company.l10n_do_ecf_public_base_url = "https://erp.example"
        self.assertFalse(self.company.l10n_do_ecf_service_url_warning)

    def test_r102_tls_and_sessions(self):
        """R102: TLS 1.2 or later, one persistent session per company and env."""
        adapter = _Tls12Adapter()
        context = adapter.poolmanager.connection_pool_kw["ssl_context"]
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        client = self.env["l10n_do_ecf.client"]
        first = client._get_session(self.company, "testecf")
        self.assertIs(first, client._get_session(self.company, "testecf"))
        self.assertIsNot(first, client._get_session(self.company, "ecf"))
        self.assertIn((self.env.cr.dbname, self.company.id, "testecf"), _SESSIONS)

    def test_r78_partner_fiscal_category(self):
        """R78: defaults from the tax ID and the country."""
        Partner = self.env["res.partner"]
        self.assertEqual(self.partner_a.l10n_do_ecf_fiscal_category, "taxpayer")
        self.assertEqual(self.partner_b.l10n_do_ecf_fiscal_category, "final_consumer")
        foreign = Partner.create(
            {"name": "Foreign", "country_id": self.env.ref("base.us").id}
        )
        self.assertEqual(foreign.l10n_do_ecf_fiscal_category, "foreign")
        government = Partner.create({"name": "Ministerio Ficticio"})
        government.l10n_do_ecf_fiscal_category = "government"
        self.assertEqual(government.l10n_do_ecf_fiscal_category, "government")
        draft = self.make_invoice(partner=government, post=False)
        self.assertEqual(draft.l10n_latam_document_type_id.code, "45")

    def test_r77_r79_presets(self):
        """R77, R79: presets for l10n_do taxes and common units."""
        ref = self.env["account.chart.template"].with_company(self.company).ref
        self.assertEqual(ref("tax_18_sale").l10n_do_ecf_billing_indicator, "1")
        self.assertEqual(ref("tax_0_sale").l10n_do_ecf_billing_indicator, "4")
        self.assertEqual(ref("tax_tip_sale").l10n_do_ecf_additional_tax_code, "001")
        self.assertEqual(ref("tax_10_telco").l10n_do_ecf_additional_tax_code, "004")
        self.assertEqual(
            ref("ret_10_income_dividend").l10n_do_ecf_withholding_kind, "isr"
        )
        self.assertEqual(
            ref("ret_100_tax_person").l10n_do_ecf_withholding_kind, "itbis"
        )
        self.assertFalse(ref("tax_9_purch").l10n_do_ecf_billing_indicator)
        units = {
            "uom.product_uom_unit": 43,
            "uom.product_uom_kgm": 21,
            "uom.product_uom_gram": 17,
            "uom.product_uom_litre": 24,
            "uom.product_uom_meter": 26,
            "uom.product_uom_hour": 19,
        }
        for xmlid, code in units.items():
            self.assertEqual(self.env.ref(xmlid).l10n_do_ecf_unit_code, code)

    def test_r48_token_not_in_logs(self):
        """R48: tokens and passwords never reach exchange logs or messages."""
        with freeze_time(START):
            move = self.make_invoice(send=True)
            texts = [move.message_ids.mapped("body")]
            exchanges = move.l10n_do_ecf_document_id.exchange_ids
            texts += exchanges.mapped("body") + exchanges.mapped("url")
            joined = " ".join(str(t) for t in texts)
            self.assertNotIn("token-1", joined)
            self.assertNotIn("prueba", joined.lower().replace("prueba ficticia", ""))
