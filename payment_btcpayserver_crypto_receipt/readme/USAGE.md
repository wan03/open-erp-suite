**Setting up** (administrator)

1. Open the BTCPay payment provider (_Accounting ‣ Configuration ‣ Payment Providers_).
2. On the tab **Criptoactivos**, map each crypto asset and network the store accepts to a
   place, for example `BTC` on the network _Bitcoin_ to the store's wallet and `BTC` on
   _Lightning_ to the Lightning node.
3. Optionally, in the same tab, give a **read-only API key**: a key of the store with only
   the permissions `btcpay.store.canviewinvoices` and `btcpay.store.canviewwallet`. When it
   is empty, the provider's own key is used.

**Receipts**

Nothing to do: a done BTCPay payment gets its receipts at once. If one cannot be recorded
(no place for a network, BTCPay not answering, an invoice in another currency than the
payment), the transaction shows the reason and the treasury managers get an activity; the
button **Reintentar** or the hourly job records it later.

**Reconciliation**

Create a statement (_Criptoactivos ‣ Conciliación con la fuente_) for a place of the
BTCPay provider, with the source _BTCPay Server_ and the period, and click **Obtener de
la fuente**. Each settled payment of the place becomes a line matched with its receipt;
for the on-chain Bitcoin wallet, the confirmed wallet transactions are added too (a
transaction that pays a recorded receipt is matched with it), and BTCPay's confirmed
balance is compared with the books.
