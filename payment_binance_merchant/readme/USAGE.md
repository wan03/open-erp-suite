**Set up**

1. In Binance's merchant portal, create an API key (Developers, API, API Keys). Keep the
   secret key when it is shown. For refunds, the key needs the refund permission.
2. In Invoicing or Website, open Configuration, Payment Providers, Binance Pay.
3. On the Credentials tab, enter the API key and the secret key, and press "Test
   connection". It tells you whether the keys work, and whether Binance has already
   turned on its new notification certificate.
4. On the Configuration tab, choose how the order is priced:
   - "Binance converts the document currency" (the default): Binance converts the
     document amount to USDT (or USDC) at its own market rate;
   - "Convert here to a crypto currency": the amount is converted with this database's
     rate for the chosen crypto currency, which needs that currency and its rates.
5. Optionally, list the coins the customer may pay with ("Allowed Payment Coins").
6. Choose the "Payment Screen": "Binance's page" sends the customer to Binance's
   checkout; "Own page with QR code" keeps them on this website, on a page with a QR
   code, a button to open the Binance app and a link to Binance's web checkout. The
   page checks every 5 seconds whether the payment is in, and counts down to the end of
   the Binance order (1 hour). When the time is up it offers a link back to the
   document.
7. Read the Eligibility tab. If your company's country is on Binance's list, the tab
   says so. "Exclude the listed countries" removes those countries from the provider's
   countries (you can edit the result).
8. Press "Confirm Binance's requirements" and choose the option, then set the state to
   Enabled. In test state, no confirmation is needed, but payments are real.

**Payments**

The transaction shows the Binance order number, the order amount and currency, and,
once paid, Binance's transaction id, commission and the coins used. "Query Binance"
asks Binance for the status now; "Close in Binance" closes an unpaid order.

**Refunds**

Refund a paid Binance transaction with the usual "Refund" button of the payment. The
refund is sent to Binance in the order currency: a full refund asks for what is left of
the order amount; a partial one asks for the same share of the order amount as of the
document amount. The refund transaction shows the request id sent, Binance's refund id
and the crypto amount; the paid transaction shows the total refunded and the refunds
Binance still allows. When Binance allows only one more refund, it returns everything
left, so only a full refund can be made; when it allows none, refunds are refused.
Pending refunds are checked by the scheduled query, or at once with "Query Binance".
