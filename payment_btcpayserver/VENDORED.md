# Vendored code

- Source: <https://github.com/btcpayserver/odoo>, branch `20.0`, commit
  `6be63ea241e02ad69361fa4327f63aec9732a456` (2026-11-18), folder
  `payment_btcpayserver`.
- Licence: GPL-3 (`LICENSE.txt`), authors as in `__manifest__.py`; it stays GPL-3
  (`standards/licences.md`).
- Status: copied verbatim and marked `"installable": False`, then ported in place from
  20.0 to 19.0 by issue #222. What changed:
  - version 19.0.1.0.0, installable, `development_status` Beta, "open-erp-suite
    contributors" added to the authors, depends on `account_payment` (which the code
    used and which `account` installs anyway);
  - 19.0 payment framework: notifications go through `_process()` (20.0's `_record()`
    and the `payment_safe_write` context do not exist in 19.0); the payment method
    declares its refund support in its data instead of a function call; providers
    enabled get the BTCPay method by default (`_get_default_payment_method_codes`);
    "reset credentials" clears the BTCPay key and secret; a `neutralize.sql` clears them
    on neutralized databases;
  - URLs built with `odoo.tools.urls` and `urllib` (werkzeug 3 has no `url_join` or
    `url_encode`), the setup state signed with `odoo.tools.misc.hmac` (19.0 has no
    `get_str` on system parameters), translations through `env._` with named
    placeholders, Font Awesome icons on the buttons;
  - the connection test no longer overwrites the warning about a key that is not bound
    to the store; when BTCPay cannot be reached while a webhook is processed, the
    webhook is answered 503 so that BTCPay delivers it again;
  - an overpaid invoice's review message, and a cancelled refund payout's message, are
    also posted on the documents of the transaction;
  - user-visible strings of the setup result page are translatable and no longer name
    another product; Spanish (`es`) was added for every string;
  - security fixes, each with a test seen failing first: an access token on the public
    checkout route; webhooks select the provider by signature among the providers of the
    store and only look for that provider's transactions; a notification whose amount or
    currency does not match never changes the transaction, even after the first one set
    it in error; the API key, the webhook secret and the setup URL are readable by
    administrators only;
  - `README.md` replaced by `readme/` fragments; tests added in `tests/` (BTCPay mocked
    by an in-memory fake of the Greenfield API), and the customer flows in the test-only
    module `payment_btcpayserver_flow_test`.
- Hooks for `payment_btcpay_coins` (issue #254, spec `specs/payment_btcpay_coins.md`
  section 2.2, A3 and A4), version 19.0.1.1.0: the checkout builds the body of the
  create-invoice request with `payment.transaction._btcpay_invoice_request_values()`
  (same body as before) and reuses a stored invoice only if
  `_btcpay_invoice_reusable(invoice)` agrees (always, in this module); the webhook also
  hands the fetched invoice to the transaction, under the key `invoice` of the payment
  data.
