---
module: currency_rate_update_bcrd
status: ready
spec_session: fedafafc-c145-4abc-96dc-4a146137f0cc
date: 2026-11-30
---

# Banco Central (Dominican Republic) exchange rates for OCA's rate updater

## Purpose

Every company in the Dominican Republic that buys, sells or holds US dollars or euros
must convert those amounts to Dominican pesos (DOP). Usually it uses the reference rates
of the Banco Central de la República Dominicana (BCRD). OCA's `currency_rate_update`
(pinned for 19.0, survey item A16) can fetch rates on a schedule, but it only ships a
European Central Bank provider. This module adds a **BCRD provider**. Each day it reads
the rates BCRD publishes and stores them as Community currency rates for USD, EUR and
the other currencies BCRD quotes. By default it follows DGII's conventions: the buy
rate, dated the day it is used. The users are the accounting manager, who sets up the
provider, and the accountants who post foreign-currency invoices and bills.

Requirements are numbered R1…R60. "(our design)" marks behaviour that no allowed source
prescribes and that we chose. "(measured)" marks a fact measured on what BCRD or DGII
served on 2026-11-30 (sources §1–§3). Spanish values in `code` style are BCRD's own
labels. The implementation must match them.

### Answer to the survey question (oca-replacements Q5)

A public, machine-readable source exists and needs no account. BCRD publishes two Excel
workbooks (`.xlsx`) at stable HTTPS addresses on its CDN, linked from its "Mercado
cambiario" statistics page. Both hold the complete daily series and are refreshed every
business day before 7:00 p.m. Dominican time (section B). BCRD also runs an API ("API
BCRD"), but only approved users can call it, with a token and an IP allow-list (R49).
This module uses the workbooks. P5 can therefore stay ranked.

### Terms used in this spec

| Term             | Meaning                                                                                                                                                                                              |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| USD workbook     | `TASA_DOLAR_REFERENCIA_MC.xlsx`: BCRD's spot-market reference rate for the US dollar, buy (`Compra`) and sell (`Venta`), one row per market day (R8).                                                |
| Other workbook   | `TASAS_CONVERTIBLES_OTRAS_MONEDAS.xlsx`: BCRD's buy rates for other convertible currencies (EUR, CAD, GBP…), one row per market day (R9).                                                            |
| Market day       | A date that has a row in a workbook. BCRD publishes rows only for its business days. Weekends and Dominican public holidays have no row (measured, R10).                                             |
| Market date      | The date of a workbook row. That day's market closes at 5:30 p.m. (USD) and the rate is published the same evening (R11).                                                                            |
| Applicable date  | The date on which a market date's rate is used. DGII uses the **next market day** after the market date (R12, R24).                                                                                  |
| Provisional date | An applicable date guessed for the newest row, before the next market day is known: the next Monday–Friday after the market date (R25).                                                              |
| DOP value        | The number BCRD publishes: pesos per one unit of the foreign currency, e.g. `58.1000` DOP per USD.                                                                                                   |
| Rate record      | A Community `res.currency.rate` row (date, currency, company, rate). OCA's module adds a link to the provider that wrote it, and clears that link when a user edits the rate or date (sources §4.1). |
| Provider         | An OCA `res.currency.rate.provider` record: company, service, currencies, schedule, last successful run (sources §4.1).                                                                              |

## Behaviour

### A. Module, dependencies, installation

- **R1.** One module, `currency_rate_update_bcrd` (OCA's naming pattern for provider
  modules: `currency_rate_update_xe`, `currency_rate_update_frankfurter`; sources §4.2).
  The manifest follows AGENTS.md rule 14: licence `AGPL-3` (it depends on AGPL-3
  `currency_rate_update`; `standards/licences.md`), version `19.0.1.0.0`,
  `development_status` `Beta`. It depends only on OCA `currency_rate_update` (AGPL-3, as
  a dependency only, which `standards/licences.md` allows). It does **not** depend on
  `l10n_do`, so a company outside the Dominican Republic can also use it (R30).
- **R2.** No new Python dependency. Downloads use `requests`. Workbooks are read with
  `openpyxl`. Both are in Community's `requirements.txt` (sources §4.3).
- **R3.** The module adds the value `bcrd`, labelled "Banco Central de la República
  Dominicana", to the provider's `service` selection, with `ondelete` "set default" as
  OCA's ECB provider does. Installing the module creates no provider and downloads
  nothing.
- **R4.** The module ships no BCRD data: no workbook, no rate, no sample copied from
  BCRD files. All test fixtures are generated with fictional values (R54; Q1).

### B. What BCRD publishes (measured on 2026-11-30, sources §1)

These are facts, not requirements. The requirements that depend on them cite them.

- **R5.** _Page:_ "Mercado cambiario"
  (`https://www.bancentral.gov.do/a/d/2538-mercado-cambiario`) loads its content in a
  frame from `/a/CustomView/2538-mercado-cambiario`. Under "Tasa de cambio de referencia
  del mercado spot" it links, for the US dollar, a PDF for today, a PDF table for the
  current year, the USD workbook and an interactive history page. Under "Otras monedas
  convertibles" it links a PDF and the other workbook.
- **R6.** _Addresses:_
  `https://cdn.bancentral.gov.do/documents/estadisticas/mercado-cambiario/documents/TASA_DOLAR_REFERENCIA_MC.xlsx`
  and
  `https://cdn.bancentral.gov.do/documents/estadisticas/mercado-cambiario/documents/TASAS_CONVERTIBLES_OTRAS_MONEDAS.xlsx`.
  They are served over HTTPS only (plain HTTP gets `400`). The files come from Azure
  blob storage behind a CDN, with `Content-Type: application/octet-stream`, `ETag`,
  `Last-Modified` and `Accept-Ranges`. The server answers `304` to `If-None-Match` and
  to `If-Modified-Since`. It answered `200` to every client name tried (`curl`,
  `python-requests`, `Python-urllib`, a custom name). Sizes: 358,938 and 924,327 bytes.
  The Internet Archive's index shows that the USD file was an `.xls` file in 2021 and
  has been `.xlsx` since at least January 2023. The address has changed once, so it must
  be configurable (R14).
- **R7.** _Freshness:_ both workbooks had `Last-Modified: Fri, 27 Nov 2026 21:15 GMT`
  (5:15 p.m. in Santo Domingo, UTC−4 all year). Their last row was dated 2026-11-27.
  BCRD's publication calendar promises the daily USD reference rate and the daily buy
  rates of convertible currencies "by 7:00 p.m. the same day", marked final.
- **R8.** _USD workbook layout:_ seven sheets. The daily sheet is named `Diaria`. Row 1
  is a title, row 2 is empty, and row 3 is the header `Año`, `Mes`, `Día`, `Compra`,
  `Venta`. Data starts at row 4, one row per market day, in ascending date order, from
  1991-01-02 to 2026-11-27: 9,014 rows, no duplicate dates. `Año` and `Día` are
  integers. `Mes` is a three-letter Spanish abbreviation (`Ene`, `Feb`, `Mar`, `Abr`,
  `May`, `Jun`, `Jul`, `Ago`, `Sep`, `Oct`, `Nov`, `Dic`). 43 rows carry a trailing
  space (`Ene `, `Jul `, the latest in January 2018). Rates are numbers (floats; 144 old
  rows hold an integer). Since 2020 they have up to 4 decimals, with one 5-decimal
  value. Columns F–K exist but are empty. The other sheets (monthly, quarterly and
  yearly averages and period ends) are not used.
- **R9.** _Other workbook layout:_ the daily sheet is named `Diario`, with the same
  title, empty row and header row as R8. Its header is `Año`, `Mes`, `Día`, then one
  column per currency, named in Spanish capitals without accents: `DOLAR AUSTRALIANO`,
  `REAL BRASILENO`, `DOLAR CANADIENSE`, `FRANCO SUIZO`, `YUAN CHINO`,
  `DERECHO ESPECIAL DE GIRO`, `CORONA DANESA`, `EURO`, `LIBRA ESTERLINA`, `YEN JAPONES`,
  `CORONA NORUEGA`, `LIBRA ESCOCESA`, `CORONA SUECA`, `DOLAR ESTADOUNIDENSE`,
  `*BOLIVAR FUERTE VENEZOLANO` (with a leading asterisk). Data rows run from 2004-01-02
  to 2026-11-27: 5,743 rows. They are followed by 19 empty rows and one footnote row
  whose first cell is text. 21 rows have `May ` with a trailing space. Some currencies
  are empty in early years. `EURO` is filled on every row. There is a single value per
  currency (a buy rate) with up to 4 decimals. `YEN JAPONES` is about `0.38`, so it
  carries only 4 significant digits.
- **R10.** _Market days:_ rows exist only for business days. In 2025 and 2026 each
  missing weekday is a Dominican public holiday (for example 2026-01-01, 2026-04-02 and
  2026-04-03, 2026-11-09). The longest gap since 2010 is 5 days (Holy Week). Weekend
  rows exist only in a few old periods (1999, 2001–2002, 2006, 2009). The two workbooks
  have the same market days since 2020, except two dates missing from the other workbook
  (2022-09-19, 2023-01-02).
- **R11.** _Meaning:_ BCRD defines the USD reference rate as a weighted average of the
  spot transactions of financial institutions and exchange agents made before 5:30 p.m.
  BCRD computes the other currencies from the IMF's international quotes against the
  dollar. Their `DOLAR ESTADOUNIDENSE` column equals the USD buy rate on 1,729 of 1,730
  market days since 2020. BCRD's daily notice (`tasaus_mc.pdf`) says the closing buy and
  sell rates of a day serve as the reference for BCRD's own operations until the next
  business day. It also says that, under the Junta Monetaria resolution of 14 August
  2003, the **buy** rate is the one used for daily revaluation of foreign-currency
  assets and liabilities.
- **R12.** _DGII's convention (sources §2):_ in DGII's help forum, DGII staff answered
  that the dollar rate for daily tax transactions is the **buy** rate. They also
  explained that BCRD publishes in the evening the rate that will be used the next day,
  and lists it under the day of publication, while DGII lists it under the day it is
  used. They recommend DGII's list. DGII's 2026 table (`Dolar2026.pdf`, 333 days) was
  compared with the USD workbook. On every listed day except one, DGII's value is BCRD's
  buy rate of the **previous market day**, and weekends and holidays repeat the value of
  the last market day before them (the "next market day" rule of R24). The exception is
  2026-03-09: DGII shows `60.3088`, which matches BCRD's other workbook for 2026-03-06,
  while the USD workbook has `60.308`. BCRD's files can therefore differ and be
  corrected after publication (R36). DGII also said that taxpayers may use a rate agreed
  with the client or BCRD's rate of the day.
- **R13.** _Terms of use (sources §1.4):_ BCRD's site terms say the content belongs to
  BCRD. They forbid commercialising, distributing or transmitting it without BCRD's
  prior authorisation. They allow use free of charge for informational or educational,
  non-commercial purposes, with mention of the source. BCRD may block access from
  sources whose behaviour it considers anomalous. The site has no `robots.txt` (`www`
  redirects to an error page; the CDN answers `400`). See Q1.

### C. Download settings

- **R14.** The two addresses are system parameters, created at install with the values
  of R6 (our design): `currency_rate_update_bcrd.usd_url` and
  `currency_rate_update_bcrd.other_url`. An administrator can change them without a code
  change if BCRD moves a file (R6).
- **R15.** A download is one HTTPS `GET` with a 30-second timeout (connect and read) and
  the header `User-Agent: currency_rate_update_bcrd/19.0` (our design: a plain, honest
  client name, which BCRD accepts; R6). No cookies, no login, no query string.
- **R16.** Only `https://` addresses on hosts equal to `bancentral.gov.do` or ending in
  `.bancentral.gov.do` are requested. Both the configured address and every redirect
  target are checked **before** any request is sent. Redirects are followed by the
  module itself (automatic redirects off), at most 3. A configured address or redirect
  that breaks the rule is a failure (R33), and no connection is made to it. Tests may
  allow extra hosts, which may then use `http://`, through the system parameter
  `currency_rate_update_bcrd.test_allowed_hosts` (comma-separated, empty by default). A
  non-empty value has no effect unless Odoo runs in test mode
  (`odoo.tools.config["test_enable"]`) (our design).
- **R17.** A response other than `200`, a body larger than 20 MB (checked while reading,
  with the body streamed), or a body that does not start with the ZIP signature
  `PK\x03\x04` (an `.xlsx` is a ZIP) is a failure (R33). The 20 MB limit is about 20
  times today's larger file (our design).
- **R18.** A run downloads only the workbooks it needs. It needs the USD workbook when
  USD is among the provider's currencies or is the company currency. It needs the other
  workbook when any other supported currency except DOP is among them or is the company
  currency. Each run downloads each needed workbook at most once (our design). No
  conditional request is made, because the files are small and fetched at most twice a
  day (R43).

### D. Reading the workbooks

- **R19.** The workbook is opened with `openpyxl` in read-only, values-only mode from
  the downloaded bytes, and nothing is written to disk. The daily sheet is found by
  name: `Diaria` for the USD workbook and `Diario` for the other workbook. The
  comparison ignores case, accents and surrounding spaces. If the sheet is missing, the
  run fails and the message names the missing sheet (R33).
- **R20.** _Normalising labels:_ a header or month label is normalised by converting it
  to text, removing accents (Unicode NFKD, combining marks dropped), upper-casing,
  removing leading `*` characters, trimming, and collapsing inner runs of spaces. For
  example `*BOLIVAR FUERTE VENEZOLANO ` becomes `BOLIVAR FUERTE VENEZOLANO` and `Día`
  becomes `DIA`.
- **R21.** _Header row:_ the header row is the first row among the first 10 whose first
  three cells normalise to `ANO`, `MES`, `DIA`. Columns are found by their normalised
  header, never by position. In the USD workbook the columns are `COMPRA` and `VENTA`.
  In the other workbook the mapping is:

  | Header (normalised) | Currency |
  | ------------------- | -------- |
  | `DOLAR AUSTRALIANO` | AUD      |
  | `REAL BRASILENO`    | BRL      |
  | `DOLAR CANADIENSE`  | CAD      |
  | `FRANCO SUIZO`      | CHF      |
  | `YUAN CHINO`        | CNY      |
  | `CORONA DANESA`     | DKK      |
  | `EURO`              | EUR      |
  | `LIBRA ESTERLINA`   | GBP      |
  | `YEN JAPONES`       | JPY      |
  | `CORONA NORUEGA`    | NOK      |
  | `CORONA SUECA`      | SEK      |

  Any other column is ignored: `DERECHO ESPECIAL DE GIRO` (not a currency),
  `LIBRA ESCOCESA` (no ISO code), `DOLAR ESTADOUNIDENSE` (USD comes from the USD
  workbook), the bolívar column (BCRD's footnote says the series switched currency in
  September 2020), and unnamed columns. If no header row is found, or if a column the
  run needs is missing, the run fails and the message names the column (R33).

- **R22.** _Data rows:_ every row after the header row is read.
  1. A row whose `Año` cell is empty or is not a whole number is **not a data row** and
     is ignored silently (empty rows, footnotes).
  2. Otherwise the year is that number. The month is the month whose Spanish
     abbreviation (`ENE`…`DIC`) equals the first three letters of the normalised `Mes`
     label. This accepts `Ene`, `Ene ` and `Enero`. The day is the `Día` cell as a whole
     number. If the month is unknown or the three values do not form a valid date, the
     row is **malformed**: it is skipped and counted (R35).
  3. A rate cell is used when it is a number (integer or float) greater than 0. An empty
     cell means no rate for that currency that day. Any other content (text, zero,
     negative, error value) is skipped for that currency and counted as a malformed cell
     (R35). Numbers are used exactly as read. No rounding is applied.
- **R23.** If two data rows of the same daily sheet have the same date, the run fails,
  because the right value is ambiguous (our design; none measured, R8).

### E. Dates: market date or applicable date

- **R24.** _Date rule:_ each BCRD provider has a **date rule** with two choices (our
  design):
  1. **Day it is used** (default, DGII's convention, R12). The rate of market date _D_
     is stored on the next market day after _D_. The market days are the union of the
     dates of the workbooks read in the run. If that next market day is more than 7 days
     after _D_ (a gap in the file; the longest real gap is 5 days, R10), the rate is
     stored on the next Monday–Friday after _D_ instead (our design). Weekends and
     holidays get no record of their own, so Community carries the previous record
     forward. That reproduces DGII's table (R12): a Friday's rate applies from Monday,
     and a Saturday or a holiday uses the rate that applied on the market day before it.
  2. **BCRD market date.** The rate of market date _D_ is stored on _D_, as in BCRD's
     files and on its rate certificates.
- **R25.** _Provisional date:_ under "day it is used", the newest market date of the
  workbooks has no later market day yet. Its rate is stored on the **next Monday–Friday
  after it** (a Friday's rate goes to the following Monday). That record is marked
  provisional only by its position: it is a provider-written record on a date that is
  not a market day.
- **R26.** _Correcting a provisional date:_ after each successful run under "day it is
  used", the module deletes the provider's stale provisional records. A record is
  deleted when all of these hold:
  - its company is the provider's company;
  - its currency is among the currencies of the run;
  - it is still linked to this provider (the user has not edited it; OCA clears the link
    on manual edits);
  - its date falls between the window's start minus 7 days and the window's end plus 7
    days;
  - its date is not a market day of the workbooks read;
  - its date is earlier than the newest market date of those workbooks.

  Example: Friday's rate was stored provisionally on Monday. Monday was a holiday, so
  the next run finds Tuesday as the next market day. Friday's rate moves to Tuesday and
  the Monday record is removed. Monday then carries Friday's record forward (DGII's
  rule). Deleting a rate changes no posted entry, because journal items store converted
  amounts.

- **R27.** _Window:_ OCA calls the provider with a start date and an end date. For BCRD
  the window selects rates as follows (our design):
  1. Under "BCRD market date": every row whose market date is in [start, end].
  2. Under "day it is used": every rate whose applicable date is in [start, end]. Also,
     for each currency, the first rate whose applicable date is after the end, is not
     before the start, and is at most 7 days after the end. This stores the rate for the
     next business day as soon as BCRD has published it, even though OCA's daily run
     asks only up to "today". For example, a run on Friday evening stores Friday's rate
     on Monday.
- **R28.** The provider returns OCA's structure: a mapping from date (ISO text) to a
  mapping from currency code to rate. Each rate is given as `{"inverted": value}`, where
  value = units of company currency per 1 unit of the foreign currency. OCA then stores
  rate = 1/value, or value itself when OCA's `currency_rate_inverted` is installed for
  that currency (sources §4.1). Currencies the provider did not ask for, and dates
  outside R27, are not returned.

### F. Which value, and other company currencies

- **R29.** _USD side:_ each BCRD provider has a **USD rate** setting with the choices
  **Buy** (`Compra`, default; DGII and the Junta Monetaria, R11, R12) and **Sell**
  (`Venta`). It applies to USD only. BCRD publishes a single (buy) rate for the other
  currencies, so they always use it. The provider form says this in a help text, in our
  own words.
- **R30.** _Company currency:_ the provider works when the company currency is DOP or
  one of the supported foreign currencies (R31). Let v(X) be the DOP value of X on a
  date, with v(DOP) = 1.
  - Company currency DOP: for each requested currency X, value = v(X).
  - Company currency B ≠ DOP: for each requested currency X ≠ B (DOP included), value =
    v(X) / v(B), on dates where both v(X) and v(B) exist. Dates where v(B) is missing
    produce no rates. With B = USD, v(USD) follows the USD side of R29 (our design, for
    companies that keep their books in dollars, for example in free zones).
  - Any other company currency: the run fails with a message saying which company
    currencies are supported (R33).
- **R31.** _Supported currencies:_ the provider's `_get_supported_currencies` returns
  `DOP`, `USD`, `EUR`, `AUD`, `BRL`, `CAD`, `CHF`, `CNY`, `DKK`, `GBP`, `JPY`, `NOK`,
  `SEK`. OCA limits the provider's currency choice to these (`available_currency_ids`).
  The issue asks for USD and EUR. The others cost one row each in R21's table (our
  design; Q4).
- **R32.** The company currency is skipped in what the provider returns, as OCA's
  `_update` expects.

### G. Failures and reports

- **R33.** _Failure:_ any of these makes the whole run of that provider fail: a download
  failure (R16, R17, connection error, timeout), a missing sheet, header or column (R19,
  R21), a duplicate date (R23), or an unsupported company currency (R30). The provider
  raises a `UserError` with a message in our own words (translatable, English source)
  that names the file and the reason. OCA's `_update` catches it, logs it and posts its
  standard failure message on the provider's chatter, then continues with the other
  providers. No rate is written for a failed run, even if another workbook of the same
  run was read successfully (our design: never leave USD and EUR dated differently
  because of a half-done run).
- **R34.** _No data yet:_ if the files are fine but the window holds no rate (for
  example on a Sunday, or before BCRD has published), the provider returns an empty
  mapping. OCA then treats the run as "try again next time" and posts nothing.
- **R35.** _Skipped rows:_ when a run succeeded but skipped malformed rows or cells
  (R22), the module posts one note on the provider's chatter after the run. The note
  gives the file, the number of skipped rows and cells, and the sheet row numbers of the
  first five (our design). If nothing was skipped, no note is posted. Every malformed
  row of the daily sheet is counted, wherever it is, because it has no usable date
  (R22.2). Malformed cells are counted only in the columns the run uses. The files
  measured on 2026-11-30 have no malformed row or cell (R8, R9), so a note is a sign
  that the file has changed.
- **R36.** _Corrections:_ a later run over a date that already has a provider-written
  record updates its value (OCA's `_update` writes over records of the same date,
  currency and company). Running OCA's update wizard over a past period therefore
  applies BCRD's corrections (R12). Records that a user edited are no longer linked to
  the provider. OCA still overwrites them when the same date comes back in a run (that
  is OCA's behaviour, unchanged).

### H. Schedule

- **R37.** OCA's scheduled action "Currency Rates Update (OCA) daily" runs every day at
  00:01 server time, which is UTC (sources §4.1). That is 8:01 p.m. in Santo Domingo,
  after BCRD's 7:00 p.m. deadline (R7). A daily BCRD provider (interval 1 day, the
  default) therefore stores each business day's rate the same evening. Under "day it is
  used", the rate is ready for the next morning's invoices.
- **R38.** _Morning retry:_ the module adds a second scheduled action, "BCRD rates:
  morning retry". It is active, runs daily at 10:30 UTC (6:30 a.m. in Santo Domingo),
  and runs OCA's scheduled update for **BCRD providers only**, with the same selection
  rules as OCA's (active provider, company with automatic updates enabled, daily or
  due). It covers a CDN delay or an outage at the evening run (our design). Because
  OCA's update works from "last successful run + 1 day", running twice is harmless.
- **R39.** No other scheduling is added. The provider's interval fields keep OCA's
  meaning. A provider with an interval longer than one day gets only the newest rate per
  run (OCA's `newest_only`), as with ECB.

### I. Screens

- **R40.** On the provider form, when the service is BCRD, two fields appear below the
  currencies: **Date rule** (R24) and **USD rate** (R29), each with a short help text in
  our own words. They are hidden for other services.
- **R41.** On the provider form, when the service is BCRD, a short note in our own words
  gives the source ("Source: Banco Central de la República Dominicana", linked to the
  Mercado cambiario page of R5). It says that BCRD publishes on business days by 7:00
  p.m. Santo Domingo time, and that BCRD's terms of use apply. This is the source
  mention BCRD's terms ask for (R13).
- **R42.** Nothing else changes in OCA's screens. The provider list, the "Update Rates
  Wizard" action, the rate list with its provider column, and the automatic-update
  setting in Invoicing settings are OCA's.

### J. Courtesy towards BCRD's servers

- **R43.** Each provider downloads at most the two workbooks per run, and at most two
  scheduled runs a day reach BCRD (R37, R38), plus manual wizard runs. Several BCRD
  providers in one database (one per company) download the files once per run each.
  Sharing downloads between companies in one run is allowed but not required.
- **R44.** No request is made at install, at module update, when the provider form is
  opened, or when the currency list is computed (`_get_supported_currencies` is static,
  unlike Frankfurter's).

### K. Tests and fixtures

- **R45.** All tests use fictional values that do not appear in BCRD's files (for
  example `58.1000`) and fictional companies. No workbook from BCRD is committed. The
  fixtures are generated at test time by a helper in `tests/` with `openpyxl` and
  reproduce R8 and R9: a title row, an empty row, the header row, data rows, trailing
  empty rows and, in the other workbook, a footnote row. Values and labels come from the
  acceptance tests.
- **R46.** Downloads in tests go to a fake HTTP server started by the test on
  `127.0.0.1`. It serves the generated workbooks and can answer `404`, `500`, a
  redirect, a slow body and an oversized body. The system parameters of R14 point at it,
  and `test_allowed_hosts` (R16) allows it. Tests check that the plain-`http://` rule
  and the host rule still hold for any host not allowed.
- **R47.** No test, install or update makes a network connection other than to the fake
  server (standards/testing.md §2).
- **R48.** The user journey of acceptance test 16 is an `HttpCase` browser tour.

### L. What the module does not do

- **R49.** It does not call BCRD's API (`api.bancentral.gov.do`). BCRD's instructions
  for it (IN-31-013, November 2019) limit it to payment-system participants,
  international bodies and other authorised users. Access needs an account approved by
  BCRD through a signed form, acceptance of BCRD's terms, a token, an IP allow-list and
  a daily quota of 1,000 calls. Its published Swagger file documents a `HistoricoTasas`
  operation (inputs `fromDate`, `toDate`, `token`), but its result is an untyped list,
  so its format cannot be specified from public material (Q6).
- **R50.** It does not read the interactive history page
  (`/SectorExterno/HistoricoTasas`) or the certificate page
  (`/SectorExterno/CertificacionTasas`). Their data comes from internal page requests
  that BCRD does not publish as an interface. It reads no PDF.
- **R51.** It does not store BCRD's other series: the averages of financial institutions
  and exchange agents, the morning quote survey (`SONDEO`), derivatives, volatility,
  monthly averages or period ends.
- **R52.** It does not revalue balances or post exchange differences (Community and OCA
  features), and does not change how invoices pick a rate (Community uses the rate of
  the invoice date or the latest earlier one).
- **R53.** It does not provide VES, XDR or the Scottish pound (R21).
- **R54.** It does not redistribute BCRD's data (R4, R13).

### M. Logging

- **R55.** Each run logs at `INFO` level: the provider, the window, the files downloaded
  with their size and `Last-Modified`, the newest market date read, the number of rates
  returned and the number of provisional records deleted. Failures are logged by OCA at
  `WARNING`.

### N. Upgrades and removal

- **R56.** Uninstalling the module sets BCRD providers to OCA's default service
  (`ondelete` "set default", R3). Their rate records stay.
- **R57.** The two settings of R24 and R29 are stored on the provider. They default to
  "day it is used" and "Buy" for new providers and at install.

### O. Multi-company

- **R58.** Each company has its own BCRD provider (OCA allows one provider per service
  per company). Settings, rates and the clean-up of R26 apply to that provider's company
  only. A company whose currency is not supported gets the failure of R30 only when its
  provider runs.

### P. Precision

- **R59.** Stored rates are full floats (Community's rate field has no rounding).
  Converting 100.00 USD at BCRD value `58.1000` gives 5,810.00 DOP. JPY carries only
  BCRD's 4 decimals (about 4 significant digits; R9). That is a limit of the source.

### Q. Documentation

- **R60.** `readme/DESCRIPTION.md` explains the two files used, the two settings with
  DGII's convention, the publication time and schedule, and BCRD's terms (R13) in our
  own words. `readme/USAGE.md` describes creating the provider and loading history with
  OCA's wizard.

## Data

No new model. The module adds to OCA's provider model `res.currency.rate.provider`
(technical field names are the implementer's choice, prefixed `bcrd_`):

- **Date rule**: selection "day it is used" / "BCRD market date", required, default "day
  it is used" (R24).
- **USD rate**: selection "Buy" / "Sell", required, default "Buy" (R29).

System parameters (R14, R16): `currency_rate_update_bcrd.usd_url`,
`currency_rate_update_bcrd.other_url`, `currency_rate_update_bcrd.test_allowed_hosts`.

One scheduled action (R38). One selection value on `service` (R3). Rate records are
Community's `res.currency.rate` with OCA's provider link. Nothing extra is stored on
them.

## Acceptance tests

Common data, all fictional (R45). Company "Cambios Ficticios SRL", currency DOP, RNC
`199000099`. The test user has no time zone, so OCA's "today" is the UTC date. DOP, USD,
EUR, CAD and JPY are active. The company has automatic updates on. A BCRD provider for
it has currencies USD and EUR, interval 1 day, and default settings unless stated. The
fake server (R46) serves these workbooks.

**U1**, USD workbook, sheet `Diaria`. Row 1 is the title `Tasas de prueba`, row 2 is
empty, row 3 is the header `Año | Mes | Día | Compra | Venta`, then:

| Sheet row | Año  | Mes    | Día | Compra     | Venta     |
| --------- | ---- | ------ | --- | ---------- | --------- |
| 4         | 2025 | `Dic`  | 30  | `60` (int) | `60.5`    |
| 5         | 2025 | `Dic ` | 31  | `60.0000`  | `60.4000` |
| 6         | 2026 | `Nov`  | 5   | `58.1000`  | `58.5000` |
| 7         | 2026 | `Nov`  | 6   | `58.2000`  | `58.6000` |
| 8         | 2026 | `Nov`  | 10  | `58.3000`  | `58.7000` |
| 9         | 2026 | `Nov`  | 11  | `58.4000`  | `58.8000` |

(2026-11-05 is a Thursday. 2026-11-09, a Monday, is a holiday and has no row.) Then 3
empty rows.

**O1**, other workbook, sheet `Diario`. Same title and empty row, then the header
`Año | Mes | Día | DOLAR CANADIENSE | EURO | YEN JAPONES | DOLAR ESTADOUNIDENSE | *BOLIVAR FUERTE VENEZOLANO`,
then:

| Sheet row | Año  | Mes   | Día | CAD       | EURO      | JPY      | USD       | VES      |
| --------- | ---- | ----- | --- | --------- | --------- | -------- | --------- | -------- |
| 4         | 2026 | `Nov` | 5   | `41.1000` | `67.1000` | `0.3800` | `58.1000` | `0.0700` |
| 5         | 2026 | `Nov` | 6   | `41.2000` | `67.2000` | `0.3810` | `58.2000` | `0.0700` |
| 6         | 2026 | `Nov` | 10  | `41.3000` | `67.3000` | `0.3820` | `58.3000` | `0.0700` |
| 7         | 2026 | `Nov` | 11  | `41.4000` | `67.4000` | `0.3830` | `58.4000` | `0.0700` |

Then 2 empty rows and a footnote row whose first cell is `* Nota de prueba`.

**U2** and **O2** are U1 and O1 cut after 2026-11-06 (rows up to Día 6).

"Rate on _d_" below means `inverse_company_rate` of the company's rate record for that
currency dated _d_ (DOP per unit). "Converts" means `res.currency._convert` with that
company and date. Floats are compared with a relative tolerance of 1e-9. Times are UTC
and frozen with `freezegun`.

### Reading and dates

1. **(R24.1, R27.2, R28, R31, R59)** Serve U1 and O1. Run OCA's update wizard for the
   provider from 2026-11-01 to 2026-11-11. Result: USD rates on 2026-11-06 = 58.1,
   2026-11-10 = 58.2, 2026-11-11 = 58.3, 2026-11-12 = 58.4 (provisional, Thursday). EUR
   rates on the same dates: 67.1, 67.2, 67.3, 67.4. No record on 2026-11-05, 07, 08
   or 09. The December 2025 rows give records on 2025-12-31 (60) and 2026-01-01 (60.0,
   R24.1's gap rule), outside the window, so they are not written. 100.00 USD converts
   to 5,810.00 DOP on 2026-11-09 (holiday, carries 11-06), and 5,820.00 DOP on
   2026-11-10. 250.00 EUR converts to 16,800.00 DOP on 2026-11-07. Each record's
   provider is the BCRD provider.
2. **(R24.2, R27.1)** Same as test 1, with date rule "BCRD market date". USD rates on
   2026-11-05 = 58.1, 06 = 58.2, 10 = 58.3, 11 = 58.4. Nothing on 2026-11-12. 100.00 USD
   converts to 5,820.00 DOP on 2026-11-09.
3. **(R29)** Same as test 2, with USD rate "Sell": USD on 2026-11-05 = 58.5 and 11 =
   58.8. EUR is unchanged (67.1…67.4).
4. **(R8, R20, R22)** Serve U1, market-date rule, wizard 2025-12-01 to 2025-12-31. USD
   on 2025-12-30 = 60 (integer cell read) and 2025-12-31 = 60.0 (`Dic ` with a trailing
   space accepted). No skipped-rows note is posted.
5. **(R21, R31, R53)** Provider currencies CAD and JPY, market-date rule, U1 and O1
   served, wizard 2026-11-05 to 2026-11-05. CAD on 2026-11-05 = 41.1, JPY = 0.38.
   1,000.00 JPY converts to 380.00 DOP. The fake server's log shows that only the other
   workbook was requested (R18). The available currencies of the provider are exactly
   the 13 of R31. VES is not among them.
6. **(R30)** Second company "Zona Ficticia SRL", currency USD, with a BCRD provider for
   EUR and DOP, market-date rule. Wizard 2026-11-05 to 2026-11-05 with U1 and O1. The
   company's EUR rate record has `inverse_company_rate` = 67.1/58.1 = 1.154905335628227,
   and its DOP record has 1/58.1 = 0.01721170395869191. With USD rate "Sell", EUR =
   67.1/58.5 = 1.147008547008547.
7. **(R30, R33)** A company with currency MXN and a BCRD provider for USD. Wizard run →
   no rate is created, and the provider's chatter has OCA's failure message whose text
   names the supported company currencies.

### Provisional dates and the schedule

8. **(R25, R27.2, R37)** Serve U2 and O2. Freeze at 2026-11-07 00:01 (Friday 20:01 in
   Santo Domingo). The provider was created with next run 2026-11-06 and no last run.
   Call OCA's `_scheduled_update`. USD rates: 2026-11-06 = 58.1, and 2026-11-09 = 58.2
   (provisional Monday). Last successful run = 2026-11-09.
9. **(R34)** Continuing test 8, freeze at 2026-11-08 00:01 and 2026-11-10 00:01 and call
   `_scheduled_update` each time. Nothing changes, no chatter message, last successful
   run still 2026-11-09.
10. **(R26)** Continuing test 9, serve U1 and O1 cut after 2026-11-10. Freeze at
    2026-11-11 00:01 and call `_scheduled_update`. USD rates: 2026-11-10 = 58.2,
    2026-11-11 = 58.3 (provisional). The 2026-11-09 record is gone. 100.00 USD converts
    to 5,810.00 DOP on 2026-11-09. The same holds for EUR (2026-11-10 = 67.2). Last
    successful run = 2026-11-11.
11. **(R26)** As test 10, but before the run a user edits the 2026-11-09 USD record to
    58.25, which clears its provider link. After the run that record still exists with
    58.25. The EUR record of 2026-11-09 is deleted.
12. **(R38)** Freeze at 2026-11-07 10:30 with U2 and O2 served. Two providers exist: the
    BCRD one and an ECB provider for another company (its `_obtain_rates` patched to
    record calls). Run the morning-retry scheduled action's method. Only the BCRD
    provider runs, and its results are those of test 8. Running it a second time changes
    nothing.

### Failures

13. **(R16, R17, R33)** For each case, run the wizard and check that no rate is created
    and the provider's chatter shows a failure naming the reason:
    - (a) the USD URL answers 404;
    - (b) it answers 500;
    - (c) it redirects to `https://example.org/x.xlsx`;
    - (d) it redirects to `http://bancentral.gov.do/x.xlsx` (BCRD's host, but not
      HTTPS);
    - (e) the body is 21 MB;
    - (f) the body is the text `<html>error</html>`;
    - (g) the server sends headers and then stalls for longer than the timeout (the test
      lowers the timeout to 1 s).

    In (c) and (d) the fake server's log and a patched socket show that no connection
    was made to the redirect target. In (a), with currencies USD and EUR and O1 served
    normally, no EUR rate is created either.

14. **(R19, R21, R23, R33)** Failure, no rate, and a message naming the problem when the
    workbook has:
    - (a) the daily sheet renamed `Hoja1` (message names `Diaria`);
    - (b) the header `Compra` renamed `Compra USD` (message names `COMPRA`);
    - (c) `EURO` missing from O1 while EUR is requested (message names `EURO`);
    - (d) two rows dated 2026-11-06.
15. **(R22, R35)** U1 with two extra rows: row 10 `2026 | Xyz | 12 | 58.5 | 58.9` and
    row 11 `2026 | Nov | 31 | 58.5 | 58.9`, plus the Venta cell of row 9 set to the text
    `n/d`. Market-date rule, USD rate "Sell", wizard 2026-11-01 to 2026-11-30. USD rates
    exist on 2026-11-05, 06 and 10, none on 2026-11-11. One note on the chatter reports
    2 skipped rows (sheet rows 10 and 11) and 1 skipped cell (row 9).

### Screen

16. **(R40, R41, R42, tour)** As an accounting manager: open Invoicing → Configuration →
    Currency Rates Providers, create a provider, choose service "Banco Central de la
    República Dominicana", and add USD and EUR. The fields "Date rule" (showing "day it
    is used") and "USD rate" (showing "Buy") and the source note are visible. Save.
    Switch the service of another provider to ECB: the two fields and the note are not
    shown. Start the update wizard from the BCRD provider for 2026-11-05 to 2026-11-06
    (fake server serving U1 and O1). The rates list for USD shows a record dated
    2026-11-06 with the BCRD provider.

### Hygiene

17. **(R3, R4, R44, R47)** Installing the module and opening the provider form make no
    HTTP request (the test patches `requests` to fail on any call outside the fake
    server). The module contains no `.xlsx`, `.xls` or `.pdf` file.

## Integrations

- **BCRD workbooks** (R5–R11, R14–R23): plain HTTPS `GET` of two `.xlsx` files, no
  authentication. The page is "Mercado cambiario",
  <https://www.bancentral.gov.do/a/d/2538-mercado-cambiario>. Publication calendar:
  <https://www.bancentral.gov.do/a/d/2637-mercado-cambiario>. Terms of use:
  <https://bancentral.gov.do/a/d/3894> (Q1).
- **OCA `currency_rate_update`** 19.0 (pinned `19.0.1.0.1.x`, AGPL-3): the provider
  model, `_obtain_rates`, `_get_supported_currencies`, `_update`, `_scheduled_update`,
  the update wizard, and the `{"inverted": …}` rate form of `_process_rate`.
- **Community currencies** (`res.currency`, `res.currency.rate`): conversions take the
  latest record on or before the date. The rates feed every Community conversion,
  including those used by `l10n_do_ecf` (exchange rate on e-CF) and
  `l10n_do_dgii_formats`. Neither module changes.
- **DGII convention** (R12): help-forum answers and the yearly table
  `https://dgii.gov.do/estadisticas/tasaCambio/1Dlar/Dolar2026.pdf`, used as the oracle
  for the date rule.

## Out of scope

- BCRD's authenticated API (R49; Q6), interactive pages and PDFs (R50).
- Other BCRD series and averages (R51); VES, XDR, Scottish pound (R53).
- Exchange-difference postings and revaluation (R52).
- A Dominican holiday calendar: market days come from BCRD's own files (R24, R26).
- Rates from commercial banks (the quote survey) or rates agreed with customers.
- Older formats: the USD file was `.xls` before 2023 (R6). Only `.xlsx` is read.
- Adding the module to the distribution profiles (a follow-up of the survey).

## Open questions

Each has a default so implementation can start. They are also in the PR.

- **Q1. BCRD's terms of use.** The terms allow free use "for informational or
  educational, non-commercial purposes" with mention of the source. They forbid
  distributing or transmitting the content without BCRD's authorisation. Is a company
  that downloads the rates into its own ERP for its own bookkeeping within those terms?
  That is a legal question. Default: the project never ships or redistributes BCRD data
  (R4, R54). Each database downloads the files itself, no more than twice a day (R43).
  The provider form names the source (R41). The readme points to the terms (R60). Should
  the maintainer ask BCRD (`info@bancentral.gov.do`) for written confirmation before
  release?
- **Q2. Default date rule.** Default: "day it is used", which matches DGII's published
  table and its staff's advice (R12, R24). Alternative: "BCRD market date", which
  matches BCRD's files and rate certificates and is simpler. With the default, a
  Friday's rate is stored on the next Monday before Monday arrives, and moved if Monday
  turns out to be a holiday (R25, R26).
- **Q3. Default USD side.** Default: Buy (DGII's answer, the Junta Monetaria
  resolution). Some accountants use Sell for purchases paid in dollars. Should the
  module offer separate rates for sales and purchases? That would need Community changes
  and is out of scope here. The setting is per provider, so per company.
- **Q4. Currencies beyond USD and EUR.** Default: also AUD, BRL, CAD, CHF, CNY, DKK,
  GBP, JPY, NOK and SEK from the same file (R21, R31). They cost nothing extra to fetch.
  Alternative: USD and EUR only, as the issue says.
- **Q5. Module name.** The issue says `currency_rate_update_bcrd`, which follows OCA's
  pattern for providers (R1). `standards/naming.md` rule 4 asks Dominican modules to use
  `l10n_do_`. Default: keep `currency_rate_update_bcrd`, because the module is a
  provider for OCA's updater and works for any company. Alternative:
  `l10n_do_currency_rate_update`. The spec session did not edit `docs/module-names.md`
  (spec sessions write only `specs/`). The implementer adds the line.
- **Q6. BCRD's API.** Should the maintainer apply for API access (BCRD form FO-38-440,
  sent to `apibcrd@bancentral.gov.do`) so that a later spec can measure the
  `HistoricoTasas` response and offer it as a second source? Default: no. The workbooks
  are enough and need no account.
- **Q7. Morning retry.** Default: a second daily run at 10:30 UTC for BCRD providers
  (R38). Alternative: rely on OCA's single 00:01 UTC run. A late CDN refresh would then
  leave the next day without its rate until the following evening.
- **Q8. Company currencies other than DOP.** Default: USD, EUR and the other supported
  currencies may be the company currency, using cross rates through DOP (R30).
  Alternative: DOP companies only.
