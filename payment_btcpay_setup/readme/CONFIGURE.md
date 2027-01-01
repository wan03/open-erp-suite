The same guide is in the application: "Guide" button on the BTCPay provider, or
Settings › Crypto payments › Setup guide (Settings administrators only). It is shown in
Spanish to Spanish-speaking users.

1. **What you need.** A BTCPay server: your own, on a virtual server with BTCPay's
   official Docker installer, or an account on a server of a third party, who then sees
   your sales data and cannot be used for Monero. A domain with HTTPS for BTCPay, and a
   public HTTPS address for this database. BTCPay is free; you pay for the server.
2. **Size of the server.** For Bitcoin with a pruned node: at least 2 GB of memory and
   80 GB of disk (requirements published by BTCPay). If you add Monero: the pruned
   Monero node takes about 105 GB (measured in July 2026 in a public guide); plan for
   250 GB of SSD disk and 4 GB of memory or more. USDT needs no node of its own, but it
   does need a network access service (for example a key from a Tron access provider)
   for real use.
3. **Wallet.** Create the store in BTCPay and connect a Bitcoin wallet whose recovery
   words you hold, kept away from the server. To refund in Bitcoin without touching the
   server, use a watch-only wallet and sign the payouts with your own wallet; for
   automatic payouts BTCPay offers a wallet on the server, easier to use and more
   exposed.
4. **Lightning.** Optional. Connect a Lightning node to the store. Lightning payments
   are confirmed at once, and refunds can be made over Lightning.
5. **USDT.** Install the "Tether USDt" plugin from BTCPay's plugins, enable the networks
   you want to accept (Tron, Ethereum, Polygon) and load a list of addresses of your
   USDT wallet: each open payment reserves one. BTCPay cannot send USDT: refunds are
   made by hand from your wallet.
6. **Monero.** Only with a server of your own: the Monero plugin uses one wallet for
   every store of the server. Enable Monero in BTCPay's installer (variable
   `BTCPAYGEN_CRYPTO2=xmr`), install the Monero plugin, and in the store create a
   view-only wallet with your primary address, your private view key and the restore
   height. The spend key never goes to the server. Choose how many confirmations to ask
   for (recommended: at least 1; 10 for large amounts). Refunds: by hand, from your
   wallet.
7. **Exchange rate.** BTCPay must be able to convert Dominican pesos (DOP) and any other
   currency you invoice in. In the BTCPay store, look at the rate rules and check with
   the preview that you get a value for BTC_DOP (and USDT_DOP, XMR_DOP if you use them).
   The connection test checks it.
8. **Connect.** In this system: Invoicing › Configuration › Payment providers › BTCPay.
   Type the BTCPay address, save, click "Connect BTCPay Server", choose the store and
   authorise. Come back and click "Run the connection test". Fix what shows in red.
9. **Coins and places.** In the "Coins" tab, choose which coins you accept and where. At
   the point of sale, use fast coins only (Lightning, USDT on Tron or Polygon).
10. **Times.** Time to pay: 15 minutes is usual. Watching for late payments: 24 hours.
    Confirmations: "Normal", except for large amounts.
11. **Legal and tax choices.** Choose an option in each one. The system shows the
    sources of each option. This is not legal advice: ask your accountant or lawyer.
12. **Test payment.** With the provider in test mode and a BTCPay store on a test
    network, make a small payment from the online shop and check that the order is
    confirmed. Then enable the provider.
13. **Day to day.** Look at "Crypto payment reviews" and "Crypto refunds" in Invoicing.
    Never mark an invoice as paid in BTCPay to confirm an order: use the review in this
    system.
