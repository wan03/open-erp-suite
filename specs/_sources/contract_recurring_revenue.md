# Sources: contract_recurring_revenue

Spec: `specs/contract_recurring_revenue.md` (issue #85, survey rank P7). Modules:
`contract_revenue_report`, `contract_payment_token`, `website_sale_contract`. Spec
session `00c92b9c-4e5a-4bd0-9b24-72fbc796e218`, 2026-11-30.

Everything below was read on 2026-11-30 (UTC). Hashes are sha256 of the bytes read:

- for repository files, the file as stored in git at the commit given
  (`git show <ref>:<path> | sha256sum`);
- for Community files, the file as installed;
- for web pages and API calls, the raw response body.

Git commits are given by full SHA, which identifies their content.

Nothing was copied verbatim except technical identifiers the spec must name: model,
field, method, route, setting and XML id names, and commit SHAs. The behaviour taken
from Odoo's public documentation is restated in our own words. No UI string, help text
or email wording was taken from it.

**Forbidden material: none encountered.** No Odoo Enterprise source, repository, package
or instance was searched for, opened or used, and no proprietary module either. The only
Odoo-made material read was the public documentation repository `odoo/documentation`
(section 4) and Community 19.0 source.

**Measurement.** None. This session had no database server (`psql` was installed but no
Postgres host was reachable), so §0.2 point 4 of the spec (double billing) comes from
reading code only, and acceptance test 32 is what will confirm it.

## 1. OCA/contract (allowed source §1.3, AGPL-3)

Cloned with `git clone https://github.com/OCA/contract.git`, plus
`git fetch origin 10.0 11.0 12.0 13.0 14.0 15.0 16.0 17.0 18.0`, read-only.

| Ref           | Commit                                     | What was taken                                                                                                                                                      |
| ------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `origin/19.0` | `fa29fddf73767a2b18c9fa3393ec9ffbaf7b9100` | The contract family the spec builds on (§0.1). Module list of 19.0.                                                                                                 |
| `origin/16.0` | `8b6a5c6d72fd7b3baf49f7a8bf483b77a13bf88f` | `contract_payment_auto`, prior art for automatic charging (§0.2, §0.3, Q2).                                                                                         |
| other series  | (branch heads of 2026-11-30)               | Module lists only (`git ls-tree`), to check names: `contract_payment_auto` on 10.0 and 16.0; no `website_sale_contract` and no revenue report on any series (§0.4). |

`git merge-base --is-ancestor 920fba3b <commit that set version 19.0.1.7.1>` succeeded.
So the `monthly_recurring` commit (`920fba3b1dc37be80fa2224930336edf591bd2de`, the 19.0
forward-port of PR #1435) is part of the pinned 19.0.1.7.1 release (R2).

Files read in full on 19.0 (`fa29fdd`):

| File                                                        | sha256                                                             | What was taken                                                                                                                                                                                                                                                               |
| ----------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `contract/__manifest__.py`                                  | `50be1ece2780e075188c3ef820767f3678cc9683c72b4c7938efb6506c43fadc` | Version 19.0.1.7.1, AGPL-3, dependencies `base`, `account`, `product`, `portal`; Production/Stable (§0.5).                                                                                                                                                                   |
| `contract/models/contract.py`                               | `028cfad86151142feb93d076aff91e14e692c3fa863626de66db0b3afc8b86dd` | Draft invoices from `_recurring_create_invoice`; cron with per-company batch and per-contract fallback in savepoints; `invoice_generation_error`; manual button; template onchange copying fields; `_get_related_invoices` through `contract_line_id` (§0.1, R19, R24, R26). |
| `contract/models/contract_line.py`                          | `df17408233a78810d4a9f72da13f1aedacde32a4b829e173fc6140f2251a428f` | `monthly_recurring` (stored monetary) and `_MONTHS_PER_RULE`; `_can_be_invoiced`; period computation (R2, R3).                                                                                                                                                               |
| `contract/models/contract_recurring_mixin.py`               | `2af795fe939c5ae106599b64f92c04a8d0953c615fa692fe15c96d6a04ee2d6f` | `date_start`/`date_end`, rules, intervals, pre-/post-paid, `last_date_invoiced`, next-period and next-invoice computations (R3, R45, test 31).                                                                                                                               |
| `contract/models/contract_template.py`                      | `299b1c60934ba95e9d34ca315863dfcf4020eba43da152f9cad3966213c66de5` | `contract_type`, `line_recurrence`, journal; that `contract.contract` inherits `contract.template` (R19).                                                                                                                                                                    |
| `contract/models/contract_template_line.py`                 | `37aa79d636f84916a77eb3ee4a239d10a4a594936422a0a196f8e17be1b2f25c` | `is_canceled`, `display_type`, price, discount and subtotal computation (R1, R2).                                                                                                                                                                                            |
| `contract/views/contract_line.xml`                          | `2f60679f7ef4ad8739a1f1aba455497f4eb2ddc9370176dc4049d8b73271faee` | The existing contract-line pivot summing `monthly_recurring` (§0.1, Out of scope).                                                                                                                                                                                           |
| `contract/controllers/main.py`                              | `8b296234762b04d9b92f5acd767c776303cb9d1f0becbbc1251072d2f2afd7c4` | Portal routes `/my/contracts` and `/my/contracts/<id>` (R37, R48).                                                                                                                                                                                                           |
| `contract/security/ir.model.access.csv`                     | `89c7a568e185df95a052bc41da5d7c2157dc50d94fb899f3cb82c6ebbebfcedd` | Managers `account.group_account_manager`, users `account.group_account_invoice`, portal read (R49).                                                                                                                                                                          |
| `contract/data/contract_cron.xml`                           | `c984dd9f87e6214e73b1f144831f87ff9e4cf67c1cd167c9dd0eae7f140a3edf` | The invoicing scheduled action (R24, R25).                                                                                                                                                                                                                                   |
| `contract_line_successor/models/contract_line.py`           | `d5b80472019dee6320744d6c2cb1eacc32cd4bc5a88136d976487900eb9d4383` | States, stop, plan successor, suspension, cancel, renew (extend or new line), renewal domain by notice date (§0.1, test 31).                                                                                                                                                 |
| `contract_line_successor/models/contract_template_line.py`  | `52cd321424d24e3aaa9bb389807832d41b7723a3e9e9ab292738938ff7010e83` | Auto-renew and notice fields and defaults (test 31).                                                                                                                                                                                                                         |
| `contract_line_successor/models/res_company.py`             | `bed41326072c4be003d57ee7489ef14852251c77979314dc2a03d4a7df277a2f` | `create_new_line_at_contract_line_renew` (§0.1).                                                                                                                                                                                                                             |
| `contract_line_successor/data/contract_renew_cron.xml`      | `c294109ffe1fc48434a443dc9f14f86da0a95cf52096b01fd1a231d09b63d63b` | Daily renewal job (test 31).                                                                                                                                                                                                                                                 |
| `contract_termination/models/contract_contract.py`          | `4f6baa71ceed3ad461002dd17bd6b4068ac9ba0ed4052b4533940eedf4a0155b` | `_terminate_contract`: reason, comment, date, keep-invoiced-period option, group check (R35).                                                                                                                                                                                |
| `contract_termination/models/contract_line.py`              | `03faa650dd9846151beaf37b1f56c6a086e90974fad51d0f9a9c6f64c8039073` | Terminated contracts allow no line actions and are not renewed (R35).                                                                                                                                                                                                        |
| `contract_termination/security/groups.xml`                  | `deec346dc7211f64c6443dbcac3fa587611b41a6386c04c6fee07e82d7d2654e` | Group `can_terminate_contract` (R35).                                                                                                                                                                                                                                        |
| `product_contract/__manifest__.py`                          | `f92c4f1d84d5d516b3ba5ecee33316c0cccad407d0c9302dda5560c9556e635e` | Dependencies `product`, `contract_termination`, `sale` (§0.5).                                                                                                                                                                                                               |
| `product_contract/models/product_template.py`               | `5515b54acac959711e57976a96e6ec0ae1205922dd94aed8d5a7b13c5bb5ee6f` | Product contract settings: template, term, invoicing rule, pre/post-paid, auto-renew, start-date methods (R39, R40).                                                                                                                                                         |
| `product_contract/models/sale_order.py`                     | `e9eb241040d731d2537cebe94f93bb578963c44543d2f7371e0f220529989c98` | Contract creation per template at confirmation, company option (R43).                                                                                                                                                                                                        |
| `product_contract/models/sale_order_line.py`                | `a3251ebab9014af01af2fc0dfe2f83a2a5702d304ff995187b8317478de67c78` | Contract line values from the order line; `qty_to_invoice` 0 and invoice status "no" for contract lines (§0.1, §0.2 point 4, R46).                                                                                                                                           |
| `product_contract/models/sale_order_line_contract_mixin.py` | `7098e66ed9df1d532e39aa9188796dfa443b2781ae195bc808caeba752fb4b14` | Start date "today" when the line is computed with manual method; end date = start + term − 1 day (R43, test 37).                                                                                                                                                             |
| `product_contract/models/contract_line.py`                  | `87ea4a02103798d672ba0bdad82cbcf72efd4fc28659b8bf56ced41f874447ea` | Invoice lines link to the order line (`sale_line_ids`) (§0.1).                                                                                                                                                                                                               |
| `product_contract/models/res_company.py`                    | `019c0fa648d8c3c9c4b7b206714fbed3648aeff3fe0bc077dbca18e561bec410` | `create_contract_at_sale_order_confirmation`, default on (R43, test 36).                                                                                                                                                                                                     |
| `contract_sale/readme/DESCRIPTION.md`                       | `c637f22ccc9e5cbdd78b6dd74137e0360da6616d5396ea5af74114b8f1341955` | It only gives sales users access to contracts (§0.1).                                                                                                                                                                                                                        |

Files read on 16.0 (`8b6a5c6`), `contract_payment_auto`:

| File                          | sha256                                                             | What was taken                                                                                                      |
| ----------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------- |
| `__manifest__.py`             | `06ea3017fc0296135bf6e7dc8f45a5eccb429ed51090ec754fbb58a1bd9e5b11` | Name, AGPL-3, dependencies (§0.2, Q2).                                                                              |
| `README.rst`                  | `9eec55cf35a3bd295fb9bc6577eb8b3b05f5fc137717abbb992fdeb54603423e` | Feature summary: auto-pay flag, retries, retry hours, message templates, token on contract or partner (§0.2, §0.3). |
| `models/abstract_contract.py` | `ff5878650e585f3f191d6bb0484bb3e5c4c0486ad4375b9734aca8752c30b784` | Defaults 3 retries, 24 hours (§0.2).                                                                                |
| `models/contract.py`          | `8ef9ca37eeeeab9462e95f5ddd45dedf48f08a8b5a8b542b715b6580be32d575` | Post-then-charge order; on the last failure it disables auto-pay and clears the token (§0.3, Q2).                   |

## 2. Odoo Community 19.0 (allowed source §1.3, LGPL-3)

Read from the OCA CI image at `/opt/odoo` (`odoo/release.py`:
`version_info = (19, 0, 0, FINAL, 0, '')`; no git metadata, so files are identified by
hash).

| File (under `/opt/odoo/addons/`)                | sha256                                                             | What was taken                                                                                                                                                                                                         |
| ----------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `payment/models/payment_token.py`               | `af4d06fce3f69e2777c35021a338bae780a97d86854fe7c08bbe3d73b4c5785a` | Token fields (partner, provider, company, active), never on the public partner, `get_linked_records_info` hook, archiving (R20–R22).                                                                                   |
| `payment/models/payment_transaction.py`         | `0df49d34e332a04b245adf869ea310290b38fcf91f00cf1fd7b9019f50441d53` | States, `offline` operation, `_charge_with_token` (catches only `ValidationError`), `_send_payment_request`, state transitions and allowed source states, `_cron_post_process` commits per transaction (R25–R28, R26). |
| `payment/models/payment_provider.py`            | `e3b0a2519880043bcfd6b501400b6ca3f0e50e083786a3eabd187d3270be1b33` | `allow_tokenization`, `capture_manually`, `available_currency_ids`, compatible-provider filter, `_is_tokenization_required` hook (R20, R25, R42).                                                                      |
| `payment/controllers/portal.py`                 | `a92c9633647375b69f134a4e2698ef455cf118f0acd8bda9738b457cd0f1a42e` | Save-details input hidden when tokenization is required; token ownership check by commercial partner; `/my/payment_method` (R20, R37, R42).                                                                            |
| `payment/data/payment_cron.xml`                 | `da094b360951422042553cee0a099400067d3356a817e14d562c0cf4b65526f6` | Post-processing job every 10 minutes (R28).                                                                                                                                                                            |
| `payment_demo/models/payment_transaction.py`    | `21e861c37d95d99ca06a751a8b4a0d228719260dd7397517b0e8e264acccbc21` | Token charges end in the token's simulated state; `action_demo_set_done/error/canceled` (tests 10–21).                                                                                                                 |
| `payment_demo/models/payment_token.py`          | `8d723c39c6ec0138b951d47982d6aa55f948ebcfa7aca8c3400f0c6f42a92741` | `demo_simulated_state` values (tests).                                                                                                                                                                                 |
| `payment_demo/models/payment_provider.py`       | `99414c5aecf69697b509f3d4364f9ea5efa95447e573961ecb7ae06b1af2cfb1` | Demo supports tokenization and manual capture (tests 16).                                                                                                                                                              |
| `account_payment/models/payment_transaction.py` | `f52eeec315fb9790337a1b8e6605482410553e00505a521084d7526b41b0d341` | `invoice_ids`; post-processing posts draft linked invoices, creates the payment and reconciles with all linked invoices (R28, R45, test 32).                                                                           |
| `sale/models/payment_transaction.py`            | `b2f1790ed7f27273badb0f79aa947245bf412153c921f3447194e16d2fbe0955` | Order confirmation from a transaction; automatic invoice: `_invoice_sale_orders` calls `_force_lines_to_invoice_policy_order` and replaces `invoice_ids` (§0.2 point 4, R43, R46).                                     |
| `sale/models/sale_order.py`                     | `4d1c9e44783418de24eec30990854cb72fc324111e1e67e97378b48b5c7b81c0` | `_force_lines_to_invoice_policy_order` writes `qty_to_invoice` on every confirmed line (§0.2 point 4).                                                                                                                 |
| `website_sale/controllers/main.py`              | `c4a073513b88815322780910169246f57011f2289e82a799a9156212de8f8f0c` | Payment values pass `sale_order_id` for the tokenization hook; sign-in redirect when accounts are mandatory (R41, R42).                                                                                                |
| `website_sale/models/website.py`                | `129e62d987dc28cb89506109d386437dabca639a2aedfef6110700f83da8cf82` | `account_on_checkout` values optional / disabled / mandatory (R40, R41).                                                                                                                                               |

Also listed, not hashed: the providers whose `_compute_feature_support_fields` sets
`support_tokenization` (`grep` over `addons/payment_*/models/payment_provider.py`):
Adyen, Authorize.Net, Flutterwave, Mercado Pago, Razorpay, Stripe, Worldline, Xendit and
Demo (Integrations).

## 3. GitHub API, OCA pull requests and names (allowed source §1.3)

Anonymous public GitHub REST API calls (`api.github.com`). The raw JSON bodies are
hashed.

| Call                                                            | sha256                                                                                                                                 | What was taken                                                                                                                                                                                                             |
| --------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `search/issues?q=repo:OCA/contract+contract_payment_auto+is:pr` | `d91fdba1f32f6c275bca075c078efd7daf2e4ae0477cdb456463054727cc0d08`                                                                     | History of `contract_payment_auto` (10.0 add, 12.0 and 16.0 migrations; no later port).                                                                                                                                    |
| `search/issues?q=repo:OCA/contract+payment+token+is:pr`         | `fe7509809d19e6bb930dc53b53805663d1caacbeb58b64c5833cb29d6d90f1a5`                                                                     | Found PR #1586 (`subscription_oca_payment`, 19.0, open) and `subscription_oca` recurrent-payment PRs.                                                                                                                      |
| `search/issues?q=repo:OCA/e-commerce+contract+is:pr`            | `7a230039d9919a621a2387e75a1defce6d05b1987ce1fe9ce3d30bc5e239ef7b`                                                                     | Found PR #842.                                                                                                                                                                                                             |
| `search/issues?q=repo:OCA/e-commerce+subscription+is:pr`        | `bc96f41abccd1ab077f5fffe8a964c507c2272bf47e75143d49d2025063d8e18`                                                                     | Nothing relevant.                                                                                                                                                                                                          |
| `search/issues?q=org:OCA+website_sale_contract+is:pr`           | `a1417b1ee37e4ec1b9d74e9b363f547d4a4a3687f0eb225f5c3c629f2ca3adf4`                                                                     | Found PR #88 (10.0 `website_sale_contract`) (§0.4).                                                                                                                                                                        |
| `search/issues?q=org:OCA+contract_revenue+is:pr`                | `840185ac69ff01c964c2bfead7f7b8a5a7764c3814155124f82ebe285189a90f`                                                                     | No result (§0.4).                                                                                                                                                                                                          |
| `search/issues?q=org:OCA+MRR+contract+is:pr`                    | `8f0a23ddfac05936721e09be3ca265ab3e3e2667a487dbcccc5b2e9555612d55`                                                                     | Found PR #1435, PR #1451 and OCA/spreadsheet PR #118.                                                                                                                                                                      |
| `repos/OCA/contract/pulls/88` and `/files`                      | `77b1afd7fd9f7feade54715b49a94bc26d30dab7f893a6f38feef35bc1122723`, `d18b4307cdfa6612cde5831062118907df3b77ca99c6f82861850816db256a83` | Closed, not merged, 2017; file list only (§0.2 point 3, §0.4).                                                                                                                                                             |
| `repos/OCA/e-commerce/pulls/842` and `/files`                   | `6386b10ab82d57fabd3620b2f94b82be241bbece9d4eea51b8d6b0ede665de11`, `051caed6ac4c349bc826aa33c6e193218873cbc6442173e367ddff05a6c94c34` | Closed, not merged; its description and cart rules (one contract product, no mixing) were read as an idea. The spec chose to allow mixing (R40).                                                                           |
| `repos/OCA/contract/pulls/1586` and `/files`                    | `e5c643ac02a915d58dfd89280906d73867f2e578eec881b1670e4485ca139e8a`, `e4322425d5a26bd953500c01e31425339b66e78bd356a49aa3acd40f0e0de257` | Open, head `37a87a70bb2bfb2c285eaae186c07ba701e9935f`. Read its README parts and models from the patches: charge before posting, exception flag, retries, token from the shop order, archived tokens never charged (§0.3). |
| `repos/OCA/contract/pulls/1451` and `/files`                    | `4f9b5987a55f0ba2fb12928687c868c14ded3a7f693e97665c82ed5396549191`, `20402f18c9463e4dc5780978b13fa0e41b52e8e130000dfe6365669b226b0f90` | Closed, not merged (MRR/ARR on `subscription_oca`); file list only.                                                                                                                                                        |
| `repos/OCA/contract/pulls/1435` and `/files`                    | `6e7256a6368fcff0c51eb49697c745b2d0dfca9a79cab2cf8b383b946d8fe945`, `9a6fa695c05d21d65b3bac848f4fc271df5e572aac4f5638d03e68b76ff35c39` | Merged 2026-05-21: `monthly_recurring` on contract lines (§0.1, R2).                                                                                                                                                       |
| `repos/OCA/spreadsheet/pulls/118` and `/files`                  | `421ea37610568c458ce5569189004886f023c06f156d6c762e3934c4b9630fa4`, `4da5bfc360c674404d069e0c620411ed6e6a2091e713817d1b15d148e0bb060d` | Open, head `8dff80a2685ba7d74aa63eae0e0294657142db99`. MRR events derived from current state; its own note that expansion and contraction are lost (§0.3).                                                                 |

OCA/e-commerce was also cloned (`--filter=blob:none`). It has no module whose name
contains "contract" or "subscri" on 12.0, 14.0, 16.0, 17.0, 18.0 or 19.0 (19.0 head
`1c2ab1b604e24d2b79d8f71e1e906e5ae4d93793`) (§0.2 point 3).

PyPI JSON API (`https://pypi.org/pypi/<name>/json`) was used for name checks (HTTP
status only) under the prefixes `odoo-addon`, `odoo10-addon` to `odoo15-addon`:

- `website-sale-contract`, `website-sale-product-contract`, `contract-revenue-report`,
  `contract-payment-token`, `contract-mrr` and `contract-recurring-revenue`: not found;
- `contract-payment-auto`: found (`odoo-addon-` and `odoo10-addon-`) (§0.4).

It also gave the released 19.0 versions of `odoo-addon-contract` (latest 19.0.1.7.1.4),
`product-contract` (19.0.2.0.1.1), `contract-termination` (19.0.1.0.2) and
`contract-line-successor` (19.0.1.0.2) (§0.5).

## 4. Odoo public documentation (allowed source §1.1, CC-BY-SA; behaviour only)

Fetched as RST from the public documentation repository, branch 19.0 (head
`13f99c07abf1448799bf31eb0930f729bfdad865`), at
`https://raw.githubusercontent.com/odoo/documentation/19.0/content/applications/sales/<path>`.
The directory listing came from the GitHub contents API (sha256
`473e31fa91faf2b78ade121501928d61ae9bd53a07b123c0f651abe455b2e632`). Only ideas of
behaviour were taken. No sentence, label or help text was reused. The spec's names ("on
hold", "charge failing", "revenue row", "month summary") are ours.

| Path                                   | sha256                                                             | What was taken (ideas only)                                                                                                                                                                                              |
| -------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `subscriptions.rst`                    | `d4dd956a11ff98cc93ab61d2bb66d38648c42eba9097081301bfd8b7584543a7` | A recurring plan can close a subscription automatically some days after an unpaid renewal (idea behind R35, made optional). Self-service options exist (left out of scope).                                              |
| `subscriptions/reports.rst`            | `e016a5797153d6b42c18de58de8b12050350eb951bcfdbfd305cf91b7647c488` | Reports show MRR and ARR change over time and broken down by kind of change, with groupings such as customer, salesperson, country, template and plan (R9, R14–R15).                                                     |
| `subscriptions/automatic_payments.rst` | `7fb39387e64999089b3edc6e25df59ec8f9fd36b1eeef56ec28d534f66969aea` | Automatic payment needs a tokenizing provider; tokens are saved at checkout or in the portal; after a failed payment further scheduled charges stop until a person has checked, to avoid charging twice (R20, R32, R42). |
| `subscriptions/ecommerce.rst`          | `3efa956363a6e03f0a831f39c2c9bf853979629e8ad9fdcbb50c0a873063ed94` | Subscription products are sold in the shop like other products and show their recurrence on the product page (R39).                                                                                                      |
| `subscriptions/renewals.rst`           | `d9f0a9d83d4005c3f9d979f9dc42dc62b226aa9872f192c4a4b4716318a32cfe` | Renewal means continuing at each period; nothing specific used.                                                                                                                                                          |
| `subscriptions/closing.rst`            | `c46a08b476f72a1cc45f4dac98183180061e7c0b6d806c631e9b5170d372f164` | Customers may close from the portal with a reason (recorded as out of scope).                                                                                                                                            |
| `subscriptions/upselling.rst`          | `32cd73b6e9c62ba9fe139c17c0e69a6c3d2274d87068a8551d8dd9f089b51163` | Read; nothing used.                                                                                                                                                                                                      |

## 5. Repository documents

- `specs/oca-replacements.md` (survey): S1, W2, rank P7, Q2 (contract over
  `subscription_oca`), the §5.3 pins.
- `specs/l10n_do_ecf.md`: R7 (default e-CF type) and R21 (posting can fail on fiscal
  checks).
- `specs/website_storefront.md`: A.1 (no Dominican acquirer; DOP support) and Q1 (Azul
  first).

Fictional tax IDs were checked with `python-stdnum` 1.x from `/opt/odoo-venv`
(`stdnum.do.rnc.is_valid`, `stdnum.do.cedula.is_valid`):

- RNCs `199000013`, `199000021`, `199000031`, `199000048`, `199000056`, `199000064` and
  `199000072` are valid;
- cédula `00100000009` is valid.

## 6. General knowledge (allowed source §1.6)

The usual SaaS revenue measures were used without relying on any page:

- MRR, ARR = 12 × MRR;
- the MRR movement categories (new, expansion, contraction, churn, reactivation);
- gross MRR churn, logo (contract) churn and net revenue retention (R7, R9).

The same goes for the general fact that card schemes limit repeated retries of a
declined card (Q6). The formulas and the measuring-day convention (R5) are our own
choices, marked "our design" in the spec.
