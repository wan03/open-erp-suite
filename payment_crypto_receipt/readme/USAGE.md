**Setting up a provider** (administrator)

Open the payment provider under _Accounting ‣ Configuration ‣ Payment Providers_ and, on
the tab **Criptoactivos**, add one row per crypto asset and network the provider
accepts, with the place that receives it (for example BTC on the bitcoin network to the
store's wallet, BTC on lightning to the Lightning node). The company also needs a
confirmed crypto policy with its fees, surcharge, gain and loss accounts
(`account_crypto_ledger`).

**Receipts**

Nothing to do: when a transaction of a provider with crypto data is done, its receipts
are posted with Community's payment. The transaction form shows them in the section
**Criptoactivos**, and Community's payment has the button **Movimientos de
criptoactivos**.

**When a receipt is pending** (crypto treasury manager)

The transaction shows **Cobro en criptoactivos pendiente** and the reason, and each
treasury manager has an activity on it. Fix the cause (add the place on the provider,
confirm the policy, open the period...) and click **Reintentar**, or let the hourly job
**Criptoactivos: reintentar cobros pendientes** do it. The filter **Cobro en
criptoactivos pendiente** on the transactions lists those still waiting.

**For provider module developers**

Override `payment.transaction._crypto_receipt_lines()` for your provider's transactions
and return one dict per coin payment with the keys `coin`, `network`, `quantity`,
`price`, `price_time`, `received_time`, `processor_fee_quantity`, `surcharge_quantity`,
`place_key`, `refs` (`invoice`, `payment`, `txid`, `order`) and `final`. Quantities and
prices are decimal strings; times are UTC. Only lines with `final` true are recorded.
For a refund transaction, `quantity` is what was sent to the customer and
`processor_fee_quantity` what the processor kept on top of it.
