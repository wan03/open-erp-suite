# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Provider set-up, connection and access rights.

The docstrings cite the points of issue #222 (this module has no spec of its
own: it is a port of the upstream module).
"""

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import API_KEY, FAKE_HOST, STORE_ID, BTCPayCommon

_PROVIDER_LOGGER = "odoo.addons.payment_btcpayserver.models.payment_provider"


@tagged("at_install", "-post_install")
class TestBTCPayProviderOwnDefaults(BTCPayCommon):
    """This module's own default payment method, which a module built on it
    may replace on purpose (payment_btcpay_coins links its coins instead,
    its spec's R7). These tests run at install, which Odoo does right after
    loading this module and before any module that depends on it: they check
    this module's behaviour whatever else is installed (#295)."""

    def test_feature_support_and_default_method(self):
        """#222 (3): full and partial refunds are offered; enabling the provider
        enables its payment method."""
        self.assertEqual(self.btcpay.support_refund, "partial")
        self.assertFalse(self.btcpay.support_tokenization)
        self.assertEqual(
            self.btcpay._get_default_payment_method_codes(), {"btcpayserver"}
        )
        self.assertTrue(self.btcpay.payment_method_ids.active)

    def test_connection_block_for_administrators_only(self):
        """#222 (6), #310: the BTCPay connection block of the provider form
        (address, store, key, webhook) is shown to Settings administrators
        only, as its key is readable by them only. This module defines the
        block, so it restricts it: users of other modules who may open the
        form (point of sale managers) then get no access rights warning."""
        # A module may let other users read providers, as Community's
        # pos_online_payment does for point of sale managers.
        readers = self.env["res.groups"].create({"name": "Lectores de proveedores"})
        self.env["ir.model.access"].create(
            {
                "name": "payment.provider readers",
                "model_id": self.env["ir.model"]._get_id("payment.provider"),
                "group_id": readers.id,
                "perm_read": True,
            }
        )
        clerk = self._create_new_internal_user(login="btcpay_clerk")
        clerk.group_ids += readers
        self.assertFalse(clerk.has_group("base.group_system"))
        Provider = self.env["payment.provider"]
        arch = Provider.with_user(clerk).get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        self.assertNotIn("btcpay_provider_config", arch)
        self.assertNotIn('name="btcpay_api_key"', arch)
        self.assertNotIn('name="btcpay_location"', arch)
        arch = Provider.with_user(self.admin_user).get_views([(False, "form")])[
            "views"
        ]["form"]["arch"]
        self.assertIn("btcpay_provider_config", arch)
        self.assertIn('name="btcpay_location"', arch)


@tagged("post_install", "-at_install")
class TestBTCPayProvider(BTCPayCommon):
    def test_credentials_register_the_webhook(self):
        """#222 (3): saving the credentials registers one webhook on the store,
        for our endpoint and the invoice and payout events, and keeps its
        secret."""
        hooks = [
            h
            for h in self.fake.webhooks.values()
            if h["id"] == self.btcpay.btcpay_webhook_id
        ]
        self.assertEqual(len(hooks), 1)
        hook = hooks[0]
        self.assertTrue(hook["url"].endswith("/payment/btcpay/webhook"))
        self.assertEqual(hook["storeId"], STORE_ID)
        events = hook["authorizedEvents"]["specificEvents"]
        self.assertFalse(hook["authorizedEvents"]["everything"])
        for event in (
            "InvoiceSettled",
            "InvoiceExpired",
            "InvoiceInvalid",
            "PayoutUpdated",
        ):
            self.assertIn(event, events)
        self.assertEqual(self.btcpay.btcpay_webhook_secret, hook["secret"])
        self.assertIn("✅", self.btcpay.btcpay_webhook_status)

    def test_existing_webhook_is_reused(self):
        """#222 (3): saving the provider again does not register a second
        webhook while the first one still points at us."""
        before = len(self.fake.webhooks)
        self.btcpay.btcpay_location = FAKE_HOST + "/"
        self.assertEqual(len(self.fake.webhooks), before)

    def test_reregister_replaces_the_webhook(self):
        """#222 (3): "Re-register Webhook" creates a new webhook and deletes the
        old one."""
        old_id = self.btcpay.btcpay_webhook_id
        self.btcpay.action_btcpay_reregister_webhook()
        self.assertNotEqual(self.btcpay.btcpay_webhook_id, old_id)
        self.assertNotIn(old_id, self.fake.webhooks)
        self.assertIn(self.btcpay.btcpay_webhook_id, self.fake.webhooks)

    def test_connection_test(self):
        """#222 (3): the connection test reads the store through the Greenfield
        API and reports the store and the webhook."""
        action = self.btcpay.action_btcpay_test_connection()
        self.assertEqual(action["params"]["type"], "success")
        self.assertEqual(self.btcpay.btcpay_store_name, "Tienda de Prueba")
        self.assertIn("✅", self.btcpay.btcpay_connection_status)

    @mute_logger(_PROVIDER_LOGGER)
    def test_connection_test_refuses_a_key_without_permissions(self):
        """#222 (3): a key without the required permissions is refused."""
        self.fake.api_keys[API_KEY]["permissions"] = [
            f"btcpay.store.canviewinvoices:{STORE_ID}"
        ]
        with self.assertRaisesRegex(UserError, "missing permissions"):
            self.btcpay.action_btcpay_test_connection()

    def test_connection_test_warns_about_a_server_wide_key(self):
        """#222 (3): a key that is not bound to the store works, with a
        warning in the connection status."""
        self.fake.api_keys[API_KEY]["permissions"] = [
            p.split(":")[0] for p in self.fake.api_keys[API_KEY]["permissions"]
        ]
        self.btcpay.action_btcpay_test_connection()
        self.assertIn("⚠️", self.btcpay.btcpay_connection_status)

    @mute_logger(_PROVIDER_LOGGER)
    def test_connection_test_unreachable(self):
        """#222 (3): an unreachable server is reported, not raised as a crash."""
        self.fake.unreachable = True
        with self.assertRaisesRegex(UserError, "connection test failed"):
            self.btcpay.action_btcpay_test_connection()
        self.assertIn("❌", self.btcpay.btcpay_connection_status)

    def test_disconnect(self):
        """#222 (3): disconnecting deletes the webhook and clears every
        credential."""
        hook_id = self.btcpay.btcpay_webhook_id
        self.btcpay.action_btcpay_disconnect()
        self.assertNotIn(hook_id, self.fake.webhooks)
        self.assertFalse(self.btcpay.btcpay_api_key)
        self.assertFalse(self.btcpay.btcpay_webhook_secret)
        self.assertFalse(self.btcpay.btcpay_store_id)

    def test_reset_credentials(self):
        """#222 (6): the generic "reset credentials" action clears the BTCPay key
        and secret too."""
        self.btcpay.action_reset_credentials()
        self.assertEqual(self.btcpay.state, "disabled")
        self.assertFalse(self.btcpay.btcpay_api_key)
        self.assertFalse(self.btcpay.btcpay_webhook_secret)

    def test_keys_are_not_copied(self):
        """#222 (6): duplicating a provider (as done for each new company) does
        not copy the key, the store or the webhook secret."""
        copy = self.btcpay.copy()
        self.assertFalse(copy.btcpay_api_key)
        self.assertFalse(copy.btcpay_webhook_secret)
        self.assertFalse(copy.btcpay_store_id)

    def test_keys_are_for_administrators_only(self):
        """#222 (6): only administrators can read the API key, the webhook
        secret and the setup URL, including users who manage payments."""
        accountant = self._create_new_internal_user(
            login="btcpay_accountant", groups="account.group_account_manager"
        )
        tx = self._create_transaction("redirect")
        tx_as_accountant = tx.with_user(accountant)
        self.assertEqual(tx_as_accountant.reference, tx.reference)
        for field in (
            "btcpay_api_key",
            "btcpay_webhook_secret",
            "btcpay_authorize_url",
        ):
            self.assertEqual(
                self.btcpay._fields[field].groups, "base.group_system", field
            )
            with self.assertRaises(AccessError):
                tx_as_accountant.provider_id.mapped(field)
        self.assertEqual(self.btcpay.with_user(self.admin_user).btcpay_api_key, API_KEY)

    def test_actions_only_on_btcpay_providers(self):
        """#222 (6): the BTCPay buttons refuse other providers."""
        for action in (
            "action_btcpay_open_authorize",
            "action_btcpay_test_connection",
            "action_btcpay_reregister_webhook",
            "action_btcpay_disconnect",
        ):
            with self.assertRaises(UserError):
                getattr(self.dummy_provider, action)()
