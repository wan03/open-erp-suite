**For tests only. Do not install this addon on a database in use.**

It holds the tests of `website_sale_contract_payment_link` that pay: the payment step,
the purchase of link-paid contract products by wire transfer (`payment_custom`) or with
Community's demo provider (`payment_demo`), and the browser tour of the checkout.
`website_sale_contract_payment_link` depends on neither provider.

The addon has no models, views or data, only tests and a test tour. It reuses the shared
test data of `website_sale_contract_demo_test` and `website_sale_contract_payment_link`.
