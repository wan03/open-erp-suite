This module refunds crypto payments of a BTCPay Server provider in the coin the customer
used (`payment_btcpay_coins`):

- Bitcoin and Bitcoin Lightning payments are refunded by BTCPay: Odoo's refund action on
  the payment asks BTCPay for a pull payment that pays out only in the coin the customer
  used, and the customer gets an email with the link where they claim it;
- USDT and Monero payments, whose BTCPay wallets cannot send, are refunded by hand from
  the business's own wallet: a refund task asks the customer for their address on a page
  of their own, checks the address against the coin's format, suggests the crypto
  amount, and keeps the proof of the transfer (transaction id, Monero transaction key,
  file);
- money that was received but not accepted (an incomplete, late, unconfirmed or orphan
  payment, or the excess of an overpayment) is returned from its review, through BTCPay
  or by hand, in the crypto that was received, without booking anything;
- a refund is never paid twice: a refund cannot start while another one of the same
  payment is under way, the transfer is recorded once, a network transaction id serves
  one refund per coin, and the database refuses what two people might do at the same
  moment.

Specification: `specs/payment_btcpay_coins.md` (module M3, section 9).
