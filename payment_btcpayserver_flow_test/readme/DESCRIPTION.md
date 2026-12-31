Test-only module. It holds the tests of `payment_btcpayserver` that need the web shop and
the sales portal: a web shop order, an online quotation, an invoice in the customer
portal and a payment link, each paid with BTCPay Server through Community's own routes,
and a partial refund of a portal payment. BTCPay is replaced by the in-memory fake server
of `payment_btcpayserver`'s tests.

It is in no profile. Do not install it on a database in use.
