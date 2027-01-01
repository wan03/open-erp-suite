# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Setup assistant callback (BTCPay's api-keys/authorize) and secrets in the
logs. The docstrings cite the points of issue #222."""

import logging
import time
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.payment.tests.http_common import PaymentHttpCommon
from odoo.addons.payment_btcpayserver.models.libs.greenfield_client import (
    GreenfieldClient,
)

from .common import API_KEY, BTCPayCommon, sign

_CONTROLLER = "odoo.addons.payment_btcpayserver.controllers.main"
_TX_MODEL = "odoo.addons.payment_btcpayserver.models.payment_transaction"
_PROVIDER_MODEL = "odoo.addons.payment_btcpayserver.models.payment_provider"
_PAYMENT_TX = "odoo.addons.payment.models.payment_transaction"
_ALL_LOGGERS = (_CONTROLLER, _TX_MODEL, _PROVIDER_MODEL, _PAYMENT_TX)

NEW_STORE = "StoreFakeN9"
NEW_KEY = "fake-new-key-0987654321"


class BTCPaySetupCase(BTCPayCommon, PaymentHttpCommon):
    def setUp(self):
        super().setUp()
        self.fake.add_store(NEW_STORE, "Tienda Nueva", NEW_KEY)

    def _authorize_redirect(self):
        """The callback URL BTCPay is told to post the new key to."""
        action = self.btcpay.action_btcpay_open_authorize()
        query = parse_qs(urlsplit(action["url"]).query)
        self.assertEqual(query["permissions"], GreenfieldClient.REQUIRED_PERMISSIONS)
        self.assertEqual(query["selectiveStores"], ["true"])
        return query["redirect"][0]

    def _callback(self, redirect, api_key=NEW_KEY, store=NEW_STORE, query_key=None):
        url = urlsplit(redirect)
        path = f"{url.path}?{url.query}"
        if query_key:
            path += f"&apiKey={query_key}"
        data = {}
        if api_key:
            data = {
                "apiKey": api_key,
                "permissions[]": [
                    f"btcpay.store.canviewinvoices:{store}",
                    f"btcpay.store.canviewstoresettings:{store}",
                ],
            }
        response = self.url_open(path, data=data, method="POST")
        self.env.invalidate_all()
        return response


@tagged("post_install", "-at_install")
class TestBTCPaySetup(BTCPaySetupCase):
    @mute_logger(*_ALL_LOGGERS)
    def test_setup_applies_the_new_store(self):
        """#222 (3): the setup callback stores the new key and store, registers
        a webhook on the new store and deletes the old one."""
        old_hook = self.btcpay.btcpay_webhook_id
        response = self._callback(self._authorize_redirect())
        self.assertEqual(response.status_code, 200)
        self.assertIn("Tienda Nueva", response.text)
        self.assertEqual(self.btcpay.btcpay_api_key, NEW_KEY)
        self.assertEqual(self.btcpay.btcpay_store_id, NEW_STORE)
        hook = self.fake.webhooks[self.btcpay.btcpay_webhook_id]
        self.assertEqual(hook["storeId"], NEW_STORE)
        self.assertEqual(self.btcpay.btcpay_webhook_secret, hook["secret"])
        self.assertNotIn(old_hook, self.fake.webhooks)

    @mute_logger(*_ALL_LOGGERS)
    def test_setup_state_is_single_use(self):
        """#222 (6): a callback URL that was used once cannot apply credentials
        again (a replayed or leaked state)."""
        redirect = self._authorize_redirect()
        self._callback(redirect)
        self.assertEqual(self.btcpay.btcpay_store_id, NEW_STORE)
        self.fake.add_store("StoreFakeEvil", "Mala", "evil-key")
        response = self._callback(redirect, api_key="evil-key", store="StoreFakeEvil")
        self.assertIn("could not be verified", response.text)
        self.assertEqual(self.btcpay.btcpay_store_id, NEW_STORE)
        self.assertEqual(self.btcpay.btcpay_api_key, NEW_KEY)

    @mute_logger(*_ALL_LOGGERS)
    def test_setup_refuses_a_forged_or_old_state(self):
        """#222 (6): a state not signed by this database, signed for another
        provider, or older than 15 minutes is refused and changes nothing."""
        redirect = self._authorize_redirect()
        forged = redirect.replace("state=", "state=1700000000.00")
        self.assertIn("could not be verified", self._callback(forged).text)
        other = self.btcpay.copy({"btcpay_location": self.btcpay.btcpay_location})
        to_other = redirect.replace(
            f"provider={self.btcpay.id}", f"provider={other.id}"
        )
        self.assertIn("could not be verified", self._callback(to_other).text)
        with patch(
            "odoo.addons.payment_btcpayserver.models.payment_provider.time.time",
            return_value=time.time() + 901,
        ):
            self.assertIn("could not be verified", self._callback(redirect).text)
        self.assertEqual(self.btcpay.btcpay_api_key, API_KEY)

    @mute_logger(*_ALL_LOGGERS)
    def test_setup_ignores_a_key_in_the_query_string(self):
        """#222 (6): the API key is only read from the posted form, never from
        the URL (which ends up in access logs)."""
        response = self._callback(
            self._authorize_redirect(), api_key=None, query_key=NEW_KEY
        )
        self.assertIn("incomplete", response.text)
        self.assertEqual(self.btcpay.btcpay_api_key, API_KEY)

    @mute_logger(*_ALL_LOGGERS)
    def test_setup_refuses_a_key_for_several_stores(self):
        """#222 (3): the key must be bound to exactly one store."""
        redirect = self._authorize_redirect()
        url = urlsplit(redirect)
        response = self.url_open(
            f"{url.path}?{url.query}",
            data={
                "apiKey": NEW_KEY,
                "permissions[]": [
                    f"btcpay.store.canviewinvoices:{NEW_STORE}",
                    "btcpay.store.canviewinvoices:StoreFakeA1",
                ],
            },
            method="POST",
        )
        self.assertIn("exactly one store", response.text)
        self.env.invalidate_all()
        self.assertEqual(self.btcpay.btcpay_api_key, API_KEY)

    @mute_logger(*_ALL_LOGGERS)
    def test_setup_for_an_unknown_provider(self):
        """#222 (6): a callback for a provider that does not exist is refused."""
        redirect = self._authorize_redirect().replace(
            f"provider={self.btcpay.id}", "provider=999999"
        )
        self.assertIn("unknown payment provider", self._callback(redirect).text)


@tagged("at_install", "-post_install")
class TestBTCPaySetupOwnLogs(BTCPaySetupCase):
    """Secrets in the logs through a payment this module confirms by itself.
    A module built on it may replace on purpose how a payment is confirmed
    (payment_btcpay_coins: its spec's R31, R45 and R50), and guards its own
    logs (its test 44). This test runs at install, which Odoo does right
    after loading this module and before any module that depends on it: it
    checks this module's behaviour whatever else is installed (#295)."""

    def test_secrets_stay_out_of_the_logs(self):
        """#222 (6): the API key and the webhook secret never appear in the
        log, through set-up, checkout, webhook and refund."""
        secret = self.btcpay.btcpay_webhook_secret
        with self.assertLogs("odoo.addons.payment_btcpayserver", "DEBUG") as logs:
            logging.getLogger("odoo.addons.payment_btcpayserver").info("start")
            self.btcpay.action_btcpay_test_connection()
            self._callback(self._authorize_redirect())
            new_secret = self.btcpay.btcpay_webhook_secret
            tx = self._create_transaction("redirect")
            processing_values = tx._get_processing_values()
            form = self._extract_values_from_html_form(
                processing_values["redirect_form_html"]
            )
            self.url_open(
                form["action"],
                data=form["inputs"],
                method="POST",
                allow_redirects=False,
            )
            self.env.invalidate_all()
            self.fake.set_invoice(tx.btcpay_invoiceId, status="Settled")
            body = self._webhook_body(tx.btcpay_invoiceId)
            self.url_open(
                "/payment/btcpay/webhook",
                data=body,
                headers={"BTCPay-Sig": sign(body, new_secret)},
                method="POST",
            )
            self.env.invalidate_all()
            self.assertEqual(tx.state, "done")
            tx.action_refund()
        output = "\n".join(logs.output)
        for value in (API_KEY, NEW_KEY, secret, new_secret):
            self.assertNotIn(value, output)
