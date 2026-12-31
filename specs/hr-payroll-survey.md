---
module: hr-payroll-survey
status: ready
spec_session: a0f46078-4041-40af-b2b1-107893821853
date: 2026-12-31
---

# Survey: HR and Dominican payroll

## Purpose

A company in the Dominican Republic must pay its staff every month or fortnight and must
report that payroll to the social security treasury (TSS), the tax office (DGII) and the
Ministry of Labour. This survey finds what Odoo Community 19.0 and OCA already cover for
HR and payroll, says whether an open payroll engine can carry the Dominican rules,
records those rules with their official sources and worked examples, and lists the files
and forms the authorities expect. From that it proposes two distribution profiles and a
ranked list of ports and new modules (H1…H14), each of which can become its own issue.
The maintainer uses it to plan work. Spec sessions for H-items use §2 and §3 as their
starting point and the worked examples as test oracles. Integrators use it to explain
what the suite can do for payroll today.

This is a survey, not a module spec. Sections 1–8 are findings. The numbered
requirements (R1–R12) cover what an implementation session builds from them: the profile
files, the checks on them and the follow-up issues. It follows the method and
conventions of `specs/oca-replacements.md` and does not repeat it: Accounting,
Inventory, Sales and Website are covered there. That survey left HR out of scope.

### Conventions

The conventions of `specs/oca-replacements.md` ("Conventions") apply, with these
differences:

- **Usage** is our judgement of how widely a small or medium Dominican company with
  employees on payroll uses the feature. It is labelled _(our judgement)_ in every table
  heading. **H**: most such companies; **M**: some; **L**: few.
- **Community 19.0** says whether stock Community 19.0 already has the feature: **yes**,
  **partly** (a piece exists, named) or **no**.
- **19.0 status**, **Licence**, **Maintainers** and **Last activity** are defined as in
  `specs/oca-replacements.md`. All data is as of **2026-12-31**.
- Marks for facts: **[checked]** means read in a source listed in
  `specs/_sources/hr-payroll-survey.md`; **[inferred]** means our conclusion from
  checked facts, with the reasoning given; **[secondary]** means only a non-official
  source says it; **(our design)** marks a choice no source prescribes.
- Amounts are in Dominican pesos (RD$). Figures with two decimals are exact. Worked
  examples use fictional people and companies.
- Legal references: **CT** is the Labour Code (Ley 16-92); **Reg. 258-93** its
  regulation (as amended by Decreto 565-99); **CTrib** the Tax Code (Ley 11-92); **Reg.
  139-98** its income-tax regulation; **Ley 87-01** the social security law (as amended
  by Ley 188-07 and Ley 13-20).

### How Enterprise-only features were established

As in `specs/oca-replacements.md`: a feature is Enterprise-only when its module is
absent from Community 19.0, or Community's settings show it as an upgrade toggle
(`widget="upgrade_boolean"`), or Community's base data lists it as a paid app. Odoo's
public 19.0 user documentation was read only for _what a feature does_; it never states
an edition, so edition was decided from Community source. In Community's HR settings the
upgrade toggles are: payslip reimbursement of expenses, expense receipt scanning,
company expense cards and CV scanning in recruitment. Payroll, appraisals, referrals,
approvals, signing, planning and document management are absent from Community
[checked]. No Enterprise source, instance or screenshot was used. Enterprise technical
names appear here only where Community source names them, so that `standards/naming.md`
rule 2 can be checked.

### What Community 19.0 changed for HR

Community 19.0 has **no `hr_contract` addon**. Contract data now lives in `hr.version`:
a dated record per employee that `hr.employee` inherits. It holds the contract start and
end dates, the trial end date, the monthly wage, the contract type, the salary-structure
type and the working schedule [checked]. `hr_work_entry` keeps work entries generated
from the working schedule. Community defines work-entry types for 14 countries, none of
them the DR [checked]. Every OCA module that depended on `hr_contract` must be reworked
to reach 19.0, which is why many HR modules are still "18.0 only" or "PR #n" [inferred].

`l10n_do` (Community) has payroll **accounts** but no payroll logic. The accounts
include salaries payable, Christmas salary, vacation and bonus payables, TSS, AFP, SFS,
SRL and INFOTEP payables, salary ISR withheld (IR-3), and expense accounts for wages,
Christmas salary, severance and employer contributions [checked].

## 1. Payroll engine

### 1.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                              | Usage | Community 19.0                                                            | Covered otherwise                                                 | Gaps against the feature                                                                                                                                                                                                                               |
| --- | ------------------------------------------------------------------------------------------------ | ----- | ------------------------------------------------------------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| E1  | Salary structures and rules: earnings, deductions, employer costs, formulas per country          | H     | partly: structure **types** only                                          | OCA `payroll` (released)                                          | Covered. No Dominican rules anywhere (E13).                                                                                                                                                                                                            |
| E2  | Payslip per employee and period: compute, check, confirm, cancel, refund                         | H     | no                                                                        | `payroll`                                                         | Covered.                                                                                                                                                                                                                                               |
| E3  | Pay runs: generate payslips for many employees at once                                           | H     | no                                                                        | `payroll` (payslip batches)                                       | No dashboard. Open fix PRs #340 and #341 (multi-company check; employees lost when adding slips to a batch).                                                                                                                                           |
| E4  | Worked days and paid leave from the working schedule, time off and public holidays               | H     | partly: work entries, leave→work-entry mapping                            | `payroll` (worked days from schedule and leaves)                  | **A company-wide public holiday in the period makes the computation fail** (OCA issue #344, fix PR #345); **reproduced** in §7. `payroll` ignores Community work entries. Community's default schedule is 40 h; the DR week is 44 h (data, H3).        |
| E5  | Figures that change by date (caps, tax brackets, minimum wages) kept as data with validity dates | H     | no                                                                        | `payroll_rule_time_parameter` + `base_time_parameter` (18.0 only) | **Nothing on 19.0.** A 19.0 PR for dated parameters (payroll PR #283) was closed unmerged. Rank H2.                                                                                                                                                    |
| E6  | Variable inputs per payslip: overtime hours, commissions, one-off bonuses                        | H     | partly: overtime rulesets in Attendances                                  | `payroll` input lines                                             | Inputs are typed by hand. No link from Community attendance overtime to payslip inputs. Rank H5.                                                                                                                                                       |
| E7  | Recurring deductions and benefits: employee loans, child support, cooperative, insurance         | M     | no                                                                        | `payroll_contract_advantages` (PR #277)                           | Nothing released. The PR still depends on `hr_contract`. Rank H13.                                                                                                                                                                                     |
| E8  | Accounting entry for each payslip, by rule (debit, credit, analytic)                             | H     | no                                                                        | `payroll_account` (released)                                      | One posted entry per payslip [checked]. No option to group a pay run into one entry. Employee partner on payable lines: see E9.                                                                                                                        |
| E9  | Paying net salaries: bank file or payment order from a pay run                                   | H     | partly: employee bank accounts and a salary split (`salary_distribution`) | none                                                              | **No OCA module sends payslips to payment orders.** `payroll_account` puts the employee as partner only on receivable and current-liability lines, so the OCA payment-order wizard (payable lines) does not see net pay [checked + inferred]. Rank H9. |
| E10 | Payslip PDF, and sending it by email                                                             | H     | no                                                                        | `payroll` (report and email wizard)                               | Open bug: email sent without recipient (issue #335, fix PR #336).                                                                                                                                                                                      |
| E11 | Employees see their own payslips (portal or self-service)                                        | M     | no                                                                        | `hr_payroll_document` (PR #279) files PDFs per employee           | No portal access to payslips on any branch. Rank H11.                                                                                                                                                                                                  |
| E12 | Payroll reports: register per run, year-to-date per employee, employer cost by department        | M     | no                                                                        | `payroll` (`payslips.sum` in rules; contribution-register report) | No register, YTD or cost report. Rank H12.                                                                                                                                                                                                             |
| E13 | Country rules for the Dominican Republic                                                         | H     | no                                                                        | none                                                              | **No Odoo payroll module for the DR exists**, in OCA or any open repository found. Rank H3 and following.                                                                                                                                              |
| E14 | Payroll computed elsewhere, imported as journal entries                                          | M     | no                                                                        | `account_payroll_sheet_import` (released)                         | Imports an XLSX of a payroll made outside the suite. A bridge for companies that keep an outside payroll provider. Optional add-on.                                                                                                                    |
| E15 | Reimbursing expenses through the payslip                                                         | L     | no (upgrade toggle)                                                       | none                                                              | Not ranked: Community pays expenses as payables to the employee's partner, which a payment order can pay.                                                                                                                                              |
| E16 | Commission payslips from an imported file; headcount snapshot report                             | L     | no                                                                        | none                                                              | Not ranked. Commissions are E6 inputs; headcount is part of H12.                                                                                                                                                                                       |

### 1.2 Engines found

| Engine                                                                                | Where                                | Licence                                          | 19.0                                    | Maintainers          | Last activity           | Notes                                                                                                                                               |
| ------------------------------------------------------------------------------------- | ------------------------------------ | ------------------------------------------------ | --------------------------------------- | -------------------- | ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| `payroll` + `payroll_account`                                                         | OCA/payroll                          | LGPL-3                                           | released 19.0.1.0.2.8 and 19.0.1.0.0.2  | appstogrow, nimarosa | 2026-11-25              | Fork of Odoo's former LGPL payroll; the oldest code commit says "from odoo v12" (an issue claims v14; conflicting, unverified). Recommended (§1.5). |
| `om_hr_payroll` + `om_hr_payroll_account`                                             | github.com/odoomates/hr (Odoo Mates) | LGPL-3 in manifests; no LICENSE file on 19.0     | 19.0.1.4.3 on branch 19.0 (not on PyPI) | —                    | 2026-12-23              | Same ancestry (author "Odoo Mates, Odoo SA") [inferred]. Not OCA; not on PyPI; no OCA review or CI.                                                 |
| `hr_payroll_community` + `hr_payroll_account_community`                               | github.com/CybroOdoo/OpenHRMS        | repo LICENSE AGPL-3, manifests LGPL-3 (mismatch) | 19.0.1.0.1 on branch 19.0 (not on PyPI) | —                    | 2026-11-24              | Licence mismatch would need clearing before any use. Not OCA.                                                                                       |
| `account_payroll_sheet_import`                                                        | OCA/account-financial-tools          | AGPL-3                                           | released 19.0.1.0.2                     | BernatObrador        | 2026-11-10              | Not an engine: imports an external payroll's results into accounting (E14).                                                                         |
| Dominican localisations (`indexa-git/l10n-dominicana`, `indexa-labs/odoo-dominicana`) | GitHub                               | LGPL-3                                           | 17.0 newest / 20.0 only                 | —                    | 2025-01-16 / 2026-12-30 | **No payroll module** in either.                                                                                                                    |

Other public repositories with payroll modules were found. They have no licence (so they
cannot be used), target Enterprise payroll, or are for other countries. They are listed
in sources §3.4. Only manifests and licence files of non-OCA repositories were read.

### 1.3 OCA `payroll` on 19.0 [checked unless marked]

- **Contracts.** It depends on `hr_holidays` and `mail` only, and adds a salary
  structure and a pay schedule (monthly, quarterly, half-yearly, yearly, weekly,
  fortnightly, twice-monthly) to `hr.version`. A payslip's contract is an `hr.version`
  record, chosen as the version overlapping the period.
- **Rules.** Each rule has a category, a sequence and a code. Its condition is always, a
  range or a Python expression, and its amount is fixed, a percentage of a base or
  Python code. Every user expression is evaluated with Odoo's `safe_eval`. A rule can
  use the payslip, the employee, the contract, earlier rule results, category totals,
  worked days, inputs, and sums over the employee's earlier payslips
  (`payslips.sum(code, from, to)`), which is enough for year-to-date figures. Structures
  have parents; categories have parents; contribution registers name the partner of
  employer contributions.
- **Worked days** are computed from the version's working schedule and the employee's
  leaves, **not** from Community work entries.
- **Batches, refunds, PDF reports, email wizard, multi-company record rules.** No
  portal.
- **Accounting** (`payroll_account`): each rule can carry a debit and a credit account,
  a tax and an analytic account. Confirming a payslip posts one journal entry. The
  partner on a line is the employee's work contact for receivable and current-liability
  accounts, the rule's contribution-register partner for payable accounts, and none
  otherwise.
- **Dated values**: none in 19.0. Rules hold figures in their code unless H2 is done.
- **Open 19.0 issues and fix PRs**: #344/#345 (public holiday in the period), #335/#336
  (email recipient), #321 (a test fails on the last day of a month), #329 (structures
  without company), #330 (worked time bounded by employment dates), #340, #341
  (batches). Issue #324 proposes renaming the models for 20.0 because their names are
  said to clash with another product's when both are installed. We did not check that
  claim. A rename would make a future 20.0 migration larger [inferred].
- **Smoke test (§7, run S1).** A test structure of five rules computed Example A of §2
  exactly (net RD$52,967.35) for March 2026. June 2026 with a company-wide holiday on
  June 4 failed with the NOT NULL error of issue #344.

### 1.4 Can it carry the Dominican rules?

| Dominican need (§2)                                   | How the engine can carry it                                                                   | Missing                                                                                     |
| ----------------------------------------------------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| TSS contributions with caps (2.1)                     | Rules in Python: `min(base, cap) × rate`, per branch, employee and employer                   | Caps and rates by date (E5 → H2)                                                            |
| SRL rate set per employer (2.1)                       | A company-level parameter read by the rule                                                    | The parameter (H3)                                                                          |
| Additional dependants' health charge (2.1)            | Count from employee dependants (`hr_employee_relative`) × the per-capita amount in force      | Dependant flag and per-capita amount by date (H3, H2)                                       |
| ISR scale, exemptions, other employers, credits (2.3) | A rule with the scale from a dated parameter, the base from categories, inputs for other pay  | Scale by year (H2); fields for single withholding agent, other employers' pay, credits (H3) |
| Overtime, night, rest day and holiday pay (2.4)       | Inputs × hourly rate (monthly ÷ 23.83 ÷ hours per day) × factor                               | Inputs from attendance (H5)                                                                 |
| Christmas salary (2.5)                                | A separate structure that sums the year's ordinary salary with `payslips.sum`                 | The structure and its cap (H6)                                                              |
| Vacation pay (2.6)                                    | Leave type with paid days; a rule for vacation pay paid before the leave                      | Structure, accrual data (H7)                                                                |
| Profit sharing (2.7)                                  | A yearly structure; the pool split needs all employees together, so a batch-level computation | Batch-level pool split (H10)                                                                |
| Notice and severance (2.8)                            | A termination structure using the last 12 months' ordinary salary                             | Structure, tenure, delay penalty (H8)                                                       |
| Minimum wage check (2.9)                              | A constraint or warning on `hr.version.wage` against the company's size tier                  | Size tier on the company and the dated minimum (H3)                                         |
| Reporting to TSS, DGII, Ministry of Labour (§3)       | Reports and file exports over confirmed payslips                                              | All of it (H4, H14)                                                                         |

**Conclusion [inferred]:** the engine's rule model is general enough for every Dominican
rule found, as long as figures are kept as dated data (H2) and the yearly and
termination calculations get their own structures. The blocking defect is the public
holiday crash (H1).

### 1.5 Recommendation

Use **OCA `payroll` and `payroll_account`** (our judgement), because:

1. they are the only engine released for 19.0 on PyPI under an OCA review process, with
   two named maintainers and activity in the last 6 weeks;
2. they are LGPL-3, so a Dominican module built only on them (and `l10n_do`) can stay
   LGPL-3 (`standards/licences.md`);
3. their 19.0 port already follows Community's move to `hr.version`;
4. their rule model can carry every rule of §2 (§1.4);
5. the alternatives are not on PyPI, have no OCA review, and one has a licence mismatch.

Risks: young on 19.0 (several open fix PRs; one reproduced crash), dated parameters
missing on 19.0, and a possible model rename in 20.0. H1 and H2 address the first two.

## 2. Dominican rules

Each rule gives its source, the date it took effect, the figures in force on 2026-12-31,
whether it changes, and a worked example. The full source list, with URLs, hashes and
articles, is in sources §5. §8 lists what needs a professional reading before it is
encoded.

### 2.1 TSS contributions (Ley 87-01) [checked]

| Branch                  | Employee | Employer                                             | Source                                             | In force since                                   |
| ----------------------- | -------- | ---------------------------------------------------- | -------------------------------------------------- | ------------------------------------------------ |
| Pension (SVDS, "AFP")   | 2.87 %   | 7.10 %                                               | Ley 87-01 art. 56 as rewritten by Ley 13-20 art. 7 | Ley 13-20 (2020); total 9.97 %                   |
| Health (SFS)            | 3.04 %   | 7.09 %                                               | Ley 87-01 art. 140                                 | final stage of the art. 140 table; total 10.13 % |
| Occupational risk (SRL) | 0 %      | 1 % fixed + 0.10–0.30 % by the employer's risk class | Ley 87-01 arts. 14, 199, 200; TSS FAQ              | the employer's rate is assigned by IDOPPRIL/TSS  |

- **The pension rate** splits as 8.40 % individual account, up to 0.95 % disability and
  survivors insurance, 0.40 % solidarity fund (employer only), 0.07 % SIPEN, 0.10 % TSS
  and 0.05 % DIDA. The 70/30 split applies to 9.57 %: 9.57 × 0.30 = 2.87 and 9.57 ×
  0.70 + 0.40 = 7.10 [inferred arithmetic, matches checked rates].
- **Caps.** Contributions apply to the monthly salary up to a multiple of the **national
  minimum wage for contributions** (SMN): pension 20 SMN (art. 57), health 10 SMN (art.
  143), risk 4 SMN (CNSS Res. 151-10, applied by TSS; the law's art. 201 says 10, see
  §8). The SMN is the simple average of the four private-sector minimum wages (art. 18),
  published by TSS.

  | Valid from | SMN       | SRL cap (4×) | SFS cap (10×) | Pension cap (20×) |
  | ---------- | --------- | ------------ | ------------- | ----------------- |
  | 2025-04-01 | 21,674.80 | 86,699.20    | 216,748.00    | 433,496.00        |
  | 2026-02-01 | 23,223.00 | 92,892.00    | 232,230.00    | 464,460.00        |

  (23,223.00 = (29,988.00 + 27,489.60 + 18,421.20 + 16,993.20) ÷ 4 [inferred, matches
  checked].) TSS Resolución 01-2025 itself could not be downloaded (HTTP 404); the
  figures come from TSS's notices and its FAQ.

- **Floor.** The contribution base is at least one minimum wage of the worker's sector
  (art. 57).
- **Base.** The TSS salary field is ordinary salary + commissions + statutory vacation
  pay. Overtime, incentives, vacation bonuses and profit sharing go to "other pay" (ISR
  only). Christmas salary, notice and severance pay and travel allowances go to
  "ISR-exempt income" (TSS FAQ). Foreign workers without residence are registered but do
  not contribute to the social security branches.
- **Additional dependants.** The worker pays a monthly charge for each additional
  dependant in the health plan (for example a parent): RD$1,970.42 from the October 2026
  notification (CNSS Res. 645-16, TSS notice of 2026-10-05). CNSS Res. 650-02 of
  2026-12-10 raises it to RD$2,052.50, phased in over the January and February 2027
  notifications; the split between the two months is not published yet. The TSS FAQ
  still shows the older RD$1,919.78 (stale).
- **Payment.** TSS issues the monthly notice from the 20th; it is due by the 3rd working
  day of the next month (art. 16). TSS publishes the yearly calendar (December 2026 is
  due 2027-01-07). Late payment costs the previous month's average pension return plus
  0.3 % a month (art. 115 as amended by Ley 13-20).
- **Changes:** rates change only by law. The SMN and caps change when the minimum wage
  changes (TSS resolution). The dependant charge changes by CNSS resolution. The SRL
  rate is per employer.

**Example A (monthly payslip, 2026).** "Ana Ficticia Pérez", monthly salary 60,000.00,
no other pay, employer "Prueba Nómina SRL" with an SRL rate of 1.10 % (fictional),
payslip for March 2026.

| Line                               | Base      | Rate   | Amount        |
| ---------------------------------- | --------- | ------ | ------------- |
| Employee SFS                       | 60,000.00 | 3.04 % | 1,824.00      |
| Employee AFP                       | 60,000.00 | 2.87 % | 1,722.00      |
| Employee ISR (2.3)                 |           |        | 3,486.65      |
| **Net pay**                        |           |        | **52,967.35** |
| Employer SFS                       | 60,000.00 | 7.09 % | 4,254.00      |
| Employer AFP                       | 60,000.00 | 7.10 % | 4,260.00      |
| Employer SRL                       | 60,000.00 | 1.10 % | 660.00        |
| Employer INFOTEP (2.2)             | 60,000.00 | 1.00 % | 600.00        |
| **Employer cost on top of salary** |           |        | **9,774.00**  |

**Example B (caps).** "Bruno Inventado Gómez", monthly salary 300,000.00, same employer,
March 2026. Employee SFS on 232,230.00 = 7,059.79; employee AFP on 300,000.00 (under
464,460.00) = 8,610.00; employer SFS 16,465.11; employer AFP 21,300.00; employer SRL on
92,892.00 at 1.10 % = 1,021.81; INFOTEP 1 % = 3,000.00 (no cap found for INFOTEP; see
§8). Amounts are rounded half up to the cent on each line (our design; no source states
the rounding).

### 2.2 INFOTEP (Ley 116-80)

- **Employer: 1 % of the monthly payroll** (art. 24 a). [checked only through an
  official Senate legal memo quoting the law; INFOTEP's site refused access and the law
  text could not be extracted.] Base: the TSS "INFOTEP salary" field = ordinary salary +
  commissions [checked, TSS FAQ].
- **Worker: 0.5 % of profit-sharing bonuses**, withheld by the employer once a year
  (art. 24 b). [secondary only for the rate; the TSS bonus file cites art. 24 b, which
  is checked.]
- **Collection.** Both go through TSS: the monthly file carries the INFOTEP salary, and
  the bonus file (§3.1) produces a separate INFOTEP liquidation. TSS accumulates monthly
  INFOTEP amounts under RD$300 until they exceed RD$300 [checked, TSS user guide].
- **Changes:** fixed by law. Example: see Example A (600.00) and Example G (0.5 %).

### 2.3 Income tax (ISR) withheld on salaries

**Scale for 2026** [checked: DGII resolution DDG-AR1-2026-00001 and DGII's ISR page]:

| Annual taxable income   | Tax                                            |
| ----------------------- | ---------------------------------------------- |
| up to 416,220.00        | exempt                                         |
| 416,220.01 – 624,329.00 | 15 % of the excess over 416,220.01             |
| 624,329.01 – 867,123.00 | 31,216.00 + 20 % of the excess over 624,329.01 |
| 867,123.01 and above    | 79,776.00 + 25 % of the excess over 867,123.01 |

Inflation indexing was suspended for 2026 by art. 45 of the 2026 budget law (Ley 99-25),
as DGII's resolution states; the exempt amount has been 416,220.00 since 2017. DGII's
fixed amounts differ slightly from the arithmetic (79,774.80 computed, 79,776.00
published); use DGII's published figures (§8).

**Scale from fiscal year 2027** [checked: Ley 30-26 art. 10, promulgated 2026-06-18;
DGII Aviso 10-26]:

| Annual taxable income     | Tax                                                 |
| ------------------------- | --------------------------------------------------- |
| up to 480,000.00          | exempt                                              |
| 480,000.01 – 685,000.00   | 15 % of the excess over 480,000.01                  |
| 685,000.01 – 910,000.00   | 30,750.00 + 20 % of the excess over 685,000.01      |
| 910,000.01 – 4,800,000.00 | 75,750.00 + 25 % of the excess over 910,000.01      |
| 4,800,000.01 and above    | 1,048,250.00 + 27 % of the excess over 4,800,000.01 |

The law indexes this scale every year by the previous year's inflation. Whether DGII
publishes indexed figures for 2027, or a budget law suspends indexing, is not known on
2026-12-31 (§8).

**How withholding works** [checked]:

- The employer withholds every month (CTrib art. 307). The month's base is the salary
  plus other taxable pay of the month, minus the employee's AFP and SFS contributions.
  The month's tax uses 1/12 of the annual exemption (Reg. 139-98 arts. 65, 67). Common
  practice is to multiply the monthly base by 12, apply the scale and divide by 12
  [inferred]; how one-off payments are treated needs an accountant (§8).
- **Exempt:** Christmas salary (CT art. 222), notice and severance pay (CT art. 86,
  CTrib art. 299 k), work-accident indemnities (art. 299 g), travel allowances (art. 299
  l). **Taxable:** overtime, incentives, vacation pay, profit sharing.
- **Several employers:** the employee picks the employer paying the highest salary as
  the single withholding agent, with DGII form IR-10 (Reg. 139-98 art. 73). That
  employer adds the other employers' pay to the base. The others report the chosen
  agent's RNC in the TSS file.
- **Credits:** a balance in the employee's favour ("saldo a favor") is applied in the
  TSS file after an IR-13 filing. An education-expense credit notified by DGII from the
  employee's IR-18 is refunded or offset by the employer in the following months until
  used up (Ley 179-09 art. 3 as rewritten by Ley 30-26 art. 26; DGII Guía 25). From
  fiscal year 2026 the deduction cap is 10 % of taxable income and at most 30 % of the
  exempt amount (RD$124,866.00 for 2026), or 50 % for spending on people with
  disabilities. Payroll does not compute the deduction; it only applies the credit.
- **Filing:** DGII builds the IR-3 return from the TSS file; it is due on the 10th of
  the next month (§3.2). Late payment surcharge: 3 % a month from 2026-07-01 (Ley 30-26
  art. 7), applying also to withholding agents (art. 5).
- **Changes:** the scale is set by law and, from 2027, indexed yearly; DGII publishes
  the year's figures in its January resolution ("DDG-AR1-<year>").

**Example A, ISR (2026).** Base 60,000.00 − 1,824.00 − 1,722.00 = 56,454.00; × 12 =
677,448.00; tax = 31,216.00 + 20 % × (677,448.00 − 624,329.00) = 41,839.80 a year; ÷ 12
= **3,486.65** a month (the payslip line in Example A).

**Same person in 2027 (Ley 30-26 scale, unindexed).** 677,448.00 is in the second
bracket: 15 % × (677,448.00 − 480,000.00) = 29,617.20 a year; **2,468.10** a month.

**Example B, ISR (2026).** Base 300,000.00 − 7,059.79 − 8,610.00 = 284,330.21; × 12 =
3,411,962.52; tax = 79,776.00 + 25 % × (3,411,962.52 − 867,123.00) = 715,985.88; ÷ 12 =
**59,665.49**. Net pay 224,664.72.

**Example C, below the threshold.** Salary 25,000.00: base 25,000.00 − 760.00 − 717.50 =
23,522.50; × 12 = 282,270.00 < 416,220.00: ISR **0.00**. Salary 40,000.00: ISR
**442.65** in 2026 and **0.00** in 2027 (451,632.00 < 480,000.00).

### 2.4 Overtime, night work, rest days and holidays (CT) [checked]

- **Normal time:** up to 8 hours a day and 44 a week (art. 147). Overtime is limited to
  80 hours a quarter (art. 155).
- **Overtime pay** (art. 203): each hour above the normal working time and up to 68
  hours a week at least **+35 %**; above 68 hours a week at least **+100 %**.
- **Night work** (arts. 149, 204): 21:00–07:00; at least **+15 %** per night hour.
- **Weekly rest** (arts. 163–164): 36 uninterrupted hours. Work during it is paid **+100
  %** or compensated with equal rest the following week, at the worker's choice.
- **Holidays** (arts. 165, 205): paid rest. Work on a holiday is paid **+100 %**. Ley
  139-97 moves holidays that fall Tuesday to Friday to the Monday, except fixed ones.
  2026 had 12 holidays: 1 Jan; 5 Jan (Reyes, moved); 21 Jan; 26 Jan; 27 Feb; 3 Apr; 4
  May (Labour Day, moved); 4 Jun; 16 Aug; 24 Sep; 9 Nov (Constitution, moved); 25 Dec.
  The Ministry of Labour publishes each year's list.
- **Hourly rate** (Reg. 258-93 art. 34 d, as amended by Decreto 565-99): monthly salary
  ÷ **23.83** ÷ hours of the normal working day. A daily rate for vacation and profit
  sharing is monthly ÷ 23.83 (art. 32 d). 23.83 = 5.5 days × 52 weeks ÷ 12 [inferred].
- **Changes:** fixed by law; the holiday list changes every year.

**Example D.** Monthly salary 47,660.00, 8-hour day: hourly rate 47,660.00 ÷ 23.83 ÷ 8 =
**250.00**.

| Week or event                                                                           | Computation              | Extra pay |
| --------------------------------------------------------------------------------------- | ------------------------ | --------- |
| 50 hours in the week (6 overtime hours)                                                 | 6 × 250.00 × 1.35        | 2,025.00  |
| 72 hours in the week (24 hours up to 68, 4 above)                                       | 24 × 337.50 + 4 × 500.00 | 10,100.00 |
| 4 night hours inside the normal day                                                     | 4 × 250.00 × 0.15        | 150.00    |
| 8 hours worked on a holiday (reading: hours paid at 200 % on top of the monthly salary) | 8 × 250.00 × 2           | 4,000.00  |

The holiday line is our reading of "+100 %"; the alternative reading (only the 100 %
surcharge, 2,000.00) is listed in §8. With the first week's 2,025.00 as other pay in
March 2026, ISR becomes 1,827.50 (base 47,660.00 + 2,025.00 − 1,448.86 − 1,367.84 =
46,868.30; overtime is not in the TSS base).

### 2.5 Christmas salary ("salario de Navidad", CT arts. 219–222) [checked]

- **Amount:** 1/12 of the ordinary salary earned in the calendar year; overtime and
  profit sharing are excluded (art. 219). Leavers get it in proportion (art. 220, Reg.
  258-93 art. 37).
- **Cap:** 5 legal minimum wages (art. 219). Which minimum wage is not defined (§8).
- **Deadline:** by **20 December** (art. 220), even for people who left earlier.
- **Tax:** exempt from ISR (art. 222; the Ley 204-97 paragraph says even above the cap,
  but Reg. 139-98 art. 48 limits the exemption to 1/12 of the annual salary: §8). Not in
  the TSS base (TSS FAQ field definitions) [inferred from the field list].
- **Changes:** the rule is fixed; the cap follows the minimum wage.

**Example E.** Ana (60,000.00 all year): 60,000.00 × 12 ÷ 12 = **60,000.00**, under any
reading of the cap. A leaver on 2026-07-31 who earned 60,000.00 a month from January:
420,000.00 ÷ 12 = **35,000.00**. A manager earning 400,000.00 a month: 1/12 =
400,000.00, capped at 149,940.00 (5 × 29,988.00, large-company minimum), 116,115.00 (5 ×
23,223.00, SMN) or 84,966.00 (5 × 16,993.20, micro-company minimum), depending on the
reading (§8).

### 2.6 Vacation (CT arts. 177–189) [checked]

- **Days:** 14 working days a year after 1 year of service; 18 after 5 years (art. 177).
  Workers on indefinite contracts with more than 5 months who could not complete a year
  get, by art. 180: more than 5 months 6 days, 6 → 7, 7 → 8, 8 → 9, 9 → 10, 10 → 11, 11
  → 12.
- **Pay:** usual pay plus payments in kind (art. 181); daily rate = monthly ÷ 23.83
  (Reg. 258-93 art. 32). Paid **the day before the vacation starts**, with salary earned
  to that date. Unused vacation is paid on termination whatever the cause (arts. 182,
  184).
- **Scheduling:** the employer posts the schedule in the first 15 days of January (arts.
  186–187); vacation is taken within 6 months (art. 188).
- **Tax:** vacation pay is taxable and in the TSS base.

**Example F.** Ana (60,000.00): daily rate 60,000.00 ÷ 23.83 = 2,517.83; 14 days =
**35,249.69** (computed from the unrounded daily rate and rounded once at the end, our
design); 18 days = 45,321.02; proportional 8 days (more than 7 months) = 20,142.68.

### 2.7 Profit sharing ("bonificación", CT arts. 223–227; Reg. 258-93 art. 38) [checked]

- **Pool:** 10 % of the company's annual net profit, before income tax, shared among
  workers on indefinite contracts (arts. 223, 227).
- **Cap per worker:** 45 days of ordinary salary under 3 years of service, 60 days from
  3 years (art. 223), using the daily rate of §2.6. If the pool cannot pay every cap, it
  is shared in proportion (Reg. 258-93 art. 38 e; the end of that paragraph could not be
  read: §8).
- **Deadline:** between 90 and 120 days after the fiscal year closes (art. 224).
- **Exempt employers** (art. 226): free-zone companies; agricultural, agro-industrial,
  industrial, forestry and mining companies in their first 3 years; agricultural
  companies with capital up to RD$1,000,000.
- **Tax:** taxable as other pay for ISR; INFOTEP withholds 0.5 % (2.2).

**Example G.** Fictional company, net profit 5,000,000.00, pool 500,000.00. Worker A:
60,000.00 a month, 2 years → cap 45 × 2,517.83… = 113,302.56. Worker B: 30,000.00 a
month, 4 years → cap 60 × 1,258.92… = 75,535.04. Caps total 188,837.60 ≤ 500,000.00, so
each gets the cap. INFOTEP 0.5 %: A 566.51, B 377.68. With a pool of 100,000.00 the
proportional reading gives A 60,000.00 and B 40,000.00.

### 2.8 Notice, severance and related payments (CT arts. 75–101) [checked]

| Continuous service   | Notice (art. 76) | Severance (art. 80) | Economic assistance (art. 82) |
| -------------------- | ---------------- | ------------------- | ----------------------------- |
| 3–6 months           | 7 days           | 6 days              | 5 days                        |
| over 6 months–1 year | 14 days          | 13 days             | 10 days                       |
| 1–5 years            | 28 days          | 21 days per year    | 15 days per year              |
| 5 years or more      | 28 days          | 23 days per year    | 15 days per year              |

- **When:** notice and severance on termination by the employer without cause
  (desahucio, arts. 76, 80) and on unjustified dismissal or justified resignation (arts.
  95, 101, which add up to 6 months' salary). Economic assistance on death, incapacity,
  illness of a year, closure or approved staff reduction (art. 82). Retirement with a
  contributory pension releases the employer (Ley 87-01 art. 58). Justified dismissal
  and plain resignation give neither, but proportional Christmas salary and unused
  vacation are always due [inferred from arts. 182, 184, 220].
- **Fraction of a year** over 3 months uses the 6-day / 13-day rules (art. 80). Service
  before 29 May 1992 counts at 15 days a year.
- **Base:** average ordinary salary of the last year (or the time worked) ÷ 23.83 (art.
  85; Reg. 258-93 art. 14). Christmas salary is not counted (art. 219).
- **Payment:** within 10 days; each day late costs one more day's salary (art. 86).
  Exempt from ISR (art. 86; CTrib art. 299 k).
- **Changes:** fixed by law. A Labour Code reform bill exists but is **not law** on
  2026-12-31 (§2.10).

**Example H.** Ana, hired 2021-01-04, desahucio effective 2026-09-30 without worked
notice; average monthly ordinary salary of the last 12 months 60,000.00 (daily
2,517.83…). Service 5 years and almost 9 months. Notice 28 days = **70,499.37**.
Severance: 5 years × 23 days + 13 days for the fraction over 6 months = 128 days =
**322,282.84**. Plus proportional Christmas salary (9 months: 45,000.00) and any unused
vacation. Paid by 2026-10-10; paid on 2026-10-13 it owes 3 extra days (7,553.50).

### 2.9 Minimum wages (Comité Nacional de Salarios resolution CNS-01-2025) [checked]

Private non-sectorised sector, dated 2025-02-26, staged:

| Company size | From 2025-04-01 | From 2026-02-01 (in force) |
| ------------ | --------------- | -------------------------- |
| Large        | 27,988.80       | 29,988.00                  |
| Medium       | 25,656.96       | 27,489.60                  |
| Small        | 17,193.12       | 18,421.20                  |
| Micro        | 15,860.32       | 16,993.20                  |

Size: large ≥ 151 workers or sales > RD$202,000,000; medium 51–150 or
RD$54,000,001–202,000,000; small 11–50 or RD$8,000,001–54,000,000; micro ≤ 10 or ≤
RD$8,000,000; when the two criteria differ, the higher size applies. Part-time (≤ 29 h a
week): hourly minimum = monthly ÷ 23.83 ÷ 8. Separate resolutions cover security guards,
field workers, domestic workers, free zones, construction and non-profits; they are out
of this survey's scope except as data. The committee must review at least every 2 years
(CT art. 456); no newer general resolution was found.

**Example I.** A medium company enters a monthly wage of 27,000.00 on an employee's
version dated 2026-03-01: below 27,489.60, so the suite must warn (H3, our design).

### 2.10 Figures that change, and how a company updates them

| Figure                            | Value on 2026-12-31                            | Valid from            | Published by                 | Changes                     | How it is updated in the suite (our design)                                                                          |
| --------------------------------- | ---------------------------------------------- | --------------------- | ---------------------------- | --------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Minimum wages by size (2.9)       | 29,988.00 / 27,489.60 / 18,421.20 / 16,993.20  | 2026-02-01            | Comité Nacional de Salarios  | at least every 2 years      | A new dated parameter version shipped in a module update; a company may add one itself.                              |
| SMN and the TSS caps (2.1)        | 23,223.00; 92,892.00 / 232,230.00 / 464,460.00 | 2026-02-01            | TSS resolution               | with the minimum wage       | Same.                                                                                                                |
| TSS rates (2.1)                   | 3.04/7.09, 2.87/7.10                           | Ley 13-20             | Congress                     | rarely                      | Same.                                                                                                                |
| SRL rate of the employer (2.1)    | per company, 1.10–1.30 %                       | —                     | IDOPPRIL/TSS to the employer | when reassigned             | A company setting with a validity date.                                                                              |
| Additional dependant charge (2.1) | 1,970.42                                       | Oct 2026 notification | CNSS resolution, TSS notice  | irregular                   | Dated parameter; 2,052.50 from the January–February 2027 notifications once TSS publishes the split.                 |
| ISR scale (2.3)                   | 2026 scale                                     | 2026-01-01            | law; DGII yearly resolution  | yearly (indexing from 2027) | Dated parameter per year; the 2027 version is shipped from Ley 30-26 and replaced if DGII publishes indexed figures. |
| Education credit cap (2.3)        | 124,866.00                                     | FY 2026               | law; DGII                    | with the exemption          | Informative only; the employer applies DGII's notified credit.                                                       |
| Holidays (2.4)                    | 12 dates of 2026                               | yearly                | Ministry of Labour           | yearly                      | Public-holiday records per year; shipped as data for the next year when published.                                   |
| Christmas salary cap (2.5)        | 5 × a minimum wage                             | —                     | follows 2.9                  | with the minimum wage       | Computed from the dated minimum wage chosen after §8's reading.                                                      |

## 3. Files and reports

| Obligation                                                            | Who and when                                                            | Official format public?                                                                                                                         | Channel                     |
| --------------------------------------------------------------------- | ----------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------- |
| TSS monthly payroll file (`AM`), retroactive (`AR`)                   | every employer; monthly window to the 3rd working day of the next month | **Yes**: TSS "Instructivo para construcción de archivos de autodeterminación y novedades" v6.0 (2025-06-25), tss.gob.do/documentos/instructivos | file upload in SUIR Plus    |
| TSS changes file (`NV`): hires, exits, leave, salary changes          | as they occur, same window                                              | **Yes**: same instructivo                                                                                                                       | upload or web form          |
| TSS ISR correction (`RT`, "rectificativa IR-3")                       | after paying the TSS notice                                             | **Yes**: same instructivo (its header positions are inconsistent)                                                                               | upload                      |
| TSS INFOTEP bonus file (`BO`)                                         | when profit sharing is paid                                             | **Yes**: TSS instructivo v3.0 (2025-06-18)                                                                                                      | upload                      |
| TSS additional dependants file (`RD`)                                 | when a dependant is added or removed                                    | **Yes**: TSS instructivo v5.0 (2025-06-20)                                                                                                      | upload                      |
| TSS payment notice                                                    | issued from the 20th; due 3rd working day of the next month             | n/a                                                                                                                                             | paid at banks               |
| DGII IR-3 (monthly salary withholding)                                | by the 10th of the next month                                           | **No file exists**: DGII builds it from the TSS file; the employer checks DGII's per-employee sheet and accepts it online                       | DGII online office          |
| DGII IR-4                                                             | —                                                                       | DGII's per-employee calculation sheet, downloaded at IR-3 time; not filed                                                                       | download                    |
| DGII IR-13 (annual salary withholding summary)                        | yearly (opened 2026-03-10 for 2025; exact deadline not confirmed)       | **No file**: pre-filled from the IR-3s, accepted online                                                                                         | DGII online office          |
| DGII IR-17 (27 % tax on fringe benefits in kind)                      | monthly by the 10th                                                     | No file; interactive form. Already covered by `l10n_do_dgii_returns`                                                                            | DGII online office          |
| Ministry of Labour DGT-3 (staff list)                                 | within 15 days of starting; renewed by 15 January                       | **No**: the upload file is made by an Excel template available only after login                                                                 | ovi.mt.gob.do (SIRLA), paid |
| DGT-4 (changes to the staff list), DGT-5 (occasional staff)           | within 5 days after month end (Reg. 258-93 art. 17)                     | **No** (same)                                                                                                                                   | same                        |
| DGT-2 (overtime)                                                      | first 10 days of the month, for the previous month                      | **No** (same)                                                                                                                                   | same                        |
| DGT-9, DGT-12, DGT-11 (suspension, end of suspension, seasonal staff) | on the event                                                            | **No**                                                                                                                                          | same                        |
| Bank file for salaries                                                | each pay run                                                            | **Only Banesco** publishes one (same file as suppliers, code `PN`)                                                                              | bank portal                 |

### 3.1 TSS files [checked]

All TSS files are fixed width with three record types: one header `E`, one detail `D`
per worker and one summary `S` with a 6-digit record count that includes the header and
summary. The employer's RNC or cédula takes 11 positions, right-aligned and padded with
spaces. Periods are `MMAAAA`, dates `DDMMAAAA`, amounts 16 positions with a decimal
point and two decimals, zero-padded. Suggested names are `<process>_<RNC>_<MMAAAA>.txt`.

- **`AM`/`AR`**: header of 20 positions; detail of 22 fields over 366 positions: payroll
  key, document type (`C` cédula, `N` social security number, `P` passport), document
  number, names and two surnames, sex and birth date (only for foreigners without
  cédula), TSS salary, voluntary contribution, ISR salary (if different), other pay,
  single withholding agent's RNC, other employers' pay, total exempt income (left at
  zero), balance in favour, INFOTEP salary (if different), income type (`0001`–`0008`),
  and three coded exempt-income columns of 18 positions (`01` Christmas salary, `02`
  notice, severance, travel allowances and accident indemnities, `03` child-support
  withholding). Each upload replaces the earlier one for the period.
- **`NV`**: as `AM`, plus a change type (`IN` hire, `SA` exit, `VC` vacation, `LV`
  voluntary leave, `LM` maternity leave, `LD` disability leave, `AD` data or salary
  change) and start and end dates; 384 positions.
- **`RT`**: ISR fields only, 312 positions. The header's lengths and positions
  contradict each other (§8).
- **`BO`**: per worker, the bonus amount; produces a separate INFOTEP liquidation.
- **`RD`**: holder and dependant documents; the published template has an add/remove
  column the layout lacks (§8).
- **Not specified anywhere:** character encoding, line endings, and how accented letters
  and ñ in names are written (§8).
- TSS also publishes Excel templates that write these files by macro, and a structure
  validator. The templates contain a hidden sheet of real identity numbers; nothing from
  them may be copied into the repository. The validator was not run.

### 3.2 DGII [checked]

- **ISR on salaries goes only through the TSS file.** DGII prepares IR-3 from it; the
  employer downloads the per-employee sheet (IR-4), checks it and accepts the return by
  the 10th. If not accepted it counts as filed. Corrections are made in the TSS payroll
  (`AR` or `RT`), never at DGII.
- **IR-13** is the yearly summary of the IR-3s, accepted online.
- **IR-17** carries the 27 % tax on fringe benefits in kind (housing, vehicles and
  similar benefits for identified employees); cash benefits are salary.
  `l10n_do_dgii_returns` already computes IR-17.
- **Certificates for employees** are issued by DGII on request, with an employer letter
  stating position, time and salary. No rule was found requiring employers to issue a
  yearly withholding certificate themselves.
- **What the suite needs (H14)**: a monthly check that compares the ISR withheld per
  employee with what the TSS file declared, so that the employer can verify DGII's IR-4
  sheet before accepting IR-3 (our design).

### 3.3 Ministry of Labour [checked]

All forms are filed and paid in the ministry's online office. DGT-3 lists each worker
with document, education, disability, hire date, shift, occupation, salary and the
year's vacation dates; DGT-4 lists changes (shift, occupation, salary, vacation,
transfer, hire, exit) dated in the month; DGT-2 lists overtime hours of the previous
month. Bulk upload is a text file made by a template that can be downloaded only after
login, so **no public layout exists**. The suite can produce printable and spreadsheet
lists with the same data for the user to type or paste (H14, our design). No form exists
for Christmas salary or profit sharing. No rule on payslip content was found (§8).

### 3.4 Bank files for salaries and `l10n_do_bank_payment_file`

`l10n_do_bank_payment_file` (in this repository) adds the Dominican bank directory and
Banesco's payment file to OCA payment orders. Its payment method line can already mark a
file as payroll (`PN`) instead of suppliers (`PP`) [checked]. Re-checked on 2026-12-31:
**Banesco is still the only bank with a public layout**; the same file serves payroll
and suppliers. For salaries it lacks [checked against its spec and code; the needs are
our design]:

1. **Payslips as the source.** Payment lines come only from payable move lines; nothing
   turns a pay run's net pay into an order (E9).
2. **Employee identity and account.** It reads the partner's tax ID and bank account; an
   employee's cédula and salary account live on the employee.
3. **Payroll per order.** `PN` is fixed per method line, not chosen per order from its
   origin.
4. **Payroll debit account.** A separate payroll account needs a separate journal.
5. **Confidentiality.** Salaries are visible to all accounting users in the order and
   the attached file; descriptions may reveal amounts; email and phone may be added.
6. **Payroll checks.** One line per employee, no grouping with other payables, skip zero
   net pay, one execution date.
7. **Bank answers.** Rejected lines are not read back.

Other banks (Popular, Banreservas, BHD, Scotiabank and others) publish no layout; see
that module's Q1 and Q2 and this survey's Q5.

## 4. HR around payroll

### 4.1 Feature map _(usage: our judgement)_

| #    | Feature (our words)                                                               | Usage | Community 19.0                                        | Covered otherwise                                                                          | Gaps against the feature                                                                                             |
| ---- | --------------------------------------------------------------------------------- | ----- | ----------------------------------------------------- | ------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------- |
| HR1  | Employee records with two surnames, cédula, social security number, dependants    | H     | partly: identity and social security fields           | `hr_employee_firstname`, `hr_employee_second_lastname`, `hr_employee_relative`             | Covered. Which relatives are "additional dependants" for TSS is DR data (H3).                                        |
| HR2  | Contracts with dated changes: wage history, contract type, end date, trial period | H     | yes (`hr.version`)                                    | `hr_contract_reference` (contract numbers, optional)                                       | Contract documents and renewal wizards are 18.0 only. Not ranked.                                                    |
| HR3  | Seniority for vacation, profit sharing and severance                              | H     | partly: contract start date on the version            | `hr_employee_service` (PR #1584)                                                           | Tenure across several versions: part of H3 (our design).                                                             |
| HR4  | Working schedule of 44 hours (Mon–Fri 8 h, Saturday 4 h)                          | H     | yes (resource calendars)                              | —                                                                                          | DR schedule as data in H3.                                                                                           |
| HR5  | Attendance: check-in and out, kiosk, reports                                      | M     | yes (`hr_attendance`)                                 | `hr_attendance_reason`, `hr_attendance_report_theoretical_time` (optional)                 | Covered.                                                                                                             |
| HR6  | Overtime from attendance, by day and week, with pay factors                       | M     | partly: overtime rulesets with rates (19.0)           | —                                                                                          | Whether rulesets express the 44 h / 68 h weekly tiers is not verified. No night hours. No link to payslips. Rank H5. |
| HR7  | Time off: types, allocations, accrual by seniority (14 → 18 days)                 | H     | yes (accrual plans with levels)                       | `hr_holidays_natural_period` (optional)                                                    | The DR vacation plan and art. 180 scale as data (H7).                                                                |
| HR8  | Public holidays, with Ley 139-97 moves                                            | H     | yes (company-wide holidays on schedules)              | `hr_holidays_public` (yearly lists, optional)                                              | Yearly DR list as data (H3). Engine crash with holidays (H1).                                                        |
| HR9  | Expenses: claims, approval, posting, reimbursement, advances                      | M     | partly: expenses without sheets (19.0 dropped sheets) | `hr_expense_sheet`, `hr_expense_advance_clearing`; `hr_expense_tier_validation` (optional) | Covered. Receipt scanning and company cards are Enterprise toggles; not ranked.                                      |
| HR10 | Recruitment: jobs, applicants, stages, interviews                                 | M     | yes (`hr_recruitment`)                                | —                                                                                          | Offer letters with salary proposals are not in Community; not ranked.                                                |
| HR11 | Appraisals: periodic reviews, goals, feedback                                     | L     | no (paid-app stub)                                    | `hr_appraisal_oca` (18.0 only; 20.0 PR, no 19.0 PR)                                        | Rank H13.                                                                                                            |
| HR12 | Employee documents: copies of ID, contracts, certificates                         | M     | partly: attachments, ID card image fields             | `hr_employee_document` (released); `dms` (released, optional); `hr_dms_field` (PR #489)    | Covered for storage. No expiry reminders; not ranked.                                                                |
| HR13 | Electronic signature of contracts                                                 | L     | no                                                    | `sign_oca` (released, optional)                                                            | Covered as an optional add-on.                                                                                       |
| HR14 | Payslip delivery to employees                                                     | H     | no                                                    | `payroll` email wizard                                                                     | Email bug (H1); no portal (H11).                                                                                     |
| HR15 | Payroll accounting entries                                                        | H     | no                                                    | `payroll_account`                                                                          | Account mapping to `l10n_do`'s payroll accounts (H3).                                                                |
| HR16 | Skills, training, timesheets, fleet, equipment                                    | L     | yes                                                   | —                                                                                          | Not payroll; not ranked.                                                                                             |
| HR17 | Referrals, approval requests                                                      | L     | no                                                    | none                                                                                       | Not ranked.                                                                                                          |
| HR18 | Medical examinations, work accidents                                              | L     | no                                                    | `hr_employee_medical_examination` (released); `hr_accident` (PR #1690)                     | Not pinned; not ranked.                                                                                              |

### 4.2 OCA module facts (HR and payroll)

| Module                                  | Repository              | 19.0 status                    | Licence | Maintainers                   | Last activity |
| --------------------------------------- | ----------------------- | ------------------------------ | ------- | ----------------------------- | ------------- |
| `payroll`                               | payroll                 | released 19.0.1.0.2            | LGPL-3  | appstogrow, nimarosa          | 2026-11-25    |
| `payroll_account`                       | payroll                 | released 19.0.1.0.0            | LGPL-3  | appstogrow, nimarosa          | 2026-11-18    |
| `payroll_contract_advantages`           | payroll                 | PR #277                        | LGPL-3  | nimarosa                      | 2026-11-22    |
| `payroll_hr_public_holidays`            | payroll                 | PR #278                        | AGPL-3  | nimarosa                      | 2026-11-24    |
| `hr_payroll_document`                   | payroll                 | PR #279                        | AGPL-3  | peluko00                      | 2026-09-25    |
| `hr_payroll_period`                     | payroll                 | PR #347 (newest release 16.0)  | —       | —                             | 2026-12-23    |
| `payroll_rule_time_parameter`           | payroll                 | 18.0 only                      | LGPL-3  | appstogrow, nimarosa          | —             |
| `payroll_rule_tag`                      | payroll                 | 18.0 only                      | LGPL-3  | dreispt, nimarosa             | —             |
| `base_time_parameter`                   | server-tools            | 18.0 only                      | LGPL-3  | appstogrow, nimarosa          | —             |
| `account_payroll_sheet_import`          | account-financial-tools | released 19.0.1.0.2            | AGPL-3  | BernatObrador                 | 2026-11-10    |
| `hr_employee_firstname`                 | hr                      | released 19.0.1.1.1            | AGPL-3  | Savoir-faire Linux, luisg123v | 2026-07-25    |
| `hr_employee_second_lastname`           | hr                      | released 19.0.1.0.2            | AGPL-3  | luisg123v                     | 2026-12-26    |
| `hr_employee_relative`                  | hr                      | released 19.0.1.0.0            | AGPL-3  | —                             | 2026-05-01    |
| `hr_employee_document`                  | hr                      | released 19.0.1.0.1            | AGPL-3  | —                             | 2026-12-01    |
| `hr_contract_reference`                 | hr                      | released 19.0.1.0.0            | AGPL-3  | —                             | 2026-11-16    |
| `hr_employee_calendar_planning`         | hr                      | released 19.0.1.4.3            | AGPL-3  | victoralmau, pedrobaeza       | 2026-12-16    |
| `hr_employee_medical_examination`       | hr                      | released 19.0.1.0.2            | AGPL-3  | —                             | 2026-12-04    |
| `hr_employee_service`                   | hr                      | PR #1584                       | AGPL-3  | —                             | 2026-11-06    |
| `hr_appraisal_oca`                      | hr                      | 18.0 only (20.0 PR #1636)      | AGPL-3  | ebauza, pedrobaeza            | —             |
| `hr_accident`                           | hr                      | PR #1690 (newest release 17.0) | —       | —                             | 2026-12       |
| `hr_attendance_reason`                  | hr-attendance           | released 19.0.1.0.0            | LGPL-3  | —                             | 2026-11-25    |
| `hr_attendance_report_theoretical_time` | hr-attendance           | released 19.0.1.1.0            | AGPL-3  | —                             | 2026-10-24    |
| `hr_contract_update_overtime`           | hr-attendance           | PR #331                        | LGPL-3  | Shide, rafaelbn               | 2026-12-10    |
| `hr_holidays_public`                    | hr-holidays             | released 19.0.1.0.5            | AGPL-3  | —                             | 2026-12-04    |
| `calendar_public_holiday`               | calendar                | released 19.0.1.0.1            | AGPL-3  | —                             | 2026-12-06    |
| `hr_holidays_natural_period`            | hr-holidays             | released 19.0.1.0.2            | AGPL-3  | victoralmau                   | 2026-09-16    |
| `hr_expense_sheet`                      | hr-expense              | released 19.0.1.0.5            | AGPL-3  | victoralmau                   | 2026-12-30    |
| `hr_expense_advance_clearing`           | hr-expense              | released 19.0.1.0.1            | AGPL-3  | kittiu, Saran440              | 2026-12-26    |
| `hr_expense_tier_validation`            | tier-validation         | released 19.0.1.0.0            | AGPL-3  | ps-tubtim                     | 2026-12-26    |
| `dms`                                   | dms                     | released 19.0.1.3.1            | LGPL-3  | —                             | 2026-12-15    |
| `hr_dms_field`                          | dms                     | PR #489                        | AGPL-3  | victoralmau                   | —             |
| `sign_oca`                              | sign                    | released 19.0.1.1.0            | AGPL-3  | etobella                      | —             |

More modules (18.0-only and PR-only HR modules, timesheet modules) are listed in sources
§3 with the same columns; none of them closes a gap ranked in §6.

## 5. Recommended pinned set

Proposed only; `distribution/` and `docs/module-names.md` are unchanged. Pins are the
newest 19.0 release on PyPI on 2026-12-31 (sources §4). Two **new** profiles are
proposed (our design, Q1): `hr`, useful in any country, and `do-payroll`, which needs
the Dominican accounting profile.

### 5.1 Profile `hr` (title "Employees and HR"; no `country`)

| Module                        | Source    | Pin (PyPI)   | Covers           |
| ----------------------------- | --------- | ------------ | ---------------- |
| `hr`                          | community | —            | HR1, HR2, HR4    |
| `hr_attendance`               | community | —            | HR5, HR6 (part)  |
| `hr_holidays`                 | community | —            | HR7, HR8         |
| `hr_work_entry_holidays`      | community | —            | E4 (leave codes) |
| `hr_expense`                  | community | —            | HR9              |
| `hr_recruitment`              | community | —            | HR10             |
| `hr_skills`                   | community | —            | HR16             |
| `hr_employee_firstname`       | oca       | 19.0.1.1.1.1 | HR1              |
| `hr_employee_second_lastname` | oca       | 19.0.1.0.2   | HR1              |
| `hr_employee_relative`        | oca       | 19.0.1.0.0.2 | HR1 (dependants) |
| `hr_employee_document`        | oca       | 19.0.1.0.1   | HR12             |
| `hr_expense_sheet`            | oca       | 19.0.1.0.5   | HR9              |
| `hr_expense_advance_clearing` | oca       | 19.0.1.0.1.5 | HR9              |

`hr_expense` pulls in `account`. Python dependency: `python-dateutil`
(`hr_employee_relative`), already in Community's requirements.

### 5.2 Profile `do-payroll` (title "Dominican payroll"; `requires = ["do-accounting", "hr"]`; `country = "DO"`)

| Module            | Source | Pin (PyPI)   | Covers                     |
| ----------------- | ------ | ------------ | -------------------------- |
| `payroll`         | oca    | 19.0.1.0.2.8 | E1–E4, E6, E10, E12 (part) |
| `payroll_account` | oca    | 19.0.1.0.0.2 | E8                         |

The H-modules of §6 join this profile as they are built (H1's fixed `payroll` as an
`oca-unreleased` pin, per `specs/distribution.md` R8). Until H1, H2 and H3 exist this
profile gives the engine only: **a company cannot run a Dominican payroll with it yet**,
and the profile description must say so (R4).

### 5.3 Optional add-ons (catalogue only, in no profile)

| Module                                  | Pin (PyPI)   | Covers | Note                                                                                |
| --------------------------------------- | ------------ | ------ | ----------------------------------------------------------------------------------- |
| `account_payroll_sheet_import`          | 19.0.1.0.2   | E14    | Needs `pandas` and `openpyxl>=3.1.0` (§7 finding 2).                                |
| `hr_holidays_public`                    | 19.0.1.0.5   | HR8    | Yearly holiday lists; brings `calendar_public_holiday` (needs `openupgradelib`).    |
| `hr_attendance_report_theoretical_time` | 19.0.1.1.0.4 | HR5    | Needs `hr_holidays_public`.                                                         |
| `hr_attendance_reason`                  | 19.0.1.0.0.3 | HR5    |                                                                                     |
| `hr_employee_calendar_planning`         | 19.0.1.4.3   | HR4    | Schedules that change by date. Skips Community's time-off demo data (§7 finding 3). |
| `hr_holidays_natural_period`            | 19.0.1.0.2   | HR7    | Leave counted in calendar days.                                                     |
| `hr_expense_tier_validation`            | 19.0.1.0.0.5 | HR9    | Brings `base_tier_validation` 19.0.1.8.1.1.                                         |
| `hr_contract_reference`                 | 19.0.1.0.0.3 | HR2    |                                                                                     |
| `sign_oca`                              | 19.0.1.1.0.2 | HR13   |                                                                                     |
| `dms`                                   | 19.0.1.3.1   | HR12   |                                                                                     |

Why public holidays stay with Community (our judgement): OCA `payroll` reads Community's
company-wide holidays on the working schedule, so one source of holidays is simpler; the
OCA yearly lists are an option for companies that want them.

## 6. Ranked ports and new modules

Ranked by need: first what blocks any Dominican payroll, then what every Dominican
employer must do every month or year, then the rest; within a level by usage ÷ size (our
judgement). **S** is up to about 3 person-days, **M** up to about 2 weeks, **L** more.
"Port" means doing or finishing a 19.0 migration in this repository, pinned to an OCA
commit or kept here, as `specs/oca-replacements.md` R15 describes. "New" means a module
in this repository. Names are proposals, checked against OCA's 18.0, 19.0 and 20.0
module lists and against the Enterprise names Community exposes; each H-item's spec
session confirms them.

| Rank | What the user gets                                                                                                                                                                                                                                                                                                                                                                             | Kind | Size | Depends on | Why it ranks here                                                                                     | Main risk                                                                                                                       |
| ---- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- | ---- | ---------- | ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| H1   | Payslips that compute in months with public holidays, and payslip emails that reach the employee: `payroll` pinned to OCA fix PRs #345 and #336 (and #330, worked time bounded by employment dates)                                                                                                                                                                                            | Port | S    | —          | Reproduced crash (§7) in any month with one of the 12 yearly holidays. Nothing else works without it. | The PRs change or are replaced before merge; an unreleased pin must be maintained (distribution R8, R10).                       |
| H2   | Figures with validity dates (caps, rates, brackets, minimum wages) that rules read by date: port `base_time_parameter` and `payroll_rule_time_parameter` (18.0, LGPL-3) to 19.0                                                                                                                                                                                                                | Port | M    | —          | Every Dominican figure changes by date (§2.10). Without it, each change means editing rule code.      | OCA closed a different 19.0 design (PR #283) unmerged: upstream may not take this port; we may carry it here (Q2).              |
| H3   | `l10n_do_payroll`: Dominican monthly and fortnightly payroll: structure, categories, TSS (SFS, AFP, SRL with caps; additional dependants), INFOTEP 1 %, ISR (scale, exemptions, single withholding agent, other employers' pay, balance in favour, IR-18 credit), minimum-wage warning by company size, 44 h schedule, holidays, accounts mapped to `l10n_do`, figures 2025–2027 as dated data | New  | L    | H1, H2     | The core (E13). Examples A–C and I become its tests.                                                  | Legal readings of §8; rounding; an accountant must review before use (Q4).                                                      |
| H4   | `l10n_do_payroll_tss`: TSS files `AM`, `AR`, `NV`, `RT` from confirmed payslips and employee changes, checked against the instructivo v6.0                                                                                                                                                                                                                                                     | New  | M    | H3         | Mandatory every month for every employer; it also feeds DGII's IR-3.                                  | Defects and gaps in the published layout (§3.1, §8); TSS's validator cannot be used as an oracle.                               |
| H5   | `l10n_do_payroll_christmas`: Christmas salary run in December and for leavers, with the cap                                                                                                                                                                                                                                                                                                    | New  | S    | H3         | Mandatory every year for every employer (Example E).                                                  | The cap's minimum wage (§8).                                                                                                    |
| H6   | `l10n_do_payroll_overtime`: overtime (+35 %, +100 % over 68 h), night (+15 %), rest-day and holiday hours as payslip inputs, from Community attendance or typed; DGT-2 list                                                                                                                                                                                                                    | New  | M    | H3         | Common in retail, security, hospitality and industry (HR6); feeds DGT-2.                              | Community overtime rulesets may not express weekly tiers; holiday-pay reading (§8).                                             |
| H7   | `l10n_do_payroll_vacation`: DR accrual plan (14/18 days, art. 180 scale), vacation pay before the leave, payout of unused days                                                                                                                                                                                                                                                                 | New  | M    | H3         | Every employee, every year (Example F).                                                               | Interplay with Community accruals and with the TSS `VC` change type.                                                            |
| H8   | `l10n_do_payroll_termination`: termination settlement: notice, severance, economic assistance, proportional Christmas salary and vacation, late-payment days, `SA` change for TSS                                                                                                                                                                                                              | New  | M    | H3, H5, H7 | Every leaver (Example H); errors here end in labour court.                                            | Readings of fractions and pre-1992 service (§8).                                                                                |
| H9   | `payroll_payment_batch`: net pay of a pay run into an OCA payment order, paid to the employee's salary account, with payroll confidentiality; Banesco `PN` file through `l10n_do_bank_payment_file`                                                                                                                                                                                            | New  | M    | H1, H3     | Every company pays salaries by bank (E9, §3.4).                                                       | Depends on AGPL-3 `account_payment_batch_oca`, so it is AGPL-3; only Banesco has a public layout.                               |
| H10  | `l10n_do_payroll_profit_sharing`: yearly profit sharing: pool, caps, proportional split, INFOTEP 0.5 %, ISR, TSS `BO` file                                                                                                                                                                                                                                                                     | New  | M    | H3, H4     | Required yearly for most companies (Example G).                                                       | Reg. 258-93 art. 38 e not fully read; fiscal years that do not match the calendar (§8).                                         |
| H11  | Employees see and download their payslips in the portal                                                                                                                                                                                                                                                                                                                                        | New  | S    | H1         | Common request; replaces printed payslips (E11).                                                      | Privacy of salary data; OCA's `hr_payroll_document` (PR #279) encrypts with the ID number, which is weak; our spec must decide. |
| H12  | `l10n_do_payroll_reports`: payroll register per run, year-to-date per employee, employer cost by department, monthly ISR check against the TSS file (IR-3/IR-4), yearly IR-13 check                                                                                                                                                                                                            | New  | S    | H3, H4     | Accountants need them every month (E12, §3.2).                                                        | Low.                                                                                                                            |
| H13  | Port `hr_appraisal_oca` to 19.0                                                                                                                                                                                                                                                                                                                                                                | Port | M    | —          | Appraisals are Enterprise-only (HR11); usage L.                                                       | Only a 20.0 PR exists; the module must be reworked for `hr.version`.                                                            |
| H14  | `l10n_do_payroll_labour_forms`: DGT-3 yearly staff list and DGT-4/DGT-5 monthly change lists as printable and spreadsheet reports                                                                                                                                                                                                                                                              | New  | S    | H3         | Mandatory, but filed by typing or with the ministry's own template.                                   | No public upload layout (Q5); the value is limited to preparing data.                                                           |

**Not ranked:** recurring deductions and benefits (E7; `payroll_contract_advantages` PR
#277 may be released by OCA first; revisit after H3), reimbursing expenses through
payslips (E15), commission payslips (E16), referrals and approvals (HR17), contract
documents and renewal (HR2), seniority module (HR3, inside H3), medical examinations and
work accidents (HR18), recruitment offers (HR10).

**Licences.** H2 and H3–H8, H10–H12 and H14 can be LGPL-3 if they depend only on
`payroll`, `payroll_account`, the H2 modules and Community; depending on any AGPL-3
module (for example `hr_employee_relative` for dependants) makes them AGPL-3
(`standards/licences.md`). H9 is AGPL-3. The choice is for each spec session.

## 7. Install test

**What ran.** On 2026-12-31, in this session's container (the OCA CI image, Odoo 19.0 at
`/opt/odoo`, Python 3.10), we started a scratch PostgreSQL 16.2 server, as the spec role
has no Postgres sidecar. We downloaded the released 19.0 wheels of every OCA module in
§5 and their OCA dependencies from PyPI, and the 91 OCA wheels locked in
`distribution/requirements.txt`, unpacked them onto the addons path together with this
repository's modules and `automation_oca` at the commit pinned in
`distribution/requirements-unreleased.txt`. Missing Python libraries (`openupgradelib`,
`pandas`, `python-barcode`, later `openpyxl` 3.1.2) went into a scratch directory on
`PYTHONPATH`. Each run was `odoo server -i <set> --stop-after-init` on a fresh database;
we then read the log and `ir_module_module`. Error counts exclude the scratch server's
`pg_trgm` line (finding 4 of `specs/oca-replacements.md` §7).

| Run              | Modules requested                                                                         | Demo | Requested installed | Installed in total | ERROR/CRITICAL lines     |
| ---------------- | ----------------------------------------------------------------------------------------- | ---- | ------------------- | ------------------ | ------------------------ |
| `hrfinal`        | profile `hr` exactly (§5.1, 13)                                                           | yes  | 13/13               | 80                 | 0                        |
| `dopayfinal`     | `hr` + `do-accounting` (33) + `do-payroll` (2) (48)                                       | yes  | 48/48               | 131                | 0                        |
| `allfinal`       | all six existing profiles + `hr` + `do-payroll` (98)                                      | yes  | 98/98               | 237                | 0                        |
| `allfinalnodemo` | as `allfinal`                                                                             | no   | 98/98               | 235                | 0                        |
| `hr`             | first draft: §5.1 + `hr_holidays_public` and `hr_attendance_report_theoretical_time` (15) | yes  | 15/15               | 83                 | 0                        |
| `pay`            | first draft: the `hr` run's set + `do-accounting` + `do-payroll` (50)                     | yes  | 50/50               | 134                | 0                        |
| `all`            | first draft: all six existing profiles + the `hr` run's set + `do-payroll` (100)          | yes  | 100/100             | 240                | 0                        |
| `allnodemo`      | as `all`                                                                                  | no   | 100/100             | 238                | 0                        |
| `opt`            | as `all` + the other 8 optional add-ons of §5.3 (108), first try                          | yes  | 0/108               | —                  | 2 (finding 2)            |
| `opt`            | the same, with `openpyxl` 3.1.2                                                           | yes  | 108/108             | 249                | 0; 1 warning (finding 3) |
| S1               | smoke test of `payroll` in the `pay` database (§1.3)                                      | —    | —                   | —                  | 1 (finding 1)            |

The first-draft runs had the two public-holiday modules in `hr`; they moved to the
optional add-ons (§5.3), and the `*final` runs check the profiles exactly as proposed.
In `hrfinal`, `payroll` stays uninstalled; in `dopayfinal`, `payroll`,
`payroll_account`, `l10n_do` and `account_payment_batch_oca` are installed (R8).

**Findings.**

1. **Public holiday crash (reproduced).** In run S1 a test structure (salary, employee
   SFS and AFP with caps, ISR 2026 scale, net) computed March 2026 for a 60,000.00 wage
   with net 52,967.35, as Example A. For June 2026, after adding a company-wide holiday
   on 2026-06-04 to the working schedule, filling the worked days failed:
   `null value in column "code" of relation "hr_payslip_worked_days" violates not-null constraint`.
   This is OCA issue #344 (H1). Worked days also showed 22 days for March on Community's
   default 40-hour schedule, not the DR's 44-hour week (H3 data).
2. **`openpyxl` version.** `account_payroll_sheet_import` requires `openpyxl>=3.1.0`.
   The CI image (Python 3.10) has 3.0.9, so Odoo refused to install the `opt` set
   (`External dependency version mismatch`). The distribution image (Python 3.12) pins
   3.1.2 in `distribution/requirements.txt`, and CI's `oca_install_addons` installs
   manifest dependencies, so this matters only for a hand-built environment; the run was
   repeated with `openpyxl` 3.1.2. The catalogue entry must list it (R5).
3. **Demo data skipped with `hr_employee_calendar_planning`.** In the second `opt` run,
   Odoo logged
   `Module hr_holidays demo data failed to install, installed without demo data`.
   Reproduced with only `hr_employee_calendar_planning` and `hr_holidays`: a Community
   demo leave falls outside the schedule that the OCA module gives the employee, and
   Odoo rejects it ("not supposed to work during that period"). It affects demo data
   only, but this repository's CI checks the log for warnings (`checklog-odoo.cfg` lists
   the warnings it ignores) [inferred], so this add-on must stay out of every profile
   (R5).
4. **No `odoo.tests` imports** outside `tests/` in any of the 20 OCA modules of §5 (the
   check of `specs/oca-replacements.md` R13).
5. **Licences.** Every module of §5 and their OCA dependencies is AGPL-3 or LGPL-3:
   `payroll`, `payroll_account`, `dms` and `hr_attendance_reason` are LGPL-3, the rest
   AGPL-3.
6. **Log noise.** Every run logs a warning that `pdfminer.six` is missing (Community's
   attachment indexing) and one about `http_interface`; neither is an error, and the
   profiles' runs had no other warnings.
7. **Not tested:** the modules' own test suites; installing `hr_holidays_public` and
   Community's holidays together beyond loading (both installed without conflict);
   anything of §6, which does not exist yet.

## 8. Needs an accountant or labour lawyer

These points must be read by a professional before H3–H14 encode them. Each H-item's
spec lists the ones it touches as open questions with a configurable default.

1. **Christmas salary cap**: which "minimum wage" (company size tier, the TSS SMN or the
   lowest tier) caps 5 minimum wages (CT art. 219) (Example E).
2. **Christmas salary above 1/12**: CT art. 222 (Ley 204-97) exempts it from ISR even
   above the cap; Reg. 139-98 art. 48 limits the exemption to 1/12 of annual salary.
3. **SRL cap**: Ley 87-01 art. 201 says 10 SMN; CNSS Res. 151-10 and TSS apply 4 SMN.
4. **SRL rate**: where each employer's rate is published and when it changes.
5. **TSS base**: the TSS FAQ lists statutory vacation pay both in the TSS salary and in
   "other pay"; confirm the treatment of vacation pay, overtime, Christmas salary,
   profit sharing, notice and severance in each TSS field.
6. **INFOTEP**: confirm the 0.5 % on profit sharing and the 1 % base (no cap?) from the
   text of Ley 116-80, which could not be read; check exemptions for non-profit or
   public employers.
7. **Additional dependants' charge**: whether it reduces the ISR base; how the 2027
   increase is split between January and February.
8. **Monthly ISR method for irregular pay**: annualising the month (Reg. 139-98 art. 65
   adds other pay to the month's salary) can push one month into a higher bracket;
   confirm the method for overtime, bonuses and profit sharing.
9. **ISR fixed amounts**: DGII publishes 79,776.00 where arithmetic gives 79,774.80; we
   use DGII's figure. Confirm.
10. **2027 scale**: whether DGII indexes the Ley 30-26 scale for 2027 or a budget law
    suspends it (re-check DGII's January 2027 resolution).
11. **Holiday pay**: whether "+100 %" for work on a holiday means 200 % of the hourly
    rate on top of the monthly salary, or only the 100 % surcharge (Example D).
12. **Profit sharing**: the end of Reg. 258-93 art. 38 e (pool below the caps), and
    fiscal years that do not match the calendar year.
13. **Severance**: fractions of a year at exactly 6 months; service before 1992.
14. **Payslip content and records**: whether any rule prescribes payslip content; the
    current form of the "Libro de Sueldos y Jornales" and of the registers of CT art.
    161; whether the printed schedule notice of CT art. 159 is still required.
15. **TSS layouts**: the `RT` header positions, the `BO` and `RD` detail positions, the
    `RD` add/remove column, income-type labels, and the encoding of names.
16. **Sources that disagree**: INFOTEP payment "1st–10th" (secondary) against TSS's 3rd
    working day; the field-worker minimum wage scaled to an 8- or 10-hour day.

## Behaviour

These requirements are for the implementation session that turns §5 into `distribution/`
entries, and for the follow-up issues.

### A. Profiles

- **R1.** Every module of §5.1–§5.3 that is not a Community addon gets a catalogue entry
  in `distribution/modules.toml` (distribution spec R20) with `source = "oca"`, its
  repository, the version of §5 or a newer 19.0 release, its licence and a `covers` line
  naming the feature codes of §1 and §4. Community addons of §5.1 that the catalogue
  lacks get `source = "community"` entries.
- **R2.** A profile `hr` lists exactly the 13 modules of §5.1 and has no `country`.
- **R3.** A profile `do-payroll` lists exactly the 2 modules of §5.2, has
  `requires = ["do-accounting", "hr"]` and `country = "DO"`.
- **R4.** The description of `do-payroll` says that it installs the payroll engine and
  that Dominican rules are not yet included, until H3 is in the profile (our design:
  users must not believe they can file with it).
- **R5.** The optional add-ons of §5.3 are in the catalogue and in no profile. The
  entries record the external Python dependencies found: `pandas` and `openpyxl>=3.1.0`
  (`account_payroll_sheet_import`), `openupgradelib` (`calendar_public_holiday`),
  `python-dateutil` (`hr_employee_relative`). `hr_employee_calendar_planning` stays out
  of every profile (§7 finding 3).
- **R6.** Only modules released on PyPI for 19.0 are in a profile; H1's fixed `payroll`
  enters as `oca-unreleased` under the distribution spec's R8–R10.

### B. Checks

- **R7.** Installing every profile together, with and without demo data, ends with every
  listed module installed and no `ERROR` or `CRITICAL` log line outside
  `checklog-odoo.cfg`'s ignores (distribution spec R24, R103).
- **R8.** Installing the `hr` profile alone does not install `payroll`; installing
  `do-payroll` installs `hr`'s and `do-accounting`'s modules.
- **R9.** The licence check of the combined closure (oca-replacements R12) passes with
  the new profiles, and the `odoo.tests` import scan (oca-replacements R13) reports
  nothing for them.

### C. Follow-up issues and figures

- **R10.** Each row H1–H14 of §6 becomes one issue whose title starts with its rank. The
  body gives the kind, size, dependencies, the feature codes and §2/§3 sections it
  covers, and the §8 points it must ask about. New modules start with a spec issue.
- **R11.** The spec of each H-item that computes money uses this survey's worked
  examples that concern it as acceptance tests, with the same inputs and results, or
  records why a professional's reading (§8) changed a figure.
- **R12.** When a figure of §2.10 changes (a new resolution or law), the change is made
  as a new dated value in the module that holds it, and this survey's table is updated
  in the same PR (our design).

## Data

No new models from this survey. R1–R6 fill `distribution/modules.toml` and two profile
files. The figures of §2.10 are the data the H-modules will hold, with validity dates.

## Acceptance tests

Company "Prueba Nómina SRL" (fictional), Dominican Republic, currency DOP, chart
`l10n_do`, a medium company. Employee "Ana Ficticia Pérez" (fictional), monthly wage
60,000.00 on a version starting 2026-01-01.

1. (R2, R3) Read the profile files: `hr` lists the 13 modules of §5.1; `do-payroll`
   lists `payroll` and `payroll_account`, requires `do-accounting` and `hr`, country
   `DO`.
2. (R1, R5, R6) Every OCA module of §5.1–§5.3 has a catalogue entry with
   `source = "oca"`, a 19.0 version, its licence (`payroll`: LGPL-3,
   `hr_employee_firstname`: AGPL-3) and, for `account_payroll_sheet_import`, `pandas`
   and `openpyxl>=3.1.0`.
3. (R4) `suitectl profiles list` shows `do-payroll` with a description that says the
   Dominican rules are not yet included.
4. (R7) Fresh database, all profiles with demo data: every listed module is installed
   and the log has no `ERROR`/`CRITICAL` line outside the ignores. Same without demo
   data. On 2026-12-31 that was 98 requested modules and 237 installed (§7, `allfinal`).
5. (R8) Fresh database, profile `hr` only: `payroll` is not installed and the 13 modules
   are. Then profile `do-payroll`: `payroll`, `payroll_account`, `l10n_do` and
   `account_payment_batch_oca` are installed.
6. (R9) The licence check prints `payroll` LGPL-3 and `hr_employee_document` AGPL-3 and
   exits 0; the import scan reports nothing.
7. (R6, H1) With H1's pinned `payroll`, a payslip for Ana for June 2026, with a
   company-wide holiday on 2026-06-04 on her schedule, fills its worked days without
   error, and the holiday is not counted as a worked day. With the released 19.0.1.0.2.8
   the same step fails (§7 finding 1).
8. (R11, H3) A payslip for Ana for March 2026 with the Dominican structure gives
   employee SFS 1,824.00, employee AFP 1,722.00, ISR 3,486.65, net 52,967.35, employer
   SFS 4,254.00, employer AFP 4,260.00, employer SRL 660.00 (company rate 1.10 %) and
   INFOTEP 600.00 (Example A).
9. (R11, H3) Bruno, 300,000.00, March 2026: employee SFS 7,059.79, employee AFP
   8,610.00, ISR 59,665.49, net 224,664.72, employer SRL 1,021.81 (Example B).
10. (R11, H3, R12) Ana's March 2027 payslip with the Ley 30-26 scale and no indexing
    gives ISR 2,468.10. Adding a 2027 scale version dated 2027-01-01 changes 2027
    payslips and leaves March 2026's at 3,486.65.
11. (R11, H3) A wage of 27,000.00 on a version dated 2026-03-01 at a medium company
    warns that it is below 27,489.60 (Example I).
12. (R11, H6) Wage 47,660.00, 6 overtime hours in a week: overtime 2,025.00; ISR for
    March 2026 1,827.50 (Example D).
13. (R11, H5) Christmas salary 2026 for Ana: 60,000.00; for a leaver on 2026-07-31 at
    60,000.00 a month: 35,000.00 (Example E).
14. (R11, H7) Vacation pay of 14 days for Ana: 35,249.69 (Example F).
15. (R11, H8) Ana's termination on 2026-09-30 (hired 2021-01-04): notice 70,499.37;
    severance 322,282.84; proportional Christmas salary 45,000.00 (Example H).
16. (R11, H10) Profit sharing, pool 500,000.00: A 113,302.56 and B 75,535.04; INFOTEP
    566.51 and 377.68. Pool 100,000.00: A 60,000.00 and B 40,000.00 (Example G).

## Integrations

- PyPI JSON API, read at CI time to check pinned versions (as in
  `specs/oca-replacements.md`).
- TSS, DGII and the Ministry of Labour are reached only by the user uploading or typing
  what the suite prepares. No module calls a government service.

## Out of scope

- Writing any H-item (each is its own issue, R10), and any change to `distribution/`,
  `docs/module-names.md` or any module in this PR.
- Public-sector payroll, domestic workers, free-zone, construction and other sectorised
  minimum wages beyond recording that their resolutions exist.
- Pension and health providers' own files (SIPEN, SISALRIL): employers report only
  through TSS.
- Running the OCA modules' own tests; OCA CI runs them.
- Proprietary payroll products and any Odoo Enterprise material.

## Open questions

Each has a default so that work can start. They are also in the PR's questions.

- **Q1. Profiles.** Two new profiles, `hr` (any country) and `do-payroll` (requires
  `do-accounting` and `hr`), or one Dominican HR-and-payroll profile? _Default: two, as
  in §5._
- **Q2. Dated parameters.** Port OCA's `base_time_parameter` and
  `payroll_rule_time_parameter` (H2), or build a small dated-figures model inside
  `l10n_do_payroll`? _Default: port, LGPL-3, kept in this repository until OCA releases
  a 19.0 version._
- **Q3. Pay frequencies.** Monthly and fortnightly in H3? _Default: both (our judgement
  of Dominican practice); weekly later if a customer needs it._
- **Q4. Professional review.** Will the maintainer arrange a review of §8 by an
  accountant and a labour lawyer before H3 ships? _Default: H-modules stay
  `development_status` "Alpha", and each §8 point is a company setting with a documented
  default, until reviewed._
- **Q5. Layouts behind logins.** May a spec use a layout that a customer obtains after
  logging in (the ministry's DGT template, a bank's payroll layout)? _Default: no, until
  the maintainer confirms the terms allow it; DGT forms are produced as reports only._
- **Q6. 2027 ISR scale.** Ship the Ley 30-26 scale as the 2027 version now and replace
  it if DGII publishes indexed figures? _Default: yes._
- **Q7. Unreleased `payroll` fixes.** Pin `payroll` to a commit with OCA PRs #345 and
  #336 (as `automation_oca` is pinned), or wait for OCA to release them? _Default: pin
  now (H1); unpin when released (distribution R10)._
