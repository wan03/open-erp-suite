**For tests only. Do not install this addon on a database in use.**

It holds the tests of `website_sale_contract` that pay: the payment step, the purchase
of contract products paid with Community's demo provider (`payment_demo`) or by wire
transfer (`payment_custom`), and the browser tour of the checkout.
`website_sale_contract` depends on neither provider, so that databases using it do not
get the demo provider.

The addon has no models, views or data, only tests and a test tour. It reuses the shared
test data of `contract_payment_token_demo_test` and `website_sale_contract`.
