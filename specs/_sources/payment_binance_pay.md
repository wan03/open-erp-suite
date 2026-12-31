# Sources: payment_binance_pay

Spec: `specs/payment_binance_pay.md` (issue #218). Spec session
`cc91b2f0-6a90-406d-a5cf-9d8f9cafb434`, 2026-12-31.

Every source below was read on **2026-12-31 (UTC)**. A hash is the sha256 of the bytes
downloaded with `curl`. For PDFs, it is the PDF file. For Community and repository
files, it is the file on disk. Pages read only through the `WebFetch` tool (which
returns a summary, not the page) have **no hash**, and are marked "summary".

Nothing was copied verbatim except technical identifiers the spec must name: API paths,
field names, header names, status and error codes, enum values, sample ids, Python and
XML identifiers. Binance's and DGII's prose is paraphrased. Every user-visible string in
the spec was written by us.

**Forbidden material: none encountered.**

- No Odoo Enterprise source, repository, package or instance was searched for, opened or
  used.
- No proprietary or third-party Odoo module's source was opened. The Odoo app store's
  listing pages could not be read at all (§5).
- Search results showed two GitHub repositories of third-party Odoo modules about
  Binance. They were **not** opened.

**Blocked pages.** Several pages answered a bot challenge to `curl`:
`developers.binance.com` HTML pages, `merchant.binance.com`, `www.binance.com` legal and
FAQ pages, and `apps.odoo.com`. The challenge was not bypassed. For Binance's API docs,
the site publishes plain-text Markdown copies of every page, listed in its own
`llms.txt` index, and those were downloaded instead (§2). For the other Binance pages,
the summary tool was used, and that is recorded below.

**Helper agents.** Two helper agents of this spec session did part of the reading:

- one read Odoo Community 19.0 source and this repository, locally, with no web access
  (§1, §7);
- one read Odoo's public 19.0 documentation and tried the Odoo app store (§5, §6).

They reported paths, line numbers and hashes. This session re-checked these facts
itself:

- `_process`, `_validate_amount` and `_extract_amount_data` in `payment_transaction.py`;
- `neutralize.sql` in `payment` and `payment_nuvei`;
- `website_payment`'s `website_id` filter;
- `l10n_do_dgii_formats`'s journal payment method.

## 1. Odoo Community 19.0 (allowed source §1.3, LGPL-3)

Read from the agent image at `/opt/odoo` (`odoo/release.py` says 19.0 final). The image
has no git metadata, so files are identified by hash.

| File (under `/opt/odoo/`)                                                                                             | sha256                                                                                                                                                                                                                                                                         | What was taken                                                                                                                                                                                                                                                                          |
| --------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `addons/payment/models/payment_provider.py`                                                                           | `e3b0a2519880043bcfd6b501400b6ca3f0e50e083786a3eabd187d3270be1b33`                                                                                                                                                                                                             | `code` selection_add pattern; `state`; `available_currency_ids` from `_get_supported_currencies`; feature fields (`support_refund` values); `_send_api_request` and helpers; `_get_compatible_providers` filter order; setup/remove hooks (R1, R2, R6, R20)                             |
| `addons/payment/models/payment_transaction.py`                                                                        | `0df49d34e332a04b245adf869ea310290b38fcf91f00cf1fd7b9019f50441d53`                                                                                                                                                                                                             | `_process` (738–756), `_search_by_reference`, `_validate_amount` and `_extract_amount_data` (`None` skips the check), state setters and allowed states (error → done allowed; cancel → done refused), `_create_child_transaction` for refunds, post-processing cron (R57, R60–R64, R70) |
| `addons/payment/models/payment_method.py`                                                                             | `cf58eddfcba9793202831de42f5daed0ecb220cb990fa2ad7543f27abcbd36e4`                                                                                                                                                                                                             | Method fields; image required; currency and country filters (R1, R7)                                                                                                                                                                                                                    |
| `addons/payment/utils.py`                                                                                             | `3ff9a483aeba8a2ef78893f74bc3672f53fe7e54d4513ff82b55249762e3a6b2`                                                                                                                                                                                                             | `generate_access_token` (R80)                                                                                                                                                                                                                                                           |
| `addons/payment/const.py`                                                                                             | `41b0fd25adfb46c44215323053ded43e37bdbd07b42a52f1625a0d7d56a1837a`                                                                                                                                                                                                             | `SENSITIVE_KEYS`; `CURRENCY_MINOR_UNITS` has DOP 2 and no crypto codes (R2, R22)                                                                                                                                                                                                        |
| `addons/payment/logging.py`                                                                                           | `3874fbad83da2c2582de5861d09b30c5c135d4e555d11dc47ecda5b2f20af4a3`                                                                                                                                                                                                             | Sensitive-key masking (R2)                                                                                                                                                                                                                                                              |
| `addons/payment/controllers/portal.py`                                                                                | `a92c9633647375b69f134a4e2698ef455cf118f0acd8bda9738b457cd0f1a42e`                                                                                                                                                                                                             | `/payment/pay` needs an active currency (106–109); `_create_transaction` (R21, R100)                                                                                                                                                                                                    |
| `addons/payment/controllers/post_processing.py`                                                                       | `167f9fc4ee6ac1842769c5993522360487f663acd6c230bd33da83516778b0db`                                                                                                                                                                                                             | `/payment/status` polling (R40)                                                                                                                                                                                                                                                         |
| `addons/payment/static/src/interactions/payment_form.js`                                                              | `f3c2211750d4ea897852daa50ac3529668ab6ca3f847bf429d23902a04318f0b`                                                                                                                                                                                                             | Redirect flow submits `redirect_form_html` (R34)                                                                                                                                                                                                                                        |
| `addons/payment/data/payment_provider_data.xml`                                                                       | `137cda63760f43185ba2186d299bc306a8a67e2cd8ff7a82d2defbfac14f280c`                                                                                                                                                                                                             | No Binance card in Community (R1)                                                                                                                                                                                                                                                       |
| `addons/payment/data/payment_method_data.xml`                                                                         | `b4ce5638a1b08854367197270fa636f1ec66a32553bd966bab0307e15ae383de`                                                                                                                                                                                                             | No crypto payment method in Community (R1)                                                                                                                                                                                                                                              |
| `addons/payment/data/neutralize.sql`                                                                                  | `39c53887adceb5ab1a55a16a2e6d572fc21fb20d4970be1e2006bf1df39a2064`                                                                                                                                                                                                             | Providers not in test are disabled on neutralization (R8)                                                                                                                                                                                                                               |
| `addons/payment/tests/common.py`, `tests/http_common.py`                                                              | `01c3a1d4d6ce57f87ccab0b992b6a13e3a56a3e6900a279c6cac6e38ee2f8708`, `ef1d7875411e45d8a02bebf296e10bf7d9be988d89ece6dd29634ec12288ac1f`                                                                                                                                         | Test helpers the implementer can reuse (acceptance tests)                                                                                                                                                                                                                               |
| `addons/payment/wizards/payment_link_wizard.py`                                                                       | `1691b0cda697f5d78f4bd533b3277e93280f112863091cef9dbdb4a8bd344c9c`                                                                                                                                                                                                             | Payment links do not filter providers (R100)                                                                                                                                                                                                                                            |
| `addons/payment_nuvei/` (manifest, `controllers/main.py`, `data/neutralize.sql`, `views/payment_nuvei_templates.xml`) | `a7fc4c274f9a0867a9134f0bc4d1adbe7e82457823dc3c4d11b2dcc5037aa2f3`, `ba59e92851db180409d3afeabd429f0864a058eefb64a68fc169b310cd78d7db`, `ab829708f4ba3b8cb9a8f89df257f6c9f46064ffaccd57eab29504cf3d37f75c`, `e0d7749ad2af6a66fd7cc9fbe01440ccf1ef6755fdcbf496c18f2be3fbe715b7` | Shape of a redirect provider: hooks, return and webhook routes, redirect template, neutralization (R1, R8, R34, R40, R50)                                                                                                                                                               |
| `addons/payment_flutterwave/controllers/main.py`                                                                      | `1377ecc8608831e48b2c03da51b2afbc6ad1b6ede484e16dc694c056d331580d`                                                                                                                                                                                                             | Return route queries the provider before processing (R40)                                                                                                                                                                                                                               |
| `addons/account_payment/models/payment_provider.py`                                                                   | `8e363b9154873c5b1340b1f7078513d45be1245ab4c3b71c8f88b13f7ba33b72`                                                                                                                                                                                                             | Provider journal; payment method created per provider code (A4)                                                                                                                                                                                                                         |
| `addons/account_payment/controllers/portal.py`, `controllers/payment.py`                                              | `2314973733c5db7d59669ddbed3d0b285d0f3fbebec93d142d63775c06a217d4`, `08423169bd8b5aafd492c38266a7ec4d58da49b6702949049d4eda84a826bea1`                                                                                                                                         | Invoice portal payment routes (R100)                                                                                                                                                                                                                                                    |
| `addons/sale/controllers/portal.py`                                                                                   | `c98d07b749ea78ab447ba8d686d4d38b32abcc4253cd8ae4d905e3d2c251354d`                                                                                                                                                                                                             | Quotation portal payment (R100)                                                                                                                                                                                                                                                         |
| `addons/website_payment/controllers/portal.py`, `models/payment_provider.py`                                          | `f5aec158229799b4aee6cc8c962c8cd19b5f27b8f772de88b11ed1383f839983`, `04d2d204c5d3b458e31276e7d0f75ef6a50dd5dbd82bfbbd56bd1caddb4f1bf2`                                                                                                                                         | Donation routes; website filter on providers (R100)                                                                                                                                                                                                                                     |
| `addons/website_sale/controllers/payment.py`                                                                          | `66fea1289940567297856ba537ccbd9c4e0a28d6fb6c4ff84b62b12866de79d1`                                                                                                                                                                                                             | Shop payment transaction route (R100)                                                                                                                                                                                                                                                   |
| `addons/website_event_sale/controllers/payment.py`                                                                    | `acf78c8463fecd0d93fb333b488bc909b1b9ef53efbcd98749bb1cc08ab67fae`                                                                                                                                                                                                             | Event tickets go through the shop (R100)                                                                                                                                                                                                                                                |
| `addons/pos_online_payment/controllers/payment_portal.py`                                                             | `292f66519aec6163032e72d6fc58681b0f1ecb51b6428ca18f4e7094c98fa57b`                                                                                                                                                                                                             | POS pay routes and checks (R100)                                                                                                                                                                                                                                                        |
| `addons/pos_online_payment/models/pos_payment_method.py`                                                              | `062187d5ac1adc6feb72b699d5eac1ce42bdf25b830fcdd4dd29463fe2747220`                                                                                                                                                                                                             | Journal currency must be empty or the POS currency (43–55) (A4, R102)                                                                                                                                                                                                                   |
| `addons/pos_online_payment_self_order/models/payment_transaction.py`                                                  | `de0718fffc7490da8e38a22545ef6edeb6ad1700c16064352aebb7cbbf102263`                                                                                                                                                                                                             | `_process` override needs a found transaction (R57)                                                                                                                                                                                                                                     |
| `odoo/addons/base/data/res_currency_data.xml`                                                                         | `130932a0c76db1afcb10ab9adc75eb7a53d3b26262be1e4322fd9ee580ff8a59`                                                                                                                                                                                                             | DOP exists, inactive by default (831–840); no crypto currencies (R21)                                                                                                                                                                                                                   |

## 2. Binance Pay merchant API documentation (allowed source §1.4, public API docs)

Index: `https://developers.binance.com/en/docs/llms.txt` (sha256
`fa14f98b54154e8931037c374537201bff860b7e4bc0f9d45b408aa8f18c1123`). It lists a Markdown
copy of each page at
`https://developers.binance.com/en/docs/products/binance-pay-merchant/<page>.md`. All 66
Binance Pay merchant pages were downloaded; these were used:

| Page (`…/binance-pay-merchant/`)                                                             | sha256                                                                                                                                                                                                     | What was taken                                                                                                                                                        |
| -------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `api-common.md`                                                                              | `2bb6b5b010bc7cf9717362cd63d9a3eb3eff56ce6c13ae491e03bcea96a8f4c3`                                                                                                                                         | Host; headers; 1-second time window; nonce; HMAC-SHA512 payload and upper-case hex; common error codes (A.1, A.2, A.6, R32)                                           |
| `webhook-common.md`                                                                          | `42af41312054a011dbdf65b38734421d2978279db42742813bc0ab388b406673`                                                                                                                                         | Webhook headers old and new; RSA/SHA256 verification; Base64; no fall-back; certificate lookup and refresh rules; header case (A.7, R50–R53)                          |
| `webhook-query-certificate-new.md`                                                           | `4bb197e2d2c67c90debe70a6eab83fea5fae5912d69a688ed18b96708ee4df6e`                                                                                                                                         | `POST /binancepay/openapi/certificates-new`; `certSerial`, `certPublic`; empty until enabled; caching rules (A.7, R5, R53)                                            |
| `webhook-query-certificate.md`                                                               | `481821aeac8c44189ee20f5f67161f60ce26404def4d991a6a694e0fabdc4c61`                                                                                                                                         | Deprecated `POST /binancepay/openapi/certificates` (A.7, R52)                                                                                                         |
| `api-order-create-v3.md`                                                                     | `970b5711c40ca4ee9541e2310666c0b30dc28b10bb17c8db3ea283d452e3c4d8`                                                                                                                                         | All request and answer fields, limits, goods categories, `orderExpireTime` default and maximum, result codes, samples (A.3, R31, R33)                                 |
| `api-order-query-v2.md`                                                                      | `b6554db861f1c5a13706037b452af70d48e5c0acaf255551ffe246172f8df6b5`                                                                                                                                         | Query request and answer; the nine order statuses (A.4, R60, R62)                                                                                                     |
| `api-order-close.md`                                                                         | `35b7d6ff3ee0cfc9f52762576e22a026a255c97e432ff6c9ca860ef0838e1546`                                                                                                                                         | Close request, `data` true, `PAY_CLOSED` later, `400204` (A.5, R35)                                                                                                   |
| `api-order-refund.md`                                                                        | `18ddb3b1ae5cc83ff6e7573f670ef6fc7a5de228876fcae8a1a5bfde268128be`                                                                                                                                         | Refund request/answer, `remainingAttempts` rule, `duplicateRequest`, codes 400601–400612 (A.5, A.6, R71–R73)                                                          |
| `api-order-refund-query.md`                                                                  | `cfed8023a68b7f837fec96ca331342c6efb90202d228c8d98aa0be5dfbec765b`                                                                                                                                         | Query refund; `REFUND_SUCCESS`/`REFUND_FAIL`/`REFUND_PENDING` (A.5, R76)                                                                                              |
| `order-notification.md`                                                                      | `fabee66325f37ed82de81e980652f2ce815975012c355596e64fbe1f90d16375`                                                                                                                                         | Payment webhook body; `data` is a JSON string; `PAY_SUCCESS`/`PAY_CLOSED`; `PAY_FAIL` direct debit only; retries up to 6; answer format (A.7, R55, R56)               |
| `webhook-refund.md`                                                                          | `883820b14af153a203df3c3a81ce672393da832adc550b401dd3b203b622931a`                                                                                                                                         | Refund webhook body; `REFUND_SUCCESS`/`REFUND_REJECTED`; `refundInfo` string vs object (A.7, R75)                                                                     |
| `fap.md` (FAQ)                                                                               | `45a41e9f8b1b4f31b35470f551bd2e079e78f7ccc1c5c44716f37421fba2f901`                                                                                                                                         | Error hints (CloudFront 403, the `SYS` system error, 400003 "within 1s", 400004 IP restriction, 400606 permission); HMAC and RSA examples; big `bizId` (A.1, A.8, R5) |
| `changelog.md`                                                                               | `c953f9e739799f0bb4b7abdde20f4801c0802bef560e0fabceb1c7b7b25471fa`                                                                                                                                         | 2026-11 new certificate and deprecation; 2025-02 EUR no longer an order currency; 2023-06 v3 (A.3, A.7)                                                               |
| `authentication.md`                                                                          | `6352f269f9ce0ebac3442e3ac8245e037d7301f9e85a7bf85903a4a7bd05e46e`                                                                                                                                         | Keys are made in the merchant admin portal; `payerDetail` decryption exists (out of scope)                                                                            |
| `introduction.md`                                                                            | `50ef1bd71b8fcc67c2c93b58b50980a3b74c2eaaf78f7386630e0c8aa24397ce`                                                                                                                                         | Scope of the docs; no sandbox mentioned (A.10)                                                                                                                        |
| `app-integration.md`                                                                         | `59657304172d33441adf517a60fd24277ccffaf9c636e54d8561109b29e3e9ea`                                                                                                                                         | Native app SDK exists; not used (out of scope)                                                                                                                        |
| `api-convert-get-to-selector.md`, `api-convert-get-quote.md`, `api-convert-execute-quote.md` | `a3d317b922d55278daa088a3069178ba738fb525bcd98273b92e4750459c74f5`, `079b37c8f7b7281b3437fed23aeae70f01504d8fc341f5956377953c5b8ff0a9`, `66707d94c460b6cd6c3a585d254ff7655d4ac6be6ccef9b58123e819fa777296` | Convert API is crypto-to-crypto and allow-listed (A4, R25, Integrations)                                                                                              |
| `api-download-report.md`                                                                     | `31e4522b44ce04d0fe401a09437548d2beff42acbf79530c2a48ac6f2b4edaad`                                                                                                                                         | Settlement and transaction reports exist (A4, Integrations)                                                                                                           |

The same pages as HTML, read through the summary tool before the Markdown copies were
found (no hash): `…/binance-pay-merchant/api-common`, `…/webhook-common`,
`…/webhook-query-certificate-new`, `…/introduction`, and
`https://developers.binance.com/docs/binance-pay/api-order-create-v3`. They agreed with
the Markdown copies.

**Binance's FAQ examples (A.8), kept here for tests.** Timestamp `1611232922428`, nonce
`5RhaTrZPhknNv0kDSA2UQ67cPMVNS4sA`. Webhook body, compact, exactly (sha256
`675781a83b5af920b02c92dd98085835b2e1efd3ad22dfca9c2d8861a6627b2a`):

```text
{"bizType":"PAY","data":"{\"merchantTradeNo\":\"9825382937292\",\"totalFee\":0.88000000,\"transactTime\":1619508939664,\"currency\":\"EUR\",\"commission\":0,\"openUserId\":\"1211HS10K81f4273ac031\",\"productType\":\"Food\",\"productName\":\"Ice Cream\",\"tradeType\":\"WEB\",\"transactionId\":\"M_R_282737362839373\"}","bizId":29383937493038367292,"bizStatus":"PAY_SUCCESS"}
```

Public key from the FAQ:

```text
-----BEGIN PUBLIC KEY-----
MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQCVAMXVTMIuttHcP1kvSk9V39S7
BqDbY+LC9JfwMzyoubo3fdsqBf4EmB1PfBUigcOL5YBqMKGEE6xmVw6SXCTH4JwX
dqJ4IRiXf76YMt6PB0dMzu/qCmhaGFGkqT6vJM0hHyEbtS/P3FR9ZU+eaOvynLWb
FvXTzIoctZM1IvDrCwIDAQAB
-----END PUBLIC KEY-----
```

Signature:
`VtniwOFAi4oBKFnvHhY6UZ+wPARf7+yWVbE61Hc7JVdRgqKJ40Yk9k5Gb2Y0S0VLUYOOOhUNUsD7R8GDEr6WH84sAEf8bXa1xYMiyjgeGleTg1MxRJCtrHcxMeMCEXPWmKTeLhn6O+cdvDGq4ZpcTTiQnEvk5xHPcxFrBT637zg=`.
It verifies with `cryptography` (PKCS#1 v1.5, SHA-256).

Binance's HMAC example uses the same timestamp and nonce, the secret
`uahr4nhailyq55yubuhuncnprfac73bcbz2qfafsevic1jruwunioxtoaozy122f`, and this body:

```text
{"merchantId":"98765987","subMerchantId":"98765987","merchantTradeNo":"9825382937292","totalFee":25.17,"productDetail":"Greentea ice cream cone","currency":"USDT","returnUrl":"","tradeType":"APP","productType":"Food","productName":"Ice Cream"}
```

Its published signature did not reproduce. We tried:

- the documented payload;
- no final LF;
- CRLF line ends;
- a doubled final LF;
- the pretty-printed and the spaced JSON;
- HMAC-SHA256 instead of SHA-512.

None matched (spec A.8, Q5).

## 3. Binance: other public pages

| Source                                                                                                                                                                                    | sha256                                                                                    | What was taken                                                                                                                                                                                                                                                                                                              |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| List of Prohibited Countries, PDF on Binance's CDN: `https://bin.bnbstatic.com/static/cms/cg08ou2ak0tn7mcplvfg/file/2dead3dd5d9bccb32694e2f0fe5c7f2c6b583e7a6f851296edef7088340e6df5.pdf` | `2dead3dd5d9bccb32694e2f0fe5c7f2c6b583e7a6f851296edef7088340e6df5` (equals the file name) | "Updated: 5 January 2026"; three categories; US (incl. citizens), CA, NL, CU, KP, IR, Crimea, Donetsk and Luhansk regions; Binance may change it without notice (R10). Read as a PDF.                                                                                                                                       |
| `https://www.binance.com/en/legal/list-of-prohibited-countries`                                                                                                                           | none (curl: bot challenge; summary tool: script-rendered page without the list)           | The official address of the list. The Terms define the list by this address, according to a search-engine summary of `https://www.binance.com/en/terms`, whose body could not be read either. The PDF above was found through the lead in §8. Its link from this page could not be confirmed, so R10 stores both addresses. |
| `https://www.binance.com/en/support/faq/7a49148912214defa816f14ee51b9f9f` ("How to apply for Binance Pay merchant", published 2021-09-17, updated 2025-12-17)                             | summary                                                                                   | Entity account; direct merchant vs channel partner; entity verification; Binance Pay agreement; one merchant account per person; rejection when regulatory requirements are not met; MiCA note for EEA; up to 10 refunds per transaction (R10, A.5)                                                                         |
| `https://merchant.binance.com/en/docs/getting-started`                                                                                                                                    | summary                                                                                   | API keys under Developers → API → API Keys; save the secret at once; optional trusted IP; "trial account" through onboarding; production host only (R10, A.10)                                                                                                                                                              |
| `https://merchant.binance.com/en/docs/functionalities/single-payment/hosted-checkout-page`                                                                                                | summary                                                                                   | Redirect to `checkoutUrl`; the page adapts to the device (QR, app, web sign-in); 1-hour default; customer returned after payment (R31, R34, A.3)                                                                                                                                                                            |
| `https://merchant.binance.com/en/docs/functionalities/refund-order`                                                                                                                       | summary                                                                                   | Full and partial refunds; refund in the settlement crypto; credited at once (R74, A.5)                                                                                                                                                                                                                                      |
| `https://merchant.binance.com/en/docs/functionalities/webhooks`                                                                                                                           | summary                                                                                   | Webhook set-up in the merchant portal; answer HTTP 200 + SUCCESS; unpaid orders closed after 24 hours (A.5, A.7)                                                                                                                                                                                                            |
| `https://merchant.binance.com/en/docs/functionalities/close-order`                                                                                                                        | summary                                                                                   | Close an unpaid order; 1-hour default (A.5)                                                                                                                                                                                                                                                                                 |
| `https://merchant.binance.com/en/docs/functionalities/single-payment/mobile-integrations`                                                                                                 | summary                                                                                   | Site map of the merchant docs; no sandbox page (A.10)                                                                                                                                                                                                                                                                       |
| `https://www.binance.com/bapi/asset/v1/public/asset-service/product/currency` (linked from Create Order's `fiatCurrency` row)                                                             | `8aff5d883f492faaaca48fe13614cbf03fd41c95fe0f8a07baaf3851036c7958`                        | 107 fiat entries, DOP included (A.9, R20, R21). A public, read-only JSON list that the doc links to; no account or key used.                                                                                                                                                                                                |

## 4. Dominican law and DGII (allowed source §1.4)

| Document                                                                                                                                                                                                     | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                           |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| DGII, technical consultation of 16/09/2024 (G. L. núm. 4217XXX, "Consulta 31 – Criptomonedas"), `https://dgii.gov.do/legislacion/consultas/Consultas Tecnicas 2024/Septiembre/Consulta 31-Criptomonedas.pdf` | `80f7c15754d963719d9043eb1d861523efeaa6502da3c6910fe8a35164fdbf1b` | Crypto not regulated or supervised, not foreign currency, not legal tender, not guaranteed as a means of payment (citing Constitution arts. 228–230, Ley 183-02 art. 24, Reglamento de Sistemas de Pago art. 11 lit. v, JM 210129-02); conversion gains taxable under Código Tributario arts. 267, 268, 297 (R110, R112) |
| DGII, technical consultation of 10/10/2023 (G. L. núm. 3667XXX, "Consulta 20 – Criptomonedas"), `https://dgii.gov.do/legislacion/consultas/Consultas Tecnicas 2023/Octubre/Consulta 20-Criptomonedas.pdf`    | `4d102ffb6962f09a95ba82a10ca3b6f800dedc7995b4164267b2b695581a273b` | Same position; the Banco Central communiqués of 27 June 2017 and 30 September 2021; no DGII register for crypto operations; gains taxable under arts. 267, 268, 296, 297 (R110, R112)                                                                                                                                    |

The Banco Central communiqués, the Constitution, Ley 183-02 and the payments regulation
were **not** read directly. The spec cites them as the DGII letters cite them, and says
so (R112). Two older DGII consultations (2022) were downloaded but not read, so they are
not used.

## 5. Odoo app store (descriptions only; naming check)

`apps.odoo.com` answered HTTP 403 with a Cloudflare challenge to every request: curl
(challenge page sha256
`4af0520bb3d876dd53181306b144a9819db30f0cf5ed2e87dbeacc38e8b864be`) and the summary tool
alike. The challenge was not bypassed. What is known comes from search-engine result
summaries of the listing pages only, and is used **only** to choose a non-clashing
technical name (Q1):

- a module `payment_binance_pay` is listed for 19.0
  (`https://apps.odoo.com/apps/modules/19.0/payment_binance_pay`), shown as proprietary;
- `d_payment_binance_pay` (18.0, 19.0, OPL-1) and `fevant_binance_pay` (19.0, OPL-1) are
  also listed.

Per the summaries, the common features are:

- hosted redirect or QR;
- a signed webhook plus a status query;
- refunds;
- shop checkout and portal invoices;
- some offer payment links and POS.

No feature in this spec was taken from them. Every behaviour comes from Binance's docs
or is marked "(our design)". No listing's source was opened.

## 6. Odoo public documentation 19.0 (allowed source §1.1, features only)

Downloaded by the helper agent with curl; base
`https://www.odoo.com/documentation/19.0/applications/`.

| Page                                                     | sha256                                                             | What was taken (behaviour only)                                                                                                       |
| -------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------- |
| `finance/payment_providers.html`                         | `07489b6b0a5b27bcbfdd66392fb5f50acc66e31e6420e0e2480a157741214544` | Provider states and test mode; refunds from the payment; availability by currency, country, maximum amount; payment journal (R6, R12) |
| `finance/accounting/payments.html`                       | `1a701c366e74b8da1d25f4a8e7c15acb5900eaf0721a0ccfa836d9d20a3e6b40` | Invoice online payment creates a payment; exchange differences on reconciliation (A4)                                                 |
| `finance/accounting/get_started/multi_currency.html`     | `df78a45cdf029fa4822b2d082beb1305a4dae823ee8ba8f317b457c403617e48` | Currency rates; documents carry their own currency (R22)                                                                              |
| `sales/sales/sales_quotations/get_paid_to_validate.html` | `1c4e181a418043a4e92bcc45d241f1932d366f74da138910b1c8e79269e2baab` | Quotations paid online, full or prepayment (R100)                                                                                     |
| `websites/ecommerce/checkout.html`                       | `1c7e7b42a8ffb77b6d26b913a82580786d90d45ce414537cf1bd9a7cbf6e7925` | Payment step of the shop (R100)                                                                                                       |
| `sales/point_of_sale/payment_methods.html`               | `fce27e6a1df8202bc249b9902b5904f5676be960d9733e018f12f19aba7b24a7` | POS online payment methods with allowed providers (R100)                                                                              |
| `sales/point_of_sale/extra/self_order.html`              | `b42d199dcd8b20e874baaad944336ff9b836d073484c24905fa77e8148e5ba01` | Self-order pays online by QR (R100)                                                                                                   |
| `marketing/events/promote_monetize/sell_tickets.html`    | `1650bfef4cf474cd5e7b1fed5aa04ac8f37b2a63a5e1c1b9b5144eddd07bda7e` | Event tickets paid through the shop (R100)                                                                                            |
| `sales/subscriptions/automatic_payments.html`            | `0aa88010ca4bbe55b9a08a24370afc138227ce38b5b59f08b0be2b770d189581` | Recurring payments need a provider that saves payment methods (R101)                                                                  |

No sentence of the documentation was copied.

## 7. This repository (branch `fleet/spec-218`, base `eb9efda`)

| File                                                       | sha256                                                             | What was taken                                                                                    |
| ---------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------- |
| `l10n_do_dgii_formats/const.py`                            | `d399e9da6753decfbbe77d0776384bc3bb710a8cd2fa439c8f2c02500d33ecaa` | `JOURNAL_METHODS` keys `cash`, `bank`, `card`, `barter`, `other`; defaults by journal type (R110) |
| `l10n_do_dgii_formats/models/account_journal.py`           | `763be760ebfe45bfc3e01b4bef512b183d6dd6c7bf8468588c4215aada0e13ff` | Field `l10n_do_dgii_payment_method` on journals (R110)                                            |
| `specs/l10n_do_dgii_formats.md` (R41–R43, Appendix B)      | `78ef3c81da52243e1dae1c988827a328712ce4c27045aef7224b8fe7dfd0d5f0` | 607 payment columns 17–23; 606 codes (R110)                                                       |
| `specs/l10n_do_ecf.md` (`FormaPago` rows)                  | `ea00e38294eaf4002453b3ff6dd2b574589b4bdcfd0970eb7d550fbc8a972c69` | `FormaPago` codes 1–8; not emitted in this version (R113)                                         |
| `contract_payment_token/models/contract_contract.py`       | `eb55cfddf36de78812e1f41f34059bef160709c53c45901000fc2634fc7b4fc5` | Token domain requires providers that allow saving (R101)                                          |
| `website_sale_contract/models/payment_provider.py`         | `e68fee4117d21eb585d536a5151ae9be7e6cdfd1983ec76ba090589a4a418918` | Tokenization required for auto-charge carts (R101)                                                |
| `website_sale_resource_booking/models/product_template.py` | `81d5421955eb598b3a3181b91c87c8d46eea63b6d434e807e6809c13df935b1a` | Booking hold of 1 hour by default (R102)                                                          |
| `l10n_do_ecf_website_sale/controllers/main.py`             | `9d396cb0d840fd54dd7bca4cc9aac43fa8a384ad29e59047e80152bc409b9686` | No transaction before the fiscal receipt step (R100)                                              |
| `website_sale_contract_demo_test/` (layout)                | in git at `eb9efda`                                                | Precedent for a test-only module (S4)                                                             |
| `standards/*.md`, `specs/_template.md`                     | in git at `eb9efda`                                                | Format, naming, licences, testing                                                                 |

## 8. Leads only (not used as facts)

- `https://cryptocodehub.com/exchanges/binance/restricted-countries/` (summary). It
  named the PDF in §3 and its date. The PDF itself is the source.
- Search-engine summaries about Binance's restricted countries, and about Binance Pay
  settlement from integration vendors (`docs.bitnbox.io`, `docs.inqud.com` and others).
  None of their claims is used. Every fact in the spec comes from §2–§4.
- Search-engine summaries of Dominican newspaper articles on the Banco Central's crypto
  communiqués. These led to the DGII letters in §4.

## 9. Our test vectors (spec Appendix B)

Made in this session with Python's `hmac`/`hashlib` and `cryptography` (the version in
the agent image):

- HMAC vectors: computed with the fictional fixture secret.
- RSA vectors: signed with a freshly generated 2048-bit key (PKCS#1 v1.5, SHA-256). Its
  private half stayed in memory only and was discarded.

After the spec was written, a separate check script parsed every vector **back out of
the spec file** and confirmed the following (7 vectors):

- each body's sha256;
- each HMAC value;
- each RSA verification;
- that the negative case fails.

The amounts in the vectors are fictional. 1,180.00 DOP at 61.50 DOP/USDT gives
19.18699187 USDT; 61.50 is the rate the public fiat list showed for DOP on the reading
date. 19.18699187 × 295/1180, rounded down, gives 4.79674796.
