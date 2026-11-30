# Sources: website_storefront

Spec: `specs/website_storefront.md` (issue #49). Spec session
`95ff0fb5-312a-4ded-a525-6e0010d029af`, 2026-11-30.

All sources below were read on 2026-11-30 (UTC). Hashes are sha256 of the bytes read:

- for source files, the file as installed or as stored in git;
- for web pages and PDFs, the bytes downloaded;
- for PDFs marked "text", the text extracted with `pypdf`.

Nothing was copied verbatim except technical identifiers the spec must name (model,
field, route, template and XML id names, schema.org type and property names, commit
SHAs). Legal provisions are paraphrased in the spec, not quoted.

**Forbidden material: none encountered.** No Odoo Enterprise source, repository, package
or instance was searched for, opened or used, and no proprietary module either. Part A.4
of the spec (features Odoo documents that Community lacks) comes from two things only:
the public documentation repository `odoo/documentation`, and the list of modules
present in Community 19.0.

**Helper agents.** Two helper agents of this spec session did part of the reading:

- one read Community 19.0 source (section 1);
- one read OCA source and the GitHub API (section 2).

They reported paths, line numbers and hashes. The spec session re-checked every fact a
requirement depends on:

- the lazy-loading rule in `ir_qweb.py`;
- the B2B address fields;
- the terms-checkbox template;
- the Taiwan checkout step;
- the image cache logic in `http.py` and `binary.py`;
- the form signature;
- the form script's success check;
- `l10n_ar_website_sale`.

## 1. Odoo Community 19.0 (allowed source §1.3, LGPL-3)

Read from the OCA CI image `ghcr.io/oca/oca-ci/py3.10-odoo19.0:latest` at `/opt/odoo`.
That is Odoo 19.0, with files dated 2026-11-23. The image has no git metadata, so files
are identified by hash.

| File (under `/opt/odoo/`)                                                  | sha256                                                             | What was taken                                                                                                                                                                  |
| -------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `odoo/http.py`                                                             | `b26ac891442ddd42dbfc0d8858b07d12afef318f9e2233999f9045efa10cb33a` | Static cache durations. `Stream.public` follows `env.user._is_public()` (line 598). `public`/`private` Cache-Control (689–696). No compression. (A.1, R60)                      |
| `addons/web/controllers/binary.py`                                         | `768f5f73b70661a4fa42a1584e12f186ee6cbc7afa8478a51381d69e4b9bab3a` | `/web/image`: `unique` → one year immutable; `access_token` → public; placeholder → private. (R60, R61)                                                                         |
| `addons/website/controllers/main.py`                                       | `4621f225b1e2c75d6fc3292fb51e323d8c10cb15bec4c3652dbcbba0e3345d73` | robots.txt, sitemap index, cache time and split size. (A.1)                                                                                                                     |
| `addons/website/controllers/form.py`                                       | `4410c4a4e9ae94b0c7e93a7dacb70bc4a04c542e3a30b47f4d31ee3ce5ce6116` | Form route, signature check (69–71), captcha, extraction. (R70, R78–R80)                                                                                                        |
| `addons/website/models/website_form.py`                                    | `71fc13cfc7bb2a49e5f2b35b08e10ebe8f2099ebbd4d0c093e2523ab64dce69b` | `_get_website_form_signature` / `_get_website_form_signature_fields` (only `mail.mail` by default). (R70)                                                                       |
| `addons/website/tools.py`                                                  | `0eed564bf0a54a766d1cc73072a7e7f25ed5b94bed62d6620600d4d8552af329` | Where the signature input is added to a saved form. (R70)                                                                                                                       |
| `addons/website/static/src/snippets/s_website_form/form.js`                | `f1f10c8d43a138084b9e75e5510b80a533ac7c3312ebe332dd3ecb5aed0ba476` | The script treats an answer without `id` as an error (line 410). (R79)                                                                                                          |
| `addons/website/models/website.py`                                         | `24b628eb0f8136eab8ec99c05e4e0d23a157d1b55c2d6df06e6373a3d65477a7` | Website fields (cookies bar, blocked domains, social links, analytics keys, CDN), `_enumerate_pages`, canonical URL, `image_url` with `unique`. (A.1, R41)                      |
| `addons/website/models/mixins.py`                                          | `f2e51f02d9b2590707f77738829f5e072b6ec251a754b831abcd90b5855cd15c` | SEO metadata mixin fields; Open Graph defaults. (A.1)                                                                                                                           |
| `addons/website/models/ir_qweb.py`                                         | `2ab57ce8b5b6804e2ad44e7a86f73d3587059f5e7c037859014e15f347519c25` | Every website `<img>` without `loading` gets `loading="lazy"` (118–120). (A.1, R56–R58)                                                                                         |
| `addons/website/models/ir_http.py`                                         | `677a1ee49edac035f8b08ea5fe09e5f5e27e4f25e4fcc8054b584222c319b28c` | Optional-cookie check; visitor tracking. (A.1)                                                                                                                                  |
| `addons/website/models/website_page.py`                                    | `5037d787b8b9d0f4aad2a2d71a550a31714062a6aabab491f403835c5ab593be` | `website_indexed`; page cache conditions. (A.1)                                                                                                                                 |
| `addons/website/models/website_rewrite.py`                                 | `80e3d3229984d09395b4781c578e45fe2b5ea08a5e3bfdf192aaa15d0e6f1f10` | Redirect types. (A.1)                                                                                                                                                           |
| `addons/website/views/website_templates.xml`                               | `7618bf46eb9ba8d61969c0e1268724617cbee1848149e1fa94e9e972ad2d5040` | Head tags (generator, robots, hreflang, canonical), cookie bar, analytics snippets, robots template. (A.1)                                                                      |
| `addons/website/static/src/scss/website.scss`                              | `8ef91e5c41e27d26e3ed2991bace01be6f221d6491bbd336c8b24b7b364d6e06` | Google Fonts `@import`; focus styles. (A.1)                                                                                                                                     |
| `addons/website/static/src/interactions/cookies/cookies_bar.js`            | `d9658ec8b3c205a34492fc81725e3a0ca046d6a868522f9bac4efd416a23a624` | Consent cookie format. (A.1)                                                                                                                                                    |
| `addons/website_sale/views/templates.xml`                                  | `5de798e1e7723231380322ea2925ca2f07b38018b8e9ac370a5c3c3a30ca62df` | Organization JSON-LD on every page (`website_sale_layout`); "Show b2b fields" view; payment-step terms checkbox (inactive); the "Taxes" row of the totals. (A.1, R12, R27, R50) |
| `addons/website_sale/models/product_product.py`                            | `11230ede4a9f1797ba1ccfb0ca0a134072bcd8ffbd3b1aab51aef6c7b4a5a33e` | `_to_markup_data`: Product/Offer properties. (A.1, R51)                                                                                                                         |
| `addons/website_sale/models/product_template.py`                           | `7d2deee3ec4cad6b35cab22eff92a2c0ff9726119586bf6cac6837ffe0871ac4` | ProductGroup markup; price with taxes; pricelist rule returned with the price. (R51, R53)                                                                                       |
| `addons/website_sale/controllers/main.py`                                  | `c4a073513b88815322780910169246f57011f2289e82a799a9156212de8f8f0c` | Product page values, BreadcrumbList, sitemap enumerators, `display_b2b_fields`. (A.1, R54, R59)                                                                                 |
| `addons/website_sale/controllers/payment.py`                               | `66fea1289940567297856ba537ccbd9c4e0a28d6fb6c4ff84b62b12866de79d1` | `/shop/payment/transaction/<order_id>`. (R22)                                                                                                                                   |
| `addons/website_sale/models/website.py`                                    | `129e62d987dc28cb89506109d386437dabca639a2aedfef6110700f83da8cf82` | `show_line_subtotals_tax_selection` (default excluded); guest checkout modes. (A.1, R10)                                                                                        |
| `addons/website_sale/data/data.xml`                                        | `641a024977e12d04a1e7d5be1245c5c5a119e6cfa1ed277ef5e8f325f09cecd8` | Checkout step sequences 0/250/500/999. (R15)                                                                                                                                    |
| `addons/website_sale/controllers/product_feed.py`                          | `123c55a9e85a7e4a5d627d6f6cf21edb158bdb59fc7bfcfd3d117bb05f34f23e` | `/gmc.xml` feed exists. (A.1)                                                                                                                                                   |
| `addons/website_sale_stock/models/product_product.py`                      | `104e869c5d6dfbbd2f2a3cb7d61b63830e4b9e7bdfecb53eca5a94ea3e892ae4` | Offer availability from stock. (R51)                                                                                                                                            |
| `addons/website_crm/controllers/website_form.py`                           | `d602ddb88dec7951e443b49c795aa56b7ef20a9cc9c52646f230d731fd70227c` | Lead values from the form (phone, state, partner, language, visitor). (A.1)                                                                                                     |
| `addons/website_crm/models/crm_lead.py`                                    | `c4c04f32c48ca7d6576590972515465826204719615e649afa371141712a02fa` | Medium "website", team, salesperson, type. (R71)                                                                                                                                |
| `addons/website_crm/data/ir_model_data.xml`                                | `eb238a5461a57df35190fde9d2f1cc0267ed8bc16e1bbb7cb2e1f3c38494e5f1` | `crm.lead` form whitelist (no tags, source or campaign). (R70)                                                                                                                  |
| `addons/website_mass_mailing/controllers/main.py`                          | `ffdd9418ecb4450b49fc47d074c4235a5274cb6059e2279b67406afa68c5e322` | Newsletter subscription without double opt-in. (A.1, R84)                                                                                                                       |
| `addons/utm/models/utm_mixin.py`                                           | `824b4b7d54d9af158eaa6275582dbb9d63e67b44be253bd557ea99dfa53cd886` | UTM defaults read from cookies. (R72)                                                                                                                                           |
| `addons/utm/models/ir_http.py`                                             | `ce5e63c97690a78ced2fbaad80195ee17f65a8053ee115f1f6ff5f0e07b36097` | UTM cookies are `optional`. (A.1, R72)                                                                                                                                          |
| `addons/portal/controllers/portal.py`                                      | `32bdcbecfff924e0167437a8f1146292f79d03fff1f9acf95a5b84b8e6fa7931` | Address mandatory fields; VAT check on the address form. (A.1)                                                                                                                  |
| `addons/portal/views/address_templates.xml`                                | `20bcc561de669a5ed5f4750b08208a75e84cf38e2fdc2c341bf7abce8de6beed` | Company name and VAT inputs (B2B). (A.1)                                                                                                                                        |
| `addons/base_vat/models/res_partner.py`                                    | `1ad58382e64e4c511e81bae082a4a6f29317de243523cf9c6df3d90f1fc3a5bc` | `check_vat_do`: RNC or cédula via stdnum. (Terms "Buyer ID", R17)                                                                                                               |
| `addons/l10n_tw_edi_ecpay_website_sale/data/data.xml`                      | `c43530adbe043a61595499cb4427a1140682a98bce04cd44ecee989a6e8a6437` | Precedent: an extra checkout step at sequence 400. (R15)                                                                                                                        |
| `addons/l10n_ar_website_sale/models/website.py`                            | `bd8f9be83c1921703ae46a2d4719d81dd3c303855f25a059033a620a24f6c352` | Precedent: tax-included default by fiscal country. (R10)                                                                                                                        |
| `addons/l10n_ar_website_sale/models/product_template.py`                   | `60147353a0c0559860caed691a56d8a05dec25eb2a0a60d71423cb514236bde1` | Precedent: second price without national taxes. (R13)                                                                                                                           |
| `addons/payment/const.py`                                                  | `41b0fd25adfb46c44215323053ded43e37bdbd07b42a52f1625a0d7d56a1837a` | DOP is a 2-decimal currency. (A.1)                                                                                                                                              |
| `addons/payment_razorpay/const.py`                                         | `f9d59640552d58ebf533281e2951dbf5a4e31144b7fd10d28f372fe2ce87c5c8` | Lists DOP. (A.1)                                                                                                                                                                |
| `addons/payment_paypal/models/payment_provider.py`                         | `d7f6617f7fec01e79140b13ec77eda4f1ec3bf11a4eb491cade1422a37763085` | Currency filter without DOP. (A.1)                                                                                                                                              |
| `addons/payment_stripe/const.py`                                           | `43a5c155dfd86bee879159d8f8f8d281686ac6b3f0d8a4bd3a563f99d1529085` | Supported onboarding countries exclude DO. (A.1)                                                                                                                                |
| `addons/payment_custom/models/payment_provider.py`                         | `cc92456c38abd9f45c0401a4f7821b9b25316e51fc1500068159e237582cc5df` | Wire transfer mode, bank accounts, QR. (A.1, R33)                                                                                                                               |
| `addons/l10n_do/__manifest__.py`                                           | `8f6a57150ecfbacaa3739800dfd17d5a51ec4bce8cf505d389e0da95bb7ded97` | Depends on `account` only; no document types. (A.1)                                                                                                                             |
| `addons/l10n_do/data/template/account.tax-do.csv`                          | `b6f69d84fa282bb36aec1175962b2092d309c355dbf03c739e00ea5613fad66e` | ITBIS taxes, `tax_18_sale`, `tax_tip_sale`. (R12, tests)                                                                                                                        |
| `addons/l10n_do/data/template/account.tax.group-do.csv`                    | `23e3d011137ca4ebd0d0837fc1234dad2a8defdf0535ce6ab1c10089380c68db` | Tax group names "ITBIS", "Propina". (R12, test 4)                                                                                                                               |
| `addons/l10n_latam_base/data/l10n_latam.identification.type.csv`           | `69f99b436672a853dd01d3fc040d61f36d97a3cc971c317ff4e55b689a01f439` | No RNC/cédula types. (A.1)                                                                                                                                                      |
| `addons/l10n_latam_base/models/res_company.py`                             | `e0298f336f8e0520103da9a510fec935ace586cdb7da44759842f959715d3ff7` | DO is not "LATAM" for the portal selector. (A.1)                                                                                                                                |
| `addons/theme_default/__manifest__.py`                                     | `6748ca4886b846849c94f719770c6daef729497b24fcd80a86683cb316ad17d1` | Only theme shipped. (A.1)                                                                                                                                                       |
| `addons/html_editor/controllers/main.py`                                   | `31d44e27303a4b4346a25463585cdb8bf963e17001f5f5f44a6054fc48ae078c` | WebP conversion of builder images. (A.1)                                                                                                                                        |
| `addons/html_builder/static/src/plugins/image/image_tool_option_plugin.js` | `a95178245fc9aeed0df3636baa324117abc28ae04940570036e401752161a419` | Default WebP and resize in the builder. (A.1)                                                                                                                                   |
| `addons/website_blog/models/website_blog.py`                               | `b18179b7d0079b426a6c422e2365c071ce4a8feebde74d92f4907d7eb49e0be8` | Blog Open Graph; no JSON-LD. (A.1)                                                                                                                                              |
| `addons/im_livechat/__manifest__.py`                                       | `2451a511fe61b13a6dab0519aaa517a0f0470d25adecf8d1465c4eb6caea13e6` | The embed stylesheet loaded on website pages. (A.1)                                                                                                                             |

The helper agent also read these without separate hashes here:

- `website/models/res_lang.py`, `website_visitor.py`, `assets.py`, `ir_ui_view.py`;
- `website/wizard/website_robots.py`;
- `http_routing/models/ir_http.py`;
- `google_recaptcha` and `website_cf_turnstile` models;
- `crm/models/crm_lead.py`;
- `crm_livechat` and `website_crm_livechat` models;
- `link_tracker` and `website_links` controllers;
- `web/views/webclient_templates.xml`, `web/static/src/scss/primary_variables.scss`;
- `odoo/addons/base/models/ir_binary.py`, `odoo/addons/base/models/assetsbundle.py`;
- the other `payment_*/const.py` files;
- `l10n_latam_base` models, controllers and views.

They gave the descriptive rows of A.1 (consent, analytics, languages, accessibility,
payments).

Python library in the same image: `python-stdnum` 1.17 (`stdnum.do.rnc`,
`stdnum.do.cedula`), used to generate the checksum-valid test IDs 130000001 and
40299999991 and to confirm that 130000002 is invalid.

## 2. OCA (allowed source §1.3)

Shallow clones, read-only:

| Repository / branch     | Commit                                     | Use                                                                         |
| ----------------------- | ------------------------------------------ | --------------------------------------------------------------------------- |
| OCA/website 19.0        | `d8318b7f0f55e84dc4b73e8f2e3ac87985097d74` | Module list and readmes (A.3).                                              |
| OCA/e-commerce 19.0     | `1c2ab1b604e24d2b79d8f71e1e906e5ae4d93793` | Module list and readmes; the pinned `website_sale_require_legal` (R1, R27). |
| OCA/website-cms 19.0    | `96c9d499e8218a8ae4f9f81d991288f723dc39ee` | Infrastructure only (A.3).                                                  |
| OCA/website-themes 19.0 | `05f31664ead1408be76cc1e29058551cbd696bba` | Empty (A.3).                                                                |
| OCA/website 18.0        | `3fce1131bb9b6055769676fdefa5f0d98ff21a70` | Modules not yet migrated (A.3, P2.2).                                       |
| OCA/e-commerce 18.0     | `272a2abf0bc4e58db4cdb665b17d763823aeb93e` | Modules not yet migrated (A.3).                                             |
| OCA/website-themes 18.0 | `99a40371edb29dfcc71743d80f3cc2bdd7188d4f` | Empty (A.3).                                                                |

Files read in detail (19.0 unless noted):

| File                                                                   | sha256                                                             | What was taken                                                                                          |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| `website_sale_require_legal/__manifest__.py`                           | `403f7e7343a4876365179129896b42fdf3ac78b3afdb7eb46379fdbfc3a34920` | AGPL-3, depends `website_sale`. (R1)                                                                    |
| `website_sale_require_legal/controllers/main.py`                       | `4041d5ace7e49060f89f4ca19b3a1cc6d4ecf7bf5a91112c7f2deeeb2a4e1330` | Records IP, browser and language in the order chatter when the payment-step terms view is active. (R27) |
| `website_sale_require_legal/templates/website_sale.xml`                | `e028fa6adbf4a7881c145c90ac85a73bfbe780ed73a088cb791046a105ff3b1d` | Address-form checkbox view (inactive by default). (A.3)                                                 |
| `website_sale_b2x_alt_price/__manifest__.py`                           | `a0305952e1b8550aa318a0ed2487e4c2824bb89966700ddfda02ed8ac8a53c4d` | LGPL-3, Production/Stable. (R1, R13)                                                                    |
| `website_sale_b2x_alt_price/models/product_template.py`                | `42aaf2c1309af165a4e4bf4decfc76eb9a6c434e4bc55d2cf0eccdac0bda7f47` | Alternative taxed/untaxed price. (R13)                                                                  |
| `website_sale_vat_required/controllers/main.py`                        | `5478478e218311d5eec003d8227dc3adf2cc6cef209c82781cfcb25b29463184` | VAT always mandatory on billing. (A.3)                                                                  |
| `website_sale_tax_selection/models/res_partner.py`                     | `f1369e6c3aff7712b95091c4883deed8f70a615001845fbd5c607ce215a1d19e` | Per-partner display, default tax excluded. (A.3)                                                        |
| `website_sale_tax_selection/models/website.py`                         | `9c1304a060701f1e9a28f89d04bc952e574cebd374180f83760fdf6dc1944667` | Website field made non-stored and per user. (A.3)                                                       |
| `website_sale_charge_payment_fee/models/sale_order.py`                 | `0401d4f4d4fbc30600224f7b2fd6a39a4e014f17cad82b85d26d24c593639cec` | Fee line per provider. (A.3)                                                                            |
| `website_form_require_legal/static/src/js/terms_and_conditions.esm.js` | `e4fd6b742cbe421fe1a6a6732d26844b7c311d4bb2f4c303df8ea7d2adc67229` | Client-side only. (A.3)                                                                                 |
| `website_google_tag_manager/views/website_templates.xml`               | `d34dddaea1dbb3fce14c90fa681b8ece848a746932475e5ccc279c79f8e25f2e` | Container loaded without consent gating. (A.3, P2.4)                                                    |
| `website_cookiefirst/views/website_template.xml`                       | `38124e28a9c62e5a4b840ab400b03c12910c340e080d2da204f203d346dc4625` | Changes the tracking script unconditionally. (A.3)                                                      |
| 18.0 `website_exclude_sitemap/models/website.py`                       | `5038561490069d6f119245485d64b9cd4ab7f8ddbec72c6e36a7404e48dd7259` | Exclusion patterns and defaults. (P2.2, R55)                                                            |

Open pull requests. Each head was fetched with `git fetch origin pull/<n>/head`; state
and CI came from the GitHub REST API.

| PR                  | Head commit                                | File and sha256                                                                                                         | What was taken                                                        |
| ------------------- | ------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| OCA/website#1213    | `729a87b86985f133c0c2c66edac0226f38284f43` | `website_blog_schema_org/models/blog_post.py` `f9adbc916f14cf77d235cc31c7b11b2ac6d8cfec68f541560378dcf6fda33d19`        | BlogPosting properties; JSON not escaped for `</script>`. (A.3, P2.2) |
| OCA/website#1212    | `711d31d4a97a9c7019327918e9fff615fac0a1ad` | `website_blog_sitemap_lastmod/models/website.py` `94aa6f0c136451179af10485fa6440e2628b46e1fb99588d834a395074e2eb4c`     | Blog `lastmod` from `write_date`. (P2.2)                              |
| OCA/website#1207    | `50bc2d3f8fbeeb5a8c842ea1e491f4e701239a87` | `website_whatsapp/models/website.py` `8483177e5e5f17a574d972d45c11dcabfdd14c857e2cc2a7872b58522c91fc8c`                 | Floating button; URL bugs. (P2.5)                                     |
| OCA/website#1154    | `80f040ec3fe1267d60c41d5973299bf0f2e9478a` | (commit only)                                                                                                           | Alternative WhatsApp port. (P2.5)                                     |
| OCA/website#1237    | `2eb5b6fb2a56984d6481d1020593e66dfbaad328` | `website_altcha/models/ir_http.py` `4085015620e2af3404469876e97937cd148855ecc5dfef73417d8a4857e2f90f`                   | Self-hosted captcha hooked on Community's captcha check. (A.3)        |
| OCA/website#1244    | `485395acd10e69dbbfa27b49bb58ef00d02ae96f` | `website_legal_page/__manifest__.py` `a4c38f7f178f83eaa4b2a29e0a6c44c32623e9389405fd9971305d7a4846083a`                 | Legal page template. (A.3)                                            |
| OCA/website#1249    | `e207c5eae2b816b7aa944a6302b76c61cbd95b5e` | `website_snippet_country_dropdown/__manifest__.py` `4bb0ea5a0cd978689bdf51529c7bf38edf8bc5452503fe7ab58c2a82e5812721`   | Country-prefix input. (A.3)                                           |
| OCA/e-commerce#1338 | `6a6cdf94f989f1fd610e58b029051fce43aa4093` | `website_sale_tax_toggle/models/product_template.py` `ba0378983bb4dc7e89026e3aaf6973ba23d5ea0b20596d6861d52499567aa7ff` | Visitor tax toggle, product prices only. (A.3)                        |
| OCA/e-commerce#1202 | `5d5bc340bc5860d71901c2cb3d7cdfa872158e42` | `website_sale_product_inquiry/controllers/main.py` `2e3773618a488e861afa177299731eb20c3c0da5d995e1024d423705ca1af9ad`   | `csrf=False`, no captcha. (A.3)                                       |
| OCA/e-commerce#1236 | `da5595bbdbeeeb9e86a3b0625987191d856c3f01` | (commit only)                                                                                                           | Superseded by the merged module. (A.3)                                |

GitHub search API answers. These are the lists of open PRs with "19.0" in the title:

| Query                                                 | sha256 of the JSON                                                 |
| ----------------------------------------------------- | ------------------------------------------------------------------ |
| `repo:OCA/website is:pr is:open 19.0 in:title`        | `84a0917ed291a0ac314f7d1dbad93288f28bfda2a8af6342c259512515e33320` |
| `repo:OCA/e-commerce is:pr is:open 19.0 in:title`     | `57d43b50b8f0a883a3eceda7e82fa567fc4a9eea6cf98a45586c6e9d0ed35c7a` |
| `repo:OCA/website-cms is:pr is:open 19.0 in:title`    | `ed583363b98d14db04c9052656f514626946574aee85a6a24a1b04c1f671f416` |
| `repo:OCA/website-themes is:pr is:open 19.0 in:title` | `840185ac69ff01c964c2bfead7f7b8a5a7764c3814155124f82ebe285189a90f` |

`https://api.github.com/repos/OCA/l10n-dominican-republic` answered 404: there is no OCA
DR localisation (A.3).

## 3. Odoo public documentation (allowed source §1.1, CC-BY-SA; features only)

Repository `https://github.com/odoo/documentation`, branch 19.0, commit
`13f99c07abf1448799bf31eb0930f729bfdad865`. This is a sparse checkout of
`content/applications/websites`, `content/applications/marketing`,
`content/applications/productivity/ai` and
`content/applications/inventory_and_mrp/inventory/shipping_receiving/setup_configuration`.

Only feature descriptions were taken, for A.4. No sentence was copied.

| File                                                                  | sha256                                                             | What was taken                                                                                                                                                                                                                       |
| --------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `content/applications/websites/website/website_creation.rst`          | `f01651cbf39e2752e1ee4be03797bca5dbce6c3d729c334822038041dfd3bf1a` | The website import tool is stated to need an Enterprise subscription. (A.4)                                                                                                                                                          |
| `content/applications/websites/website/structure/seo.rst`             | `bd7da44370217d31f46f5a480d0d53e8311790d1a536187967cf4e70c81260f5` | AI-filled meta title and description exist as a feature. (A.4)                                                                                                                                                                       |
| `content/applications/websites/ecommerce/configuration/products.rst`  | `f2188a1804fb8ecd1141e070ddf16c2dfebb66497b449c81ab9a3e746f4b84fb` | AI product descriptions exist as a feature. (A.4)                                                                                                                                                                                    |
| `content/applications/websites/website/reporting/analytics.rst`       | `7d2efb4e5519f1a94eb25022fd2e62fef7909fc13cd2ce8b2f3e7f6f84585096` | Tag Manager data layers are not managed. (A.4, P2.4)                                                                                                                                                                                 |
| `content/applications/websites/ecommerce/checkout.rst`                | `feda2b90cee217c8ca4f16ef1525f28004a6b1fb53ab5ee07fca32adcdda004e` | Checkout feature overview (cross-check of A.1).                                                                                                                                                                                      |
| `content/applications/websites/ecommerce/google_merchant_center.rst`  | `95ff5408588e4d2ba2dc76a61cc872d6f1089d6039ecb75532d1f83ff298b5bc` | Merchant Center feed feature (matches Community's `/gmc.xml`).                                                                                                                                                                       |
| `content/applications/websites/ecommerce/shipping.rst`                | `152979e41bbbb353783fb829e7ecae0a8a4d6f644799f46131b1c87f163891c8` | Links to the carrier connector pages. (A.4)                                                                                                                                                                                          |
| `content/applications/websites/website/configuration/cookies_bar.rst` | `af66aa386c3ebb87cd645684cf4b3a79c18c58e3354896b0f348273d8492a7ce` | Cookie bar feature (cross-check of A.1).                                                                                                                                                                                             |
| `…/shipping_receiving/setup_configuration/*.rst`                      | (directory listing, 20 pages)                                      | Names of the documented carrier connectors (FedEx, UPS, DHL, USPS, bpost, Sendcloud, EasyPost, Shiprocket, Starshipit, Envia). These were compared with Community's `delivery_*` modules: only `delivery_mondialrelay` exists. (A.4) |
| `content/applications/marketing/` (directory listing)                 | —                                                                  | Marketing automation and social marketing are documented. Community has no such modules (`social_media` holds only links). (A.4)                                                                                                     |

`grep` over the docs for "Enterprise" found only the import-tool note above and two
unrelated mentions.

## 4. Law and standards (allowed source §1.4)

| Source                                                                                                                                                                   | sha256                                                                                                                                          | What was taken                                                                                                                                                                                                                                                                                                                                                                                |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Ley No. 358-05, Ley General de Protección de los Derechos del Consumidor o Usuario (Dominican Republic). PDF from FAOLEX: `https://faolex.fao.org/docs/pdf/dom89990.pdf` | PDF `9d093a4ca5ffacd2f3066e433ad886b6d5d35eff1d06f021b45292b9fdd2e80a`; text `42df91d19a108d2c9aeea68cadc4b96f6908b891fe940452e4a1679cc9909b15` | Art. 45: an offer includes applicable sales taxes or warns that they are excluded. Art. 46: a shown price is the total, with taxes stated, or a warning. Art. 62 a): online and distance sales must first inform the price including taxes, the delivery form and date, and the shipping cost. Art. 87: prices in national currency, not changed by payment method. (R10, R11, R14, R28, A.3) |
| `l10n_do_ecf` spec in this repository, `specs/l10n_do_ecf.md` at `b2105e0`                                                                                               | `b1cd395293a7dbf6272af7a66c7e9c06c66417aeaac41f5ee0607ab8252e5887`                                                                              | e-CF types 31/32, R7 default type, R9 buyer rules, R58 RD$250,000 threshold, R78 fiscal category. (R15–R23)                                                                                                                                                                                                                                                                                   |
| DGII XSD `specs/l10n_do_ecf/xsd/dgii/e-CF 41 v.1.0.xsd` (as stored in this repository)                                                                                   | `eae1993c637375bc1cbe80932411d87f5680cd54e77e4d1b2752d72a6c8b2ab3`                                                                              | `RazonSocialComprador` is `AlfNum150Type` (150 characters). (R17)                                                                                                                                                                                                                                                                                                                             |
| schema.org (`https://schema.org`)                                                                                                                                        | — (vocabulary, not fetched as a page)                                                                                                           | Type and property names: Organization, LocalBusiness subtypes, OnlineStore, PostalAddress, GeoCoordinates, OpeningHoursSpecification, MerchantReturnPolicy, WebSite, Offer, ItemCondition and ItemAvailability values. (R40–R42, R51)                                                                                                                                                         |
| Sitemaps protocol 0.9, `https://www.sitemaps.org/protocol.html`                                                                                                          | — (general knowledge)                                                                                                                           | `lastmod` in W3C date format. (R54)                                                                                                                                                                                                                                                                                                                                                           |
| WHATWG HTML, image `loading`, `fetchpriority`, `srcset` and `sizes` attributes                                                                                           | — (general knowledge)                                                                                                                           | Attribute meaning. (R56–R59)                                                                                                                                                                                                                                                                                                                                                                  |

## 5. Public API and integration documentation (allowed source §1.4)

| Source                                                                                                                                                                                                 | sha256                                                                                                                                          | What was taken                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Google Search Central, Merchant listing structured data: `https://developers.google.com/search/docs/appearance/structured-data/merchant-listing?hl=en`                                                 | `375043ce161124ab17cdbe140402a7287ca24358f5072329bbcf8b93a9d2bca9`                                                                              | Required Offer price > 0 and ISO 4217 currency; recommended `availability`, `itemCondition`, `priceValidUntil`, `url`; return policy and shipping preferably at Organization level. (R41, R51, R52)                                                                                                                                                                                                                                                                 |
| Google Search Central, Local business: `https://developers.google.com/search/docs/appearance/structured-data/local-business?hl=en`                                                                     | `fa251bafce21f21f83696660b407240e0fb7d06750f341048141f31e9c8c60f0`                                                                              | `name` and `address` required; recommended `geo` (5+ decimals), `openingHoursSpecification`, `priceRange` (< 100 chars), `telephone`, `url`; use the most specific subtype. (R40, R41)                                                                                                                                                                                                                                                                              |
| Google Search Central, Organization: `https://developers.google.com/search/docs/appearance/structured-data/organization?hl=en`                                                                         | `db9a7b205d10a307d5d07aecf08e7b8e98169a23700c63bd756a12ddd1f11255`                                                                              | Recommended properties (`name`, `url`, `logo`, `sameAs`, `address`, `telephone`, `email`, `taxID`, `hasMerchantReturnPolicy`); placement on the home page; logo at least 112×112 px. (R41, R43)                                                                                                                                                                                                                                                                     |
| Google Search Central, Product snippet: `…/structured-data/product-snippet?hl=en`                                                                                                                      | `521534cbf329dc46620d1cb57fd182c6774d4507637eb57171db27c52ca2b85f`                                                                              | Downloaded for reference; the merchant-listing page was the one used.                                                                                                                                                                                                                                                                                                                                                                                               |
| Google Search Central, Breadcrumb and Article pages                                                                                                                                                    | `546ec1cf60f207978b54046ee2798e8cda985cce985a12b6ea77493d0af78fb5`, `8ea3f0c5268ac01323089f5b0f637a9ecf0dc75dca1a1334a46ad7e28634f3f7`          | Downloaded for reference; not used for phase-1 requirements.                                                                                                                                                                                                                                                                                                                                                                                                        |
| Azul, "Documento E-commerce WebServices (Español) 2023 v3.2": `https://www.azul.com.do/Pages/developer/documentos/plugins/Documento%20E-commerce%20WebServices%20-%20(Espa%C3%B1ol)%202023%20v3.2.pdf` | PDF `f1a2421fa7910b5ddf8d7fa8e26d1b5bfcf07b19fe8b28c28950b6c160859c86`; text `a91822c1e6d6062bbf88c12b24849e2f9263f82b1e599fb08fec47d727a96bdc` | The merchant website requirements (clear trade name, product descriptions, refund/return and delivery policies, customer-service contact, permanent address with country, prices in RD$, privacy and card-security policies, a terms checkbox at checkout). Web services over VPN or mutual-TLS client certificates. The Payment Page is described in a separate document. The `Amount` includes ITBIS, and `ITBIS` is sent as its own field. (R27, P2.1, P2.9, Q1) |
| Web searches (standard mode) for Azul and CardNET developer documentation                                                                                                                              | —                                                                                                                                               | Pointers only. CardNET's developer portal (`developers.cardnet.com.do`) was not opened. Third-party SDKs and plugins found (pyazul, azul-ts, WooCommerce plugins) were **not** read. (P2.1)                                                                                                                                                                                                                                                                         |

## 6. Measurements (this session)

**Setup:**

- Postgres 16.2 from the `pgserver` 0.1.4 wheel on PyPI, run privately on 127.0.0.1:5433
  (the spec container has no Postgres service). `pg_trgm` was not available; Odoo
  continued without it.
- Database `web19`, created with `--with-demo` and the modules listed in spec A.
- Odoo served on 127.0.0.1:8069 with `--workers=0`.
- Lighthouse 12.8.2 (npm), run under Node 20.20.2 (npm package `node@20`), with Chrome
  for Testing 139.0.7258.154
  (`--headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage`). Categories:
  performance, accessibility, best-practices, seo.
- Mobile uses default throttling; desktop uses `--preset=desktop`. There were 3 runs per
  page and form factor, and medians are reported.
- The gzip runs went through a measuring proxy written for this session. It is a Python
  `ThreadingHTTPServer` on :8070 that forwards to :8069 and gzips text responses over 1
  KiB at level 6 (script sha256
  `c934ded915bcac8574fbf5b5e3f2c1bb138c6cfca8b53492546b697fa8c02a9b`). It models a
  reverse proxy with gzip; it is not a production setup.
- Pages: `/`, `/shop`, `/shop/furn-7777-office-chair-5`,
  `/blog/astronomy-2/beyond-the-eye-7` and `/contactus`.

**Raw HTTP captures** with `curl` (anonymous):

| Capture                          | sha256                                                             | Finding                                                                                                                                                                                                                                              |
| -------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `/sitemap.xml`                   | `7d11396a6cbb287aa8ac16506d622e83e0504e1a9a234b254e3be7880e8488f5` | 87 URLs, 1 `lastmod`; includes `/website/info` and two `/blog/*/feed`.                                                                                                                                                                               |
| `/shop/furn-7777-office-chair-5` | `42ed03c7e4ab387d191bf322e80b93756135b572e0a76930a32b09883e949ec4` | All 9 `<img>` lazy, including the logo and main image; Organization, Product and BreadcrumbList JSON-LD; one CSS file and two JS files.                                                                                                              |
| `/robots.txt`                    | `f64a399ae81de1f81bc0c42f68bca9abe00323bf062f4b7a42bd360f64c40e1f` | Default content.                                                                                                                                                                                                                                     |
| Response headers                 | (not stored)                                                       | HTML: `Set-Cookie: session_id`, no Cache-Control. Product `image_1024?unique=…`: `max-age=31536000, private, immutable`. CSS bundle: `public, max-age=31536000, immutable`, 1,099,790 bytes, no `Content-Encoding` with `Accept-Encoding: gzip, br`. |

**Lighthouse JSON reports** (file name = page-formfactor-run; `gz/` = through the gzip
proxy):

| Report                     | sha256                                                             |
| -------------------------- | ------------------------------------------------------------------ |
| `blog-desktop-1.json`      | `593cc51eaac571b49e8065782bfc1b290f01d591a65128c446f0467db76c96a2` |
| `blog-desktop-2.json`      | `949b8e8934ab149f4500e4eb48ceb284d866db176ae90780d862a7892de1a405` |
| `blog-desktop-3.json`      | `b1533d062ede472cbe76af8a8a9f8bc855b889cc5890753f6fdef2ccd58887d3` |
| `blog-mobile-1.json`       | `0e9a1a2a23fe6e477694c78946ba10056cb425284dae7c10dc32f7b8e4672e6b` |
| `blog-mobile-2.json`       | `8703790f71632812f6bbd6b37b3a7c896b3ddd61e8263e505492c45ccd3a1f92` |
| `blog-mobile-3.json`       | `96557256cbf5c6207867b4c17f50009d51bac1ca0d7c0b6e87f812d6ff685a12` |
| `contact-desktop-1.json`   | `5835a923f9e73f3e3eca44a6d9d40619fd6caa4868e87818e1abfc7df77d37b6` |
| `contact-desktop-2.json`   | `65af235e8d427532dac7521188304b5945670b3fd2fb564a4ac500ac1a616634` |
| `contact-desktop-3.json`   | `c97a1b8a1766fea328cec3fe77fb0da9fac55d5608da045af607b5b93d71c723` |
| `contact-mobile-1.json`    | `d05cdf572b2a96b361c5de17c09a296c87f21a14d75d84c0d4e7cb9d033bbcfb` |
| `contact-mobile-2.json`    | `d14791eed64140f3f44d018409756ae3cc088d03c39de4e851f144155bb67a41` |
| `contact-mobile-3.json`    | `eca205ac240da91bd411bad1fe2be5d7a65df3965b79442551078daebdb5c055` |
| `home-desktop-1.json`      | `9b7cfa967d5a2ba2de4868e26dcc4427a2cf49eb3d75abc9751f77ae3430f177` |
| `home-desktop-2.json`      | `5f9a02bb50196ad1ad37059c6d66d30ede946202c71ce5f7d658d94907f74017` |
| `home-desktop-3.json`      | `f9e6f40118cd1cced5b9cdacbd095778e5e4ba39f826deb5c4b038de18297a53` |
| `home-mobile-1.json`       | `788c4db42b1e09da0376bc7136cb63f8628db8f4e695fb1bb8f6d5ae7ce78adf` |
| `home-mobile-2.json`       | `a2cceb66b0019cb2fbfb74929f333dd75590ed3e6d4cde3c5a140117b4dfa63a` |
| `home-mobile-3.json`       | `fe328a4627a4668ed43558ea3fb18b0f9d52cb549209b0978725d1d294ad60d9` |
| `product-desktop-1.json`   | `bc78987a9377fb6df7ef688e19a3b343f3ed6abb85bf790b6c9375f8b9a3fd8a` |
| `product-desktop-2.json`   | `d065d6873d7591a1f07e2f005926d89fe05474972787de58e20c19c3573a4f2d` |
| `product-desktop-3.json`   | `6bde1bebf2c087af0bae25880b60cfe9a149afa69130482c0263efe8b787147a` |
| `product-mobile-1.json`    | `be5f6d4b49f0abd08811b44cee949e7d2bfd6ef1bdb5ba030574797524551a00` |
| `product-mobile-2.json`    | `49915f495eca35e0d7f02812623a27987ee2d1d98f875e8990094ba414cd6685` |
| `product-mobile-3.json`    | `06ddc05e69d3a1bdcff36cd5437dde4a6ee504fc8d89eb824c49b16588954a9f` |
| `shop-desktop-1.json`      | `8d345169185a61139ab5346f3983ad012ac35dc2d8cb461dac9afb325463554c` |
| `shop-desktop-2.json`      | `7dd1bba81ce9453dc4166f1b656afc7af221161b99ed8bb468079739ec330290` |
| `shop-desktop-3.json`      | `a5dc14e19b213b2b0393f38fc2f9e51b19b09c4c2bf0ace9a5c0030bb13a8388` |
| `shop-mobile-1.json`       | `10c28afd47ad02f33a14f8e51daaf8d4c835faf1cb9654c80636cfb6ea8c9d88` |
| `shop-mobile-2.json`       | `c0e2e8825ea8f9474364902fb44753ab3a2523ef0fcfaf450d1cfa837d2e6a26` |
| `shop-mobile-3.json`       | `62d8c568e45fd2cec65b5086a5e86cba2f795d113346fcf95fc649379658db1d` |
| `gz/blog-mobile-1.json`    | `96a06d1e623eee879ff6499dbd3b9072de38fc6c6f3794746243726d15f234f1` |
| `gz/blog-mobile-2.json`    | `0a530c0b633e46d72107038164fff3a942ae19380760d40ab2a58268be7ca3d8` |
| `gz/blog-mobile-3.json`    | `8b471f04734ebecf1e3db9957b6f99814bdf42b5e74d46a3639e82ca87361f49` |
| `gz/contact-mobile-1.json` | `c0bb29aff747a471e219581f55b683931a463828066681249e8c8960b0a93054` |
| `gz/contact-mobile-2.json` | `5a6a0190f7bd5a5131b1dffb19f8bcd2c2a5695f57ea6d21942e248da90ed624` |
| `gz/contact-mobile-3.json` | `8dc9759e95b988641385e93c78e36165091d86e59a6c65f9ef9ea02d7408cc79` |
| `gz/home-mobile-1.json`    | `3eb5846c0a26dc257c5b6ae61c9ab7133b6df7541a47d1a6a99530242674130e` |
| `gz/home-mobile-2.json`    | `84311d419da75a6b59d60fe9b34a529b58631d0cb339b2e98460dfef94b18eef` |
| `gz/home-mobile-3.json`    | `eb8a486df4bb32582b77af4bf39e0d0442bbb8262de78074b80a6fac8d72581a` |
| `gz/product-mobile-1.json` | `4e63ec84c51a1a68e3d5026aec2b6a00ef4620ef03154c6cc2e98676e35e368d` |
| `gz/product-mobile-2.json` | `a7ff7042c162cadd3c71d1d5ca40e1175cb13b3838f6e82a509da737361b4603` |
| `gz/product-mobile-3.json` | `4ba7d7096d1ec87c6ea927d3a6ea309aa833e7ea16dcb4bda3b1f7839243add9` |
| `gz/shop-mobile-1.json`    | `2fa983a6f74f9b823c3dd320321f77b11322aa935a38464908304477a0d9a728` |
| `gz/shop-mobile-2.json`    | `4abc4e23d063a3ee0f7fa77b2f0a2ac3afcd7d482d94d7638b6fe3d0fa2aa444` |
| `gz/shop-mobile-3.json`    | `5122c14d26c1e96ad02a17200af9f44c27093e2fa136e62bb268d7048b3302b8` |

The medians in spec A.2 were computed from these reports with a small script that reads
each report's category scores and the audits `first-contentful-paint`,
`largest-contentful-paint`, `total-blocking-time`, `cumulative-layout-shift`,
`speed-index`, `total-byte-weight` and `network-requests` (script sha256
`04c0b6455404833ea7038139049199ddaf3013603c7e240cd4a38a7500b0c5b3`). Failing audits and
their nodes were read from the `-1` run of each page (A.1, A.2).
