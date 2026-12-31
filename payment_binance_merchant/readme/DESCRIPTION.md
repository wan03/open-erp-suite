Binance Pay as an online payment provider, for businesses that already have a Binance
Pay merchant account.

- A customer who pays a document online can choose Binance Pay. The module creates an
  order in Binance and sends the customer to Binance's checkout page, where they pay
  from the Binance app, a QR code or the web.
- Binance confirms the payment with a signed notification. The module checks the
  signature with Binance's platform certificate, checks the amount and currency, and
  marks the payment confirmed, cancelled or in error.
- When the customer comes back, and every 10 minutes for pending orders, the module
  asks Binance for the order's status, so a lost notification does not leave a payment
  pending.
- The price can be converted by Binance at its own rate, or here with this database's
  rate for a crypto currency.
- Payments can be refunded in full or in part from the payment, as with other
  providers.
- The provider form shows who may use Binance (Binance's list of prohibited countries
  and its merchant requirements). Enabling the provider needs an administrator to
  confirm the requirements. That confirmation, like every setup decision, is kept with
  the user and the time and cannot be changed.

Binance publishes no test environment: payments made in test state are real.
