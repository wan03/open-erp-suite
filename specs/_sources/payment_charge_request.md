# Sources: payment_charge_request

Spec session `c3dce7f1-a243-40f6-b35a-700c74820cc7`, 2026-12-31. Everything below was
read on 2026-12-31 (UTC). Hashes are sha256 of the bytes as fetched with `curl` (web
pages) or of the file (source code). Pages with dynamic content will not reproduce their
hash; the date and URL identify what was read.

No Odoo Enterprise source, package, screen or instance was searched for, opened or used.
No forbidden material was encountered. No form was submitted, no account was used, and
no provider's live service was called. Nothing was copied into the spec: no sentence, UI
string, icon or template. The spec's texts are our own.

## 1. Odoo's public documentation, 19.0 (allowed source §1.1; behaviour only)

| Page                                                                                                               | sha256                                                             | What was taken                                                                                                                                                                                                                   |
| ------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://www.odoo.com/documentation/19.0/applications/finance/payment_providers.html>                              | `07489b6b0a5b27bcbfdd66392fb5f50acc66e31e6420e0e2480a157741214544` | Providers are enabled, test or disabled and published or not; filtering by currency, country and maximum amount; refunds full or partial depending on the provider; each provider books into a payment journal (§0.1, R41, R81). |
| <https://www.odoo.com/documentation/19.0/applications/finance/payment_providers/bank_payments.html>                | `939dd5fc6f7b932114b18870817349f5fa15444acc9eea64c7f89de5f785b1cd` | Wire transfer shows instructions and the payment is confirmed by hand later (test 26, tour 72).                                                                                                                                  |
| <https://www.odoo.com/documentation/19.0/applications/finance/payment_providers/demo.html>                         | `0d1cdac8900057aa2870136a05f99b32569a6226edfa2bd2cc004036005aaa97` | The demo provider exists for testing flows without credentials (§0.5, step 5).                                                                                                                                                   |
| <https://www.odoo.com/documentation/19.0/applications/finance/accounting/payments.html>                            | `1a701c366e74b8da1d25f4a8e7c15acb5900eaf0721a0ccfa836d9d20a3e6b40` | A payment not linked to an invoice is an outstanding credit offered on later invoices; invoice online payment from the portal (§0.1, option D, R59, R64).                                                                        |
| <https://www.odoo.com/documentation/19.0/applications/finance/accounting/customer_invoices.html>                   | `d9921ebc205e3548904c42e7c673884ce458d6e153210611561de7b71c4893e5` | Read for context on invoice states; nothing specific taken.                                                                                                                                                                      |
| <https://www.odoo.com/documentation/19.0/applications/sales/sales/sales_quotations/get_paid_to_validate.html>      | `1c4e181a418043a4e92bcc45d241f1932d366f74da138910b1c8e79269e2baab` | A quotation can require online payment to be confirmed, and the salesperson is told on payment (R8, R57.2).                                                                                                                      |
| <https://www.odoo.com/documentation/19.0/applications/sales/sales/sales_quotations/get_signature_to_validate.html> | `e439d12ba0fe6a86076e7bca3187bdee6ba930d5ef59545bf9967aa90e428413` | Read for context (online confirmation); nothing taken.                                                                                                                                                                           |
| <https://www.odoo.com/documentation/19.0/applications/sales/sales/invoicing/down_payment.html>                     | `b5b7e17d9ccbcf630b58c8538bea6f3b921543ecdba6d28ffa6a441ca80cf627` | Down payments as a fixed amount or a percentage, invoiced from the order and deducted on the final invoice (option B, R57.2).                                                                                                    |

Three older URLs (`…/accounting/payments/online.html`,
`…/sales/send_quotations/get_paid_to_validate.html`,
`…/payment_providers/wire_transfer.html`) only redirect to pages above. One URL guessed
for online payments (`…/accounting/payments/online_payments.html`) returned 404.

One search with the session's search engine, restricted to `odoo.com`:
`odoo.com documentation 19.0 "payment link" generate sales order invoice`. It found no
19.0 page on payment links beyond those above. Its results included an apps.odoo.com
page and a forum thread; neither was opened.

## 2. Odoo Community 19.0 source (allowed source §1.3)

Read from the local checkout at `/opt/odoo` in the agent image, built from Community
commit `44fc5931cb35c33cf742e212345df74c5734a528` (`distribution/Dockerfile`,
`ODOO_COMMIT`). Paths are relative to `addons/`.

| File                                               | sha256                                                             | What was taken                                                                                                                                                                                 |
| -------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `payment/wizards/payment_link_wizard.py`           | `1691b0cda697f5d78f4bd533b3277e93280f112863091cef9dbdb4a8bd344c9c` | The generic link carries amount, currency, partner and company ids and an HMAC token; `_get_default_payment_link_values` hook (§0.1, option F).                                                |
| `payment/controllers/portal.py`                    | `a92c9633647375b69f134a4e2698ef455cf118f0acd8bda9738b457cd0f1a42e` | `/payment/pay`, `/payment/transaction`, `_create_transaction`, `_validate_transaction_kwargs`, `_can_partner_pay_in_company`, landing route, no tokens for visitors (R7.2, R31, R41, R45).     |
| `payment/utils.py`                                 | `3ff9a483aeba8a2ef78893f74bc3672f53fe7e54d4513ff82b55249762e3a6b2` | The link token is an HMAC of its values (§0.1).                                                                                                                                                |
| `payment/models/payment_transaction.py`            | `0df49d34e332a04b245adf869ea310290b38fcf91f00cf1fd7b9019f50441d53` | States, refunds as child transactions, amount check on provider data, post-processing and its retry job (A1, A3, R48, R49, R50).                                                               |
| `payment/models/payment_provider.py`               | `e3b0a2519880043bcfd6b501400b6ca3f0e50e083786a3eabd187d3270be1b33` | `state`, `is_published`, `support_refund`, `available_currency_ids`, `available_country_ids`, `maximum_amount`, `_get_compatible_providers` (R41, R81, A2).                                    |
| `payment/tests/common.py`                          | `01c3a1d4d6ce57f87ccab0b992b6a13e3a56a3e6900a279c6cac6e38ee2f8708` | A dummy provider for tests without a real provider (§0.5, common data).                                                                                                                        |
| `payment_demo/models/payment_transaction.py`       | `21e861c37d95d99ca06a751a8b4a0d228719260dd7397517b0e8e264acccbc21` | The demo provider simulates outcomes and supports partial refunds (step 5).                                                                                                                    |
| `account_payment/models/payment_transaction.py`    | `b093bb00cb9d37cf3383a4e76ed652b7754da13071bd58643dca2c71f48d1ce1` | Payment created on `done` for the commercial partner in the provider's journal; reconciled with `invoice_ids`, otherwise left open; draft invoices of the transaction posted (§0.1, R48, R58). |
| `account_payment/wizards/payment_link_wizard.py`   | `1f8364778e2382917911f4a2d8c21a4d407dc12debbaa3c7d5aaf2d1b82591a6` | Invoice links use the portal page and an amount token (§0.1).                                                                                                                                  |
| `account_payment/wizards/payment_refund_wizard.py` | `d105e6b068542cb167101f06a27a904cd36c921c3360aea8b7e664ab2a3908a4` | Refund wizard on a payment, bounded by `amount_available_for_refund` (R81).                                                                                                                    |
| `sale/wizard/payment_link_wizard.py`               | `784fc42643b9eace8ff9d51e8e8358d5fd573f53de18d596692fe9d86ba4a599` | Order links: prepayment and expired-quotation checks (R5.2, R7.1, R8).                                                                                                                         |
| `sale/models/payment_transaction.py`               | `b2f1790ed7f27273badb0f79aa947245bf412153c921f3447194e16d2fbe0955` | Confirmation on prepayment, automatic invoicing (down payment or final), order payment emails (§0.1, R57.2, R61, R74).                                                                         |
| `sale/models/sale_order.py`                        | `1dbf5ac9415afb29622a85ae569d120f15d8e3b10b852cba01617e99e3bdda35` | `amount_paid`, `_get_default_payment_link_values`, `_get_prepayment_required_amount`, `_is_confirmation_amount_reached`, `_generate_downpayment_invoices` (R5.2, R57.2, R64).                  |
| `sale/controllers/portal.py`                       | `c98d07b749ea78ab447ba8d686d4d38b32abcc4253cd8ae4d905e3d2c251354d` | How an order's portal page takes a `payment_amount` (§0.1).                                                                                                                                    |
| `sale/wizard/sale_make_invoice_advance.py`         | `b051c36df811283304d2a2fdab7c31acd062a6fded1809a66ed5568f574840af` | Fixed-amount down payments (R57.2).                                                                                                                                                            |
| `account/models/account_tax.py`                    | `a3b747a20a7668d330b82d757e78a98d3376b813cc90b0e0fe7563d7d02b1cec` | `_reduce_base_lines_to_target_amount`: lines whose total with taxes equals a target amount (R57.1, tests 31–32).                                                                               |
| `web/controllers/report.py`                        | `57d76b39549bef9db86cf32305a81e0fbbc37945bc92ae51ca337b02a2549e1e` | QR codes through `ir.actions.report.barcode` (R20).                                                                                                                                            |
| `link_tracker/controller/main.py`                  | `cbd6dfa86e3a659ec53e1d062c3c493f8b66b64118ce9bbff7f0d3f2c324d2f1` | Community's short links; considered for the link and not used (the key is the link).                                                                                                           |
| `crm/models/crm_lead.py`                           | `1aebe0388e13ca1d7b581cd956a2845351ddebb4dab0d674cc1f8cfed94715e6` | `_handle_partner_assignment`, `action_set_won`, `won_status` (R6, R92).                                                                                                                        |
| `sale_crm/models/crm_lead.py`                      | `6ab9b84deb4e7a1dca073f77e10502164c2724189a1651947be1b66c04b7ed40` | `order_ids` of an opportunity (R2, R90).                                                                                                                                                       |

Also read without taking anything beyond the names used: `crm/models/crm_stage.py`
(`sequence`, `is_won`, `team_ids`), `account/models/account_move.py` (`payment_state`
values), `web/static/src/views/fields/copy_clipboard/copy_clipboard_field.js`
(`CopyClipboardChar`), Community `requirements.txt` (`qrcode`, `reportlab`).

## 3. Dominican tax: DGII's public help forum (allowed source §1.4)

`ayuda.dgii.gov.do`. Only DGII staff's answers were used; other users' replies were read
for context only. Both pages were already recorded by the e-CF spec
(`specs/_sources/l10n_do_ecf.md` §5d); they were read again for this spec. Nothing was
copied except the regulation number cited.

| Page                                                                                                                                                                                                                                                                                                         | sha256 (2026-12-31)                                                | What was taken                                                                                                                                                                                                                                                                                     |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| "Factura sin Mercancia desaduanizada" — <https://ayuda.dgii.gov.do/conversations/discusiones/factura-sin-mercancia-desaduanizada/69fc8cd9db1cca1013672cbc> (question of 2026-05-07)                                                                                                                          | `dbba0387851f791fb79addd7f960a2386f12219d26d42f0b70d08b00aa8e8ac7` | DGII's answer marked as the official solution: ITBIS is due at the first of invoicing, full or partial collection, or delivery of the service (Reglamento 293-11, Art. 7), so a partial collection needs a fiscal document; only a formal consultation is binding (section E, option `auto_post`). |
| "Anticipos de clientes - Consulta sobre facturación de anticipos según Reglamento 254-06, Artículo 2" — <https://ayuda.dgii.gov.do/conversations/discusiones/anticipos-de-clientes-consulta-sobre-facturacin-de-anticipos-segn-reglamento-25406-artculo-2/67a3ab0a3caa102e75011086> (question of 2025-02-05) | `d0adeb2fdefc939deac59a0439066f2952297c32032fc6006ff946f72cbe9bf3` | DGII staff's answer (not the one marked as solution): the invoice of an advance is delivered when the service is performed (section E, option `manual`). The marked solution is about withholding and was not used.                                                                                |

## 4. Meta's public developer documentation (allowed source §1.4)

These pages render their content with scripts, so the fetched HTML is a small shell; the
hash identifies the shell. Their text was read through the session's page reader.

| Page                                                                              | sha256 of the fetched HTML                                         | What was taken                                                                                                                                            |
| --------------------------------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://developers.facebook.com/docs/sharing/webmasters/web-crawlers/>           | `b7077084f657d02f8ceba9ec14f5d2e18dd0583901f0cbf251d179a9cddf8b23` | Meta's crawlers fetch shared links to build previews, with the user agents `facebookexternalhit` and `meta-externalfetcher` (R47's default list).         |
| <https://developers.facebook.com/docs/whatsapp/cloud-api/messages/text-messages/> | `de70c50f7328e00f92ca8c0b90736923b02ef30a820bd594f09cb8d5a2c8700d` | WhatsApp clients may render a preview of the first URL of a text message (`preview_url`), so a link can be fetched without the customer opening it (R47). |

The other words in R47's default list (`bot`, `crawler`, `spider`, `preview`,
`whatsapp`, `telegrambot`, `slackbot`, `discordbot`, `twitterbot`, `linkedinbot`,
`skypeuripreview`) are general knowledge of how chat and social apps announce their
link-preview fetchers (allowed source §1.6); no page was relied on for them.

## 5. OCA (allowed source §1.3)

Directory listings of the 19.0 branches, through GitHub's public contents API
(`https://api.github.com/repos/OCA/<repo>/contents?ref=19.0`), to look for an existing
payment-request or payment-link module:

| Repository          | sha256 of the listing                                              | Result                                                      |
| ------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------- |
| OCA/account-payment | `ef966376985a67bc7e397914df0d5e6ed5450b8b2174c57ea869a95a3d9c1577` | No payment-request or payment-link module.                  |
| OCA/bank-payment    | `266c7e8bbd731bb4924518751422f491949684620dca39830ba6b64d5db15515` | None (payment orders and mandates only).                    |
| OCA/sale-workflow   | `b6237151f32f83de08d9e351b78ba0d01c86cae623c2d71ec547e16e29e83ea8` | `sale_advance_payment` found (below); nothing else related. |
| OCA/crm             | `fc5b88d4f1a027fbf21aa4d5a1d297a7d0bb1a679a5dc9d3d75bf42a16694f56` | No module in the 19.0 listing related to payments.          |
| OCA/e-commerce      | `83d233e7c5fa774be9200a3d0cc494fea4cc92c9d2da7983d7cccf82a3b5faca` | Shop-only payment modules; none for links or requests.      |

| File                                                                                            | sha256                                                             | What was taken                                                                         |
| ----------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------- |
| <https://raw.githubusercontent.com/OCA/sale-workflow/19.0/sale_advance_payment/README.rst>      | `0dec87aacab6e009e191b3bbdabd2e3862813e2743963ac40ea2eb585fd1f688` | Manual advance payments from a journal on an order, used later on invoices (option E). |
| <https://raw.githubusercontent.com/OCA/sale-workflow/19.0/sale_advance_payment/__manifest__.py> | `514083677ee931d4bc3eae839539279e53659027c75f552c769c1aef415268a6` | Version 19.0.1.2.0, AGPL-3, depends on `sale` (option E).                              |

One search with the session's search engine, restricted to `github.com`:
`github OCA payment link partner module "payment_link" OR "payment request" odoo 17 18 19`.
Its results were forks of OCA/bank-payment and an old third-party repository; none was
opened, and the listings above were used instead.

## 6. This repository

| File                                      | What was taken                                                                                                                                        |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `specs/l10n_do_ecf.md` (D3, D4, R9)       | Deposit invoices and their deductions are supported; posting refuses consumer invoices of 250,000.00 or more without the buyer's id (R57.2, test 82). |
| `specs/_sources/l10n_do_ecf.md` §5d       | The DGII answers on advances already recorded (section 3 above).                                                                                      |
| `specs/mail_gateway_whatsapp_document.md` | Composer, window, consent, templates, lead contact creation (R6, section K, A6).                                                                      |
| `specs/contract_recurring_revenue.md`     | The test-only module pattern with `payment_demo` and `payment_custom` (§0.5 step 5).                                                                  |
| `standards/*.md`, `specs/_template.md`    | Format, naming, licences, testing.                                                                                                                    |
