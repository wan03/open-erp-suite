---
module: oca-replacements
status: ready
spec_session: 479fa475-c49d-4a6d-80b8-d79a7e902e7f
date: 2026-11-30
---

# Survey: OCA replacements for Enterprise-only Accounting, Inventory, Sales and Website features

## Purpose

Businesses that run Odoo Enterprise mostly for accounting, and that also use Inventory,
Sales and the Website/eCommerce apps, need to know what they lose by moving to this
suite and what replaces it. This survey lists the features of those four apps that
Community 19.0 lacks, maps each one to OCA modules, and says how ready each module is
for 19.0. From that it defines a pinned OCA set for each distribution profile
(`do-accounting`, `inventory`, `sales`, `website`) and a ranked list of ports and new
modules, each of which becomes its own issue. The maintainer uses it to plan work, an
implementation session uses it to write `distribution/`, and integrators use it to
explain the migration to customers.

This is a survey, not a module spec. Sections 1–6 are findings. The numbered
requirements (R1–R16) cover what an implementation session builds from them: the profile
files, the checks on them, and the follow-up issues.

### Conventions

- **Usage** is our judgement of how widely a typical small or medium business uses the
  feature, for a company that is accounting-heavy and also uses Inventory, Sales and
  Website. It is labelled _(our judgement)_ in every table heading. **H** means most
  such companies use it, **M** some, **L** few, and **n/a** means it does not apply in
  the Dominican Republic (for example SEPA or Intrastat).
- **19.0 status**:
  - _released_: the module is installable on OCA's `19.0` branch and published on PyPI
    as `odoo-addon-<module>` with a 19.0 version;
  - _PR #n_: it is not on `19.0`, a migration pull request is open against `19.0`, and
    18.0 is released;
  - _18.0 only_: released on 18.0, with no open 19.0 migration PR;
  - _older_: the newest release is older than 18.0.
- **Last activity** is the date of the last commit on `19.0` that touched the module.
  For PR-only modules it is the date the PR was last updated. "—" means none.
- **Maintainers** are the GitHub logins in the manifest's `maintainers` key. "—" means
  the manifest names none, in which case the repository's OCA team (PSC) maintains it.
- **Licence** is the manifest's `license`. Every module listed here is AGPL-3 or LGPL-3;
  both are on `standards/licences.md` (dependency only for AGPL-3).
- "(our design)" marks a choice no source prescribes.
- All data is as of **2026-11-30**. The OCA commits and PyPI versions it was read from
  are in `specs/_sources/oca-replacements.md` §3–§4.

### How "Enterprise-only" was established

A feature is listed only if an allowed public source shows that it needs Enterprise:

1. Odoo's public editions comparison page (sources §1.1), which marks features Community
   or Enterprise;
2. Odoo's public 19.0 user documentation, read for _what the feature does_ (sources
   §1.2), where a page says so ("requires an Enterprise subscription") or describes a
   feature that has no counterpart in Community;
3. **Community 19.0 source** (sources §2). In Community's settings screens, a toggle
   rendered with the `upgrade_boolean` widget installs a module that is not in
   Community. That is a direct, public, LGPL-3 signal of an Enterprise-only feature. We
   also checked that no Community addon provides the feature.

No Enterprise source, instance, screenshot or remembered internal was used. Features are
described in our own words. Where this spec has to name an Enterprise module (because a
Community settings toggle names it), it does so only so that `standards/naming.md` rule
2 can be checked against it.

## 1. Accounting

Community 19.0 ships the _Invoicing_ app (`account`). The editions page marks
"Accounting" as Enterprise-only. Under it are the general ledger, bank reconciliation,
analytic accounting, vendor bill OCR, budgets, check writing, consolidation,
localisations and reports. Community's accounting settings screen offers these as
upgrade toggles: dynamic reports, budget management, batch payments, SEPA direct debit,
SEPA credit transfer / ISO 20022, document digitisation, QIF import, Intrastat and
automatic currency rates. The base settings screen also offers inter-company rules.
Community does keep the definitions of tax reports (report, line and expression
records), check printing, reconciliation models, lock dates, the hash-chain
inalterability check and analytic plans.

### 1.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                                    | Usage | OCA module(s)                                                                                                                                                                                        | Gaps against the feature                                                                                                                                                                                                                |
| --- | ------------------------------------------------------------------------------------------------------ | ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Ledger reports: general ledger, trial balance, aged receivable/payable, journal ledger, partner ledger | H     | `account_financial_report` (+ `report_xlsx`)                                                                                                                                                         | Static wizard → screen/PDF/XLSX, not an interactive unfold-in-place report. Partner ledger is covered by general ledger filtered by partner and by "open items". No audit-trail report.                                                 |
| A2  | Financial statements: balance sheet, profit and loss, cash flow, executive summary, comparisons        | H     | `mis_builder`, `mis_builder_cash_flow`, `account_ebitda_report`; generic BS/P&L templates in `mis_template_financial_report` (PR #1485)                                                              | No released 19.0 BS/P&L template. **No Dominican-format statements** (DR chart in `l10n_do`): rank P2. Executive-summary KPIs must be built as an MIS template.                                                                         |
| A3  | Report designer (custom lines, formulas, columns, comparison periods)                                  | M     | `mis_builder`                                                                                                                                                                                        | Different model (KPI expressions over accounts). It does not reuse Community's tax-report definitions.                                                                                                                                  |
| A4  | Tax return: tax report by period, closing entry, tax lock date                                         | H     | `account_tax_balance` (balances by tax and period), `account_financial_report` (VAT report), `account_lock_date_update`                                                                              | No tax-closing entry that moves period tax balances to a payable account. **Dominican returns (IT-1 ITBIS, IR-17) are not covered by anything**: `l10n_do_dgii_formats` covers 606–609 only and names IT-1/IR-17 out of scope. Rank P1. |
| A5  | Bank reconciliation screen (match statement lines with open items, write-offs, models, partial)        | H     | `account_reconcile_oca` (+ `account_statement_base`)                                                                                                                                                 | Covers the core. Automatic mass matching of receivables (`account_mass_reconcile`, PR #1079) is not released.                                                                                                                           |
| A6  | Bank statement file import (CSV, XLS/XLSX, CAMT, QIF, OFX)                                             | H     | `account_statement_import_file`, `account_statement_import_sheet_file` (+ `_xlsx`), `account_statement_import_camt`, `account_statement_import_qif`; OFX in `account_statement_import_ofx` (PR #924) | Each bank's CSV layout needs a sheet mapping. We should ship mappings for the main Dominican banks: rank P4. OFX not released.                                                                                                          |
| A7  | Online bank feeds (automatic statement synchronisation)                                                | M     | `account_statement_import_online` + providers (Ponto, GoCardless, PayPal, Stripe, Qonto released; Wise PR #1067; Plaid PR)                                                                           | **No provider reaches Dominican banks.** Whether any DR bank offers a public statement API is unknown (Q4). Until then, file import (A6) is the path.                                                                                   |
| A8  | Fixed assets: asset register, depreciation schedules, models, disposal, modification                   | H     | `account_asset_management`; `account_asset_number` (PR #2456), `account_asset_transfer` (PR #2299), `account_asset_compute_batch` (PR #2300)                                                         | Core lifecycle covered. Numbering and transfer from construction-in-progress wait on PRs.                                                                                                                                               |
| A9  | Deferred revenue and expense (spread an invoice line over months)                                      | M     | `account_invoice_start_end_dates` (released, adds service dates to lines); `account_cutoff_start_end_dates` (PR #383), `account_spread_cost_revenue` (PR #2422)                                             | **No released 19.0 module generates the deferral entries.** Rank P3 (finish one upstream port).                                                                                                                                         |
| A10 | Budgets: analytic budgets and financial (P&L) budgets, budget vs actual                                | M     | `account_budget_oca` (LGPL-3, analytic budgets), `mis_builder_budget` (budget by KPI or account on any MIS report)                                                                                   | No budget-control blocking. Covered for reporting.                                                                                                                                                                                      |
| A11 | Payment follow-ups (levels by days overdue, letters, emails, actions)                                  | H     | `account_credit_control`; simpler alternative `account_invoice_overdue_reminder`                                                                                                                     | Covered. Spanish (DR) wording of the letters is ours to write (Q6).                                                                                                                                                                     |
| A12 | Customer and vendor statements                                                                         | H     | `partner_statement`                                                                                                                                                                                  | Covered (activity, detailed activity, outstanding, aging buckets).                                                                                                                                                                      |
| A13 | Batch payments (group vendor payments; group customer checks for deposit)                              | M     | `account_payment_batch_oca` (bank-payment-alternative), or `account_payment_order` (bank-payment); `account_check_deposit`                                                                           | No Dominican bank payment file formats (ACH/LBTR files for local banks): rank P8, needs the banks' public file specs.                                                                                                                   |
| A14 | SEPA credit transfer and direct debit                                                                  | n/a   | `account_banking_sepa_credit_transfer`, `account_banking_sepa_direct_debit` (both released); alternative family `account_payment_sepa_*`                                                             | EU only. Not pinned.                                                                                                                                                                                                                    |
| A15 | Vendor bill digitisation (OCR or AI extraction from PDF)                                               | M     | `account_invoice_import` (released framework); `account_invoice_import_simple_pdf` (PR #1414)                                                                                                        | No OCR or AI service. For Dominican suppliers, `l10n_do_ecf_receiver` already turns received e-CF XML into draft bills, which covers most B2B bills once e-CF is mandatory. Paper and PDF bills remain manual.                          |
| A16 | Automatic currency rates                                                                               | H     | `currency_rate_update` (19.0 ships the ECB provider only)                                                                                                                                            | **No Banco Central de la República Dominicana provider**: rank P5, needs a public rate source confirmed (Q5).                                                                                                                           |
| A17 | Year-end closing (closing and opening entries, fiscal years)                                           | M     | `account_fiscal_year` (date ranges), `account_fiscal_year_closing` (template-based closing), `account_lock_date_update`, `account_journal_lock_date`                                                 | Community already computes current-year earnings. Closing templates for the DR chart: optional, not ranked.                                                                                                                             |
| A18 | Loans (amortisation schedule, interest entries)                                                        | L     | `account_loan` (PR #2235)                                                                                                                                                                            | Not released. Rank P10.                                                                                                                                                                                                                 |
| A19 | Consolidation of several companies                                                                     | L     | `account_consolidation_oca` (newest release 14.0)                                                                                                                                                    | Older than 18.0. A port is large. Not ranked for SMBs (§6, "not ranked").                                                                                                                                                               |
| A20 | Inter-company invoices and orders                                                                      | L     | `account_invoice_inter_company`, `purchase_sale_inter_company` (released); `purchase_sale_stock_inter_company` (PR #945)                                                                             | Covered for invoices and orders. Not pinned; optional.                                                                                                                                                                                  |
| A21 | Editable spreadsheets and custom dashboards                                                            | M     | `spreadsheet_oca`, `spreadsheet_dashboard_oca`                                                                                                                                                       | Community already ships read-only dashboards (Invoicing, Sales, eCommerce, Warehouse Metrics…). OCA adds editing and new dashboards.                                                                                                    |
| A22 | Full accounting menus (journal items, statements, account groups…)                                     | H     | `account_usability`                                                                                                                                                                                  | Covered.                                                                                                                                                                                                                                |
| A23 | Intrastat; tax units; external tax engine (AvaTax); Silverfin                                          | n/a   | `intrastat_product` (released, EU)                                                                                                                                                                   | Not relevant to DR SMBs. Not pinned, not ranked.                                                                                                                                                                                        |

### 1.2 OCA module facts (Accounting)

| Module                                        | Repository                  | 19.0 status          | Licence | Maintainers      | Last activity |
| --------------------------------------------- | --------------------------- | -------------------- | ------- | ---------------- | ------------- |
| `account_financial_report`                    | account-financial-reporting | released 19.0.0.0.27 | AGPL-3  | —                | 2026-11-11    |
| `mis_builder`                                 | mis-builder                 | released 19.0.1.2.2  | AGPL-3  | sbidoul          | 2026-11-11    |
| `mis_builder_budget`                          | mis-builder                 | released 19.0.1.0.1  | AGPL-3  | sbidoul          | 2026-07-20    |
| `mis_builder_cash_flow`                       | account-financial-reporting | released 19.0.1.0.1  | AGPL-3  | jjscarafia       | 2026-11-10    |
| `mis_template_financial_report`               | account-financial-reporting | PR #1485             | AGPL-3  | hbrunn           | 2026-09-21    |
| `account_ebitda_report`                       | account-financial-reporting | released 19.0.1.0.0  | AGPL-3  | —                | 2026-10-21    |
| `account_tax_balance`                         | account-financial-reporting | released 19.0.1.0.3  | AGPL-3  | —                | 2026-10-21    |
| `partner_statement`                           | account-financial-reporting | released 19.0.1.1.1  | AGPL-3  | MiquelRForgeFlow | 2026-11-21    |
| `report_xlsx`                                 | reporting-engine            | released 19.0.1.0.4  | AGPL-3  | —                | 2026-11-11    |
| `account_reconcile_oca`                       | account-reconcile           | released 19.0.1.1.3  | AGPL-3  | etobella         | 2026-11-11    |
| `account_statement_base`                      | account-reconcile           | released 19.0.1.0.1  | LGPL-3  | alexis-via       | 2026-11-11    |
| `account_mass_reconcile`                      | account-reconcile           | PR #1079             | AGPL-3  | —                | 2026-11-11    |
| `account_statement_import_file`               | bank-statement-import       | released 19.0.1.0.0  | LGPL-3  | alexis-via       | 2026-11-11    |
| `account_statement_import_file_reconcile_oca` | bank-statement-import       | released 19.0.1.0.0  | AGPL-3  | alexis-via       | 2026-11-11    |
| `account_statement_import_sheet_file`         | bank-statement-import       | released 19.0.2.0.3  | AGPL-3  | alexey-pelykh    | 2026-11-11    |
| `account_statement_import_sheet_file_xlsx`    | bank-statement-import       | released 19.0.2.0.0  | AGPL-3  | —                | 2026-07-07    |
| `account_statement_import_camt`               | bank-statement-import       | released 19.0.1.0.0  | AGPL-3  | —                | 2026-11-18    |
| `account_statement_import_qif`                | bank-statement-import       | released 19.0.1.0.0  | AGPL-3  | —                | 2026-07-01    |
| `account_statement_import_ofx`                | bank-statement-import       | PR #924              | AGPL-3  | alexis-via       | 2026-11-29    |
| `account_statement_import_online`             | bank-statement-import       | released 19.0.1.0.7  | AGPL-3  | alexey-pelykh    | 2026-11-26    |
| `account_statement_import_online_wise`        | bank-statement-import       | PR #1067             | AGPL-3  | alexey-pelykh    | 2026-11-24    |
| `account_asset_management`                    | account-financial-tools     | released 19.0.1.0.5  | AGPL-3  | —                | 2026-11-19    |
| `account_asset_number`                        | account-financial-tools     | PR #2456             | AGPL-3  | —                | 2026-11-16    |
| `account_asset_transfer`                      | account-financial-tools     | PR #2299             | AGPL-3  | kittiu, Saran440 | 2026-11-08    |
| `account_invoice_start_end_dates`             | account-closing             | released 19.0.1.0.0  | LGPL-3  | alexis-via       | 2026-06-30    |
| `account_cutoff_start_end_dates`              | account-closing             | PR #383              | AGPL-3  | alexis-via       | 2026-11-20    |
| `account_spread_cost_revenue`                 | account-financial-tools     | PR #2422             | AGPL-3  | —                | 2026-11-07    |
| `account_budget_oca`                          | account-budgeting           | released 19.0.1.1.0  | LGPL-3  | —                | 2026-11-11    |
| `account_credit_control`                      | credit-control              | released 19.0.1.0.2  | AGPL-3  | —                | 2026-11-25    |
| `account_invoice_overdue_reminder`            | credit-control              | released 19.0.1.0.0  | AGPL-3  | alexis-via       | 2026-11-26    |
| `account_financial_risk`                      | credit-control              | released 19.0.1.0.2  | AGPL-3  | carlosdauden     | 2026-11-16    |
| `account_payment_batch_oca`                   | bank-payment-alternative    | released 19.0.2.2.0  | AGPL-3  | alexis-via       | 2026-11-17    |
| `account_payment_order`                       | bank-payment                | released 19.0.1.0.8  | AGPL-3  | —                | 2026-11-11    |
| `account_check_deposit`                       | account-financial-tools     | released 19.0.1.0.1  | AGPL-3  | —                | 2026-11-11    |
| `account_banking_sepa_credit_transfer`        | bank-payment                | released 19.0.1.0.0  | AGPL-3  | —                | 2026-06-13    |
| `account_banking_sepa_direct_debit`           | bank-payment                | released 19.0.1.1.1  | AGPL-3  | —                | 2026-10-19    |
| `account_invoice_import`                      | edi                         | released 19.0.1.1.1  | AGPL-3  | alexis-via       | 2026-10-21    |
| `account_invoice_import_simple_pdf`           | edi                         | PR #1414             | AGPL-3  | alexis-via       | 2026-11-10    |
| `currency_rate_update`                        | currency                    | released 19.0.1.0.1  | AGPL-3  | —                | 2026-11-11    |
| `account_fiscal_year`                         | account-financial-tools     | released 19.0.1.0.1  | AGPL-3  | eLBati           | 2026-11-10    |
| `account_fiscal_year_closing`                 | account-closing             | released 19.0.1.0.2  | AGPL-3  | —                | 2026-11-20    |
| `account_lock_date_update`                    | account-financial-tools     | released 19.0.1.0.0  | AGPL-3  | —                | 2026-11-11    |
| `account_journal_lock_date`                   | account-financial-tools     | released 19.0.1.0.0  | AGPL-3  | —                | 2026-11-11    |
| `account_loan`                                | account-financial-tools     | PR #2235             | AGPL-3  | etobella         | 2026-11-01    |
| `account_consolidation_oca`                   | account-consolidation       | older (14.0)         | AGPL-3  | —                | —             |
| `account_invoice_inter_company`               | multi-company               | released 19.0.1.0.7  | AGPL-3  | —                | 2026-11-27    |
| `purchase_sale_inter_company`                 | multi-company               | released 19.0.1.0.3  | AGPL-3  | —                | 2026-11-27    |
| `intrastat_product`                           | intrastat-extrastat         | released 19.0.1.0.0  | AGPL-3  | —                | 2026-11-09    |
| `spreadsheet_oca`                             | spreadsheet                 | released 19.0.1.1.0  | AGPL-3  | —                | 2026-11-11    |
| `spreadsheet_dashboard_oca`                   | spreadsheet                 | released 19.0.1.1.1  | AGPL-3  | —                | 2026-11-11    |
| `account_usability`                           | account-financial-tools     | released 19.0.1.1.0  | AGPL-3  | legalsylvain     | 2026-11-19    |
| `account_move_template`                       | account-financial-tools     | released 19.0.1.0.1  | AGPL-3  | —                | 2026-11-11    |
| `account_netting`                             | account-financial-tools     | released 19.0.1.0.0  | AGPL-3  | —                | 2026-11-11    |

`account_consolidation_oca` has no manifest on 15.0–19.0. Its newest release is on 14.0;
12.0 had `account_consolidation`.

## 2. Inventory

The editions page marks Inventory and Manufacturing as Community, but lists _Barcode_
(under Inventory), _Quality_ and _PLM_ as Enterprise-only. Community's Inventory,
Manufacturing, Sales and Purchase settings screens offer these upgrade toggles: the
barcode app, quality and quality worksheets, the master production schedule, PLM, 3-way
matching of purchases, receipts and bills, and the shipping connectors (bpost, DHL
Express, Easypost, Envia.com, FedEx, Sendcloud, Shiprocket, Starshipit, UPS, USPS).

**Already in Community 19.0, so not gaps:** landed costs (`stock_landed_costs`), batch,
wave and cluster transfers (`stock_picking_batch`), the dispatch management system
(`stock_fleet`), lots, serials and expiry, putaway and removal strategies, multi-step
routes, reordering rules, the replenishment report, the "Warehouse Metrics" dashboard,
and GS1 barcode nomenclature for scanner input in forms (`barcodes_gs1_nomenclature`).

### 2.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                          | Usage | OCA module(s)                                                                                                                                     | Gaps against the feature                                                                                                                                                                                                     |
| --- | -------------------------------------------------------------------------------------------- | ----- | ------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| I1  | Barcode app: guided scanning of receipts, deliveries, internal moves, counts and batches     | H     | `stock_barcodes` (PR #742), `stock_barcodes_picking_batch` (18.0 only); full WMS `shopfloor` + `shopfloor-app` (18.0 only, no 19.0 PR)            | **Nothing released on 19.0.** This is the largest Inventory gap: rank P1 (finish the `stock_barcodes` migration upstream). `product_multi_barcode` and `barcodes_generator_product` (released) only manage product barcodes. |
| I2  | Quality: control points on operations, pass/fail and measure checks, alerts                  | M     | `quality_control_oca`, `quality_control_stock_oca` (released); `quality_control_mrp_oca` (PR #1942); alerts as `mgmtsystem_nonconformity`         | No picture or instruction steps inside the transfer screen. Checks are separate inspections. No worksheets.                                                                                                                  |
| I3  | Carrier connectors (rates, labels, tracking for UPS, FedEx, DHL, USPS, Easypost, Sendcloud…) | L     | `delivery_easypost_oca` (PR #1256), `delivery_sendcloud_oca` (PR #1243), `delivery_ups_oca` (18.0 only); framework modules `delivery_carrier_*`   | No FedEx/DHL connector in OCA. Dominican SMBs mostly use local couriers, which need their own connectors if any offer an API. Rank P11 (Easypost, which aggregates many carriers).                                           |
| I4  | Master production schedule (manual demand forecast grid → suggested replenishment)           | L     | `mrp_multi_level`, `mrp_multi_level_estimate` (released, LGPL-3); `ddmrp` (released, LGPL-3)                                                      | Multi-level MRP computes planned orders from estimates. There is **no editable period-by-product grid**. Needs Manufacturing (`mrp`): optional add-on, not in the `inventory` profile. Rank P12.                             |
| I5  | 3-way matching (bill may be paid only when ordered = received = billed)                      | M     | `purchase_reception_status`, `purchase_stock_picking_invoice_link`, `stock_picking_invoice_link` (released); Community bill control "on received" | Status and links exist, but nothing flags or blocks a bill as "not yet payable" when the quantities differ. Rank P6 (new module, our design).                                                                                |
| I6  | Extra inventory dashboards (daily operations, operation analysis)                            | L     | `spreadsheet_dashboard_oca` (released)                                                                                                            | Community ships "Warehouse Metrics". The others can be built as OCA spreadsheet dashboards. Not ranked.                                                                                                                      |
| I7  | Cycle counting by location frequency                                                         | L     | `stock_cycle_count` (18.0 only, no PR); `stock_inventory` (grouped counts, released)                                                              | Community has per-location count frequency. A full ABC cycle-count planner is missing. Not ranked.                                                                                                                           |
| I8  | Stock valuation report at a past date                                                        | M     | `stock_account_valuation_report` (PR #456)                                                                                                        | Not Enterprise-only (Community has valuation layers). Listed for completeness, not ranked.                                                                                                                                   |
| I9  | PLM (engineering change orders); RFID scanning; barcode lookup database                      | n/a   | none                                                                                                                                              | Manufacturing/IoT scope, outside this survey (Out of scope).                                                                                                                                                                 |

### 2.2 OCA module facts (Inventory)

| Module                                | Repository                | 19.0 status         | Licence | Maintainers                                  | Last activity |
| ------------------------------------- | ------------------------- | ------------------- | ------- | -------------------------------------------- | ------------- |
| `stock_barcodes`                      | stock-logistics-barcode   | PR #742             | AGPL-3  | carlosdauden, sergio-teruel                  | 2026-11-26    |
| `shopfloor`                           | stock-logistics-shopfloor | 18.0 only           | AGPL-3  | jbaudoux, simahawk, sebalix, mmequignon, TDu | —             |
| `product_multi_barcode`               | stock-logistics-barcode   | released 19.0.1.0.1 | AGPL-3  | —                                            | 2026-11-11    |
| `barcodes_generator_product`          | stock-logistics-barcode   | released 19.0.1.0.0 | AGPL-3  | legalsylvain                                 | 2026-03-11    |
| `quality_control_oca`                 | manufacture               | released 19.0.1.0.0 | AGPL-3  | —                                            | 2026-11-11    |
| `quality_control_stock_oca`           | manufacture               | released 19.0.1.0.0 | AGPL-3  | —                                            | 2026-11-19    |
| `quality_control_mrp_oca`             | manufacture               | PR #1942            | AGPL-3  | —                                            | 2026-11-27    |
| `mgmtsystem_nonconformity`            | management-system         | released 19.0.1.2.0 | AGPL-3  | —                                            | 2026-11-17    |
| `delivery_easypost_oca`               | delivery-carrier          | PR #1256            | AGPL-3  | —                                            | 2026-11-26    |
| `delivery_sendcloud_oca`              | delivery-carrier          | PR #1243            | LGPL-3  | tarteo, bytemeasap                           | 2026-10-23    |
| `delivery_ups_oca`                    | delivery-carrier          | 18.0 only           | AGPL-3  | —                                            | —             |
| `mrp_multi_level`                     | manufacture               | released 19.0.1.0.5 | LGPL-3  | JordiBForgeFlow, LoisRForgeFlow              | 2026-09-14    |
| `mrp_multi_level_estimate`            | manufacture               | released 19.0.1.0.0 | LGPL-3  | LoisRForgeFlow                               | 2026-07-20    |
| `ddmrp`                               | ddmrp                     | released 19.0.1.2.1 | LGPL-3  | JordiBForgeFlow, LoisRForgeFlow              | 2026-11-20    |
| `purchase_reception_status`           | purchase-workflow         | released 19.0.1.0.0 | AGPL-3  | alexis-via                                   | 2026-10-25    |
| `purchase_stock_picking_invoice_link` | stock-logistics-workflow  | released 19.0.1.0.0 | AGPL-3  | —                                            | 2026-07-10    |
| `stock_picking_invoice_link`          | stock-logistics-workflow  | released 19.0.1.1.0 | AGPL-3  | —                                            | 2026-11-11    |
| `stock_cycle_count`                   | stock-logistics-warehouse | 18.0 only           | AGPL-3  | LoisRForgeFlow                               | —             |
| `stock_inventory`                     | stock-logistics-warehouse | released 19.0.1.2.1 | LGPL-3  | —                                            | 2026-11-26    |
| `stock_inventory_discrepancy`         | stock-logistics-warehouse | released 19.0.1.0.1 | AGPL-3  | —                                            | 2026-11-04    |
| `stock_picking_batch_extended`        | stock-logistics-workflow  | released 19.0.1.0.1 | AGPL-3  | gurneyalex, carlosdauden, i-vyshnevska       | 2026-11-04    |
| `stock_move_location`                 | stock-logistics-warehouse | released 19.0.1.0.1 | AGPL-3  | —                                            | 2026-11-12    |
| `stock_picking_report_valued`         | stock-logistics-reporting | released 19.0.1.0.1 | AGPL-3  | —                                            | 2026-11-11    |
| `stock_landed_costs_purchase_auto`    | stock-logistics-workflow  | released 19.0.1.0.2 | AGPL-3  | victoralmau                                  | 2026-11-11    |
| `stock_location_lockdown`             | stock-logistics-warehouse | released 19.0.1.0.0 | AGPL-3  | —                                            | 2026-10-26    |
| `stock_account_valuation_report`      | stock-logistics-reporting | PR #456             | AGPL-3  | —                                            | 2026-10-22    |

## 3. Sales

The editions page marks CRM, Sales and Point of Sale as Community, and _Subscriptions_,
_Rental_ and the _Amazon Connector_ as Enterprise-only. Community's Sales settings
screen offers upgrade toggles for commissions, the Amazon connector and the Shopee
connector. The public docs also describe Shopify, Lazada and TikTok connectors, and
Community 19.0 has no module for any of them.

**Already in Community 19.0, so not gaps:** the PDF quote builder
(`sale_pdf_quote_builder`), optional products, quotation templates, online signature and
payment, loyalty, gift cards and e-wallets (`loyalty`, `sale_loyalty`), the product
matrix, margins, the Gelato print-on-demand connector, and the "Sales" dashboard
(`spreadsheet_dashboard_sale`).

### 3.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                                              | Usage | OCA module(s)                                                                                                                                        | Gaps against the feature                                                                                                                                                                                                                                                                                                       |
| --- | ---------------------------------------------------------------------------------------------------------------- | ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| S1  | Subscriptions: recurring plans, recurring invoices, renewals, upsell, closing reasons, recurring-revenue figures | M     | `contract`, `product_contract`, `contract_sale`, `contract_termination` (released, contract family); alternative `subscription_oca` (released, Beta) | Recurring invoicing, sale-order origin, termination and portal are covered. **No recurring-revenue reporting** (MRR, churn by period; `subscription_oca` keeps a recurring total per subscription only). **No automatic charge of a saved card at renewal.** **No eCommerce purchase of subscription products** (W2). Rank P7. |
| S2  | Rental: rental products and pricing by period, pickup and return, late fees, deposits                            | L     | `sale_rental` (PR #88, vertical-rental); `rental_base`, `rental_pricelist` only on 16.0–17.0                                                         | Not released. 19.0 branch of vertical-rental is empty. Rank P9.                                                                                                                                                                                                                                                                |
| S3  | Commissions: plans per salesperson or team, by achievement or target, settlements                                | M     | `commission_oca`, `sale_commission_oca`, `account_commission_oca` (released); `commission_formula_oca` (PR #679)                                     | Agent-based percentage or sections, settled from invoices. **No target-based plans** (a share of a target reached in a month, quarter or year). Rank P13.                                                                                                                                                                      |
| S4  | Marketplace connectors (Amazon, Shopee, Shopify, Lazada, TikTok)                                                 | L     | none on 19.0                                                                                                                                         | Not covered. Rare among DR SMBs. Not ranked; reopen if a customer needs one.                                                                                                                                                                                                                                                   |
| S5  | Sales analysis and targets dashboards                                                                            | M     | Community "Sales" dashboard; `sales_team_invoiced_target_report`, `sale_report_salesman` (released); `spreadsheet_oca` for custom boards             | Covered for SMB needs.                                                                                                                                                                                                                                                                                                         |

### 3.2 OCA module facts (Sales)

| Module                              | Repository      | 19.0 status         | Licence | Maintainers        | Last activity |
| ----------------------------------- | --------------- | ------------------- | ------- | ------------------ | ------------- |
| `contract`                          | contract        | released 19.0.1.7.1 | AGPL-3  | —                  | 2026-11-27    |
| `product_contract`                  | contract        | released 19.0.2.0.1 | AGPL-3  | sbejaoui           | 2026-11-25    |
| `contract_sale`                     | contract        | released 19.0.1.0.0 | AGPL-3  | —                  | 2026-07-25    |
| `contract_termination`              | contract        | released 19.0.1.0.2 | AGPL-3  | —                  | 2026-11-11    |
| `contract_sale_generation`          | contract        | PR #1485            | AGPL-3  | —                  | 2026-11-20    |
| `subscription_oca`                  | contract        | released 19.0.1.1.5 | AGPL-3  | —                  | 2026-11-27    |
| `sale_rental`                       | vertical-rental | PR #88              | AGPL-3  | alexis-via         | 2026-10-26    |
| `commission_oca`                    | commission      | released 19.0.2.1.1 | AGPL-3  | pedrobaeza         | 2026-11-24    |
| `sale_commission_oca`               | commission      | released 19.0.1.0.1 | AGPL-3  | pedrobaeza         | 2026-11-11    |
| `account_commission_oca`            | commission      | released 19.0.1.0.2 | AGPL-3  | pedrobaeza         | 2026-11-24    |
| `commission_formula_oca`            | commission      | PR #679             | AGPL-3  | —                  | 2026-11-23    |
| `sale_financial_risk`               | credit-control  | released 19.0.1.0.1 | AGPL-3  | —                  | 2026-11-11    |
| `sale_report_salesman`              | sale-reporting  | released 19.0.1.0.0 | AGPL-3  | carolina-fernandez | 2026-08-25    |
| `sales_team_invoiced_target_report` | sale-reporting  | released 19.0.1.0.0 | AGPL-3  | —                  | 2026-09-25    |
| `sale_order_report_product_image`   | sale-reporting  | released 19.0.1.0.0 | AGPL-3  | —                  | 2026-11-04    |

## 4. Website and eCommerce

The editions page marks Website Builder, eCommerce, Blog, Forum, Live Chat and eLearning
as Community. The public docs mark one website feature as Enterprise-only: the tool that
imports an existing website and rebuilds it with AI models. Community 19.0 has the
product feed for Google Merchant Center, wishlists, product comparison, click and
collect, Mondial Relay, Gelato and the "eCommerce" dashboard. The Enterprise-only gaps a
web shop feels come from other apps that Enterprise connects to the shop.

### 4.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                                                               | Usage | OCA module(s)                                                                                                                                                                                                                                                                                                             | Gaps against the feature                                                                                                                                                                                                                                                                                      |
| --- | --------------------------------------------------------------------------------------------------------------------------------- | ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| W1  | Import an existing website (AI rebuild)                                                                                           | L     | none                                                                                                                                                                                                                                                                                                                      | Not covered and not planned (Out of scope).                                                                                                                                                                                                                                                                   |
| W2  | Sell subscription products in the shop                                                                                            | L     | none                                                                                                                                                                                                                                                                                                                      | Depends on S1. Part of rank P7.                                                                                                                                                                                                                                                                               |
| W3  | Rent products online                                                                                                              | L     | none                                                                                                                                                                                                                                                                                                                      | Depends on S2. Not ranked separately.                                                                                                                                                                                                                                                                         |
| W4  | Online booking of appointments and resources, with prepayment                                                                     | M     | `resource_booking` (calendar), `sale_resource_booking` (sale-workflow), `website_sale_resource_booking` (e-commerce), all released                                                                                                                                                                                        | Covered, but `website_sale_resource_booking` imports Odoo's test framework from business code, so Odoo logs an ERROR every time it loads (§7). It is kept out of the pinned set until fixed upstream: rank P14 (S). `resource_booking` needs the `cssselect` Python library.                                  |
| W5  | B2B shop conveniences (hide prices, tax-included/excluded toggle, VAT/RNC required at checkout, brands, stock shown, legal terms) | M     | `website_sale_hide_price`, `website_sale_b2x_alt_price`, `website_sale_vat_required`, `website_sale_product_brand`, `website_sale_stock_available`, `website_sale_require_legal`, `website_sale_cart_expire`, `website_sale_product_minimal_price`, `website_sale_wishlist_keep`, `website_google_tag_manager` (released) | Not Enterprise features. They fill common B2B/B2C shop needs and are recommended (our judgement). `website_sale_vat_required` makes the customer enter a tax number, which a company buyer needs for a fiscal credit e-CF (type 31) under `l10n_do_ecf`. Checking the RNC format belongs to the l10n modules. |

### 4.2 OCA module facts (Website)

| Module                               | Repository    | 19.0 status         | Licence | Maintainers           | Last activity |
| ------------------------------------ | ------------- | ------------------- | ------- | --------------------- | ------------- |
| `resource_booking`                   | calendar      | released 19.0.1.0.2 | AGPL-3  | pedrobaeza, ows-cloud | 2026-11-11    |
| `sale_resource_booking`              | sale-workflow | released 19.0.1.0.0 | AGPL-3  | Yajo                  | 2026-11-10    |
| `website_sale_resource_booking`      | e-commerce    | released 19.0.1.0.1 | AGPL-3  | Yajo                  | 2026-09-15    |
| `website_sale_hide_price`            | e-commerce    | released 19.0.1.0.0 | AGPL-3  | —                     | 2026-11-11    |
| `website_sale_b2x_alt_price`         | e-commerce    | released 19.0.1.1.0 | LGPL-3  | Yajo                  | 2026-09-30    |
| `website_sale_vat_required`          | e-commerce    | released 19.0.1.0.1 | AGPL-3  | —                     | 2026-09-28    |
| `website_sale_product_brand`         | e-commerce    | released 19.0.2.3.2 | AGPL-3  | —                     | 2026-11-11    |
| `product_brand`                      | brand         | released 19.0.1.0.0 | AGPL-3  | —                     | 2026-11-11    |
| `website_sale_stock_available`       | e-commerce    | released 19.0.1.0.2 | AGPL-3  | —                     | 2026-11-06    |
| `website_sale_require_legal`         | e-commerce    | released 19.0.1.0.2 | AGPL-3  | —                     | 2026-08-20    |
| `website_sale_cart_expire`           | e-commerce    | released 19.0.1.0.0 | AGPL-3  | ivantodorovich        | 2026-03-19    |
| `website_sale_product_minimal_price` | e-commerce    | released 19.0.1.1.4 | AGPL-3  | sergio-teruel         | 2026-09-30    |
| `website_sale_wishlist_keep`         | e-commerce    | released 19.0.1.0.1 | LGPL-3  | —                     | 2026-09-14    |
| `website_google_tag_manager`         | website       | released 19.0.1.0.0 | AGPL-3  | —                     | 2026-11-11    |

## 5. Recommended pinned sets

Each profile lists the modules a site installs directly. Their OCA dependencies come in
through pip and are not listed. The pin is the newest 19.0 release on PyPI on
2026-11-30. Modules marked † fill a common need but do not replace an Enterprise feature
(our judgement); they may be dropped without breaking any requirement except R2–R5's
lists. The profiles are designed to combine: a typical customer installs
`do-accounting` + `inventory` + `sales` + `website`.

### 5.1 `do-accounting` (27 modules)

| Module                                        | Pin (PyPI)    | Replaces        |
| --------------------------------------------- | ------------- | --------------- |
| `account_financial_report`                    | 19.0.0.0.27.5 | A1              |
| `mis_builder`                                 | 19.0.1.2.2.3  | A2, A3          |
| `mis_builder_cash_flow`                       | 19.0.1.0.1    | A2              |
| `account_tax_balance`                         | 19.0.1.0.3.5  | A4              |
| `account_reconcile_oca`                       | 19.0.1.1.3.3  | A5              |
| `account_statement_import_file_reconcile_oca` | 19.0.1.0.0.6  | A5, A6          |
| `account_statement_import_sheet_file`         | 19.0.2.0.3.4  | A6              |
| `account_statement_import_sheet_file_xlsx`    | 19.0.2.0.0.3  | A6              |
| `account_asset_management`                    | 19.0.1.0.5.5  | A8              |
| `account_invoice_start_end_dates`             | 19.0.1.0.0.6  | A9 (dates only) |
| `account_budget_oca`                          | 19.0.1.1.0.8  | A10             |
| `mis_builder_budget`                          | 19.0.1.0.1    | A10             |
| `account_credit_control`                      | 19.0.1.0.2.4  | A11             |
| `partner_statement`                           | 19.0.1.1.1.1  | A12             |
| `account_payment_batch_oca`                   | 19.0.2.2.0.3  | A13             |
| `account_check_deposit`                       | 19.0.1.0.1.2  | A13             |
| `currency_rate_update`                        | 19.0.1.0.1.12 | A16             |
| `account_fiscal_year`                         | 19.0.1.0.1    | A17             |
| `account_lock_date_update`                    | 19.0.1.0.0.3  | A4, A17         |
| `account_journal_lock_date`                   | 19.0.1.0.0.4  | A17             |
| `spreadsheet_oca`                             | 19.0.1.1.0.5  | A21             |
| `spreadsheet_dashboard_oca`                   | 19.0.1.1.1.4  | A21             |
| `account_usability`                           | 19.0.1.1.0.5  | A22             |
| `account_move_template` †                     | 19.0.1.0.1.1  | —               |
| `account_netting` †                           | 19.0.1.0.0.8  | —               |
| `account_invoice_constraint_chronology` †     | 19.0.1.0.1.2  | —               |
| `account_financial_risk` †                    | 19.0.1.0.2.3  | —               |

These bring in, among others, `account_statement_base`, `account_statement_import_base`,
`account_statement_import_file`, `account_payment_base_oca`,
`account_payment_method_base`, `date_range`, `report_xlsx` and `report_xlsx_helper`.

### 5.2 `inventory` (15 modules)

| Module                                | Pin (PyPI)   | Replaces       |
| ------------------------------------- | ------------ | -------------- |
| `quality_control_oca`                 | 19.0.1.0.0.9 | I2             |
| `quality_control_stock_oca`           | 19.0.1.0.0.2 | I2             |
| `purchase_reception_status`           | 19.0.1.0.0.7 | I5             |
| `purchase_stock_picking_invoice_link` | 19.0.1.0.0.2 | I5             |
| `stock_picking_invoice_link`          | 19.0.1.1.0.1 | I5             |
| `product_multi_barcode`               | 19.0.1.0.1.1 | I1 (data only) |
| `barcodes_generator_product`          | 19.0.1.0.0.2 | I1 (data only) |
| `stock_inventory`                     | 19.0.1.2.1.1 | I7             |
| `stock_inventory_discrepancy` †       | 19.0.1.0.1   | —              |
| `stock_picking_batch_extended` †      | 19.0.1.0.1   | —              |
| `stock_move_location` †               | 19.0.1.0.1   | —              |
| `stock_picking_report_valued` †       | 19.0.1.0.1.1 | —              |
| `stock_landed_costs_purchase_auto` †  | 19.0.1.0.2.3 | —              |
| `stock_location_lockdown` †           | 19.0.1.0.0.2 | —              |
| `stock_analytic` †                    | 19.0.1.0.0.7 | —              |

External Python dependency: `python-barcode` (from `barcodes_generator_abstract`).

Optional add-on for companies that manufacture (not part of the profile; R10):
`mrp_multi_level` 19.0.1.0.5 and `mrp_multi_level_estimate` 19.0.1.0.0 (I4).

### 5.3 `sales` (11 modules)

| Module                              | Pin (PyPI)   | Replaces |
| ----------------------------------- | ------------ | -------- |
| `contract`                          | 19.0.1.7.1.4 | S1       |
| `product_contract`                  | 19.0.2.0.1.1 | S1       |
| `contract_sale`                     | 19.0.1.0.0.4 | S1       |
| `contract_termination`              | 19.0.1.0.2   | S1       |
| `commission_oca`                    | 19.0.2.1.1.4 | S3       |
| `sale_commission_oca`               | 19.0.1.0.1.6 | S3       |
| `account_commission_oca`            | 19.0.1.0.2.4 | S3       |
| `sales_team_invoiced_target_report` | 19.0.1.0.0.3 | S5       |
| `sale_report_salesman`              | 19.0.1.0.0.2 | S5       |
| `sale_financial_risk` †             | 19.0.1.0.1.2 | —        |
| `sale_order_report_product_image` † | 19.0.1.0.0.4 | —        |

The contract family is chosen over `subscription_oca` because it is Production/Stable
and `subscription_oca` is Beta (our judgement, Q2).

### 5.4 `website` (10 modules)

| Module                                 | Pin (PyPI)   | Replaces |
| -------------------------------------- | ------------ | -------- |
| `website_sale_hide_price` †            | 19.0.1.0.0.8 | —        |
| `website_sale_b2x_alt_price` †         | 19.0.1.1.0   | —        |
| `website_sale_vat_required` †          | 19.0.1.0.1   | —        |
| `website_sale_product_brand` †         | 19.0.2.3.2.2 | —        |
| `website_sale_stock_available` †       | 19.0.1.0.2.2 | —        |
| `website_sale_require_legal` †         | 19.0.1.0.2   | —        |
| `website_sale_cart_expire` †           | 19.0.1.0.0.2 | —        |
| `website_sale_product_minimal_price` † | 19.0.1.1.4   | —        |
| `website_sale_wishlist_keep` †         | 19.0.1.0.1   | —        |
| `website_google_tag_manager` †         | 19.0.1.0.0.5 | —        |

Every website module is marked † because Website and eCommerce are Community apps. The
profile still exists so that a shop gets the B2B set the survey recommends.

Optional add-on for online booking (W4): `resource_booking` 19.0.1.0.2 and
`sale_resource_booking` (PyPI 19.0.1.0.0). Add `website_sale_resource_booking` once P14
is fixed upstream. External Python dependency: `cssselect`.

## 6. Ranked ports and new modules

Ranked by (usage × number of profiles affected) ÷ size, with DR-specific needs first
when they block the `do-accounting` profile (our judgement). **S** is up to about 3
person-days, **M** up to about 2 weeks, **L** more. "Port" means finishing or doing the
19.0 migration in OCA's repository, proposed upstream like `automation_oca` (#3), not
kept here. "New" means a module in this repository, named per `standards/naming.md`. The
names below are proposals, each checked against OCA's 19.0 and 18.0 module lists and
against the Enterprise module names that Community's settings expose.

| Rank | Item                                                                                                                                                                             | Kind | Size | Why                                                                                                                                                                                        |
| ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| P1   | Port `stock_barcodes` to 19.0 (help finish OCA/stock-logistics-barcode PR #742)                                                                                                  | Port | M    | Barcode scanning (I1, H) is the biggest Inventory gap, and nothing is released on 19.0. A PR exists and was updated 2026-11-26.                                                            |
| P1   | `l10n_do_dgii_returns`: ITBIS return IT-1 and withholding return IR-17 figures from posted entries, with the period's closing entry                                              | New  | L    | A4 for DR. Every DR company files IT-1 monthly. Nothing covers it, and `l10n_do_dgii_formats` explicitly leaves it out. Needs its own spec session from DGII's published forms.            |
| P2   | `l10n_do_mis_reports`: MIS Builder templates for the balance sheet, profit and loss and cash flow over the Dominican chart (`l10n_do`)                                           | New  | M    | A2 (H): the statements an accountant prints. MIS templates are data plus a few KPIs. It depends on `mis_builder`. P2's generic half also needs `mis_template_financial_report` (PR #1485). |
| P3   | Port `account_cutoff_start_end_dates` (account-closing PR #383) or `account_spread_cost_revenue` (PR #2422) to generate deferral entries                                                | Port | M    | A9 (M). Both PRs are open; pick one (Q3).                                                                                                                                                  |
| P4   | `l10n_do_bank_statement_import`: sheet-import mappings for the main Dominican banks' CSV/XLSX statement exports                                                                  | New  | S    | A6 (H). Data-only module on `account_statement_import_sheet_file`. Needs sample layouts from customers (Q4); test files must be fictional.                                                 |
| P5   | `currency_rate_update_bcrd`: provider for the Banco Central de la República Dominicana USD/EUR reference rates                                                                   | New  | S    | A16 (H). Every DR company books USD purchases. Blocked on confirming a public, documented rate feed (Q5).                                                                                  |
| P6   | `account_bill_receipt_match`: mark a vendor bill "hold" when billed quantities exceed received quantities, and keep it out of payment batches                                    | New  | S    | I5 (M). Builds on `purchase_reception_status`. Behaviour is ours to design in its spec.                                                                                                    |
| P7   | Subscription revenue: recurring-revenue report (MRR, new, churned, by month) and renewal charge of a saved payment token for `contract`; then shop purchase of contract products | New  | M    | S1 and W2 (M). OCA's contract family lacks both. One spec, two modules (`contract_revenue_report`, `website_sale_contract`): names to confirm against OCA at spec time.                    |
| P8   | Dominican bank payment files for `account_payment_batch_oca` (supplier pay runs)                                                                                                 | New  | M    | A13 (M). Needs each bank's public file specification. Spec session first.                                                                                                                  |
| P9   | Port `sale_rental` (vertical-rental PR #88) and `rental_base`/`rental_pricelist` (17.0) to 19.0                                                                                  | Port | L    | S2 (L). The 19.0 branch is empty, and `rental_base` has no PR.                                                                                                                             |
| P10  | Port `account_loan` (account-financial-tools PR #2235)                                                                                                                           | Port | S    | A18 (L). The PR is open and active.                                                                                                                                                        |
| P11  | Port `delivery_easypost_oca` (delivery-carrier PR #1256)                                                                                                                         | Port | S    | I3 (L). One connector that reaches many carriers.                                                                                                                                          |
| P12  | `mrp_multi_level_schedule`: editable period-by-product demand grid feeding `mrp_multi_level` estimates                                                                           | New  | L    | I4 (L). Only for manufacturers.                                                                                                                                                            |
| P13  | Target-based commission plans on `commission_oca`                                                                                                                                | New  | M    | S3 (M): achievement against monthly, quarterly or yearly targets.                                                                                                                          |
| P14  | Fix `website_sale_resource_booking` upstream: stop importing `odoo.tests` in `models/resource_booking.py` and `controllers/main.py`                                              | Port | S    | W4. It is the only error in the combined install (§7).                                                                                                                                     |

**Not ranked:** consolidation (A19, L, rare in SMBs), marketplace connectors (S4),
cycle-count planner (I7), extra inventory dashboards (I6), website import (W1),
Intrastat, AvaTax and tax units (A23). Each can become an issue if a customer needs it.

## 7. Install test

**What ran.** On 2026-11-30, in this session's container (the OCA CI image
`ghcr.io/oca/oca-ci/py3.10-odoo19.0`, Odoo 19.0 at `/opt/odoo`), we started a scratch
PostgreSQL 16.2 server, because the spec role has no Postgres sidecar. We cloned each
OCA repository's `19.0` branch at the commits in sources §3.1 and put them all on the
addons path. That has the same effect as `oca_install_addons`, which builds the addons
path and installs released packages. We installed the two missing Python libraries
(`python-barcode`, `cssselect`) into a scratch directory, ran
`odoo -i <set> --stop-after-init` on a fresh database for each run, then read the log
and `ir_module_module`.

| Run              | Modules requested                 | Demo data | Requested installed         | Modules installed in total | OCA modules in closure | ERROR/CRITICAL lines (excluding `pg_trgm`) |
| ---------------- | --------------------------------- | --------- | --------------------------- | -------------------------- | ---------------------- | ------------------------------------------ |
| `fin_acc`        | §5.1 (27)                         | yes       | 27/27                       | 91                         | 35                     | 0                                          |
| `fin_inv`        | §5.2 (15)                         | yes       | 15/15 (`mrp` not installed) | 97                         | 16                     | 0                                          |
| `fin_sal`        | §5.3 (11)                         | yes       | 11/11                       | 78                         | 13                     | 0                                          |
| `fin_web`        | §5.4 (10)                         | yes       | 10/10                       | 99                         | 12                     | 0                                          |
| `fin_all`        | §5.1–§5.4 together (63)           | yes       | 63/63                       | 190                        | 75                     | 0                                          |
| `fin_all_nodemo` | §5.1–§5.4 together (63)           | no        | 63/63                       | 188                        | 75                     | 0                                          |
| `fin_opt`        | §5.1–§5.4 + optional add-ons (70) | yes       | 70/70                       | 210                        | —                      | 0                                          |

`fin_opt` adds `mrp_multi_level`, `mrp_multi_level_estimate`, `resource_booking`,
`sale_resource_booking`, `account_fiscal_year_closing`, `subscription_oca` and
`account_invoice_overdue_reminder`. It shows that `contract` and `subscription_oca`, and
`account_credit_control` and `account_invoice_overdue_reminder`, install together
without technical conflict. R9 still keeps them apart, because each pair duplicates a
function.

An earlier round with the first-draft sets (`inst_*` runs: `mrp_multi_level` in
inventory, `website_sale_resource_booking` in website, without `account_usability`) also
installed 25/25, 16/16, 11/11, 11/11 and 63/63. It produced findings 1 and 2 below. The
final `do-accounting` run first failed on a missing Python library (finding 3) and
passed once the library was added.

**Conflicts and findings.**

1. **`website_sale_resource_booking`** imports `odoo.tests.Form` in
   `models/resource_booking.py` and `controllers/main.py`. When it loads, Odoo 19 logs
   `ERROR odoo.tests.common: Importing test framework, avoid importing from business modules and when not running in test mode`.
   The module installs, but this repository's CI runs with `OCA_ENABLE_CHECKLOG_ODOO=1`,
   and `checklog-odoo.cfg` does not ignore that line, so any test run that installs it
   fails. It is therefore kept out of the pinned website set (P14). No other module in
   the combined closure imports `odoo.tests` outside `tests/`.
2. **`mrp_multi_level`** pulls in `mrp` (Manufacturing). It was first in the inventory
   set and installed cleanly (run `inst_inv`), but it is moved to an optional add-on so
   that the `inventory` profile does not install Manufacturing (R10).
3. **Missing Python libraries.** `cssselect` (needed by `resource_booking`),
   `python-barcode` (needed by `barcodes_generator_abstract`) and `openupgradelib`
   (needed by `account_usability`, AGPL-3) are not in the CI image, so Odoo refuses to
   install a module that needs them. CI's `oca_install_addons` installs them from the
   manifests. The profile files must list them (R5).
4. **Environment-only error.** The scratch PostgreSQL build has no `pg_trgm` extension,
   so every run logs
   `ERROR odoo.sql_db: bad query: CREATE EXTENSION IF NOT EXISTS pg_trgm`, and Odoo
   carries on without it. This comes from the scratch server and will not appear on CI's
   Postgres. It is excluded from the error counts above.
5. **Mutually exclusive families were not co-installed.** We did not install
   `account_payment_order` (bank-payment) together with `account_payment_batch_oca`
   (bank-payment-alternative), because both provide payment and debit orders. R9 keeps
   them apart. Whether they can technically co-exist was not tested.
6. Each profile was installed only, with no module's tests run, as the issue asks.
   Released PyPI versions (§5) can be a few commits behind the tested `19.0` heads.

## Behaviour

These requirements are for the implementation session that turns §5 into the
repository's `distribution/` directory and its checks.

### A. Profiles (in the distribution's format)

The distribution spec (`specs/distribution.md`, R20–R26) defines the format: a catalogue
`distribution/modules.toml` and one file `distribution/profiles/<name>.toml` per
profile. This survey only fills them (maintainer review, 2026-11-30; replaces this
spec's earlier `.txt` files).

- **R1.** Every module of §5.1–§5.4 and every optional add-on gets an entry in
  `distribution/modules.toml` under the distribution spec's R20, with its source (PyPI
  `odoo-addon-<module>`), the version of §5 or a newer 19.0 release, and its licence.
  The entry's comment names the feature codes it replaces (for example `# A5, A6`).
- **R2.** The profiles `do-accounting`, `inventory`, `sales` and `website` list exactly
  the modules of §5.1 (27), §5.2 (15), §5.3 (11) and §5.4 (10). They replace the
  distribution spec's seed profiles of the same names (its Q9).
- **R3.** A profile lists only modules released for 19.0 on PyPI. A module whose 19.0
  status is "PR #n" or "18.0 only" is never in a profile. If one is needed before OCA
  releases it, it is pinned to an exact commit in `test-requirements-unreleased.txt`, as
  `automation_oca` is today.
- **R4.** Optional add-ons (§5.2 and §5.4 "optional") are in the catalogue but in no
  profile, grouped by a comment naming the feature code.
- **R5.** The external Python dependencies found on 2026-11-30 go in each catalogue
  entry as the distribution spec says: `do-accounting` needs `openupgradelib` and
  `python-dateutil`; `inventory` needs `python-barcode`; `sales` needs
  `python-dateutil`; `website` needs `geoip2` (already needed by Community's `website`);
  the optional booking add-on needs `cssselect`.

### B. Checks

- **R9.** No profile and no combination of the four profiles contains two modules from
  these mutually exclusive groups:
  - `account_payment_batch_oca` / `account_payment_order`;
  - `contract` / `subscription_oca`;
  - `account_credit_control` / `account_invoice_overdue_reminder`.

  A check script fails, naming the pair, if one does (our design).

- **R10.** Installing the `inventory` profile alone on a fresh database does not install
  `mrp`.
- **R11.** Installing all four profiles together on a fresh 19.0 database ends with
  every listed module in state `installed`. The Odoo log then contains no line at level
  `ERROR` or `CRITICAL` other than those `checklog-odoo.cfg` ignores. This holds both
  with and without demo data.
- **R12.** Every module in the dependency closure of each profile has licence `AGPL-3`
  or `LGPL-3`. The check prints the closure with each module's licence and fails on any
  other licence, naming the module.
- **R13.** No module in any profile imports `odoo.tests` from a file outside its
  `tests/` directory. The check scans the installed addons and names offenders. This is
  the P14 class of defect.
- **R14.** The checks of R9–R13 run in CI on every PR that changes `distribution/` (our
  design). CI uses the repository's normal Postgres service, so the scratch-server
  `pg_trgm` line of §7 cannot occur.

### C. Follow-up issues

- **R15.** Each row P1–P14 of §6 becomes one GitHub issue in this repository. Its title
  starts with the rank, and its body gives the kind (port or new), the size, the feature
  codes it closes and, for ports, the OCA PR to build on. New modules start with a spec
  issue. Ports are done in this repository: either the module is pinned to the OCA PR's
  commit (R3) and fixed here, or the port is kept as a module in this repo. Nothing is
  sent upstream to OCA until the maintainer decides to (OCA upstreaming is deferred,
  2026-11-28).
- **R16.** When an OCA module listed here as "PR #n" or "18.0 only" is released for 19.0
  and it closes a feature gap of §1–§4, the profile gains it through a PR that also
  updates this survey's row.

## Data

No new models. The feature only fills the distribution's `distribution/modules.toml` and
`distribution/profiles/*.toml` (R1–R5). The check script reads those files plus the
installed addons' manifests (licence, dependencies) and Python files (R13).

## Acceptance tests

The tests run on the database of R11 (all four profiles, with demo data) unless stated
otherwise. Company: a fictional Dominican company "Prueba Distribución SRL", currency
DOP, chart `l10n_do`. Customer: "Cliente Ficticio SRL". Vendor: "Suplidor Ficticio SRL".
Tax: ITBIS 18 % sale and purchase from `l10n_do`. All dates are in 2026. Amounts are in
DOP. Where a test names an OCA screen, it means the screen that module adds. Behaviour
tests (4–19) check that the pinned replacement does what §1–§4 say. They are written as
`TransactionCase` tests in a test-only module (see Q7), one test per item.

1. (R1, R2) Read the four profile files and the catalogue. The profiles' module sets
   equal §5.1–§5.4 exactly (27, 15, 11 and 10 modules), and every one has a catalogue
   entry with a PyPI source, a 19.0 version and a licence.
2. (R3) For every catalogue entry used by a profile, PyPI's JSON for
   `odoo-addon-<module>` lists that version. Adding `sale_rental` at 19.0.1.0.0 to the
   `sales` profile makes the check fail with "sale_rental: not released for 19.0".
3. (R9) Add `account_payment_order` (19.0.1.0.8) to the `do-accounting` profile. The
   check fails, naming `account_payment_batch_oca` and `account_payment_order`. Remove
   it and the check passes.
4. (R10) Fresh database, install the `inventory` profile only. Afterwards
   `ir_module_module.state` of `mrp` is not `installed`, and all 15 profile modules are
   `installed`.
5. (R11) Fresh database, install the four profiles together with demo data. All 63
   requested modules are `installed`, and the log has no `ERROR`/`CRITICAL` line outside
   `checklog-odoo.cfg`'s ignores. Repeat without demo data: same result.
6. (R12) Run the licence check on the combined closure of the four profiles. On
   2026-11-30 it prints 75 OCA modules, each `AGPL-3` or `LGPL-3`, and exits 0. Changing
   a test copy of one manifest's licence to `GPL-2` makes it exit non-zero and name that
   module.
7. (R13) Run the scan with `website_sale_resource_booking` (19.0.1.0.1) on the addons
   path. It reports `website_sale_resource_booking/models/resource_booking.py` and
   `website_sale_resource_booking/controllers/main.py`. Run it on the four profiles: it
   reports nothing.
8. (A1, `account_financial_report`) Post a customer invoice dated 2026-01-15 for 1
   service at 1,000.00 + ITBIS 18 % = 1,180.00, due immediately. The trial balance for
   2026-01-01…2026-01-31 shows the receivable account with debit 1,180.00, the income
   account with credit 1,000.00 and the ITBIS payable account with credit 180.00, and
   total debit equals total credit.
9. (A1) Aged partner balance at 2026-03-01 for that invoice: 1,180.00 for "Cliente
   Ficticio SRL", in the bucket that covers 31–60 days overdue (it is 45 days overdue),
   with nothing in any other bucket.
10. (A12, `partner_statement`) Outstanding statement for "Cliente Ficticio SRL" at
    2026-02-28: one open line of 1,180.00, total due 1,180.00.
11. (A11, `account_credit_control`) Policy with level 1 "15 days after due date" and
    level 2 "30 days after due date" (computation mode: due date). Run credit control on
    2026-02-20 (36 days after the due date). It creates one control line for the invoice
    at level 2 with amount due 1,180.00.
12. (A6, `account_statement_import_sheet_file`) Sheet mapping: comma-separated, header
    row, columns `Fecha` (date `%d/%m/%Y`), `Descripcion` (label), `Monto` (signed
    amount). Import a CSV with two rows: `10/02/2026,Deposito Cliente Ficticio,1180.00`
    and `11/02/2026,Comision bancaria,-150.00`. One statement is created with 2 lines
    whose amounts total 1,030.00.
13. (A5, `account_reconcile_oca`) Reconcile the 1,180.00 statement line of test 12 with
    the invoice of test 8. The invoice's payment state becomes "Paid" and its amount due
    is 0.00.
14. (A8, `account_asset_management`) Asset profile: linear, 60 periods, monthly, no
    prorata, no salvage value. Asset "Camion de reparto" bought 2026-01-01 for
    120,000.00. The depreciation board has 60 lines of 2,000.00. After the January to
    March lines are posted, the residual value is 114,000.00.
15. (A10, `mis_builder_budget`) MIS template with KPI "Ingresos" = balance of income
    accounts (credit positive). Budget for January 2026: Ingresos 5,000.00. A report
    with an "actual" column and a "budget" column for January shows 1,000.00 and
    5,000.00.
16. (A13, `account_payment_batch_oca`) Two posted vendor bills of 500.00 and 700.00 for
    "Suplidor Ficticio SRL", due 2026-02-01. Add both to one outbound payment batch and
    confirm it. The batch total is 1,200.00 with 2 lines, and after generating and
    posting, both bills are paid.
17. (S1, `contract`) Customer contract starting 2026-01-01, monthly, invoiced at the
    start of the period, one line "Soporte mensual" 1 × 2,500.00. Run recurring
    invoicing for 2026-01-01. One customer invoice with untaxed amount 2,500.00 is
    created, and the contract's next invoice date is 2026-02-01.
18. (S3, `sale_commission_oca`/`account_commission_oca`) Commission "10 %", fixed
    percentage, on the gross amount. Agent "Vendedor Ficticio" is assigned to "Cliente
    Ficticio SRL". A sale order of 1,000.00 untaxed is confirmed and invoiced, and the
    invoice is posted on 2026-01-20. Settling January 2026 creates one settlement for
    the agent of 100.00.
19. (I2, `quality_control_stock_oca`) Quality test "Inspeccion visual" with one
    qualitative question whose correct answer is "Conforme". Trigger: the receipts
    operation type. Validating a receipt of 10 units of a storable product creates one
    inspection for that receipt. Answering "Conforme" and approving it leaves the
    inspection in a successful (passed) state.

## Integrations

- PyPI JSON API (`https://pypi.org/pypi/<package>/json`), public, to check that a pinned
  version is released (R3). The check reads it at CI time only.
- No other external service.

## Out of scope

- Writing any port or new module of §6 (each is its own issue, R15).
- Manufacturing-only Enterprise features (PLM, shop-floor tablet, work-order
  scheduling), Point of Sale, HR, Services, Marketing and Productivity apps. These are
  separate surveys. Online appointments appear only as W4.
- The AI website importer (W1), RFID and the barcode lookup database (I9).
- Running each OCA module's own tests. The issue asks for an install test only, and OCA
  CI already runs those tests upstream.
- Recommending OCA modules that replace nothing Enterprise-only, beyond the † items of
  §5.

## Open questions

Each question has a default, so implementation can start without waiting.

- **Q1. Payment-order family.** Pin `account_payment_batch_oca`
  (bank-payment-alternative, built on Community's own payment methods) or
  `account_payment_order` (bank-payment, the older family)? _Default: the alternative
  family, as in §5.1._
- **Q2. Subscriptions engine.** `contract` (Production/Stable) or `subscription_oca`
  (Beta, closer to a sales-led subscription flow with stages and pause/resume)?
  _Default: `contract`; `subscription_oca` stays optional and excluded from
  co-installation (R9)._
- **Q3. Deferrals.** Which upstream port for A9: `account_cutoff_start_end_dates` (cut-off
  entries at period end) or `account_spread_cost_revenue` (a spread board per line)?
  _Default: `account_cutoff_start_end_dates`, because `account_invoice_start_end_dates` is
  already pinned and it builds on that._
- **Q4. Dominican banks.** Which banks' statement exports (P4) and payment files (P8) to
  support first, and can customers supply fictionalised sample files? Is any DR bank
  known to offer a public statement API (A7)? _Default: Banreservas, Banco Popular and
  BHD first; no online feed until a public API is documented._
- **Q5. BCRD rates.** Does the maintainer know of a public, documented machine-readable
  feed of Banco Central's reference rates that we may use? _Default: P5's spec session
  checks the BCRD public site first, and if there is no documented feed, P5 drops to
  "not ranked" and rates stay manual._
- **Q6. Follow-up letter wording.** Should the suite ship Spanish (DR) follow-up email
  and letter templates for `account_credit_control` as data in a small module, or leave
  them to each customer? _Default: ship them in P2's module family as data, in our own
  words._
- **Q7. Where the acceptance tests 8–19 live.** A test-only module in this repository
  (proposed name `distribution_profile_test`, not installable in production, depends on
  the four profiles), or a script outside the addons? _Default: the test-only module,
  run in CI by R14._
- **Q8. Profile file format.** Settled: the distribution spec's TOML catalogue and
  profiles (R1–R5).
