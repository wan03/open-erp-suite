# Sources: payment_btcpay_coins

Spec: `specs/payment_btcpay_coins.md` (issue #216). Spec session
`1e5143b7-1f48-4029-ac22-890c425f0f8f`, 2026-12-31.

All sources were read on 2026-12-31 (UTC). Hashes are sha256 of the bytes read: for
local Community and repository files, the file as installed or as stored in git; for web
pages, API answers and PDFs, the bytes downloaded with `curl`. Some HTML pages are
rendered on the fly, so a later download may hash differently; PDFs and raw GitHub files
should not.

Nothing was copied verbatim except technical identifiers the spec must name (model,
field, method, route, API path, JSON key, enum value, permission and payment-method-id
names, commit SHAs) and the public example addresses used as test vectors (section 4.6).
Legal provisions are paraphrased, not quoted. Every Spanish user-visible text in the
spec is our own wording.

**Forbidden material: none encountered.** No Odoo Enterprise source, repository, package
or instance was searched for, opened or used, nor any proprietary module. No page needed
signing in; nothing was registered or submitted, and no live BTCPay server or other
provider service was called.

**Helper agents.** Four helper agents of this spec session did part of the reading under
the same rules: (1) Community 19.0 and this repository (local files), (2) BTCPay Server
core and its documentation, (3) BTCPay's coin plugins, (4) Dominican and international
legal sources. They reported paths, line numbers and hashes. The spec session itself
read the base module (section 3), the address formats (section 4.6), and re-checked the
facts that requirements depend on: the 19.0 compatibility signatures and the kwargs each
page passes (`_get_compatible_providers`, `_get_compatible_payment_methods`),
`getFinalStates`, `_set_pending`/`_set_done` allowed states, the payment ACLs,
`pos_order_id`, `source`, `is_donation`, `website_id`, `_has_to_be_paid`, the
`contract_payment_token` outcomes, reason codes and `_charge_failing_attempts`,
`paidAmount` in the invoices OpenAPI file, and every test vector (Monero, Tron, EIP-55
checksums and the webhook HMAC were recomputed with a scratch script outside the
repository).

**Licence note.** The base module `payment_btcpayserver` is GPL-3, which is not on
`standards/licences.md`. It was read only to describe what the base already does and
what our modules assume of its port (spec section 2.2), because issue #216 names it as
the base. No code of it is reproduced in the spec. Question Q1 asks for the licence row.

**One read-only POST.** The BCRD communiqué page (section 6) loads its text with a
script; helper agent 4 obtained the text with the same read-only request the public page
makes (an article-content request by id). No form was submitted.

## 1. Odoo Community 19.0 (allowed source §1.3), as installed in `/opt/odoo`

`odoo/release.py`: `version_info = (19, 0, 0, FINAL, 0, '')`.

| File                                                                  | sha256                                                             | What was taken                                                                                                                                                                                   |
| --------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `payment/models/payment_provider.py`                                  | `e3b0a2519880043bcfd6b501400b6ca3f0e50e083786a3eabd187d3270be1b33` | `_get_compatible_providers` signature and filters, `_is_tokenization_required`, `_compute_feature_support_fields`, `pending_msg`/`done_msg`/`cancel_msg`, `_get_status_message` (2.1, R11, R41). |
| `payment/models/payment_method.py`                                    | `cf58eddfcba9793202831de42f5daed0ecb220cb990fa2ad7543f27abcbd36e4` | `_get_compatible_payment_methods` (primary methods only), method fields `code`, `brand_ids`, images, support fields, supported currencies and countries (R1, R14).                               |
| `payment/models/payment_transaction.py`                               | `0df49d34e332a04b245adf869ea310290b38fcf91f00cf1fd7b9019f50441d53` | States; `_set_pending` from draft only; `_set_done` not from cancel; `_process`, `_validate_amount` without tolerance; `_cron_post_process` 4-day window (2.1, R31, R52).                        |
| `payment/static/src/interactions/post_processing.js`                  | `568aef8cb7f0daaf9568bad1fac539d67cf978232845be5283f208f345b3bf40` | `getFinalStates` without `pending`; polling with no end (2.1, R40).                                                                                                                              |
| `payment_custom/static/src/interactions/post_processing.js`           | `304dad40f023d4ade19111097cf50d7b0b01252c82fa74674513ae2db419ccdc` | The pattern of adding `pending` to final states per provider code (R40).                                                                                                                         |
| `payment/controllers/post_processing.py`                              | `167f9fc4ee6ac1842769c5993522360487f663acd6c230bd33da83516778b0db` | `/payment/status`, `/payment/status/poll` (R40).                                                                                                                                                 |
| `payment/controllers/portal.py`                                       | `a92c9633647375b69f134a4e2698ef455cf118f0acd8bda9738b457cd0f1a42e` | `/payment/pay`: amount and currency signed by the access token; kwargs passed on (R14).                                                                                                          |
| `payment/data/payment_cron.xml`                                       | `da094b360951422042553cee0a099400067d3356a817e14d562c0cf4b65526f6` | `payment.cron_post_process_payment_tx` every 10 minutes (R42).                                                                                                                                   |
| `payment/logging.py`                                                  | `3874fbad83da2c2582de5861d09b30c5c135d4e555d11dc47ecda5b2f20af4a3` | `get_payment_logger(name, sensitive_keys)` and its redaction (R67).                                                                                                                              |
| `payment/security/ir.model.access.csv`                                | `3d06d7bae97691c1ff3cd8518d1ea339ba05d8fda0f53f742cb2d515028d8856` | Providers readable and writable by `base.group_system` only (R69).                                                                                                                               |
| `payment/views/payment_form_templates.xml`                            | `81635612c3102823b2324f10b2257c65b9cb3d6ddb51ffea693b92e52a3e44b7` | How methods and logos are shown on the form (R10).                                                                                                                                               |
| `account_payment/models/payment_transaction.py`                       | `b093bb00cb9d37cf3383a4e76ed652b7754da13071bd58643dca2c71f48d1ce1` | `_post_process` and `_create_payment` on done (R33, R52, R58).                                                                                                                                   |
| `account_payment/models/account_move.py`                              | `4cce0016b3370a8bf2b05f9afc3eea28ef773d3056d9b6ffd58817b5f40580fb` | `_has_to_be_paid` blocks while a transaction is pending (2.1, R55).                                                                                                                              |
| `account_payment/models/account_payment.py`                           | `06869668ff309a7dac44a87348ccb12a8693ce64f18348f96de5dddb6d05da8c` | Refund availability, `has_pending_refund` (R80).                                                                                                                                                 |
| `account_payment/wizards/payment_refund_wizard.py`                    | `d105e6b068542cb167101f06a27a904cd36c921c3360aea8b7e664ab2a3908a4` | Refund support from provider and method (R1, R80).                                                                                                                                               |
| `account_payment/wizards/payment_link_wizard.py`                      | `1f8364778e2382917911f4a2d8c21a4d407dc12debbaa3c7d5aaf2d1b82591a6` | Invoice links go to the invoice portal; `_get_portal_payment_link()` (R122, 2.1).                                                                                                                |
| `account_payment/controllers/portal.py`                               | `2314973733c5db7d59669ddbed3d0b285d0f3fbebec93d142d63775c06a217d4` | Invoice page passes no document to `_get_compatible_payment_methods` (R14).                                                                                                                      |
| `account_payment/controllers/payment.py`                              | `08423169bd8b5aafd492c38266a7ec4d58da49b6702949049d4eda84a826bea1` | `/invoice/transaction/<id>` (R17).                                                                                                                                                               |
| `sale/models/payment_transaction.py`                                  | `b2f1790ed7f27273badb0f79aa947245bf412153c921f3447194e16d2fbe0955` | Pending → quotation sent; `_check_amount_and_confirm_order` and the prepayment rule (R34, R48, R104).                                                                                            |
| `sale/models/sale_order.py`                                           | `1dbf5ac9415afb29622a85ae569d120f15d8e3b10b852cba01617e99e3bdda35` | `_has_to_be_paid` ignores pending; `amount_paid`; prepayment amount (R102, R104).                                                                                                                |
| `sale/controllers/portal.py`                                          | `c98d07b749ea78ab447ba8d686d4d38b32abcc4253cd8ae4d905e3d2c251354d` | `sale_order_id` passed to both compatibility calls; `/my/orders/<id>/transaction` (R101, R102).                                                                                                  |
| `sale/wizard/payment_link_wizard.py`                                  | `784fc42643b9eace8ff9d51e8e8358d5fd573f53de18d596692fe9d86ba4a599` | Sale link amount not signed (2.1).                                                                                                                                                               |
| `website_sale/controllers/payment.py`                                 | `66fea1289940567297856ba537ccbd9c4e0a28d6fb6c4ff84b62b12866de79d1` | Shop transaction route and full-amount rule (2.1).                                                                                                                                               |
| `website_sale/models/website.py`                                      | `129e62d987dc28cb89506109d386437dabca639a2aedfef6110700f83da8cf82` | Cart reset when the last transaction is pending (2.1).                                                                                                                                           |
| `website_sale/models/sale_order.py`                                   | `9c900c88ee9b4ff69e4315a0e89d3e3e01b341a204eb86226cf1bd07179b7d0d` | `website_id` on sale orders (R16).                                                                                                                                                               |
| `website_payment/controllers/portal.py`                               | `f5aec158229799b4aee6cc8c962c8cd19b5f27b8f772de88b11ed1383f839983` | Donation routes (2.1, R14).                                                                                                                                                                      |
| `website_payment/models/payment_transaction.py`                       | `fa847d0856a38de074164587f8e8d576f363e20543198e965d4e72b8b47a06ad` | `is_donation`; donation email on done only (R16, R43).                                                                                                                                           |
| `pos_online_payment/controllers/payment_portal.py`                    | `292f66519aec6163032e72d6fc58681b0f1ecb51b6428ca18f4e7094c98fa57b` | Provider selection, session must be open, pending treated as error on the confirmation page (2.1, R110, R111).                                                                                   |
| `pos_online_payment/models/payment_transaction.py`                    | `30a461d9dd0af61ea932089ae6b43ce6a0fad31781980be30c4ff71709d48d4b` | `pos_order_id`; `_process_pos_online_payment` and the bus notification on done (R112, R115).                                                                                                     |
| `pos_online_payment/models/pos_payment_method.py`                     | `062187d5ac1adc6feb72b699d5eac1ce42bdf25b830fcdd4dd29463fe2747220` | `_get_online_payment_providers` (R119).                                                                                                                                                          |
| `pos_online_payment/static/src/app/utils/order_payment_validation.js` | `bd3402b2725cf6bb8bff5c7191be3861a1a5b5f9e8e60e58fa6570b8bdfd214d` | Till popup waits with no time limit; negative online lines refused (2.1, R93).                                                                                                                   |
| `pos_online_payment_self_order/models/payment_transaction.py`         | `de0718fffc7490da8e38a22545ef6edeb6ad1700c16064352aebb7cbbf102263` | `progress`/`fail`/`success` notifications (R113).                                                                                                                                                |
| `pos_self_order/models/pos_order.py`                                  | `28ddf0919550c2e3f974acef58706dba25994d400fcd70f9cd84a8609ba5914b` | `source` values `mobile`, `kiosk` (R16).                                                                                                                                                         |
| `event/models/event_event.py`                                         | `ee1dfc3c04599844909e8d40bffbb28d46562897baead8eb65d6d8d072edbbe9` | Seats count only confirmed registrations (2.1, section 17).                                                                                                                                      |
| `website_event_sale/controllers/payment.py`                           | `acf78c8463fecd0d93fb333b488bc909b1b9ef53efbcd98749bb1cc08ab67fae` | Seats checked at transaction creation only (2.1).                                                                                                                                                |

## 2. This repository at `eb9efda` (our own code and specs)

| File                                                       | sha256                                                             | What was taken                                                                                                           |
| ---------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| `contract_payment_token/models/contract_contract.py`       | `eb55cfddf36de78812e1f41f34059bef160709c53c45901000fc2634fc7b4fc5` | `_recurring_create_invoice`, `_charge_queue_scheduled`, `_charge_queue` (R121).                                          |
| `contract_payment_token/models/contract_charge_attempt.py` | `2996e04baa6307d263d5267d49cbc254dd083d4d461a4242ca85714d738616f8` | Origins, outcomes, reason codes, `_charge_prepare`, `_charge_failing_attempts`, pending reminder, stop rule (R122–R127). |
| `contract_payment_token/models/contract_template.py`       | `8df42d63954d63ac20c02070293f227afe40d3dc49841c0158fdfb4e2868273d` | `charge_automatically` (R120).                                                                                           |
| `contract_payment_token/models/res_company.py`             | `10528111c755f28cdf6db94b5bb0a4e7c09906dd521dce9a10269856b80571ed` | `contract_charge_stop_days` and other company settings (R126).                                                           |
| `contract_payment_token/models/payment_transaction.py`     | `3c9ef41d4d5aedc9f4be3f4b6a8a32a4b2350bb240e1760e3a746b1f77a076d3` | `_charge_follow_transaction` on later results (R124).                                                                    |
| `website_sale_contract/models/payment_provider.py`         | `e68fee4117d21eb585d536a5151ae9be7e6cdfd1983ec76ba090589a4a418918` | `_is_tokenization_required` (R132).                                                                                      |
| `website_sale_contract/models/payment_transaction.py`      | `b9bbe81a245ab777d9425b10492d78d84f7868e2a4bc5fd8249d10fdba34680e` | Contracts and first invoices created on confirmation; missing-token message (R133, R135).                                |
| `website_sale_resource_booking/models/resource_booking.py` | `c50d6496216a606a28c29dbae5826814f183a27b178fb414e5d43d46afad0ca1` | Hold expiration, cron releasing held bookings (R105–R109).                                                               |
| `website_sale_resource_booking/models/product_template.py` | `81d5421955eb598b3a3181b91c87c8d46eea63b6d434e807e6809c13df935b1a` | `resource_booking_timeout`, default 1 hour (R106).                                                                       |
| `website_sale_resource_booking/data/ir_cron_data.xml`      | `93c4636121045f71be74f684f1a2f269c878ca33e3ced9657bffd5e900d6a886` | Release cron every minute (2.1).                                                                                         |
| `l10n_do_ecf_website_sale/controllers/main.py`             | `9d396cb0d840fd54dd7bca4cc9aac43fa8a384ad29e59047e80152bc409b9686` | Shop overrides independent of the provider (2.1).                                                                        |
| `specs/contract_recurring_revenue.md`                      | `947bed6e7b0174e4d3d323e9222e832196b58a2291f7d54a69095d68d40a3851` | CRR R29, R33, R35 referred to in section 14.                                                                             |
| `specs/l10n_do_ecf.md`                                     | `ea00e38294eaf4002453b3ff6dd2b574589b4bdcfd0970eb7d550fbc8a972c69` | `TablaFormasPago`/`FormaPago` not emitted yet (Q10).                                                                     |
| `distribution/profiles/sales.toml`                         | `08900bd68870c7dc0c259e45e2d83d86a1647700da7d22a8b9b2d7694e8714b3` | The `sales` profile has `sale` without `website_sale` (why M9 exists).                                                   |

OCA source installed in the agent image (`/opt/odoo-venv`):
`sale_resource_booking/models/sale_order.py`
(`c947559e39d54bfe9a91c6eda712d9c012e89f7e55de9f2ef5b498de5a10d34d`) and
`sale_resource_booking/models/sale_order_line.py`
(`4b68bca33719dfa7602ed64db657c5047e8cee0e15b95dffc91d46f954de1804`): bookings are
confirmed when the order is confirmed; a released booking is skipped (R109).

## 3. The base module: github.com/btcpayserver/odoo, branch `20.0`, commit `6be63ea241e02ad69361fa4327f63aec9732a456`

GPL-3 (see the licence note). Downloaded from
`raw.githubusercontent.com/btcpayserver/odoo/20.0/…`. Branch list and repository data
from the GitHub API: branches 9.0, 16.0–20.0, testing; branch `19.0` manifest is version
`19.0.1.1` and still uses the legacy API (its README and AGENTS.md say so).

| File                                                    | sha256                                                             | What was taken                                                                                                   |
| ------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------- |
| `payment_btcpayserver/__manifest__.py`                  | `c1785ad4216a160c31a4199dad28b53459e1abae570f4623a4bba96e5fa491e7` | Version 20.0.2.0, GPL-3, depends `account`, `payment`.                                                           |
| `payment_btcpayserver/models/payment_provider.py`       | `d6c8e9604d7437216a2a6bcca6a4ea15e7a3cadcc7b0dfe8bb463a4f8d59aebf` | A1: fields, wizard, webhook registration, connection test, refund variant, `support_refund` partial.             |
| `payment_btcpayserver/models/payment_transaction.py`    | `aacc21a1eb8b76aeda1256ba6241e3903ba88e8234de2d4f3fcefbbbe2a22f91` | A5, A6: status mapping replaced by R31; refund by pull payment, duplicate guard, payout methods from the store.  |
| `payment_btcpayserver/models/libs/greenfield_client.py` | `38da0ac5deaaab3bf882817a9beebf3e948563203b4984637b9a9ade0fee3917` | A2: client methods, the nine webhook events, signature check, the six permissions.                               |
| `payment_btcpayserver/controllers/main.py`              | `9f728ca64e7b3007dad770ea93afc78ba4f9501faba4d0f51ba0c88e2e7c3fbe` | A3, A4: checkout (invoice reuse and replacement, lock), webhook (binding checks), payout webhooks, return route. |
| `payment_btcpayserver/data/payment_provider_data.xml`   | `a548c904159e441054ecdd294064ab9c644be705873d0d07abcf0b3e72758988` | A7: the single generic payment method `btcpayserver`.                                                            |
| `payment_btcpayserver/README.md`                        | `f1fde1267e12094b50d9c926885946d5add49a37d9530502e3c7c23370919483` | Setup flow (wizard, manual), refund variants as documented (guide 10.2 step 8).                                  |
| `AGENTS.md`                                             | `c29b0b6ebc20e46936abe1d46098b8ab737b2a6cde61e4fe2be7023d78098a76` | Branch scheme (16.0–19.0 legacy API; 20.0 Greenfield) and the base's security invariants (section 7 preamble).   |
| `payment_btcpayserver/LICENSE.txt`                      | `800feca4c833ea883e05404d6993e6b08a77e01fa685a6020e59ad164cb6d7b8` | GPL-3 (Q1).                                                                                                      |

## 4. BTCPay Server, its plugins, and address formats (allowed sources §1.4–§1.6)

Prefixes: `C` =
`raw.githubusercontent.com/btcpayserver/btcpayserver/564add395f65feb1c9639c1110579bcdd9d95989/`
(master on 2026-12-31; the OpenAPI files used are byte-identical at tag v2.5.1); `SW` =
`C` + `BTCPayServer/wwwroot/swagger/v1/`; `D` =
`raw.githubusercontent.com/btcpayserver/btcpayserver-doc/dea3e2ede24c57fffeb61b28ac00829e0446a598/`.
All MIT.

### 4.1 Releases

| Source                                                               | sha256                                                             | What was taken                                                                                                                                         |
| -------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `api.github.com/repos/btcpayserver/btcpayserver/releases/latest`     | `afc9daf84ddcb78895b269015b8f6ad4ef972cc670ffab45813412b94a8de8b8` | Latest release v2.5.1, 2026-12-17 (section 3.1).                                                                                                       |
| `api.github.com/repos/btcpayserver/btcpayserver/releases?per_page=8` | `cb177728dadafca5f93b12a7867cce7c3190817e0199be7257613923d7ca227f` | v2.5.0, v2.4.7 dates.                                                                                                                                  |
| `C` `Changelog.md`                                                   | `752d652e2df51aee10c73487109708cf4b9b552f5d2edaa9fbb83aab9df478cc` | 2.5.0: at least one confirmation on-chain, Payjoin and language fields removed, duplicate refunds blocked; 2.1.0: Monero moved to a plugin (3.1, R23). |

### 4.2 Greenfield API (OpenAPI files)

| Source                                              | sha256                                                             | What was taken                                                                                                                                                                         |
| --------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SW` `swagger.template.invoices.json`               | `6b2698cab71396351030c79812b92d53fad1b443e33c856784cd0e2c1a7a4c9d` | Statuses and additional statuses; create-invoice `checkout` options and defaults; `paidAmount`; invoice payment methods fields; refund request and variants (5.2, 5.3, R45, R80, R88). |
| `SW` `swagger.template.json`                        | `53b5909016c9dedbee76ea923a9a3a2dc2b67b3675fa8918da328ec29e90d2e9` | `PaymentMethodId` and `PayoutMethodId` values; `SpeedPolicy` enum; permissions (3.1, R23).                                                                                             |
| `SW` `swagger.template.stores.json`                 | `1001ca07a9a4feb8a588233b4b67ea881fad18ee5b07a29aa59d4c19e371b161` | Store fields `networkFeeMode`, `paymentTolerance`, `speedPolicy`, expirations (C11, R74).                                                                                              |
| `SW` `swagger.template.stores-payment-methods.json` | `a3543832513281b40f5a3094da084dbbc85b780eb7e18b35b1f1a2a232529c64` | `GET …/payment-methods?onlyEnabled`, permission (R4, C9).                                                                                                                              |
| `SW` `swagger.template.stores-rates.json`           | `03f41ea782834301668d19d4d17e7e8aea1466e6bcde4cff6ebe46f211810019` | `GET …/rates?currencyPair` answer with `rate` and `errors` (R5, C10).                                                                                                                  |
| `SW` `swagger.template.webhooks.json`               | `b8123819173e0b0c725f7130fbf0474a1dd13b994a0130c726f42d1943eea5fe` | Webhook model, `automaticRedelivery`, events, redeliver endpoint (section 7, C7).                                                                                                      |
| `SW` `swagger.template.pull-payments.json`          | `fb105db506e12a659fd38bd37b5c7c7e5d5b459de5fc3188efb859138b1a2e92` | Pull payment `viewLink`, payout states, mark-paid with proof (R80, R88).                                                                                                               |
| `SW` `swagger.template.serverinfo.json`             | `b6cfeed1b071d9fca59047051f512badb7114355f9e3878b6ad86762a0498d0a` | `version`, `fullySynched`, `syncStatus`, `supportedPaymentMethods` (C6, C9).                                                                                                           |
| `SW` `swagger.template.health.json`                 | `6394254efa410bf9048d2fd5360800ced96f9c567b49fc55ff5e6d32d3526172` | `GET /api/v1/health`, no authentication, `synchronized` (C2).                                                                                                                          |
| `SW` `swagger.template.api-keys.json`               | `8ed63c8856ff38f42db85c47a1d0c22372f93296f5cd9f5124da6223f37939e4` | `GET /api/v1/api-keys/current` (C3).                                                                                                                                                   |

### 4.3 BTCPay Server C# source (behaviour behind the API)

| Source                                                                             | sha256                                                             | What was taken                                                                                          |
| ---------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| `C` `BTCPayServer/HostedServices/InvoiceWatcher.cs`                                | `07826ace1a39a606e5191794221e510b1fd9ceb65107d9c04296208da6a72533` | How New, Processing, Settled, Expired, Invalid and PaidPartial/PaidOver/PaidLate arise (5.3).           |
| `C` `BTCPayServer/Services/Invoices/InvoiceEntity.cs`                              | `638b11549e930947ca3c6c29e7f9ce9424f02bd4f807c7f01a0389919b93990d` | Which invoices can be refunded (`CanRefund`) (R88).                                                     |
| `C` `BTCPayServer/Payments/Bitcoin/NBXplorerListener.cs`                           | `8bf4d14112799486b20d7351668a32753dbd1722ac65e8c95d863d67a9dfb31c` | Confirmations per speed policy 1/2/6 (3.1).                                                             |
| `C` `BTCPayServer.Client/Models/StoreBaseData.cs`                                  | `b32ac9077304ac1557ce17776489a469cba7299da8cb78fb812a9886e66dbda7` | `HighSpeed` normalised to `MediumSpeed`; `NetworkFeeMode` values (3.1, R74).                            |
| `C` `BTCPayServer/Payments/Bitcoin/BitcoinLikePaymentHandler.cs`                   | `e57b0d60dd2e4d5ec5b58fe65dc31962c3a2d6808a6b68612f97fb6ec4363e29` | When the network fee is added (R49, R74).                                                               |
| `C` `BTCPayServer/Payments/Lightning/LightningListener.cs`                         | `f97a30ac05a64bf8ecca56852807c4ee5297939fed8dff6f9379a8bb378f96d3` | Lightning payments recorded as settled at once (3.1).                                                   |
| `C` `BTCPayServer/Payments/Lightning/LightningLikePaymentHandler.cs`               | `8390626c366322f3078575a7395001fcd3229a124fd1505676051481e87f7254` | Lightning invoice expiry follows the BTCPay invoice (3.1).                                              |
| `C` `BTCPayServer/Payments/PaymentTypes.cs`                                        | `cd033bc821774ff49a66d1f5ea497d16a597f1f260183d4708ee0e681513670d` | `CHAIN`, `LN`, `LNURL` suffixes (3.1).                                                                  |
| `C` `BTCPayServer/Payments/PaymentMethodId.cs`                                     | `29be74be5807c0df29abb86f9bc69fcdfc7b5e0dde129de50eddb1903fe64836` | Method id parsing, legacy forms (3.1).                                                                  |
| `C` `BTCPayServer/Payouts/PayoutTypes.cs`                                          | `b71a67f3ad7b6c8ed2ef581926b660af100bad3efc28be3b668113de5c570cac` | Payout ids (3.1, R80).                                                                                  |
| `C` `BTCPayServer/Hosting/BTCPayServerServices.cs`                                 | `aedbfa390309cef0835fc942ca2074c11f80462a6e327a2d85280b96975479d1` | Payout handlers only for wallets that can send (3.1, R79).                                              |
| `C` `BTCPayServer/Plugins/Altcoins/Liquid/AltcoinsPlugin.LiquidAssets.cs`          | `87202a59b94917e180c0b85465740e9d67ef78e8d563d4275a32b564a1dffccd` | Liquid USDT: `USDT-CHAIN`, read-only wallet (3.1).                                                      |
| `C` `BTCPayServer/Plugins/Webhooks/WebhookSender.cs`                               | `3b7c6fc72d1535e34d75022d857c311a745d9a03b3efb959b1a34f3341dfc175` | Signature header, retry schedule and retried status codes, `originalDeliveryId` (section 7, R62).       |
| `C` `BTCPayServer/Plugins/Webhooks/HostedServices/CleanupWebhookDeliveriesTask.cs` | `e276698b827257b3e0ba54b007a1af042922e79e97a356b45040ee64cdf06be2` | Delivery bodies pruned after 60 days (R62).                                                             |
| `C` `BTCPayServer.Client/Models/WebhookEvent.cs`                                   | `58cc111ae2a8ce6eecff423844607354ddd4ef3f28d0c69b228722c9725e0f95` | Common webhook fields (15.1 helper).                                                                    |
| `C` `BTCPayServer.Client/Models/WebhookInvoiceEvent.cs`                            | `68934d642a0e49ccf62a468cae40541dcbce67ddce7bfb62fa8d6f7098ad3892` | Invoice event extra fields (15.1, test 40).                                                             |
| `C` `BTCPayServer/Controllers/GreenField/GreenfieldInvoiceController.cs`           | `ef6046f8554b9877a6ab7723c29649a4df9a93031ffaf5a80fd8d49973ada6b7` | Legacy store-scoped routes still accepted; refund variants' behaviour and permission (section 18, R88). |
| `C` `BTCPayServer/DefaultRules.cs`                                                 | `b81570624121ca40a83824c0b8147a85cdd1382939aa6ab3d3c85f36d25f1838` | No built-in rate source recommendation for DOP (R5, guide step 7).                                      |
| `C` `BTCPayServer.Rating/Currencies.json`                                          | `93abfe5019718a747caa71123410e7011d63b84608f5067acfc62f8296a36e58` | DOP known with 2 decimals (R5).                                                                         |

### 4.4 BTCPay documentation

| Source                                     | sha256                                                             | What was taken                                                               |
| ------------------------------------------ | ------------------------------------------------------------------ | ---------------------------------------------------------------------------- |
| `C` `docs/users/invoices.md`               | `454111211073af74b4400c3b85d866baa75202735e58b9eec55d77b7cfc1d979` | Status and exception meanings; Marked is not proof of payment (5.3, R37).    |
| `D` `docs/Refund.md`                       | `03a5b49f08656e7cfdedd90b9ee31743c886a0466d8baa428a4cf29b7fccea39` | Refund through a pull payment claimed by the customer (R73, R80).            |
| `D` `docs/PullPayments.md`                 | `9b33542891490f203a03ee19284eeca690d73b3dfed0b26e31524b1bf650f18c` | Claim, approval and sending are separate steps (R80).                        |
| `D` `docs/FAQ/Stores.md`                   | `fd88f12b341cb7729438f98fef39966816bed9df63b1efcf74e5b981a0d4ae1c` | What the network fee covers; timer as volatility protection (R21, R74).      |
| `D` `docs/Wallet.md`                       | `7350774011ac19000424ab76483a4fcb950abbcb78b86a77bba76a5878cea55e` | Watch-only versus hot wallet (guide step 3).                                 |
| `D` `docs/LightningNetwork.md`             | `55c71dda75eb8a08131b2f739e661928f663f140e2555950b0c6a2b2f7f0bae0` | Lightning setups (guide step 4).                                             |
| `D` `docs/Deployment/Hardware.md`          | `bedbf446f43b472f5ca4a676ab1daf220994f7d10e1ae51d3d0e41351ee99dc2` | 2 GB memory, 80 GB storage with pruning (guide step 2).                      |
| `D` `docs/Deployment/ThirdPartyHosting.md` | `42a7afec8fdbe82092c6001848de36252a52ec8bdfcfccf3de92b43f1b7367d7` | A third-party host sees its users' data (guide step 1).                      |
| `D` `docs/FAQ/Altcoin.md`                  | `87b7bf3652fdf183d2d862ca9ce05821a12c1adae84c979de8cb083ea38e4c1b` | Links to the USDt and Monero plugins; Liquid comes with Liquid Tether (3.1). |
| `D` `docs/Plugins.md`                      | `9fec21c3c348b3960a1ad510ca5ad7c5b92ad6fe87bc785fe1a168c11baad98f` | Plugins are installed by the server administrator (guide steps 5, 6).        |

### 4.5 Plugins

Tether USDt:
`raw.githubusercontent.com/btcpayserver-tether/BTCPayServer.Plugins.USDt/dfd2dba557b51262fa6cccb3869767700e54140b/`
(`U`). Monero:
`raw.githubusercontent.com/btcpay-monero/btcpayserver-monero-plugin/d50c3ea2964116fb1fb15872f00ac79373fc9261/`
(`M`). Docker:
`raw.githubusercontent.com/btcpayserver/btcpayserver-docker/38c56b38caa10495d20eb6a8dfe1a2254dc20603/`.

| Source                                                                                                     | sha256                                                             | What was taken                                                                                                         |
| ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------- |
| `U` `LICENSE`                                                                                              | `2eb0886927293d4d531c3f718c4f619a4e39c0255e3e1741a08111825eff5ad0` | MIT.                                                                                                                   |
| `U` `README.md`                                                                                            | `89753d079085fa9182767ff362746ad654d313f18b623161f58b9b921ebba18f` | Networks Tron, Ethereum, Polygon; address list; public RPC for testing only (3.1, R99, guide 5).                       |
| `U` `…/Configuration/Constants.cs`                                                                         | `362e33a10781e892b7d79a300f61bd81d0df38fd245bc1a7b717d2d31a8dc143` | Chain names `TRON`, `ETHEREUM`, `POLYGON`, `BSC` (3.1).                                                                |
| `U` `…/Configuration/USDtPluginConfigurationItem.cs`                                                       | `37fd5b7922f4312169a0d8ea769b1a5ce376e9b8cab36f5643750006cdf57222` | Method id `{currency}-{chain}` upper-cased (3.1).                                                                      |
| `U` `…/Services/Payments/TronUSDtLikePaymentMethodHandler.cs`                                              | `83fe13e2720cb25b11b3b2566666b6e97c00a7d236fcf123348fbff6fc0e5bad` | One address reserved per open invoice; error when none is free (3.1, R99).                                             |
| `U` `…/Services/Payments/USDtPaymentData.cs`                                                               | `9d5f89e7995f3f4d1abb7eb681e6ba031bdb7bacd3e04793b3098b2942f319d7` | Confirmations per speed policy 2/6/12/20 (3.1, R23).                                                                   |
| `U` git tree at `dfd2dba` (GitHub API)                                                                     | `339ad3bee554d675aacb15df64fcb4ff8b18dcb80bf51d5ac434f2de07d9a229` | No payout handler in the plugin (3.1, R79).                                                                            |
| `plugin-builder.btcpayserver.org/public/plugins/tether-usdt`                                               | `ef38d51c39301d2ac165cdbcf62da148c6ec2cf5e3adcbc2c50001937bb9f3a3` | Version 0.7.11, minimum BTCPay 2.4.7 (3.1).                                                                            |
| `plugin-builder.btcpayserver.org/public/plugins/`                                                          | `c119b92d2db3fe92408c04ec5b13992f21986f89c35cc1650f1fbf6948da34ad` | No USDT-over-Lightning plugin listed (section 17).                                                                     |
| `M` `LICENSE.md`                                                                                           | `ab49e2d209b2fd6be8e40b2beebcad09028097dc4996bdf75aa50b599fb480ad` | MIT.                                                                                                                   |
| `M` `README.md`                                                                                            | `0cc8f58d83d36b038ca74828bf7c5e2b49a98c5e50b5a9c3b5dfc505181f7cc7` | One wallet shared by all stores of a server; environment variables (3.1, R99, guide 6).                                |
| `M` `Plugins/Monero/MoneroPlugin.cs`                                                                       | `5d52ac5db20cc37f3cb91b460330b336ea62c977f0809a2ec94b4f0e54b5f45f` | `XMR-CHAIN`, divisibility 12, no payout handler (3.1, R85).                                                            |
| `M` `Plugins/Monero/Controllers/MoneroLikeStoreController.cs`                                              | `5cadbc505a9867028667734f85f1e2b9334d14b422ef855552d60c5530c77ae1` | View-only wallet setup; settlement threshold choices (3.1, guide 6).                                                   |
| `M` `Plugins/Monero/Services/MoneroRpcListener.cs`                                                         | `25a53bde85d2fb72ab562a2f8676192d28bd3c532be45f89372aa7c338bfe06b` | Confirmations required per threshold and speed policy (3.1).                                                           |
| `M` `Plugins/Monero/Data/MoneroStoreWallet.cs`                                                             | `98f912d7713063b632e5132bc2b86c73a199ba64ea46b0f2294192a1f75b5036` | One default wallet per installation (3.1).                                                                             |
| `M` `Plugins/Monero/BTCPayServer.Plugins.Monero.json`                                                      | `37e0efca4b5368ffa8627846135c68e39921334e833cfd79ad4d26ab7b0f220a` | Needs BTCPay ≥ 2.3.7 (3.1).                                                                                            |
| `api.github.com/repos/btcpay-monero/btcpayserver-monero-plugin/releases?per_page=3`                        | `781ed4e2f554db037766472d85ab8f3749d587c08ba6e5d2fef9a567e525fc40` | Release 1.5.0, 2026-11-20 (3.1).                                                                                       |
| btcpayserver-docker `docker-compose-generator/docker-fragments/monero.yml`                                 | `dcc39d7c092d3fd65a5fd0bc7eef26df5e4267ba945caf2f1c1a6b827bf0edd8` | Pruned `monerod` and `monero-wallet-rpc` services (guide 6).                                                           |
| sethforprivacy.com/guides/accepting-monero-via-btcpay-server/ (third-party guide linked from BTCPay's FAQ) | `2ad059750c6b114a395d9a12dc773d478d9a060c11999587534098f46202f184` | Pruned Monero node about 105 GB (measured July 2026); 4 GB+ memory, 250 GB+ SSD; `BTCPAYGEN_CRYPTO2=xmr` (guide 2, 6). |

### 4.6 Address formats and Keccak (standards, general knowledge §1.6)

| Source                                                          | sha256                                                             | What was taken                                                                                                       |
| --------------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| `docs.getmonero.org/public-address/standard-address/`           | `f14d2115f68076fdd8d3ad706da22bec24d7d09438d277fcc125a7133c2b2f77` | 69 bytes, network bytes 18/24/53, Keccak checksum, Monero Base58, 95 characters; the example address of tests 55–56. |
| `docs.getmonero.org/public-address/subaddress/`                 | `2a0581702330fea9e6f1a0c7e7cbc124041ccf64fb030c9d20ba430b0150e213` | Network bytes 42/36/63 (R81).                                                                                        |
| `docs.getmonero.org/public-address/integrated-address/`         | `9e225101f6256e07c836f812cb3fd9181a29f3c0bc6fb391d8b67f19692c49e5` | 77 bytes, network bytes 19/54, 106 characters; the example address of test 56.                                       |
| `developers.tron.network/docs/account`                          | `d96c9e5273a41906704e2def44c4c031b3caeb595a005a0d8c0904545f9cf7ca` | 21 bytes with prefix `0x41`, Base58Check, 34 characters starting with `T`; the example address of test 56.           |
| `raw.githubusercontent.com/ethereum/ERCs/master/ERCS/erc-55.md` | `54a9b25ffcd12966c60d6abd6584734d2793734f266fbe41118e6ee52b05dc9e` | EIP-55 mixed-case checksum; the example address of test 56.                                                          |
| `keccak.team/keccak_specs_summary.html`                         | `902d1d352e5d7184dcd2752f1779c886624b61f5099db61e04da115a83b1b966` | Keccak-f[1600] and its padding, for a pure-Python Keccak-256 (section 1).                                            |

## 5. Name checks (naming standard)

| Request                                                                                   | sha256 / result                                                    | What was taken                                        |
| ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------- |
| `GET api.github.com/repos/OCA/contract/contents?ref=19.0`                                 | `f511922dfe642884b2b4cbfa803255c972bd2aba9b24a0f94fd5d965161a6609` | No `contract_payment_link` (also checked 16.0, 17.0). |
| `GET api.github.com/repos/OCA/contract/contents?ref=18.0`                                 | `ecbc90b12cf4eb1684de8fd41b728a7618421f6453b0b60c1f73b50a0113520f` | Same.                                                 |
| `pypi.org/simple/odoo-addon-<name>/` for the nine module names and `payment-btcpayserver` | HTTP 404 each, not hashed                                          | No released package with these names.                 |
| `api.github.com/search/repositories?q=btcpay+odoo`                                        | not hashed                                                         | Only `btcpayserver/odoo` found.                       |

## 6. Law and official statements (allowed source §1.4)

| Source                                                                                                    | Publisher, date                       | sha256                                                             | What was taken                                                                                                           |
| --------------------------------------------------------------------------------------------------------- | ------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| bancentral.gov.do/a/d/5196-comunicado-sobre-criptomonedas-y-monedas-y-activos-virtuales                   | BCRD, 30-09-2021 (repeats 27-06-2017) | `9a99e337bda7b32d7adc095c72ba47f5a5ac55d21e76b9ad904d7b441db2bafd` | Not legal tender, no backing, no one obliged to accept, accepted at own risk (R72).                                      |
| bancentral.gov.do/Home/GetContentForRender (article 5196; see the note at the top)                        | BCRD                                  | `61c3ef9a158f2f5b590963084d699c1b6dc0aa5da083f3928a5e378d821c26a7` | The text of the same communiqué.                                                                                         |
| sb.gob.do/media/jjzluzox/20250828-segunda-res-jm-reglamento-sipard.pdf                                    | Junta Monetaria, 28-08-2025           | `ea577f686eae67375ac84d5279286fde5d323b583d90543cf4a7f10cd414cc94` | Payment-system providers may not offer virtual-asset services; merchants not addressed (context of R72; no requirement). |
| sb.gob.do/media/oepagpnr/ley-no-155-17-contra-el-lavado-de-activos-y-el-financiamiento-del-terrorismo.pdf | Ley 155-17, 01-06-2017                | `18c183c1f214ed33770c509689e5111f188a7c573e2973990190788184498a74` | Arts. 32, 33 (obligated persons), 45 (new technologies) (R71).                                                           |
| biblioteca.gafilat.org/wp-content/uploads/2024/04/Guia-para-la-regulacion-ALACFT-AV-PSAV.pdf              | GAFILAT, 2023                         | `ced7e32e1cfbcdbdb7de609c9b79de9963fa6fb445d22a5b27f14916de3e8be4` | Virtual-asset provider definition and USD/EUR 1,000 threshold (R71).                                                     |
| micm.gob.do/…/Ley 358-05 Proteccion al Consumidor o Usuario.pdf                                           | Ley 358-05, 2005                      | `3e3710fe1526c6651f1dd4389a3c0cadda1446cc9fa50081009b3a82051bfc1c` | Arts. 46, 62, 87 (R73, R74, R75).                                                                                        |
| faolex.fao.org/docs/pdf/dom89990.pdf                                                                      | FAOLEX copy of Ley 358-05             | `9d093a4ca5ffacd2f3066e433ad886b6d5d35eff1d06f021b45292b9fdd2e80a` | Same text, cross-check.                                                                                                  |
| dgii.gov.do/legislacion/consultas/…/Consulta 06- Tratamiento fiscal Criptomoneda.pdf                      | DGII, 2021                            | `7ab6ee8907fd21e806dbed31e5ac7c51f62ba51adc70da1ad8c69b5dbc49db33` | Crypto income taxable on conversion; consultations bind only the asker (R75).                                            |
| dgii.gov.do/legislacion/consultas/…/Consulta 10-Tratamiento fiscal criptomoneda.pdf                       | DGII, 2021                            | `bc6c26f827feb9d4d2abe820958c077114cbe7d592e5744b64bd1db06151e4ce` | Same (R75).                                                                                                              |
| dgii.gov.do/legislacion/consultas/…/Consulta 6-Tratamiento fiscal para las Criptomonedas.pdf              | DGII, 23-12-2021                      | `e958217beee774e46316c2d37b801ba42c7960e985203d52115ffb3ecff58827` | ITBIS on crypto not assessed until recognised (R75).                                                                     |
| dgii.gov.do/legislacion/consultas/Consultas Tecnicas 2022/Marzo/Consulta 24-Criptomonedas.pdf             | DGII, 16-03-2022                      | `55a0ae82f2f6ad4918a53ad084b99ec15a69cde762c8f65d5e5cc27f88186cf8` | Same (R75).                                                                                                              |
| dgii.gov.do/legislacion/consultas/Consultas Tecnicas 2022/Mayo/Consulta 40-…criptomonedas.pdf             | DGII, 25-05-2022                      | `445d0036732d3d8a3bb77a9710aa5f9fbf01b07026224b62234f6a52eae82ad4` | Same (R75).                                                                                                              |
| dgii.gov.do/legislacion/consultas/Consultas Tecnicas 2023/Octubre/Consulta 20-Criptomonedas.pdf           | DGII, 10-10-2023                      | `4d102ffb6962f09a95ba82a10ca3b6f800dedc7995b4164267b2b695581a273b` | Same (R75).                                                                                                              |
| dgii.gov.do/legislacion/consultas/Consultas Tecnicas 2024/Septiembre/Consulta 31-Criptomonedas.pdf        | DGII, 16-09-2024                      | `80f7c15754d963719d9043eb1d861523efeaa6502da3c6910fe8a35164fdbf1b` | Same (R75).                                                                                                              |
| dgii.gov.do/transparencia/baseLegal/Documents/Leyes/30-26.pdf                                             | Ley 30-26, 2026                       | `755b032ca4eb97a82053e41938ab7a4078747fdd81d78cb7287786f19720ed39` | Art. 19: crypto assets in the definition of capital assets (R75).                                                        |
| presidencia.gob.do/noticias/presidente-abinader-promulga-ley-30-26-…                                      | Presidencia, 18-06-2026               | `da8c702eac11c3cecc932957c08eb0c2da8725bbca5bdfe6a229d27863ec933d` | Promulgation date of Ley 30-26.                                                                                          |
| dgii.gov.do/…/Consulta 23-Reporte pagos en dólares.pdf                                                    | DGII, 13-02-2023                      | `0104ff82da9e8921d4d5411593986ded9d34ee0a87f2e516c0cb452bb2364abc` | Foreign-currency operations at the rate of the day (context of R75; accounting spec).                                    |
| dgii.gov.do/…/Consulta 8-Tasa de cambio y facturación electrónica..pdf                                    | DGII, 09-10-2025                      | `270c519ff018ec138db206b23b83f8cbf9735504d9db5c6bf5f4a012eb09c074` | Rates published by DGII from BCRD for e-invoicing (context of R75).                                                      |
| dgii.gov.do/…/Formato Comprobante Fiscal Electrónico (e-CF) V1.0.pdf                                      | DGII, e-CF format v1.0                | `c811c91a9e6a61a65d0637920cea51ef474160d7cd7bc7087fbf895597e17d5a` | `OtraMoneda` block for foreign-currency documents; no crypto currency code found (R75, Q10).                             |

## 7. Read but not relied on, secondary, or blocked

- FATF 2021 Updated Guidance on virtual assets: fatf-gafi.org answered HTTP 403 to
  automated fetches; not read. A secondary summary (davispolk.com client update of
  28-10-2021, `108982cc64645efe77fc7b507154f14a917fb771f40f4a990df8b6b41f992a2e`) quotes
  the guidance excluding merchants paid in coins for their goods; not used as a source
  (Q11).
- SIMV Circular 04/23 (warning on virtual assets): simv.gob.do answered 403; only a
  header page on vLex was seen
  (`deff1870aed29ddb5191459f5b0ab9e5dda2f6de84564699d033a41cc2325a48`). Not used.
- Crypto bill 05400-2024-2028-CD (deposited 16-03-2026), newspaper copy
  (`ebde65f8c646cd5ca2aab1fde3bb4f261263ce86d18024e7de9dede9d2434665`): not law; not
  used.
- Plugins that accept USDT but settle in BTC (OpenReceive, MakePay, plugin-builder
  pages): read to confirm they do not give the merchant USDT; not used.
- Web searches were used only to locate pages; no search result is a source.
