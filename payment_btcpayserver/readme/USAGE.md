**Connect the store (recommended)**

1. Go to the payment providers, open **BTCPay Server payments** and set **BTCPay Server
   URL** to the address of your BTCPay Server (with `https://`). Save.
2. Click **Connect BTCPay Server**. A new tab opens on BTCPay: choose the store and
   authorize the requested permissions.
3. BTCPay sends you back to a page that says whether the connection worked. The provider
   now shows the store, the connection status and the registered webhook. You may need
   to log in again: the session cookie does not travel through BTCPay's redirect.
4. Click **Test Connection**, choose the payment journal, and enable the provider.

The API key created this way is bound to the chosen store and has exactly these
permissions: `btcpay.store.canviewinvoices`, `btcpay.store.cancreateinvoice`,
`btcpay.store.canmodifyinvoices`, `btcpay.store.webhooks.canmodifywebhooks`,
`btcpay.store.canviewstoresettings` and `btcpay.store.cancreatenonapprovedpullpayments`.

**Connect the store by hand**

1. On BTCPay, create an API key with the six permissions above, bound to one store, and
   copy the store id (store settings).
2. On the provider, tick **Manual Setup**, paste the store id and the API key, and save.
   The webhook is registered on the store and its secret kept.
3. Click **Test Connection**.

The webhook address is built from the database's base URL (`web.base.url`, shown as
**Webhook Endpoint**). It must be reachable by BTCPay over public https, without
redirects.

**Refunds**

Use **Refund** on a confirmed payment. **Refund Variant** on the provider decides what a
full refund pays: the invoice currency at the rate of the payout (Fiat), or the crypto
amount at the rate of the payment (RateThen) or of today (CurrentRate). Partial refunds
are always an amount in the transaction currency. The refund stays pending until the
customer claims it: send them the **Refund Claim Link** shown on the refund transaction.

**Maintenance**

- **Re-register Webhook** replaces the webhook, for example after a change of domain.
- **Disconnect** deletes the webhook on the store and clears every credential.
