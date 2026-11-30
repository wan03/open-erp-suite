# Sources: oca-replacements

Spec: `specs/oca-replacements.md`. Spec session `479fa475-c49d-4a6d-80b8-d79a7e902e7f`,
2026-11-30. Every source below was read on 2026-11-30 (UTC).

Hashes are sha256 of the bytes fetched: for git files, the file at the stated commit;
for local Community files, the file in the CI image; for web pages, the HTML as served
(web pages embed dynamic content, so their hashes will not reproduce, and are recorded
for completeness). Nothing was copied into the spec verbatim except module names,
version numbers, PR numbers, GitHub logins, and the one Odoo log line quoted in §7 of
the spec (which the implementation must match).

**Clean-room notes.** No Odoo Enterprise source, package, instance, trial or screenshot
was opened or searched for. Enterprise module technical names appear in the spec only
where Community 19.0's settings code names them (§2 below). Two OCA README files that we
read (`spreadsheet_oca`, `account_usability`) mention that they replace Enterprise
features; that is OCA's text and only the fact was used. Forbidden material encountered:
none.

## 1. Odoo public pages and documentation (allowed source §1.1)

### 1.1 Editions comparison page

| URL                                                           | sha256                                                             | What was taken                                                                                                                                                                                                                                                                 |
| ------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| <https://www.odoo.com/page/editions>                          | `dfc2a7788be93fdef66f4e9ad7e32cb9c33de37378ec77b0a9ad454ecf80b876` | Which apps and sub-features are marked Community or Enterprise (Accounting with its list, Barcode, Quality, PLM, Subscriptions, Rental, Amazon Connector, Spreadsheet; Website, eCommerce, Inventory, Sales as Community). Parsed from the check and cross icons of the table. |
| <https://www.odoo.com/pricing-plan> (redirects to `/pricing`) | not used                                                           | Fetched alongside, not relied on.                                                                                                                                                                                                                                              |

### 1.2 Odoo 19.0 user documentation

Read from the public documentation's source, `https://github.com/odoo/documentation`,
branch `19.0`, commit `13f99c07abf1448799bf31eb0930f729bfdad865` (2026-11-29). It is the
same content as `https://www.odoo.com/documentation/19.0/applications/…`, CC-BY-SA. Only
`content/applications/{finance,inventory_and_mrp,sales,websites,essentials}` was checked
out (sparse checkout); developer docs were not read. Used for _what each feature does_
and for the pages that state an Enterprise subscription is required (bank
synchronisation, the website import tool). No sentence was reused.

| File                                                                                                              | sha256                                                             |
| ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| `content/applications/finance/accounting/reporting.rst`                                                           | `3fcd1a233ffaee55eadf11c2181310a3e0f48001972a8ba346f74ccd8e11ef4c` |
| `content/applications/finance/accounting/reporting/customize.rst`                                                 | `a60e47c516a15c13f560665b565b72c7005bb2fb2d5a65b00e641c2714b1de93` |
| `content/applications/finance/accounting/reporting/budget.rst`                                                    | `b47ab0c02d8644719916084292f1b3181f001681ad80b12bc97ab255f8c58987` |
| `content/applications/finance/accounting/reporting/tax_returns.rst`                                               | `c8b460dca33912f47ffc71dca34a783004bacbd5c608b3dba76c79c1a383c277` |
| `content/applications/finance/accounting/reporting/year_end.rst`                                                  | `ddc9a54179832e01b0d502ad5f32bd4b99221eec5ed0a799ba2b2d1636d39095` |
| `content/applications/finance/accounting/reporting/annual-report.rst`                                             | `166245cf1f3484e6f0f4c359e6ac504ae760e8ea72f29d0db8bbd6d9af0a86be` |
| `content/applications/finance/accounting/bank/reconciliation.rst`                                                 | `00b07913dcb73b8e06e9904798c6b016c9a63d458d796e4f794ff64de2b5f5d8` |
| `content/applications/finance/accounting/bank/bank_synchronization.rst`                                           | `39ec597b1cc3705a71116e705b3c041028b2aa4be6a43398647802197fe25a01` |
| `content/applications/finance/accounting/bank/loans.rst`                                                          | `7b19820949e469834ae2e91983b6ddc6ced0a21963b51d4fc1ea1ccd9bfa9614` |
| `content/applications/finance/accounting/bank/foreign_currency.rst`                                               | `d2e1c4479da399fc379466788042d2db4a31c68973f30ee210bc785bbe5ea074` |
| `content/applications/finance/accounting/vendor_bills/assets.rst`                                                 | `5b4a6a2fe496af4612cd8f8a0034e05fccae9e0033238daad977d4f8aa7d8fd3` |
| `content/applications/finance/accounting/vendor_bills/deferred_expenses.rst`                                      | `8a3208439cfe9c099cab382b8dfee6ecb5f98888e61310171d3e37a47d44fc62` |
| `content/applications/finance/accounting/customer_invoices/deferred_revenues.rst`                                 | `492f0e4e514b87d0138463300e078e0cab462b376033f0dadc0e2e129d7d11e9` |
| `content/applications/finance/accounting/vendor_bills/invoice_digitization.rst`                                   | `8bd7b1d5cd7e218d86178715f613b6cb60d0bf809365e58353e2e6a02023b8a9` |
| `content/applications/finance/accounting/payments/follow_up.rst`                                                  | `8fb906d0c75c244f67071988fa4c453aab277f6a12f82d65609ceb7f7c560c6c` |
| `content/applications/finance/accounting/payments/batch.rst`                                                      | `f3ddd5736ce7805d935251e2edb78a6f59bd7079c67f340cb0354aa18a6fda36` |
| `content/applications/finance/accounting/payments/sepa_payments.rst`                                              | `3d528fc651e85df57fdc3cf3618da7ef88e674a2901bd558b1361a961e192537` |
| `content/applications/finance/accounting/get_started/consolidation.rst`                                           | `5d0dcc8998a0bfd9199c65a1be9b6cfd5a49a5ebd580295112b1cdd5283dd054` |
| `content/applications/finance/accounting/get_started/tax_units.rst`                                               | `a88016ff1ed1ac233e0465dd73bf032d9c7db8406fc5c11db4facbefc2d69c60` |
| `content/applications/finance/accounting/reporting/intrastat.rst`                                                 | `5792f40173df476a9cfc5a0198f872582dd5048a244c57e0b7ba6d0923116a6b` |
| `content/applications/finance/accounting/taxes/avatax.rst`                                                        | `03e870dead019f60211e8bc9aed839073eceb26e5e7880e942fff60b915d8e63` |
| `content/applications/inventory_and_mrp/barcode.rst`                                                              | `8ce1d85504eb8d3dc00a7a3c6f081e7aa849a07de0a22ee96b10f7d14aff1fea` |
| `content/applications/inventory_and_mrp/barcode/operations/scan_rfid.rst`                                         | `0b423b3c53ad16f4fdd03e1b1df81b2d66b1c164f421967f4722aacee1da378c` |
| `content/applications/inventory_and_mrp/quality.rst`                                                              | `154f2f029c5e48b7d2341f04fe5e04421376322a2b59a0112b2c885909b0c60d` |
| `content/applications/inventory_and_mrp/quality/quality_management/quality_control_points.rst`                    | `e34011f91dc75fb44158d138137eb0c24bc3cddf87f8a59c20c28f6021eb4a97` |
| `content/applications/inventory_and_mrp/manufacturing/workflows/use_mps.rst`                                      | `297db58dfdafdd284cc3c720e2e6713e61acd9f0bdd5170dc41790a051ad5a54` |
| `content/applications/inventory_and_mrp/plm.rst`                                                                  | `22241e041ea95bf48bf72c7f6d4373f0a6207f7348f67118faf491df98f87fd1` |
| `content/applications/inventory_and_mrp/inventory/inventory_valuation/landed_costs.rst`                           | `ded449b63af9768508d26bc3ec812238a092565f50d1970b190ca2d90b2c883a` |
| `content/applications/inventory_and_mrp/inventory/shipping_receiving/setup_configuration/third_party_shipper.rst` | `7272a97f82eab5b56bfaedfb66b56e398ac333afc736da8a81d4b13782f7b96c` |
| `content/applications/inventory_and_mrp/inventory/warehouses_storage/reporting/dashboards.rst`                    | `bee303365cc0dd0a815748fb99f4697257604267d355b7d3013dcc555164c7a9` |
| `content/applications/inventory_and_mrp/inventory/shipping_receiving/setup_configuration/dispatch.rst`            | `83609fe4d2eb73750a1af2ac80ee4258b3496efd5e4aa010b35595504506b221` |
| `content/applications/sales/subscriptions.rst`                                                                    | `d4dd956a11ff98cc93ab61d2bb66d38648c42eba9097081301bfd8b7584543a7` |
| `content/applications/sales/subscriptions/renewals.rst`                                                           | `d9f0a9d83d4005c3f9d979f9dc42dc62b226aa9872f192c4a4b4716318a32cfe` |
| `content/applications/sales/subscriptions/ecommerce.rst`                                                          | `3efa956363a6e03f0a831f39c2c9bf853979629e8ad9fdcbb50c0a873063ed94` |
| `content/applications/sales/rental.rst`                                                                           | `e7c742d3430f7e3647f1eac3c1b9534b19435048d0fba32ae9f651692bee41ed` |
| `content/applications/sales/rental/rental_orders/manage_deposits.rst`                                             | `3a6e31e668e43ab3199f900f8a148d63b38677196a8c3afef977d1f19e86768b` |
| `content/applications/sales/sales/commissions.rst`                                                                | `d691137e5eabbdbc3c9f2cc805cbeace1918001acc3669089f7dcdbce889d519` |
| `content/applications/sales/sales/amazon_connector.rst`                                                           | `a7ae89af2642c29917150758c46eeb2677e2530e9f06866ffd569b36fdabf421` |
| `content/applications/sales/sales/shopify_connector.rst`                                                          | `7729e52270cb219b03c1888a29278f13b43056604f47f166992884309aaa0f9a` |
| `content/applications/sales/sales/sales_quotations/pdf_quote_builder.rst`                                         | `4403808ecf5ad2b697f2829f62cce53742dbed2a9eaecaeb6fd01f737b46f40c` |
| `content/applications/websites/website/website_creation.rst`                                                      | `f01651cbf39e2752e1ee4be03797bca5dbce6c3d729c334822038041dfd3bf1a` |
| `content/applications/websites/ecommerce.rst`                                                                     | `a5e5bacf8561362d9fab59186574410c1e26a2895fb587342209a39d5938c247` |

What was taken, by page group: reporting pages: the list of reports, the report
designer, budgets (analytic and financial), the tax return and closing, year-end
closing. Bank pages: the reconciliation screen, bank feeds ("requires an Enterprise
subscription"), loans, foreign-currency revaluation. Vendor-bill pages: assets,
deferrals, digitisation. Payments pages: follow-ups, batch payments, SEPA. Get-started
pages: consolidation, tax units. Inventory pages: barcode app, RFID, quality, MPS
(manual demand forecast grid, suggestions only), PLM, landed costs, third-party
carriers, dashboards, dispatch. Sales pages: subscriptions (recurring plans, renewals,
eCommerce), rental (orders, pickup/return, deposits), commissions (plans by achievement
or target, per person or team, target frequency), Amazon and Shopify connectors, PDF
quote builder. Website pages: the import tool ("available only with an Odoo Enterprise
subscription") and the eCommerce index.

## 2. Odoo Community 19.0 source (allowed source §1.3)

The CI image's Odoo (`/opt/odoo`, `odoo/release.py` version_info
`(19, 0, 0, FINAL, 0, '')`, pip package `odoo` 19.0; not a git checkout, so no commit
hash). LGPL-3.

| File                                                    | sha256                                                             | What was taken                                                                                                                                                                             |
| ------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `addons/account/views/res_config_settings_views.xml`    | `3b3019cd49aa70abb3fc072ad4286d64ce80e74a9bb551432003f705008567d0` | Settings rendered with `widget="upgrade_boolean"`: currency rates, Intrastat, batch payments, SEPA direct debit, SEPA credit transfer, digitisation, QIF import, dynamic reports, budgets. |
| `addons/account/models/res_config_settings.py`          | `ba51bb86b4fa57338dc98a4ffa4461c1214a4b550cac40b884402484abc1e065` | The `module_*` fields behind those toggles and their labels.                                                                                                                               |
| `addons/base_setup/views/res_config_settings_views.xml` | `c878278db09044ed6ffdffefa9e9070546a8a9bb2e509e9b047ac1acd0976a7c` | Inter-company rules toggle.                                                                                                                                                                |
| `addons/stock/views/res_config_settings_views.xml`      | `69b66d242a074f7e01ea6074dd94485b6a9c8d8c5ed5dd321a11a4db75a5bae9` | Barcode, quality, carrier connector toggles.                                                                                                                                               |
| `addons/stock/models/res_config_settings.py`            | `7ae01aab8f7b8cb08c8fcddea6afe3bd0d8f2df22b3693fd254186be4efacf27` | Labels of those toggles (incl. DHL, FedEx, UPS, USPS).                                                                                                                                     |
| `addons/mrp/views/res_config_settings_views.xml`        | `54eb465c7cfc897d0f4d999275fef8ea8666f0ab2c2653ca22c57db2b10413ac` | Barcode, quality, worksheet, MPS toggles.                                                                                                                                                  |
| `addons/mrp/models/res_config_settings.py`              | `5c98d64f38fe361387cf1790a9a525c107d8d1783241c9d8dfff69bee5368892` | MPS and PLM labels.                                                                                                                                                                        |
| `addons/purchase/views/res_config_settings_views.xml`   | `f8144ddc9739cc74b4815e35a691244c7a07da8589a34e33c30c71cec02cad9e` | 3-way matching toggle.                                                                                                                                                                     |
| `addons/sale/wizard/res_config_settings_views.xml`      | `f227c8411aeae7a2bfa49f98b558b29fbd67ed20cb3f468dd6c58d68b7ada14f` | Commissions, Amazon, Shopee and carrier toggles.                                                                                                                                           |
| `addons/account/models/account_report.py`               | `ae55f38ab702b4f848897692435fa3d66e9e495d749abaa79cd1ccfa3465d5ce` | Community keeps report definitions (report, line, expression) but no viewer.                                                                                                               |
| `addons/spreadsheet_dashboard_sale/__manifest__.py`     | `196b3707d5e1ce27a1f6452f328b271bc9eb65a77f79523e1dfa77d9829f9dbb` | Sales dashboard is Community.                                                                                                                                                              |
| `addons/stock_landed_costs/__manifest__.py`             | `7fd4bb783d4d145a4867edeebfe81c7fa86f20cf018f4039b94c581ff0e6dda1` | Landed costs are Community.                                                                                                                                                                |
| `addons/sale_pdf_quote_builder/__manifest__.py`         | `06fb71e21d9b17895c63eb48cdfe1ca6d9b6e0fe9b42edfe78753573a84dcb2c` | PDF quote builder is Community.                                                                                                                                                            |
| `addons/website_sale/models/product_feed.py`            | `c0e58c7ad1980d68ffcac7a4679e113f0bc913f10dfb6d8c4a755720dfeb63fe` | Google Merchant Center feed is Community.                                                                                                                                                  |
| `addons/stock_picking_batch/__manifest__.py`            | `07ecf0f14bd4c361bf5d203c49abf76d52136acfcda25807a32bf24305804749` | Batch and wave transfers are Community.                                                                                                                                                    |

Also read, without a hash: the list of the 646 addons in `/opt/odoo/addons`, to confirm
that no Community addon provides each listed feature, and the dashboard names in
`addons/spreadsheet_dashboard_*/data/*.xml`.

## 3. OCA source (allowed source §1.3)

Each repository `https://github.com/OCA/<repo>` was cloned (`--filter=blob:none`) and
its `19.0` branch checked out; `18.0` was checked out in a separate worktree. A script
read every `__manifest__.py` (name, version, `license`, `installable`,
`development_status`, `maintainers`, `depends`, `external_dependencies`) and
`git log -1 -- <module>` for last activity. Module READMEs (`readme/DESCRIPTION.md`,
`USAGE.md`, `CONFIGURE.md`) were read for the modules the spec describes; some code was
read to confirm behaviour (`account_credit_control` level computation modes,
`account_asset_management` profile options, `commission_oca` commission types,
`subscription_oca` recurring total, `currency_rate_update` providers, the `odoo.tests`
imports of `website_sale_resource_booking`). The same checkouts were the addons path of
the install test (spec §7).

Repositories with no module on 18.0 or 19.0: `account-consolidation` (fetched 12.0–17.0
to find the newest release: 14.0), `vertical-rental` (16.0 and 17.0 fetched), `wms`,
`connector-ecommerce`, `website-themes`, `stock-weighing` (19.0 empty; 18.0 has
modules), `stock-logistics-shopfloor` and `shopfloor-app` (19.0 empty). Repositories
that do not exist under OCA: `account-move-import`, `quality`, `rental`,
`connector-amazon`, `account-tax`, `account-asset`.

### 3.1 `19.0` commits read

| Repository                   | Commit                                     | Commit date |
| ---------------------------- | ------------------------------------------ | ----------- |
| account-analytic             | `5dba106a728dc8a04af26ab65664a1d9fd7c7e2f` | 2026-11-26  |
| account-budgeting            | `eb60deecc285a04ae026beba49ed702c6dbb9783` | 2026-11-11  |
| account-closing              | `bfdc7b0496fc6d07a113fd8788f281d63e4efc8a` | 2026-11-20  |
| account-consolidation        | `38c5cc7b0d57076bae05303416d53e39badaee57` | 2025-09-30  |
| account-financial-reporting  | `cb29a0138464ee2d0fb5cce410059b72b94a9e7d` | 2026-11-21  |
| account-financial-tools      | `0572ec7ee2427a5bff90ffe82e7f526d6d5c7283` | 2026-11-26  |
| account-fiscal-rule          | `ddf1dfa3b9956b72df331a2b486b7584102c807a` | 2026-10-21  |
| account-invoice-reporting    | `79bd733123c25c61bcd8dfb507312d1356ae294f` | 2026-11-12  |
| account-invoicing            | `005e515cc69df9a75a5f95b378f1ebb0ff99298d` | 2026-11-19  |
| account-payment              | `8b4bde6b7664d945fc630b4b42afc522c456c8b5` | 2026-11-18  |
| account-reconcile            | `fa7be059a06dc87a2df84926b40183a77e409ece` | 2026-11-11  |
| bank-payment-alternative     | `8738c44e322afbd652e11f09f5c1b911dfac54d7` | 2026-11-17  |
| bank-payment                 | `b5d4fbf7095f41c547e517954763f21a6892ca57` | 2026-11-15  |
| bank-statement-import        | `813d49470afcd0422672d9a818ef73e3ae232dfc` | 2026-11-26  |
| brand                        | `a89a1c273bf8c3b3127092b36f2f6f64c997b35a` | 2026-11-15  |
| calendar                     | `1d6bd36b91963a13b8ed6dd1ca17dc059f624eaf` | 2026-11-11  |
| commission                   | `6b493c9754720631f51e6f95f0ef5dc2b94764cd` | 2026-11-24  |
| connector-ecommerce          | `1d286657afd17abfd0d140b40b3d639cfa9bbcd2` | 2025-09-30  |
| contract                     | `1a40b768513122083e4be399ad12aee3c1ca573c` | 2026-11-27  |
| credit-control               | `dc20cc4b5437397d7f04ff3aa6cf2bda31f3d552` | 2026-11-26  |
| currency                     | `ec7e09510afd3d504604b83e38c9b07be6ec7aea` | 2026-11-11  |
| ddmrp                        | `37d72103eee5c5c40bed3047fb099a44f770b4ab` | 2026-11-20  |
| delivery-carrier             | `b6258c720a02b43676214507c5e2e091f1f93f49` | 2026-11-12  |
| e-commerce                   | `1c2ab1b604e24d2b79d8f71e1e906e5ae4d93793` | 2026-11-18  |
| edi-framework                | `a12e52c8079ce8683ea0caebddfb4afbd6f1db10` | 2026-11-27  |
| edi                          | `7d74698040abc18b265987a598e4af6f53b66b56` | 2026-11-28  |
| intrastat-extrastat          | `caaf18f7b7460d1c49916056fa7a79e0444bf18b` | 2026-11-09  |
| knowledge                    | `99c47633028ead430f0a56e12cd7730beefca9b0` | 2026-11-27  |
| management-system            | `f99470ad08fc196eab4b0edb567471d638455532` | 2026-11-25  |
| manufacture-reporting        | `ef6afd4b7ad625eb9dd3870f8f14301144e03176` | 2026-10-27  |
| manufacture                  | `d59454fa89c2b8e78422092123e21490eff248a3` | 2026-11-25  |
| mis-builder                  | `e8e7e927c2c5553cf10a60129293cc6b9a7c5fc8` | 2026-11-20  |
| multi-company                | `e77ac1ed1ff2ec6a4ea6edf719ee19b41fe9a15b` | 2026-11-27  |
| product-attribute            | `f2d6aea4fc10c077922989d2f16a74a442bd9f34` | 2026-11-27  |
| product-pack                 | `3d3af232f6be497f277013ad8a0e1c1b0922bbcd` | 2026-11-05  |
| product-variant              | `1e5ca790f1de6c4e732119d63d2d0ac253c85bc3` | 2026-11-27  |
| purchase-workflow            | `c03d8253e21c8dd948681c83f77b8b0492807fcc` | 2026-11-27  |
| reporting-engine             | `e6a79d3e5821b5b6463427ffb26df0f64b3bb95c` | 2026-11-25  |
| sale-promotion               | `7ba5f05992245b72863639c052d85ebb1b6ef589` | 2026-11-26  |
| sale-reporting               | `b113056c8fe23322ab16753bf943e2be9139fd21` | 2026-11-12  |
| sale-workflow                | `d615076dcf60f1e92d519e4f19ee1a6e0528a26f` | 2026-11-27  |
| server-ux                    | `0e1041b9820b85ddf10db9aec063e05470251607` | 2026-11-27  |
| shopfloor-app                | `592dc5d2bf9dca6d3308ecbac601b3395792a3ce` | 2025-09-30  |
| spreadsheet                  | `e9206c945d05764998aeb0b8ff2a0783d331401e` | 2026-11-11  |
| stock-logistics-availability | `f6f0272389a8c1d1aa900f3010f23f46c5a81013` | 2026-10-29  |
| stock-logistics-barcode      | `e57881ba6f5819904b14124bcd0dd498c8fc6bbe` | 2026-11-11  |
| stock-logistics-reporting    | `501706a53c3d78f3757bfd11b7161df4eae31085` | 2026-11-11  |
| stock-logistics-shopfloor    | `e7400737eb5a20d7bc532b3cac0b6f0ab60da074` | 2026-01-16  |
| stock-logistics-tracking     | `aae1e6f2c5aee95133ecf9ad74dc2228f3537de2` | 2026-11-17  |
| stock-logistics-transport    | `34fbbe91c54f3378a09b6fa82919faee2eba3139` | 2026-11-26  |
| stock-logistics-warehouse    | `c2fc6261228e444730ab08fcfdcf5ff285f601f5` | 2026-11-26  |
| stock-logistics-workflow     | `21d67952dfc4f24b79005a658a3d03c61cce9c49` | 2026-11-26  |
| stock-weighing               | `cebc24efb9ac5a4491492c62af0ff56dd88c72e5` | 2026-11-12  |
| vertical-rental              | `34c9039c35ae17992b2e06bba4ef3cbf68b7da9b` | 2025-09-30  |
| web                          | `3aba25158f6f3a232be08fe595efa8a3fd61e95b` | 2026-11-25  |
| website-cms                  | `96c9d499e8218a8ae4f9f81d991288f723dc39ee` | 2026-10-20  |
| website-themes               | `05f31664ead1408be76cc1e29058551cbd696bba` | 2025-09-30  |
| website                      | `d8318b7f0f55e84dc4b73e8f2e3ac87985097d74` | 2026-11-11  |
| wms                          | `c6c9534a782d44b052cffabec927f239054de6ac` | 2026-01-16  |

### 3.2 `18.0` commits read

| Repository                   | Commit                                     |
| ---------------------------- | ------------------------------------------ |
| account-analytic             | `6660ae9f9d0687873648feb642cce79f96fd4f79` |
| account-budgeting            | `87938395b996a636606c0852d16679c81f4e1803` |
| account-closing              | `43a4e0b05e0a593bc1bf6d420fbcb2197786378d` |
| account-consolidation        | `85a1fd4d7b80a7accadbb12e9e0e0fd9775ce67b` |
| account-financial-reporting  | `b9e032f3cec91d37f91909facb48200b9a557de0` |
| account-financial-tools      | `441393a81629d30bda8ad54b53cbfea4fd1ae810` |
| account-fiscal-rule          | `69fd78de5a2d37a2141a8848071714af0000cdf2` |
| account-invoice-reporting    | `9af1bdc72a9f2ad106cf7114f676754dff5d76ff` |
| account-invoicing            | `64719f52cdb6a0efd8c03dae425a3162ca884c03` |
| account-payment              | `c33de7f2b923cb5f0308098b616f3dc049cfbf97` |
| account-reconcile            | `243dc189d21d1b132d7d92cc2dfe5c3e2700b00f` |
| bank-payment-alternative     | `2120e329ff2ff66f4ef8adfe67c53cb586816162` |
| bank-payment                 | `24ba2409a0be5fc9338c2d800f04aa7846808745` |
| bank-statement-import        | `4114bfc4d2e8b49de6fef05b4af8cf022af13a4f` |
| brand                        | not read (only 19.0 used)                  |
| calendar                     | not read (only 19.0 used)                  |
| commission                   | `82e5e2cd2e1c8db1455b28f4a9a881f1d99bd006` |
| connector-ecommerce          | `7d9c0ea9f260a1b7998697befaa4f72a89a82572` |
| contract                     | `25c98e37a620e3386fbb934f300c4e1f8e736600` |
| credit-control               | `a051ce14bec4e9bd7a18bd42b05529c61d367ccb` |
| currency                     | `e7d64f88733c085767b5be656e1ff96297a3e8b9` |
| ddmrp                        | `bb203b5efb4275e99fdfbb6e307efb5db07afe85` |
| delivery-carrier             | `7145daee8136536209a17396c6ed72a992e85815` |
| e-commerce                   | `272a2abf0bc4e58db4cdb665b17d763823aeb93e` |
| edi-framework                | `5e35d02ab3d9c5ea58acb9cb9441f40c89e0185d` |
| edi                          | `adae9b566e27acb4320ae2ffe970e07e5c35a47e` |
| intrastat-extrastat          | `82dcb88fe66f6d311066b6a1536e4fbf4fe2622c` |
| knowledge                    | `792591682ff21f835baa0410e0b37daa60be1067` |
| management-system            | `fd91bec97f1817e1163d9c4fc52f26f8a6695546` |
| manufacture-reporting        | `d1c5609b6831bf2f5a2d582f9547255142c9e17b` |
| manufacture                  | `8dcc74544aa0b54848842ebff1cdb2a64fd2a184` |
| mis-builder                  | `62a6c83934181a5271656b3c246bc875b865cf6b` |
| multi-company                | `7c5d834cb049a68cfea0e3a3b7409da1702e05dc` |
| product-attribute            | `e98f5ccb240e011dead8d8bbe792eaa9f981b261` |
| product-pack                 | `ffa5b3546bdc4d624d672e24b42b8504445ea2fb` |
| product-variant              | `1f49cb803f837d94e429d096dac518f8da71d403` |
| purchase-workflow            | `c9fc7f286537db9f220e3bdeb7107b99c4da07c0` |
| reporting-engine             | `328722f98600335e86a2ca5510d2203d3963cedd` |
| sale-promotion               | `15747246843bd170ea364e825c61b380c2df55df` |
| sale-reporting               | `5ea7741ffed8f7bc830de8a7f8b18cd5ef74d6f7` |
| sale-workflow                | `eb68706a5a4cca55ae7d0fc06081f2f4a82811f1` |
| server-ux                    | `2391852f5cb7f048ac827e1200c588fe12517f2a` |
| shopfloor-app                | `403b01608af3e802026090ed6a55c7c5aef2d619` |
| spreadsheet                  | `0fc9648999ba0e251e4290b5b86bd2cc16b41f01` |
| stock-logistics-availability | `9358076ef4fe42ce56fed79abf1abbdf6d939716` |
| stock-logistics-barcode      | `9060d16496922a461a47bd04ce5b65bb364e7e8f` |
| stock-logistics-reporting    | `0981dec05b56233a06b8fc8a0e36b8117f27fb83` |
| stock-logistics-shopfloor    | `1d43e626cd51305efee25adf931000c82a70a2b3` |
| stock-logistics-tracking     | `039260029a39594370565246afed8936404bde61` |
| stock-logistics-transport    | `f42e24ffaf065a7e5d8f745320d6e9836d2defea` |
| stock-logistics-warehouse    | `0bb42250005a26e4fadfa05fbb2cf6207bc081c2` |
| stock-logistics-workflow     | `f8d32bd6aa2748febb8e3902bcf458e6b14a7ff6` |
| stock-weighing               | `6dca281401dfa6c8d29d59739f65674786e304e9` |
| vertical-rental              | `f5d3f1a7d7080a1fa40d7c233205cc41e4f3dca9` |
| web                          | `043e7e2125cb86a095a7644d613a8ed0939ae76a` |
| website-cms                  | `d8fdc92a6c7f236c9d97d39ab702711c8abb930c` |
| website-themes               | `99a40371edb29dfcc71743d80f3cc2bdd7188d4f` |
| website                      | `3fce1131bb9b6055769676fdefa5f0d98ff21a70` |
| wms                          | `fcb1718ef8e498e1fb87fb2dbc48d5ad90473046` |

## 4. PyPI (OCA's published packages)

`https://pypi.org/pypi/odoo-addon-<module>/json` (underscores as hyphens) for every OCA
module in the combined closure of the four profiles, the optional add-ons and
`website_sale_resource_booking`. What was taken: the newest 19.0 release that has files,
and its upload date. These are the pins of spec §5 and the "released" test of R6. The
JSON is dynamic, so no hash is recorded.

| Module                                        | Newest 19.0 release | Uploaded   |
| --------------------------------------------- | ------------------- | ---------- |
| `account_asset_management`                    | 19.0.1.0.5.5        | 2026-11-20 |
| `account_budget_oca`                          | 19.0.1.1.0.8        | 2026-11-12 |
| `account_check_deposit`                       | 19.0.1.0.1.2        | 2026-11-12 |
| `account_commission_oca`                      | 19.0.1.0.2.4        | 2026-11-25 |
| `account_credit_control`                      | 19.0.1.0.2.4        | 2026-11-26 |
| `account_financial_report`                    | 19.0.0.0.27.5       | 2026-11-12 |
| `account_financial_risk`                      | 19.0.1.0.2.3        | 2026-11-17 |
| `account_fiscal_year`                         | 19.0.1.0.1          | 2026-11-10 |
| `account_fiscal_year_closing`                 | 19.0.1.0.2          | 2026-11-20 |
| `account_invoice_constraint_chronology`       | 19.0.1.0.1.2        | 2026-11-12 |
| `account_invoice_overdue_reminder`            | 19.0.1.0.0.2        | 2026-11-26 |
| `account_invoice_start_end_dates`             | 19.0.1.0.0.6        | 2026-07-01 |
| `account_journal_lock_date`                   | 19.0.1.0.0.4        | 2026-11-12 |
| `account_lock_date_update`                    | 19.0.1.0.0.3        | 2026-11-12 |
| `account_move_template`                       | 19.0.1.0.1.1        | 2026-11-12 |
| `account_netting`                             | 19.0.1.0.0.8        | 2026-11-12 |
| `account_payment_base_oca`                    | 19.0.1.1.0.4        | 2026-11-18 |
| `account_payment_batch_oca`                   | 19.0.2.2.0.3        | 2026-11-18 |
| `account_payment_method_base`                 | 19.0.1.0.0.4        | 2026-06-19 |
| `account_reconcile_oca`                       | 19.0.1.1.3.3        | 2026-11-12 |
| `account_statement_base`                      | 19.0.1.0.1.3        | 2026-11-12 |
| `account_statement_import_base`               | 19.0.1.0.0.10       | 2026-11-12 |
| `account_statement_import_file`               | 19.0.1.0.0.7        | 2026-11-12 |
| `account_statement_import_file_reconcile_oca` | 19.0.1.0.0.6        | 2026-11-12 |
| `account_statement_import_sheet_file`         | 19.0.2.0.3.4        | 2026-11-12 |
| `account_statement_import_sheet_file_xlsx`    | 19.0.2.0.0.3        | 2026-07-08 |
| `account_tax_balance`                         | 19.0.1.0.3.5        | 2026-10-22 |
| `account_usability`                           | 19.0.1.1.0.5        | 2026-11-20 |
| `barcodes_generator_abstract`                 | 19.0.1.0.0.9        | 2026-08-26 |
| `barcodes_generator_product`                  | 19.0.1.0.0.2        | 2026-03-11 |
| `commission_oca`                              | 19.0.2.1.1.4        | 2026-11-25 |
| `contract`                                    | 19.0.1.7.1.4        | 2026-11-28 |
| `contract_line_successor`                     | 19.0.1.0.2          | 2026-11-11 |
| `contract_sale`                               | 19.0.1.0.0.4        | 2026-07-26 |
| `contract_termination`                        | 19.0.1.0.2          | 2026-11-11 |
| `currency_rate_update`                        | 19.0.1.0.1.12       | 2026-11-12 |
| `date_range`                                  | 19.0.1.0.3.2        | 2026-11-12 |
| `mis_builder`                                 | 19.0.1.2.2.3        | 2026-11-12 |
| `mis_builder_budget`                          | 19.0.1.0.1          | 2026-07-20 |
| `mis_builder_cash_flow`                       | 19.0.1.0.1          | 2026-11-10 |
| `mrp_multi_level`                             | 19.0.1.0.5.4        | 2026-09-15 |
| `mrp_multi_level_estimate`                    | 19.0.1.0.0.2        | 2026-07-20 |
| `mrp_warehouse_calendar`                      | 19.0.1.0.0.8        | 2026-07-15 |
| `partner_statement`                           | 19.0.1.1.1.1        | 2026-11-22 |
| `product_brand`                               | 19.0.1.0.0.6        | 2026-11-12 |
| `product_contract`                            | 19.0.2.0.1.1        | 2026-11-26 |
| `product_multi_barcode`                       | 19.0.1.0.1.1        | 2026-11-12 |
| `purchase_reception_status`                   | 19.0.1.0.0.7        | 2026-10-26 |
| `purchase_stock_picking_invoice_link`         | 19.0.1.0.0.2        | 2026-07-10 |
| `quality_control_oca`                         | 19.0.1.0.0.9        | 2026-11-12 |
| `quality_control_stock_oca`                   | 19.0.1.0.0.2        | 2026-11-19 |
| `report_xlsx`                                 | 19.0.1.0.4.2        | 2026-11-12 |
| `report_xlsx_helper`                          | 19.0.1.0.0.4        | 2026-11-12 |
| `resource_booking`                            | 19.0.1.0.2          | 2026-11-11 |
| `sale_commission_oca`                         | 19.0.1.0.1.6        | 2026-11-12 |
| `sale_financial_risk`                         | 19.0.1.0.1.2        | 2026-11-12 |
| `sale_order_report_product_image`             | 19.0.1.0.0.4        | 2026-11-05 |
| `sale_report_salesman`                        | 19.0.1.0.0.2        | 2026-08-25 |
| `sale_resource_booking`                       | 19.0.1.0.0.3        | 2026-11-11 |
| `sales_team_invoiced_target_report`           | 19.0.1.0.0.3        | 2026-09-26 |
| `spreadsheet_dashboard_oca`                   | 19.0.1.1.1.4        | 2026-11-12 |
| `spreadsheet_oca`                             | 19.0.1.1.0.5        | 2026-11-12 |
| `stock_analytic`                              | 19.0.1.0.0.7        | 2026-11-20 |
| `stock_available`                             | 19.0.1.0.2          | 2026-10-29 |
| `stock_inventory`                             | 19.0.1.2.1.1        | 2026-11-27 |
| `stock_inventory_discrepancy`                 | 19.0.1.0.1          | 2026-11-04 |
| `stock_landed_costs_purchase_auto`            | 19.0.1.0.2.3        | 2026-11-13 |
| `stock_location_lockdown`                     | 19.0.1.0.0.2        | 2026-10-26 |
| `stock_move_location`                         | 19.0.1.0.1          | 2026-11-12 |
| `stock_picking_batch_extended`                | 19.0.1.0.1          | 2026-11-04 |
| `stock_picking_invoice_link`                  | 19.0.1.1.0.1        | 2026-11-13 |
| `stock_picking_report_valued`                 | 19.0.1.0.1.1        | 2026-11-12 |
| `stock_warehouse_calendar`                    | 19.0.1.0.0.8        | 2026-07-10 |
| `subscription_oca`                            | 19.0.1.1.5.3        | 2026-11-28 |
| `web_calendar_slot_duration`                  | 19.0.1.0.0.2        | 2026-03-18 |
| `web_ir_actions_act_multi`                    | 19.0.1.0.0.2        | 2026-05-18 |
| `website_google_tag_manager`                  | 19.0.1.0.0.5        | 2026-11-12 |
| `website_sale_b2x_alt_price`                  | 19.0.1.1.0          | 2026-09-30 |
| `website_sale_cart_expire`                    | 19.0.1.0.0.2        | 2026-03-19 |
| `website_sale_hide_price`                     | 19.0.1.0.0.8        | 2026-11-12 |
| `website_sale_product_brand`                  | 19.0.2.3.2.2        | 2026-11-12 |
| `website_sale_product_minimal_price`          | 19.0.1.1.4          | 2026-09-30 |
| `website_sale_require_legal`                  | 19.0.1.0.2          | 2026-08-20 |
| `website_sale_resource_booking`               | 19.0.1.0.1          | 2026-09-15 |
| `website_sale_stock_available`                | 19.0.1.0.2.2        | 2026-11-07 |
| `website_sale_vat_required`                   | 19.0.1.0.1          | 2026-09-28 |
| `website_sale_wishlist_keep`                  | 19.0.1.0.1          | 2026-09-14 |

## 5. GitHub public search API (OCA pull requests)

`https://api.github.com/search/issues?q=repo:OCA/<repo>+is:pr+is:open+base:19.0&per_page=100&page=<n>`,
unauthenticated, for each repository of §3, on 2026-11-30 between 07:15 and 07:40 UTC.
There were 968 open PRs against 19.0 in total, 502 modules with a migration PR (title
containing "MIG" or "migration"; module taken from the `mod:` label or else from the
title). What was taken: the PR number and last-update date of each "PR #n" in the spec.
sha256 of the concatenated per-file hashes of the 58 JSON responses:
`0e9bf0e576291173d860daea0f88cf7067fa40683f8b56e613bd865e5240210e` (dynamic, will not
reproduce). Each PR cited can be opened at `https://github.com/OCA/<repo>/pull/<n>`.

## 6. Tools used for the install test (not dependencies of anything)

Installed in scratch directories outside the repository:

| Tool                                                | Version                                                                                                                                                       | Source | Licence                              | Use                                                                                                                                 |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ | ------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------- |
| `pgserver` wheel (bundles PostgreSQL 16.2 binaries) | 0.1.4, `pgserver-0.1.4-cp310-cp310-manylinux_2_17_x86_64.manylinux2014_x86_64.whl`, sha256 `cb0e711e257dbfa2681d78c0bd789dd81753bc28c207889dcefa8f80706f3fed` | PyPI   | Apache-2.0 wheel; PostgreSQL licence | Only its `initdb`, `pg_ctl` and `postgres` binaries were run, to start a scratch server on 127.0.0.1:5433 (no `pg_trgm` extension). |
| `python-barcode`                                    | 0.16.1                                                                                                                                                        | PyPI   | MIT                                  | External dependency of `barcodes_generator_abstract`.                                                                               |
| `cssselect`                                         | 1.5.0                                                                                                                                                         | PyPI   | BSD-3                                | External dependency of `resource_booking`.                                                                                          |
| `openupgradelib`                                    | 3.13.7                                                                                                                                                        | PyPI   | AGPL-3                               | External dependency of `account_usability`.                                                                                         |
| `pre-commit`                                        | 4.6.2                                                                                                                                                         | PyPI   | MIT                                  | Running the repository's hooks on the two spec files.                                                                               |

## 7. General knowledge (allowed source §1.6)

The usage marks (H/M/L/n/a) and the ranking in spec §6 are our own judgement of small
and medium Dominican businesses. No external source was used for them.
