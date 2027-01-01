# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import json
from datetime import date

import requests

from odoo import fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.modules.neutralize import get_neutralization_queries
from odoo.tests import tagged

from .common import SERIAL, BinanceCommon, fail, ok

CERTS_NEW = "/binancepay/openapi/certificates-new"


@tagged("post_install", "-at_install")
class TestProviderSetup(BinanceCommon):
    def test_r01_provider_and_method(self):
        """R1, R7: the module makes the provider and the method; the method is
        linked and is enabled once the provider leaves the disabled state."""
        provider = self.env.ref(
            "payment_binance_merchant.payment_provider_binance_merchant"
        )
        self.assertEqual(provider.code, "binance_merchant")
        self.assertEqual(provider.name, "Binance Pay")
        self.assertTrue(provider.image_128)
        self.assertEqual(self.pm_binance.code, "binance_merchant")
        self.assertEqual(self.pm_binance.name, "Binance Pay")
        self.assertIn(self.pm_binance, provider.payment_method_ids)
        self.assertEqual(
            provider._get_default_payment_method_codes(), {"binance_merchant"}
        )
        self.assertTrue(self.pm_binance.active)
        self.assertTrue(provider.redirect_form_view_id)

    def test_r02_credentials(self):
        """R2: keys are system-only, not copied, and required unless disabled."""
        for name in ("binance_api_key", "binance_secret_key"):
            self.assertEqual(self.binance._fields[name].groups, "base.group_system")
            self.assertFalse(self.binance._fields[name].copy)
        user = self._create_new_internal_user(login="binance_internal")
        with self.assertRaises(AccessError):
            self.binance.with_user(user).read(["binance_secret_key"])
        copy = self.binance.copy()
        self.assertFalse(copy.binance_api_key)
        self.assertFalse(copy.binance_secret_key)
        with self.assertRaises(ValidationError):
            copy.state = "test"

    def test_r03_default_prefix(self):
        """R3: the default prefix is the first 4 characters of the database
        uuid, without hyphens, in upper case."""
        uuid = self.env["ir.config_parameter"].sudo().get_param("database.uuid")
        expected = uuid.replace("-", "")[:4].upper()
        self.assertEqual(
            self.env["payment.provider"]._default_binance_trade_prefix(), expected
        )
        provider = self.env["payment.provider"].create(
            {"name": "Binance 2", "code": "binance_merchant"}
        )
        self.assertEqual(provider.binance_trade_prefix, expected)

    def test_r04_api_url(self):
        """R4: the API URL must start with https://."""
        self.assertEqual(self.binance.binance_api_url, "https://bpay.binanceapi.com")
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.binance.binance_api_url = "http://bpay.binanceapi.com"
        self.binance.binance_api_url = "https://bpay.example.test"

    def test_r04_test_state_warning_in_view(self):
        """R4 (M23): the form says that test state moves real money."""
        arch = self.env["payment.provider"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        self.assertIn(
            "Binance has no test environment: payments made in test state are real.",
            arch,
        )

    def test_r06_features(self):
        """R6: no saved methods, no manual capture, no express checkout; so the
        provider is not offered when saving a method is required."""
        self.assertFalse(self.binance.support_tokenization)
        self.assertFalse(self.binance.support_manual_capture)
        self.assertFalse(self.binance.support_express_checkout)
        providers = self.env["payment.provider"]._get_compatible_providers(
            self.company_do.id,
            self.customer.id,
            1180.0,
            currency_id=self.currency_dop.id,
            force_tokenization=True,
        )
        self.assertNotIn(self.binance, providers)
        providers = self.env["payment.provider"]._get_compatible_providers(
            self.company_do.id,
            self.customer.id,
            1180.0,
            currency_id=self.currency_dop.id,
            is_express_checkout=True,
        )
        self.assertNotIn(self.binance, providers)

    def test_26_neutralize(self):
        """Test 26 (R8): neutralization clears both keys and the store."""
        queries = list(get_neutralization_queries(["payment_binance_merchant"]))
        self.assertTrue(queries)
        self.env.flush_all()
        for query in queries:
            self.env.cr.execute(query)
        self.binance.invalidate_recordset()
        provider = self.binance.sudo()
        self.assertFalse(provider.binance_api_key)
        self.assertFalse(provider.binance_secret_key)
        self.assertFalse(provider.binance_cert_new)
        self.assertFalse(provider.binance_cert_old)


@tagged("post_install", "-at_install")
class TestCurrencies(BinanceCommon):
    def _offered(self, currency):
        providers = self.env["payment.provider"]._get_compatible_providers(
            self.company_do.id, self.customer.id, 100.0, currency_id=currency.id
        )
        return self.binance in providers

    def test_06_currency_filter(self):
        """Test 6 (R20): ISK is not offered until it is added to the extra fiat
        currencies; DOP, USD and the crypto codes are supported."""
        isk = self._enable_currency("ISK")
        self.assertFalse(self._offered(isk))
        self.binance.binance_extra_fiat_codes = "ISK"
        self.assertTrue(self._offered(isk))
        supported = self.binance._get_supported_currencies().mapped("name")
        self.assertIn("DOP", supported)
        self.assertIn("USD", supported)
        self.assertTrue(self._offered(self.currency_dop))

    def test_r20_crypto_codes(self):
        """R20: a res.currency named like an order crypto currency is supported
        (BTC: Community limits currency names to 3 characters, so USDT needs
        the crypto currency module of A2)."""
        btc = self.env["res.currency"].create(
            {"name": "BTC", "symbol": "BTC", "rounding": 0.000001}
        )
        self.assertIn(btc, self.binance._get_supported_currencies())
        self.binance.binance_crypto_codes = "BNB"
        self.assertNotIn(btc, self.binance._get_supported_currencies())

    def test_r20_r24_code_lists_validated(self):
        """R20, R24 (M4): the code lists must be upper-case codes separated by
        commas."""
        message = (
            "List the coins as upper-case codes separated by commas, for example "
            "USDT,BTC."
        )
        refused = [
            ("binance_pay_codes", "usdt;bnb", message),
            ("binance_pay_codes", "USDT," * 300 + "BNB", message),
            ("binance_crypto_codes", "USDT BTC", message),
            ("binance_extra_fiat_codes", "isk", "upper-case ISO codes"),
        ]
        for field_name, value, expected in refused:
            with (
                self.assertRaisesRegex(ValidationError, expected),
                self.env.cr.savepoint(),
            ):
                self.binance.write({field_name: value})
        self.binance.binance_pay_codes = "USDT,BNB"
        self.binance.binance_pay_codes = False

    def test_r22_local_rate_needs_currency(self):
        """R22: the own-rate mode needs a crypto currency from the order crypto
        currencies."""
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            self.binance.binance_pricing_mode = "local_rate"
        eur = self.currency_euro
        with self.assertRaises(ValidationError):
            self.binance.write(
                {
                    "binance_pricing_mode": "local_rate",
                    "binance_order_currency_id": eur.id,
                }
            )


@tagged("post_install", "-at_install")
class TestConnection(BinanceCommon):
    def setUp(self):
        super().setUp()
        self.quiet()

    def _notification(self):
        return self.binance.action_binance_test_connection()["params"]["message"]

    def test_23_connection_test(self):
        """Test 23 (R5): the answers success, 400002, 400004, 400003 and a timeout
        each give their message; success refreshes the certificate store."""
        self.set_store(refreshed_ago=7200)
        self.fake.set(
            CERTS_NEW,
            ok([{"certSerial": "B" * 32, "certPublic": self.webhook_pem}]),
            fail("400002"),
            fail("400004"),
            fail("400003"),
            requests.exceptions.Timeout(),
        )
        message = self._notification()
        self.assertIn("1", message)
        self.assertIn("Binance has turned the new certificate on.", message)
        self.assertEqual(
            self.binance.sudo().binance_cert_new, {"B" * 32: self.webhook_pem}
        )
        self.assertGreater(
            self.binance.binance_cert_refreshed_at,
            fields.Datetime.subtract(fields.Datetime.now(), seconds=60),
        )
        call = self.fake.calls_to(CERTS_NEW)[0]
        self.assertEqual(call["body"], b"{}")
        self.assertEqual(
            self.binance.action_binance_test_connection()["params"]["message"],
            "The signature is not valid: check the secret key.",
        )
        self.assertEqual(
            self._notification(),
            "The API key is not valid, or its IP restriction does not include this "
            "server.",
        )
        message = self._notification()
        self.assertIn("The server clock is not in step with Binance", message)
        self.assertIn("UTC", message)
        self.assertEqual(
            self._notification(),
            "Binance could not be reached. Try again in a few minutes.",
        )
        # The failures left the store as the success made it.
        self.assertEqual(
            self.binance.sudo().binance_cert_new, {"B" * 32: self.webhook_pem}
        )

    def test_23_connection_without_new_certificate(self):
        """R5: an empty list means Binance has not turned the new certificate on."""
        self.fake.set(CERTS_NEW, ok([]))
        message = self._notification()
        self.assertIn("0", message)
        self.assertIn("Binance has not turned the new certificate on yet.", message)

    def test_r53_daily_refresh(self):
        """R53: the daily action refreshes every store, by serial, and accepts a
        single object as a list of one."""
        self.fake.set(
            CERTS_NEW,
            ok([{"certSerial": SERIAL, "certPublic": self.webhook_pem}]),
        )
        self.fake.set(
            "/binancepay/openapi/certificates",
            ok({"certSerial": "OLD1", "certPublic": self.webhook_pem}),
        )
        self.set_store(refreshed_ago=90000)
        self.env["payment.provider"]._cron_binance_refresh_certificates()
        store = self.binance.sudo()
        self.assertEqual(store.binance_cert_new, {SERIAL: self.webhook_pem})
        self.assertEqual(store.binance_cert_old, {"OLD1": self.webhook_pem})


@tagged("post_install", "-at_install")
class TestEligibility(BinanceCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.admin = cls.env["res.users"].create(
            {
                "name": "Admin Ficticio",
                "login": "admin_ficticio",
                "email": "admin@example.do",
                "company_id": cls.company_do.id,
                "company_ids": [(6, 0, (cls.company_do | cls.env.company).ids)],
                "group_ids": [(6, 0, [cls.env.ref("base.group_system").id])],
            }
        )

    def _confirm(self, provider, user=None, topic="binance_eligibility"):
        provider = provider.with_user(user or self.admin)
        action = provider.with_context(decision_topic=topic).action_open_decision_form()
        wizard = (
            self.env[action["res_model"]]
            .with_user(user or self.admin)
            .browse(action["res_id"])
        )
        return wizard

    def test_24_country_warning(self):
        """Test 24 (R10, R11, M2): with company country US, the form shows the
        warning naming the country and the list date."""
        self.assertFalse(self.binance.binance_country_warning)
        self.company_do.country_id = self.env.ref("base.us")
        self.binance.invalidate_recordset()
        self.assertEqual(
            self.binance.binance_country_warning,
            "Your company's country (United States) is on Binance's list of "
            "prohibited countries dated 01/05/2026. Check with Binance before you "
            "use this provider.",
        )

    def test_r10_notice_data(self):
        """R10: the list as installed: countries, regions, dates, link and the
        merchant requirements."""
        provider = self.binance
        self.assertEqual(
            set(provider.binance_prohibited_country_ids.mapped("code")),
            {"US", "CA", "NL", "CU", "KP", "IR"},
        )
        self.assertIn("Crimea", provider.binance_prohibited_regions)
        self.assertIn("Luhansk", provider.binance_prohibited_regions)
        self.assertEqual(provider.binance_prohibited_list_date, date(2026, 1, 5))
        self.assertEqual(provider.binance_prohibited_checked_on, date(2026, 12, 31))
        self.assertEqual(
            provider.binance_prohibited_list_url,
            "https://www.binance.com/en/legal/list-of-prohibited-countries",
        )
        self.assertRegex(
            provider.binance_prohibited_pdf_url,
            r"^https://bin\.bnbstatic\.com/.+\.pdf$",
        )
        note = str(provider.binance_eligibility_note)
        for text in ("KYB", "direct merchant", "one merchant account", "API Keys"):
            self.assertIn(text, note)
        self.assertIn("without notice", note)

    def test_24_enable_needs_acknowledgement(self):
        """Test 24 (R12, R15, R16): enabling is refused until an administrator
        confirms; then one decision records topic, option, user and time. A new
        list date asks again, shows M3 and the old record is marked replaced.
        Nothing is blocked in test state."""
        # Spec test 24 uses a company in the US. A Dominican company would also
        # need the DGII choice of l10n_do_payment_binance_merchant (R111), which
        # CI installs with every module.
        self.company_do.country_id = self.env.ref("base.us")
        provider = self.binance.with_user(self.admin)
        with self.assertRaisesRegex(UserError, "Confirm Binance's requirements"):
            provider.state = "enabled"
        self.assertEqual(self.binance.state, "test")

        wizard = self._confirm(self.binance)
        self.assertEqual(wizard.topic, "binance_eligibility")
        self.assertEqual(wizard.line_ids.mapped("option"), ["confirmed"])
        self.assertTrue(wizard.line_ids.sources)
        before = fields.Datetime.now()
        wizard.line_ids.action_choose()
        decision = self.binance.binance_decision_ids
        self.assertEqual(len(decision), 1)
        self.assertEqual(decision.topic, "binance_eligibility")
        self.assertEqual(decision.option, "confirmed")
        self.assertEqual(decision.user_id, self.admin)
        self.assertEqual(decision.company_id, self.company_do)
        self.assertGreaterEqual(decision.decided_at, before.replace(microsecond=0))
        self.assertEqual(decision.list_date, date(2026, 1, 5))
        self.assertTrue(self.binance.binance_eligibility_confirmed)
        provider.state = "enabled"
        self.assertEqual(self.binance.state, "enabled")
        self.assertFalse(self.binance.binance_list_changed_warning)

        self.binance.binance_prohibited_list_date = date(2027, 2, 1)
        self.assertEqual(
            self.binance.binance_list_changed_warning,
            "Binance's list of prohibited countries has changed. Confirm Binance's "
            "requirements again.",
        )
        self.assertEqual(self.binance.state, "enabled")
        provider.state = "test"
        with self.assertRaisesRegex(UserError, "Confirm Binance's requirements"):
            provider.state = "enabled"
        self._confirm(self.binance).line_ids.action_choose()
        decisions = self.binance.binance_decision_ids
        self.assertEqual(len(decisions), 2)
        newest, oldest = decisions[0], decisions[1]
        self.assertEqual(oldest, decision)
        self.assertEqual(decision.superseded_by_id, newest)
        self.assertFalse(newest.superseded_by_id)
        provider.state = "enabled"

    def test_r15_decisions_are_permanent(self):
        """R15: nobody edits or deletes a decision, administrators included, and
        none is created outside the decision form."""
        self._confirm(self.binance).line_ids.action_choose()
        decision = self.binance.binance_decision_ids
        with self.assertRaises(UserError):
            decision.with_user(self.admin).write({"option": "other"})
        with self.assertRaises(UserError):
            decision.sudo().write({"option": "other"})
        with self.assertRaises(UserError):
            decision.with_user(self.admin).unlink()
        with self.assertRaises(UserError):
            decision.sudo().unlink()
        with self.assertRaises(UserError):
            self.env["payment.provider.decision"].with_user(self.admin).create(
                {
                    "provider_id": self.binance.id,
                    "company_id": self.company_do.id,
                    "topic": "binance_eligibility",
                    "option": "confirmed",
                    "user_id": self.admin.id,
                    "decided_at": fields.Datetime.now(),
                }
            )

    def test_r16_unknown_topic_and_rights(self):
        """R16: only declared topics have a form; only administrators choose."""
        with self.assertRaises(UserError):
            self.binance.with_context(decision_topic="nope").action_open_decision_form()
        user = self._create_new_internal_user(login="binance_plain")
        with self.assertRaises(AccessError):
            self._confirm(self.binance, user=user)

    def test_25_country_filter(self):
        """Test 25 (R13): the button leaves the listed countries out and records
        decision binance_country_filter."""
        self.binance.with_user(self.admin).action_binance_exclude_countries()
        codes = set(self.binance.available_country_ids.mapped("code"))
        self.assertTrue(codes)
        self.assertFalse(codes & {"US", "CA", "NL", "CU", "KP", "IR"})
        self.assertIn("DO", codes)
        decision = self.binance.binance_decision_ids
        self.assertEqual(decision.topic, "binance_country_filter")
        self.assertEqual(decision.option, "applied")
        self.assertEqual(decision.user_id, self.admin)

    def test_r12_create_enabled_refused(self):
        """R12: a Binance provider cannot be created already enabled."""
        with self.assertRaises(UserError):
            self.env["payment.provider"].create(
                {
                    "name": "Binance 3",
                    "code": "binance_merchant",
                    "state": "enabled",
                    "binance_api_key": "K",
                    "binance_secret_key": "S",
                }
            )

    def test_r53_store_shape(self):
        """R53: the store maps serial to PEM."""
        self.assertEqual(
            json.loads(json.dumps(self.binance.sudo().binance_cert_new)),
            {SERIAL: self.webhook_pem},
        )
