Test-only module. It holds the tests of `payment_binance_merchant` that need the places
where customers pay online: the web shop (with and without the Dominican fiscal receipt
step), event tickets, quotations and invoices in the customer portal, payment links,
donations, the point of sale and its self-ordering screens.

Each test pays a real order, invoice or point-of-sale order with Binance Pay in a
browser, against a fake Binance that runs inside the test, and checks that the document
ends up paid. Other tests check that Binance Pay is not offered where a saved payment
method is needed.

Do not install this module on a database in use: it adds nothing to the suite and is in
no profile. It is AGPL-3 because it depends on `website_sale_contract` and
`contract_payment_token`.
