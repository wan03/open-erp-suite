**Setting up** (administrator)

Open the Binance Pay payment provider (_Accounting ‣ Configuration ‣ Payment Providers_)
and, on the tab **Criptoactivos**, map each crypto asset the business is credited in to
a place, on the network _Internal (within the provider)_: for example `USDT` to the
place "Binance Pay – USDT".

**Receipts**

Nothing to do: a done Binance Pay payment gets its receipt at once. If it cannot be
recorded (no place for the asset, Binance Pay not answering), the transaction shows the
reason and the treasury managers get an activity; the button **Reintentar** or the
hourly job records it later.

**Reconciliation**

Create a statement (_Criptoactivos ‣ Conciliación con la fuente_) for the Binance Pay
place, with the source _Binance Pay_ and the period, and click **Obtener de la fuente**.
Each paid order becomes a line (the amount credited, net of the commission) matched with
its receipt. Import Binance's files for refunds and the balance.
