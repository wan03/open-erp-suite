# Sources: account_bill_receipt_match

Spec: `specs/account_bill_receipt_match.md` (modules `account_bill_receipt_match` and
`account_bill_receipt_match_payment_batch`), issue #84 (survey item P6). Spec session
`fc14a61b-6f9f-406b-8cb2-5f253ce8ecb3`. Everything below was read on 2026-11-30 (UTC).

Hashes are sha256 of the bytes fetched: the file as stored in git for repository files,
the file as installed for local Community files, and the raw HTML for web pages. Git
commits are given by full SHA. Nothing was copied verbatim except technical identifiers
the spec must name (model, field, method, selection value, group, decimal-precision and
XML-id names; version numbers).

No Odoo Enterprise source, Enterprise or Online database, or proprietary module was
searched for, opened or used. No forbidden material was encountered. Community's
Purchase settings name an Enterprise module (`module_account_3way_match`, an upgrade
toggle). That name was only seen in Community's own settings file, and its source was
not looked for. Odoo's documentation page was read for what the feature does. None of
its sentences, labels or examples were reused: the spec's labels, states, defaults and
examples are our own.

## 1. OCA repositories (allowed source §1.3)

Each was cloned read-only with `git clone --depth 1 -b 19.0`. For older branches,
`git fetch --depth 1 origin <branch>` was used, and only the module list and the files
named below were read.

| Repository                                                                                                               | Ref            | Commit                                                                                 | What was taken                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------ | -------------- | -------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| OCA/purchase-workflow                                                                                                    | `19.0`         | `c03d8253e21c8dd948681c83f77b8b0492807fcc`                                             | `purchase_reception_status`, `purchase_reception_status_line` (below); the 19.0 module list (no matching module). |
| OCA/purchase-workflow                                                                                                    | `17.0`, `18.0` | `25e2a29cd96ff388eecbfa1623dc32f27649a1f7`, `c9fc7f286537db9f220e3bdeb7107b99c4da07c0` | Module lists only (name clash check; no bill-against-receipt module).                                             |
| OCA/bank-payment-alternative                                                                                             | `19.0`         | `8738c44e322afbd652e11f09f5c1b911dfac54d7`                                             | `account_payment_batch_oca` (below).                                                                              |
| OCA/account-invoicing                                                                                                    | `19.0`         | `005e515cc69df9a75a5f95b378f1ebb0ff99298d`                                             | Module list: no payment-block module on 19.0.                                                                     |
| OCA/account-invoicing                                                                                                    | `17.0`         | `593b1704865dfc19107b375dca2ba86ea64b41b6`                                             | `account_invoice_block_payment`, `account_invoice_blocking` (below), as prior art.                                |
| OCA/account-invoicing                                                                                                    | `16.0`, `18.0` | `24499a610654d7c9faa48ae5feb648da55f33c17`, `048d8af28acee0727ed3fafc87437ae9e6bb8f14` | Module lists only.                                                                                                |
| OCA/account-payment, OCA/bank-payment, OCA/stock-logistics-workflow, OCA/account-financial-tools, OCA/purchase-reporting | `19.0`         | (HEAD at clone time)                                                                   | Module lists only, to check names (no `*receipt_match*` module, no clash).                                        |

### 1.1 `purchase_reception_status` (purchase-workflow 19.0, AGPL-3, 19.0.1.0.0)

| File                                      | sha256                                                             | What was taken                                                                                                     |
| ----------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------ |
| `__manifest__.py`                         | `e2f732e9866dc28386dc614329cdb2ab9e233bf618ec6c71357c8910ba982834` | Version, licence, `depends: purchase_stock` (spec §0, §0.1).                                                       |
| `models/purchase_order.py`                | `86f17887666591603886ebae5ade8b0ac23180998670e1aa37b1ab0baaaad5de` | `receipt_status` values and computation, `force_received` and its meaning, precision "Product Unit" (§0, R5, R34). |
| `readme/DESCRIPTION.md`                   | `c141e6aab538ec03e35d1704b786fd730aefab776b9fd0066d753048aa4d99ce` | Purpose of the module (§0).                                                                                        |
| `readme/USAGE.md`                         | `5ec79773fd55c6648562d17bfa06afe3ef4e8d8501c8dc5b684c77af4c4eeef3` | `force_received` editable by purchase managers on locked orders (R5, test 8).                                      |
| `views/purchase_order.xml`                | `1fcfc60d07b4b32daaca2dbba5a6053c9e87f226ef2506a91bc4889fe061914b` | Where the fields show (§0).                                                                                        |
| `tests/test_purchase_reception_status.py` | `57d67e4cdb3b7fa6034888ef3322f6fdb1224261e79f04330de4475a8b7b42fa` | How tests set up a forced order (lock, then set) (test 8).                                                         |

### 1.2 `purchase_reception_status_line` (purchase-workflow 19.0, AGPL-3)

| File                            | sha256                                                             | What was taken                                                                                          |
| ------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| `__manifest__.py`               | `6bc64ab5f5893276f77e46aaeeb8455deb82d70754534fe47de14b49d361a2a5` | Existence of line-level forcing (Out of scope).                                                         |
| `models/purchase_order_line.py` | `9e3b4985e3e124f328ae0a0be01caad11f010c782ca0c543a9bb293571cd064b` | Line-level `receipt_status`/`force_received`; reads precision "Product Unit of Measure" (Out of scope). |

### 1.3 `account_payment_batch_oca` (bank-payment-alternative 19.0, AGPL-3, 19.0.2.2.0)

| File                                    | sha256                                                             | What was taken                                                                                                       |
| --------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| `__manifest__.py`                       | `466d69a01295cef9857d60a71992ea1c4f67cef15ce0a12098d0b2e448130ec2` | Version, licence, dependencies, `excludes: account_payment_order` (§0, Out of scope).                                |
| `models/account_move.py`                | `8d087ae2e0e46a88281dc571a593919042571d4ed14c5de1e1a7e8cb98877396` | `create_account_payment_line` checks and behaviour (draft order reuse, messages), `payment_order_ok` (R45, test 20). |
| `models/account_move_line.py`           | `75f4cb4fccf485c7e3af308605b81c4255ca09c5c7c10aaff3fe1634f7e7a85b` | `payment_line_ids`, `create_payment_line_from_move_line` (R48).                                                      |
| `models/account_payment_line.py`        | `514fb54dfd1cd9e6a62501ba01c605a0819d4021451e88633263248c8a4b10bc` | Payment line fields (`move_line_id`, `name`, `state`), draft-to-open checks (R48, R49).                              |
| `models/account_payment_order.py`       | `11e1c575484a4a690d308ce28b1df724c8b247c99f77c70eb1b9a8124328abc2` | Order states (draft, open, generated, uploaded, cancel), `draft2open` creating payments and lots (R49, R50).         |
| `wizard/account_payment_line_create.py` | `36a6e4a24d41583549a16cefecbee63157eed077761ec2e3a46e5d735a96685f` | `_prepare_move_line_domain` (candidate lines, existing `payment_state` filter), `create_payment_lines` (§0, R47).    |
| `views/account_move.xml`                | `95f193e8b87f4a5299babcc8ce3221b8fc1994e1e2c57398660653458f52e974` | The "Add to Payment Order" button and its visibility conditions (R46).                                               |
| `readme/USAGE.md`                       | `80dc04a5c127772e097d9a9b0d0a641734032a86e743fc6f873a1bf4726331bc` | Ways bills enter orders (§0).                                                                                        |

### 1.4 Prior art in account-invoicing 17.0 (AGPL-3)

| File                                                  | sha256                                                             | What was taken                                        |
| ----------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------- |
| `account_invoice_block_payment/__manifest__.py`       | `434d3d1999b3efc6a56eddbf1670bc3dafa86150779965002f14e53c4c3d4b90` | Existence, version and licence (§0).                  |
| `account_invoice_block_payment/readme/DESCRIPTION.md` | `64de11cf927cba22ed7ff8ab54bee5c8421e710fe4a22af04f859caf3d6113f9` | A manual flag that refuses payment registration (§0). |
| `account_invoice_blocking/__manifest__.py`            | `d7097b2136629d77584d00340203f07d80604abee437bff155798ef055b619a0` | Existence, version and licence (§0).                  |
| `account_invoice_blocking/readme/DESCRIPTION.md`      | `37aacb3b86546fff511ae4611d17d33ca21906bc19bbdc574111bc8ed57e1d05` | A manual "no follow-up" flag on payable lines (§0).   |

## 2. Odoo Community 19.0 (allowed source §1.3, LGPL-3)

The Community tree installed in the session container at `/opt/odoo` (`odoo/release.py`:
`version_info = (19, 0, 0, FINAL, 0, '')`).

| File (under `addons/`)                           | sha256                                                             | What was taken                                                                                                                                                               |
| ------------------------------------------------ | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `purchase/models/purchase_order_line.py`         | `c2f74c5aaabbeac28426f3c4cf35c192db6e8ff2a84dfcddda1c3245a424e79a` | `qty_received`, `qty_invoiced` (counts every non-cancelled bill, drafts included), `qty_received_method`, `is_downpayment`, unit conversion of bill quantities (§0, R2, R6). |
| `purchase/models/account_invoice.py`             | `4dc381e13e40ff43d0089df0c8cc8ebfb079cf1c78645cdac0b757b6b26858f7` | `purchase_line_id` on bill lines and its copy on reversal, `is_downpayment` on bill lines (§0, R2, R6).                                                                      |
| `purchase/models/product.py`                     | `7d79d7f8e9faa90d3d9149fd988c13f622fe0a82771344ca1ce21473e061ccf5` | Bill-control policy `purchase_method` values (§0, fixture).                                                                                                                  |
| `purchase/models/res_config_settings.py`         | `bba76a0dd96d6349ce1aafd05ca0b6f3f2bf15d60ce734bac082d664741691e0` | The Enterprise upgrade toggle exists in Community settings (§0); field name only.                                                                                            |
| `purchase/views/res_config_settings_views.xml`   | `f8144ddc9739cc74b4815e35a691244c7a07da8589a34e33c30c71cec02cad9e` | Link from that toggle to the public documentation page of §3.                                                                                                                |
| `purchase_stock/models/purchase_order_line.py`   | `25e8ab9696dbeb96e6c813a293e878d65acac28d3502a6c83f07618da0ff80cb` | Goods get `qty_received_method = 'stock_moves'`; receipts add and returns to the vendor subtract (§0, R2, R5).                                                               |
| `account/models/account_move.py`                 | `6f5911d9c1d9683fafd69bcd169a5206b6d47810ac991095b056e508b303518b` | `payment_state` values incl. `blocked`, `action_toggle_block_payment`, `action_register_payment`/`action_force_register_payment` refusing blocked bills (§0, R25, R28).      |
| `account/wizard/account_payment_register.py`     | `6c6a45da290113868c85af7c3039c39cc9099fc287ebaa9c38628b366a4b440e` | The wizard's own refusal of blocked bills on journal items (R26).                                                                                                            |
| `account/views/account_move_views.xml`           | `781203b94eb31cac446efaf6ebbeb0a23d49b9837fc7e7e911c86204b6311c3d` | The "(Un)Block Payment" server action and the payment ribbons (§0, R32).                                                                                                     |
| `account/tests/test_account_payment_register.py` | `cf26e55805cffb86d97b27b9c6018ebf57be6625420cb69016fd7e6b8a8b06f9` | How the manual block is tested (test 3).                                                                                                                                     |
| `uom/data/uom_data.xml`                          | `8268bb3d5a2208f5b591b1f639f9a1e1a117f38c7eef67606ca26ca02012d2d3` | Precision "Product Unit" has 2 digits; "Pack of 6" (active) and "Dozens" (inactive) units (§2, test 7).                                                                      |

## 3. Odoo public documentation (allowed source §1.1, CC-BY-SA; ideas only)

| URL                                                                                                             | sha256 (raw HTML)                                                  | What was taken                                                                                                                                                                                                                                                                  |
| --------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| https://www.odoo.com/documentation/19.0/applications/inventory_and_mrp/purchase/manage_deals/control_bills.html | `d90c8df55cf10020b07adeaeed48d3884ec706c61bcdeebfd73b66c83a28202d` | The Community bill-control policies (on ordered / on received quantities) and what each proposes on a bill; that a three-way-matching option exists which keeps a payability status on bills, set automatically and changeable by hand. No label, value or sentence was reused. |

## 4. Repository documents

| File                                     | What was taken                                                                                                                |
| ---------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `specs/oca-replacements.md` (I5, P6, §5) | The scope of P6; `purchase_reception_status` in the inventory set and `account_payment_batch_oca` in the accounting set (Q1). |
| `standards/naming.md`                    | Module naming. Neither name is an Enterprise app name, and neither exists in OCA (§1 checks).                                 |

## 5. General knowledge (allowed source §1.6)

- Three-way matching (purchase order, goods receipt, supplier invoice) as taught in
  accounts-payable control: holding an invoice until goods are received, quantity
  tolerances, and a supervisor override with a recorded reason. Used for the general
  shape of R7, R11 and R15. The allocation rule (R8), the states and every label are our
  own.
- Dominican usage: "retención" means tax withholding (ITBIS/ISR retenido), so the
  Spanish labels avoid it (R44).
