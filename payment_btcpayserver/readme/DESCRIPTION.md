Accept payments in cryptocurrencies through your own [BTCPay Server](https://btcpayserver.org)
store, with its Greenfield API.

- The customer chooses BTCPay at checkout (web shop, online quotation, invoice in the
  portal or payment link) and is sent to the BTCPay checkout page of an invoice created
  for the exact amount of the transaction. Which coins are offered is decided by the
  BTCPay store.
- BTCPay notifies the database through a signed webhook. The invoice is then read again
  through the API before anything changes: a paid invoice confirms the transaction, an
  expired one cancels it, an invalid one sets it in error.
- Payments that arrive late, short or over the price are never confirmed silently: the
  transaction carries a message asking for a review.
- Full and partial refunds are created on BTCPay as pull payments; the customer claims
  them with a link, and the refund is done when BTCPay reports the payout completed.

This module is a port to 19.0 of the BTCPay Server team's module (GPL-3).
