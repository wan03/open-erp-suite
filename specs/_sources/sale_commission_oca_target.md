# Sources: sale_commission_oca_target

Spec: `specs/sale_commission_oca_target.md`, issue #91 (backlog P13 of
`specs/oca-replacements.md`). Spec session `b4c62b33-7c1e-46d6-b8e0-d7369db97b69`.
Everything below was read on 2026-11-30 (UTC).

Hashes are sha256 of the bytes fetched: the file as stored in git for repository files,
the file as installed for local Community files, and the raw file for documentation
pages and images. Git commits are given by full SHA. Nothing was copied verbatim except
technical identifiers the spec must name (model, field, selection and XML id names;
commit SHAs; version numbers).

No Odoo Enterprise source, Enterprise or Online database, or proprietary module was
searched for, opened or used. No forbidden material was encountered. The documentation
pages' UI labels (the names of the plan fields, tabs, buttons and stages) were **not**
reused: this spec uses its own terms (plan period, measure, payout curve, full payout,
result; states draft, confirmed, closed, cancelled).

## 1. Odoo public documentation (allowed source §1.1, CC-BY-SA, ideas only)

Fetched from `https://raw.githubusercontent.com/odoo/documentation/19.0/…` (the source
of odoo.com/documentation/19.0). A sparse checkout of `content/**/*.rst` at
`13f99c07abf1448799bf31eb0930f729bfdad865` was searched for "commission" to find every
relevant page; only the two below describe the feature.

| Path                                                                   | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                    |
| ---------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `content/applications/sales/sales/commissions.rst`                     | `d691137e5eabbdbc3c9f2cc805cbeace1918001acc3669089f7dcdbce889d519` | Spec §0.3: per salesperson or team; validity dates; monthly/quarterly/yearly frequency with a target per period; payout for 100 %; levels from 0 % and above 100 %, capped at the last level; the list of measures and product/category filters; draft → approved → done, no edits once approved. |
| `content/applications/sales/sales/commissions/commission-levels.png`   | `d5159be4e358c743b8eacc64c5d5af97b7d9a904df01713ab4e774bd988d24f5` | The chart joins levels with straight lines and stays flat after the last level (R21). Its figures were not reused; the spec's curve and amounts are our own.                                                                                                                                      |
| `content/applications/sales/sales/commissions/new-commission-plan.png` | `fa8aa72d6f6899bbb41ded0c7e5bc80fa77513acae45f7eaa5ecef9e045f5752` | Confirms a plan has a company and three stages. Nothing else taken.                                                                                                                                                                                                                               |
| `content/applications/hr/payroll/commissions.rst`                      | `df0190ab0b74381d363bbfc2625ce96fce55e750da5c9c059365a5a76ceef867` | Read only to check scope: paying commissions through payroll is an Enterprise payroll feature; put out of scope.                                                                                                                                                                                  |

## 2. OCA/commission (allowed source §1.3, AGPL-3)

Cloned read-only with `git clone https://github.com/OCA/commission.git`, branch
`origin/19.0` at `6b493c9754720631f51e6f95f0ef5dc2b94764cd` (the commit
`specs/oca-replacements.md` records). Branches 16.0, 17.0, 18.0 and 20.0 were listed
with `git ls-tree` for module names. No code is copied into this spec; it names OCA
models and fields that the module extends.

### 2.1 Files read (19.0)

| File                                                                              | sha256                                                                                                                                 | What was taken                                                                                                                   |
| --------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `commission_oca/__manifest__.py`                                                  | `2521e18208b3ef71ddac6db26be90e4e7260f2dc1c59090d8d5b624d15e8cf75`                                                                     | Version 19.0.2.1.1, AGPL-3, depends (0.1).                                                                                       |
| `commission_oca/readme/CONFIGURE.md`                                              | `bdb175bacc1fd9e2ae07fe3d20553cfa61fd9494fe0f7b6891c958c14c47b057`                                                                     | Commission types and agent setup (0.1).                                                                                          |
| `commission_oca/readme/USAGE.md`                                                  | `75d1eddc327102ea5224188789dbd7db123fd2aaaaf0ad5a817ebd8ba205cfa0`                                                                     | Settle wizard's "up to" date convention (R33).                                                                                   |
| `commission_oca/readme/ROADMAP.md`                                                | `bb825ce133170d5fbd9b4b444e79564ff9f3cfb7d2a8df950e9b67940263aa34`                                                                     | Known limits (multi-company awareness) (0.1).                                                                                    |
| `commission_oca/models/commission.py`                                             | `929c554a5300dab0158f7f6babc7b313752994681076a46aed2985b759a7f0e3`                                                                     | `commission` fields: fixed/section types, base amount (R31, 0.1).                                                                |
| `commission_oca/models/commission_mixin.py`                                       | `29499779b135ae7c08ae86f982c1975674a21ae9f8c7b7fe78f4f7b22e5546fe`                                                                     | Agent lines on documents; margin uses `standard_price` × quantity, floored at 0 per line (R15 note).                             |
| `commission_oca/models/commission_settlement.py`                                  | `090579a68764a726ba09fb6b21ddb295ff1731d799aec23aeb8ab07c7bd11b15`                                                                     | Settlement and line fields; `settlement_type` selection; line's required `commission_id`; hooks for date/amount (R31–R34, Data). |
| `commission_oca/models/res_partner.py`                                            | `c7b84f4c32c5c4cc47e396a3da51d5c9367216b2a408910ff108bd46165d3dc4`                                                                     | Agent flag, agent type, default commission, settlement frequency (Terms, R18, R33).                                              |
| `commission_oca/wizards/commission_make_settle.py`                                | `f5c0e7f42618bb6553c1cb9fb207246a57e5bc2c6a78e0da6c0e9a0c8caccbe6`                                                                     | Wizard flow, `_get_settlement` reuse rule, `_get_agent_lines` hook (R33, R34).                                                   |
| `commission_oca/security/commission_security.xml`                                 | `916ca90ed9d18b8228763d1f6787d57a4641c6df6e555a50d3b75b85aeb52635`                                                                     | User/Manager groups, multi-company rule on settlements (R37, R38).                                                               |
| `commission_oca/security/ir.model.access.csv`                                     | `b402beedcd0a5b2abc25f38ac0fa6c3e1ebc1888aef7ea4e703a55f18477ebb1`                                                                     | Users read, managers write (R37).                                                                                                |
| `commission_oca/data/menuitem_data.xml`, `views/*.xml`                            | (covered by commit)                                                                                                                    | Top menu `commission_oca.menu_commission` (Module facts, R40).                                                                   |
| `account_commission_oca/__manifest__.py`                                          | `732af1c30b8f87030a318f99c32314d3826b0f35cb581b7aa78437968670a764`                                                                     | Version, AGPL-3, depends (0.1).                                                                                                  |
| `account_commission_oca/readme/USAGE.md`                                          | `2c8ba4531fc70bec8adbae5131443a51e32744795b64403d100cbdd556106ad1`                                                                     | Settlements billed for external agents (R36).                                                                                    |
| `account_commission_oca/models/account_move.py`                                   | `0bf316476411294bea9b167c2df8cc6228507fa349ab16e264ba4061585e8fd7`                                                                     | `account.invoice.line.agent`, credit notes negative, invoice date (R14, R15).                                                    |
| `account_commission_oca/models/commission.py`                                     | `00810c00a81187c25e806a7568c28ea54cec20acf2f4f1149773bade2c57d380`                                                                     | Invoice- or payment-based settling (Q1).                                                                                         |
| `account_commission_oca/models/commission_settlement.py`                          | `1a8edc28aae775db9bddfd38446c72a137f8f241e53326fa027e1a1c4262797c`                                                                     | `sale_invoice` type, invoiced/exception states, non-editable invoice settlements, cancel rule, vendor bill (R28, R32, R36).      |
| `account_commission_oca/wizards/commission_make_settle.py`                        | `0becca19639c3a94b249a8acb9d79e33270d9e5f6b567d8492885bc295155156`                                                                     | How a settlement type plugs into the wizard (R32, R33).                                                                          |
| `account_commission_oca/wizards/wizard_invoice.py`                                | `8ec09d6f1ff640e27085424c04f24a20fa7daca8e060f22ed8b2e2752e6fcb5f`                                                                     | Make-invoice wizard selects settled settlements of external agents regardless of type (R36, test 15).                            |
| `account_commission_oca/report/commission_analysis.py`                            | `92604a492fc8388c71322cc3cb0499ee7ee95967823657769afd21fbb6ad7bfd`                                                                     | Existing analysis is per invoice line only (0.1).                                                                                |
| `sale_commission_oca/__manifest__.py`                                             | `5d57016123670bca601f5b19c545e30e24c72c744424bde3125782aaa0495bbd`                                                                     | Version 19.0.1.0.1, AGPL-3, depends `sale`, `account_commission_oca` (0.2, Module facts).                                        |
| `sale_commission_oca/models/sale_order.py`                                        | `fea65b3fd625ad079b6ba6da85927b1fb13e9ec53377575ba28146d44eaf890d`                                                                     | `sale.order.line.agent` (R14).                                                                                                   |
| `hr_commission_oca/__manifest__.py`                                               | `9e5b725317d7b75329d56d7c950e30e0bba5bbacb151787542b6b2a692d12d03`                                                                     | Version, AGPL-3, depends (0.1).                                                                                                  |
| `hr_commission_oca/models/res_partner.py`, `models/sale_commission_settlement.py` | `038e84582d62e38a27f9dbddb80707e2ff53222db1911207a97f0aef9b74d64b`, `6e14b73dd0ed72e072459360da8a2f0747ee58cbbd1b1936b477fdacb97d88fd` | Employee agent type; "mark as invoiced" for employees (R36).                                                                     |

### 2.2 Other refs

| Ref                                                   | Commit / hash                                                         | What was taken                                                                                                                                                           |
| ----------------------------------------------------- | --------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| All 550 `refs/pull/*/head`                            | fetched with `git fetch origin '+refs/pull/*/head:refs/remotes/pr/*'` | No pull request adds a file whose path contains "target", "quota" or "goal"; no commit message mentions targets (0.1).                                                   |
| `pull/679/head`                                       | `ca1ba873dc738a8864f296f8a68b3de9c4f46b70`                            | `commission_formula_oca` 19.0 migration: per-line formula only. `readme/DESCRIPTION.md` sha256 `5d7638dd166d4fc645caa8b411d99969cb149d486b9770ce1db25f4f3bfaa05c` (0.1). |
| 18.0 `sale_commission_salesman/readme/DESCRIPTION.md` | `f0c3e4946d30c411852fd5ce9e9a450c28cd68d16eaa334d9f3b8febe42ea39a`    | Salesperson as agent exists on 18.0 only (Out of scope).                                                                                                                 |
| 18.0 module list                                      | (via `git ls-tree origin/18.0`)                                       | `sale_commission_oca_product_criteria` naming pattern (0.2).                                                                                                             |

## 3. Odoo Community 19.0 (allowed source §1.3, LGPL-3)

Read from the install in the agent image, `/opt/odoo` (`odoo/release.py`: 19.0 final).

| File                                                         | sha256                                                                                                                                 | What was taken                                                                                        |
| ------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `addons/sale/wizard/res_config_settings_views.xml`           | `f227c8411aeae7a2bfa49f98b558b29fbd67ed20cb3f468dd6c58d68b7ada14f`                                                                     | The commissions upgrade toggle installs a module named `sale_commission`; our name must differ (0.2). |
| `addons/sale/models/crm_team.py`                             | `b176276730e2974878354b5e865ffbc9d329ae5bfe298518c919759fbee4a1fe`                                                                     | Community's only target: one monthly invoicing target per team, no payout (0.1).                      |
| `addons/sale/models/account_move.py`                         | `0f3bbfaf0a37edd925f09f9f0cd9285f2847ba4679c065709e6503be4db3781a`                                                                     | `account.move.team_id` comes from `sale`, so team plans need `sale` (R14, 0.2).                       |
| `addons/account/models/account_move.py`                      | `6f5911d9c1d9683fafd69bcd169a5206b6d47810ac991095b056e508b303518b`                                                                     | `invoice_user_id` (R14).                                                                              |
| `addons/sale/models/sale_order.py`                           | `4d1c9e44783418de24eec30990854cb72fc324111e1e67e97378b48b5c7b81c0`                                                                     | `date_order` (datetime), `currency_rate`, `user_id`, `team_id` (R14–R16).                             |
| `addons/sales_team/models/crm_team.py`, `crm_team_member.py` | `5ae3c5a20d92f7ca9021923a31fe6685021b02ebcb0de7a3c230564927b27577`, `202706082e02a664188b9b12d3e9de54a2676507a730104dbb91cb99cf1fa5ec` | Team leader (`user_id`), optional company, members (R18, test 11).                                    |

## 4. Name checks

| Check                                                                                                                                                                                       | Result                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| PyPI `https://pypi.org/pypi/odoo-addon-<name>/json` for `sale-commission-oca-target`, `sale-commission-target`, `commission-target`, `commission-oca-target`, `sale-commission-target-plan` | 404 for all (no such package).                                            |
| OCA/sale-workflow `README.md` on 16.0–19.0 (raw GitHub)                                                                                                                                     | Only `sales_team_invoiced_target_domain` (17.0) relates to targets (0.1). |
| OCA/commission module lists, all branches                                                                                                                                                   | No module with "target" in its name.                                      |
