**Prices with ITBIS.** On installation, and when a website is created for a Dominican
company, *Website > Configuration > Settings > Display Product Prices* is set to
**Tax Included**, as Ley 358-05 asks for prices offered to consumers. You may still
choose *Tax Excluded*: the product page, the shop and the cart then say that prices do
not include ITBIS. If the website's default pricelist is not in Dominican pesos, the
same settings page shows a warning; nothing is blocked.

**The fiscal receipt step.** It appears in the checkout of a website whose company
issues e-CF (*Issue e-CF* switched on), after the address step, when the billing
address is in the Dominican Republic:

- *Consumer invoice (e-CF 32)* needs nothing more below RD$250,000.00. From that amount
  the buyer gives a cédula or RNC and a name.
- *Tax credit invoice (e-CF 31)* asks for the RNC or cédula and the legal name. When
  they are not those of the customer's own company, a new company contact is created
  for them and used as the invoice address. Existing contacts are never looked up by
  RNC: merge duplicates with the contact merge tool.

The choice is shown on the order, tab *Other Info*, where salespeople may change it
until an invoice is posted, and on the confirmation page, email and portal.

**Wire transfers to Dominican bank accounts.** Install *Payment Provider: Wire
Transfer* (`payment_custom`), open it in *Website > Configuration > Payment Providers*,
write the bank, account holder, account number and type of each Dominican account in
its payment instructions, and publish it on the website.

**Showing the price without ITBIS too.** The OCA module `website_sale_b2x_alt_price`
(OCA/e-commerce) shows the other price, without or with taxes, under the main price.
It is optional and this module does not depend on it.
