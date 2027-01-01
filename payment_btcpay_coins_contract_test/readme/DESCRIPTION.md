**For tests only. Do not install this addon on a database in use.**

It holds the tests of `payment_btcpay_coins` that need modules it does not depend on:
the places of contract invoices (OCA's `contract`) and donations (Community's
`website_payment`), and sale orders (Community's `sale`) that a partial, late or
hand-marked crypto payment must not confirm.

The addon has no models, views or data.
