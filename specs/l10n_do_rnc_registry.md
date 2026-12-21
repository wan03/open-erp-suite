---
module: l10n_do_rnc_registry
status: ready
spec_session: a4e13bca-a3ac-4bc0-a360-953f4c31563f
date: 2026-11-30
---

# DGII taxpayer list: local registry, number checks, partner completion and supplier-status warnings

## Purpose

DGII (Dirección General de Impuestos Internos) publishes, as a free download, the list
of every taxpayer registered in the RNC (Registro Nacional de Contribuyentes): number,
legal name, economic activity, start date, status (active, suspended, ceased, …) and tax
regime. Dominican accountants use it to check that a supplier or customer exists and is
active before accepting its fiscal numbers, and to fill in partner names correctly.

This module keeps a local copy of that list in Odoo Community 19.0, shared by every
company of the database, and refreshes it on a schedule without user work. With it, the
module checks RNC and cédula numbers (check digit and presence in the list), fills in a
partner's name and shows its status when an RNC is typed, warns on invoices and vendor
bills whose partner is suspended, ceased or not registered, and adds supplier-status
warnings to the 606 check view of `l10n_do_dgii_formats`. That spec lists "DGII's
registry checks" as out of scope (its R65 and Q8); this module supplies them. Users are
the accountants (warnings, partner forms), the accounting manager (posting policy) and
the system administrator (download settings).

Requirements are numbered R1…R92. "(our design)" marks behaviour that no allowed source
prescribes and that we chose. "(measured)" marks a fact measured on the files DGII
served on 2026-11-30 (sources §2). Spanish values in `code` style are DGII's values,
kept because the implementation must match them.

### Terms used in this spec

| Term           | Meaning                                                                                                                                                |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Taxpayer list  | The file DGII publishes with all RNC taxpayers ("Listado de todos los RNC"), in one of two forms: the **CSV list** and the **TXT list** (section D).   |
| Registry       | This module's local copy of the taxpayer list: one **entry** per number.                                                                               |
| Number         | An RNC (9 digits, legal persons and foreigners without cédula) or a cédula (11 digits, individuals). DGII uses the cédula as the RNC of an individual. |
| Listed         | An entry whose number appeared in the most recent applied list (R44).                                                                                  |
| Status         | DGII's status text for an entry (`ACTIVO`, `SUSPENDIDO`, …). Its **status group** is set by R15.                                                       |
| List date      | The date of the list an import read (R32).                                                                                                             |
| Import run     | One attempt to bring the registry up to date from one file (section F).                                                                                |
| Stale          | The registry is stale when its list date is older than the staleness limit (R53).                                                                      |
| Partner number | A partner's `vat` with every non-digit character removed, used only when the partner's country is the Dominican Republic or empty (R7).                |
| Registry check | The result of looking up a number: its kind, whether its check digit is right, and the entry, if any (R12).                                            |

## Behaviour

### A. Modules, dependencies and activation

- **R1.** Two modules (our design, see Q3):
  1. `l10n_do_rnc_registry` depends on Community `account`, `base_vat` and `l10n_do`. It
     holds the registry, the import, the number checks, the partner features (section H)
     and the warnings on journal entries (section I).
  2. `l10n_do_rnc_registry_dgii_formats` depends on `l10n_do_rnc_registry` and
     `l10n_do_dgii_formats`, is `auto_install: True`, and holds the 606 pre-check
     (section J). Installing both base modules installs it.
- **R2.** The module adds no Python dependency beyond Community's own. It reads ZIP
  files with Python's standard `zipfile`, CSV with `csv`, and downloads with `requests`,
  which Community already uses.
- **R3.** Installing the module creates an empty registry and the scheduled action of
  R50 **inactive**. Nothing is downloaded at install or update time, and no test
  downloads anything (R85).
- **R4.** The registry, the import runs and the download settings are **global**: they
  have no company and are the same for every company of the database (issue #48: "one
  shared registry"). Only the posting policy of R67 is per company.
- **R5.** The number checks (section B) and the partner features (section H) work for
  every partner whose country is the Dominican Republic or empty. The warnings on
  journal entries (section I) apply only to moves of companies whose country is the
  Dominican Republic. Nothing changes for other partners or companies.

### B. Numbers and check digits

- **R6.** _Normalisation:_ a number is normalised by removing every character that is
  not a digit `0`–`9` (dashes, spaces, dots, a `DO` prefix). `1-99-00001-3` becomes
  `199000013`; `999-2000001-1` becomes `99920000011`. Leading zeros are kept.
- **R7.** _Partner number:_ for a partner whose country is the Dominican Republic or
  empty, the partner number is its `vat` normalised by R6; for any other partner it is
  empty. Child contacts use their commercial partner's number (Community
  `commercial_partner_id`).
- **R8.** _Kind:_ a normalised number of 9 digits is an **RNC**; of 11 digits, a
  **cédula**; empty, **none**; any other length, **wrong length**.
- **R9.** _RNC check digit (modulus 11):_ multiply the first eight digits, left to
  right, by the weights 7, 9, 8, 6, 5, 4, 3, 2 and add the products; let _r_ be the sum
  modulo 11. The expected ninth digit is 2 when _r_ = 0, 1 when _r_ = 1, and 11 − _r_
  otherwise (_r_ = 2…10 gives 9…1). The RNC passes when its ninth digit equals the
  expected digit. Examples (all fictional):

  | Number      | Sum of products       | _r_ | Expected | Result |
  | ----------- | --------------------- | --- | -------- | ------ |
  | `199000005` | 1·7 + 9·9 + 9·8 = 160 | 6   | 5        | pass   |
  | `199000082` | 160 + 8·2 = 176       | 0   | 2        | pass   |
  | `199000031` | 160 + 3·2 = 166       | 1   | 1        | pass   |
  | `199000021` | 160 + 2·2 = 164       | 10  | 1        | pass   |
  | `199000006` | 160                   | 6   | 5        | fail   |

  This is the rule of the `python-stdnum` library that Community `base_vat` calls
  (`stdnum.do.rnc`, sources §3). DGII's publications describe the RNC's structure (first
  digit 1 = profit-making legal person, 4 = non-profit legal person, 5 = foreign
  individual; then a sequence) but not the check digit (sources §1.4). The rule is
  confirmed by the list itself: 506,413 of the 506,418 nine-digit numbers in DGII's TXT
  list pass, and the 5 that fail are all on stdnum's list of known exceptions
  (measured).

- **R10.** _Cédula check digit (Luhn, modulus 10):_ number the 11 digits 1…11 from the
  left. Multiply digits 1–10 by 1, 2, 1, 2, …, 2 (digit 1 by 1, digit 2 by 2, …, digit
  10 by 2); when a product is 10 or more, replace it by the sum of its two digits; add
  the results; let _s_ be the total. The expected eleventh digit is (10 − (_s_ mod 10))
  mod 10. Example: `99900000011` → 9 + (18→9) + 9 + 0 + 0 + 0 + 0 + 0 + 0 + (2) = 29 →
  expected 1 → pass; `99900000012` → fail. This is the Luhn rule of `stdnum.do.cedula`
  (sources §3). The cédula is issued by the Junta Central Electoral, not DGII; no
  allowed source of the issuer describes the rule. In DGII's TXT list, 293,405 of
  293,439 cédulas pass and 34 do not (measured; all 34 begin with `402` and none is on
  stdnum's list of exceptions). In the CSV list of 28 Nov 2026, 36 of 293,790 cédulas
  fail (re-measured 2026-11-30).
- **R11.** _Listed numbers count as valid:_ a number that is listed in the registry
  passes the check, whatever its check digit (our design, following R9–R10: DGII's own
  list holds numbers that fail the rules). Numbers on stdnum's lists of exceptions also
  pass, because stdnum accepts them.
- **R12.** _Registry check:_ the module provides one model method that takes any text
  and returns its registry check: the normalised number (R6), its kind (R8), whether the
  check digit passes (R9–R11; "not applicable" for kinds none and wrong length), the
  registry entry with that number if one exists (listed or not), its status group (R15),
  the list date of the registry, and whether the registry is stale (R53) or has never
  been loaded. Sections H, I and J use only this method for lookups. A lookup is one
  indexed query; it never touches the network.
- **R13.** _Community `base_vat`:_ Community refuses to save a Dominican partner whose
  `vat` fails `check_vat_do` (stdnum's RNC or cédula rule). The module extends
  `check_vat_do` so that a number that is listed in the registry is also accepted (R11).
  It does not make any number fail that Community accepts. When `l10n_do_dgii_formats`
  is installed, its warning R58 (check digit) uses the same `check_vat_do` and so stops
  warning on listed numbers.

### C. The registry

- **R14.** A registry entry holds (sources: DGII's CSV header and TXT columns, section
  D):

  | Data            | Content                                                                                                 |
  | --------------- | ------------------------------------------------------------------------------------------------------- |
  | number          | 1–11 digits, unique, indexed                                                                            |
  | legal name      | DGII's "Razón social" (text as listed, upper case in DGII's files)                                      |
  | trade name      | DGII's commercial name (TXT list only, R21); empty if never received                                    |
  | activity        | DGII's "Actividad económica"                                                                            |
  | start date      | DGII's "Fecha de inicio operaciones"; empty when missing or invalid (R29)                               |
  | status          | DGII's "Estado" text, trimmed and upper-cased                                                           |
  | status group    | computed from the status by R15, stored, indexed                                                        |
  | regime          | DGII's "Régimen de pago" text (`NORMAL`, `RST`, `PST` measured)                                         |
  | listed          | true while the number is in the most recent applied list (R44)                                          |
  | first listed on | list date of the first applied list that contained it                                                   |
  | unlisted on     | list date of the first applied list that no longer contained it; empty while listed                     |
  | previous status | the status before the last change                                                                       |
  | status since    | list date of the first applied list that showed the current status; empty if unchanged since first seen |
  | last import     | the import run that last created or changed it                                                          |

- **R15.** _Status groups_ (our design for the grouping; meanings from DGII's RNC guide,
  sources §1.4):

  | DGII status     | Group    | Meaning (DGII's guide, in our words)                                                                                    |
  | --------------- | -------- | ----------------------------------------------------------------------------------------------------------------------- |
  | `ACTIVO`        | active   | enabled for tax purposes                                                                                                |
  | `SUSPENDIDO`    | inactive | no tax returns or payments for 18 months in a row; may still file overdue returns                                       |
  | `CESE TEMPORAL` | inactive | operations paused with DGII's approval (up to 3 years); **may not request or issue NCF**                                |
  | `DADO DE BAJA`  | closed   | operations ended for good (dissolution, death, long suspension, duplicate…); may not issue NCF after the cessation date |
  | `ANULADO`       | closed   | not described by DGII's guide (Q11)                                                                                     |
  | `RECHAZADO`     | closed   | not described by DGII's guide (Q11)                                                                                     |
  | any other text  | other    | shown as DGII wrote it; treated like "inactive" by sections I and J                                                     |

  Measured counts in the CSV list of 2026-11-28: `ACTIVO` 388,768; `SUSPENDIDO` 324,305;
  `DADO DE BAJA` 74,984; `CESE TEMPORAL` 11,223; `ANULADO` 1,260; `RECHAZADO` 276.

- **R16.** Entries are never deleted by an import. A number that leaves the list stays
  as an unlisted entry (R44) (our design: a bill from last month may still need to know
  the supplier existed). There is no automatic purge.
- **R17.** _Access:_ every internal user (`base.group_user`) can read entries. Nobody
  can create, change or delete an entry through the user interface or the ORM without
  `sudo`; only the import writes them. Import runs are readable by the accounting
  manager (`account.group_account_manager`) and the system administrator
  (`base.group_system`); only they can start an import (R49), upload a file (R48) or
  accept a held run (R46).
- **R18.** _Screens:_ under the Invoicing/Accounting app's Configuration menu, an entry
  "DGII taxpayer list" opens a read-only list of entries (number, legal name, trade
  name, status, regime, start date, listed) with search by number (exact, after R6) and
  by legal or trade name (contains, case-insensitive; accent-insensitive when the
  database has Community's `unaccent` option on), and filters: active, inactive, closed,
  not listed. An entry "Taxpayer list imports" opens the import runs (R39) for the users
  of R17. The legal name and the trade name have trigram indexes (Community
  `index='trigram'`) so that name search stays usable on a million entries (our design).

### D. DGII's taxpayer list (measured on 2026-11-30)

- **R19.** _Where:_ DGII's RNC consultation page ("RNC Contribuyentes",
  `https://dgii.gov.do/herramientas/consultas/Paginas/RNC.aspx`, which embeds
  `https://dgii.gov.do/app/WebApps/ConsultasWeb2/ConsultasWeb/consultas/rnc.aspx`) links
  two downloads under "Descargar listado de todos los RNC":

  | Form     | URL                                                                    | ZIP size   | Member                                           | Member size | Last-Modified (HTTP)          |
  | -------- | ---------------------------------------------------------------------- | ---------- | ------------------------------------------------ | ----------- | ----------------------------- |
  | CSV list | `https://dgii.gov.do/app/WebApps/Consultas/RNC/RNC_CONTRIBUYENTES.zip` | 26,909,290 | `RNC_Contribuyentes_Actualizado_28_Nov_2026.csv` | 117,052,783 | Sat, 28 Nov 2026 05:01:12 GMT |
  | TXT list | `https://dgii.gov.do/app/WebApps/Consultas/RNC/DGII_RNC.zip`           | 23,044,973 | `TMP/DGII_RNC.TXT`                               | 91,723,836  | Sat, 21 Nov 2026 07:07:42 GMT |

  Each ZIP holds exactly one file. The member's name changes with the date (CSV) and
  carries a folder (TXT), so the import must not rely on it (R25).

- **R20.** _CSV list format:_ one header line, then one record per line; lines end with
  LF only; every field is enclosed in double quotes, comma-separated (RFC 4180 style);
  no field contains a line break; encoding is ISO-8859-1 / Windows-1252 (not UTF-8: `Ó`
  is byte `D3`). Header:
  `RNC,RAZÓN SOCIAL,ACTIVIDAD ECONÓMICA,FECHA DE INICIO OPERACIONES,ESTADO,RÉGIMEN DE PAGO`.
  800,816 records; numbers are 9 digits (507,025), 11 digits (293,790) or 8 digits (1);
  no duplicate numbers; longest legal name 115 characters, longest activity 199; start
  date `DD/MM/AAAA` or empty (67,940 empty).
- **R21.** _TXT list format:_ no header; records end with CR LF; 11 fields separated by
  `|`, unquoted; same encoding as the CSV. Fields: (1) number, (2) legal name, (3) trade
  name, (4) activity, (5)–(8) always a single space (meaning not published; ignored),
  (9) start date `DD/MM/AAAA` or empty, (10) status, (11) regime. 799,886 physical lines
  hold 799,858 records: **16 records are broken over 2–4 lines** by line breaks inside
  the legal or trade name. Names are cut at 65 characters and activities at 30
  (truncated text, measured against the CSV). One record has the date `00/00/0000`;
  dates range from year 1005 to 2048. The meaning of fields 1, 2, 4, 9, 10 and 11 was
  established by matching the 799,723 numbers present in both lists against the CSV's
  labelled columns (start dates equal for every one); field 3 is the only one the CSV
  lacks and holds business names different from the legal name (empty in 350,087
  records).
- **R22.** _Contents:_ the list holds taxpayers only. People registered with DGII
  without being taxpayers ("RNC de Registrados", e.g. individuals who only own a vehicle
  or are employees) are not in it and have no download, only a web lookup (DGII's RNC
  guide and help answers, sources §1.4–§1.5). A cédula that is not listed is therefore
  not necessarily unknown to DGII; an RNC (9 digits) that is not listed is. DGII's help
  answer says the numbers in the list are valid for filing reports, and DGII staff and
  users note that very recent registrations can be missing.
- **R23.** _Freshness:_ DGII's terms of use say the downloadable files, the RNC database
  among them, are "updated periodically", without a schedule. On 2026-11-30 (a Monday)
  the CSV list was dated Saturday 2026-11-28 and the TXT list Saturday 2026-11-21; 1,297
  statuses differed between the two (measured). The CSV list is the fresher and the
  complete one (untruncated names); the TXT list is the only one with trade names.
- **R24.** _HTTP behaviour:_ both URLs answer `200` with `ETag` and `Last-Modified`, and
  answer `304 Not Modified` with an empty body to a request with `If-None-Match` or
  `If-Modified-Since` (measured). The server refuses some generic client names with
  `403` (`curl/…`, `python-requests/…`) and accepts others (`Python-urllib/3.10`, and
  the module's own name `l10n_do_rnc_registry/19.0`) (measured).

### E. Getting and reading a file

- **R25.** _Download_ (our design): the import downloads the configured source (R51;
  default the CSV list) over HTTPS with certificate verification, sending:
  - `User-Agent: l10n_do_rnc_registry/<module version>` and nothing that identifies the
    company, the database or a person;
  - `If-None-Match` with the `ETag`, and `If-Modified-Since` with the `Last-Modified`,
    of the last run that downloaded the same URL successfully, when known.

  Redirects are followed only to `https://` URLs on `dgii.gov.do` or its subdomains, at
  most 3. Timeouts: 30 s to connect, 120 s without receiving data. The body is written
  to a temporary file while it arrives, never held in memory, and the download stops
  with an error beyond 200 MB (measured size: 27 MB). Any HTTP status other than 200 or
  304 is an error. No retry within a run; the next scheduled run tries again.

- **R26.** _Unchanged list:_ an answer `304`, or a body whose sha256 equals the sha256
  of the file of the last applied run, ends the run in state **unchanged** without
  reading the file. The registry's "last checked" time is updated; its list date is not.
- **R27.** _ZIP checks:_ the file must be a ZIP whose entries, ignoring folders, are
  exactly one file whose name ends with `.csv` or `.txt` (case-insensitive). Its
  declared uncompressed size, and the bytes actually read from it, must not exceed 1 GB
  (protection against ZIP bombs; measured member: 117 MB). The member is read as a
  stream; it is never extracted under its own name. Anything else ends the run in state
  **failed** with a message saying what was wrong.
- **R28.** _Format detection:_ the member (or uploaded file, R48) is a CSV list when its
  first line, decoded by R29 and compared without accents and case, starts with `RNC,`;
  it is a TXT list when its first record has 11 `|`-separated fields; otherwise the run
  fails with "file format not recognised". The file name is not used.
- **R29.** _Decoding and cleaning_ (our design, following R20–R21): bytes are decoded as
  Windows-1252; the few bytes that Windows-1252 leaves undefined (2 measured, byte `90`)
  become U+FFFD. In every field, tabs, CR, LF and other control characters become
  spaces, runs of spaces become one space, and leading and trailing spaces are removed.
  Case is kept. The number is normalised by R6 and must then be 1–11 digits, otherwise
  the record is malformed. A start date must be `DD/MM/AAAA`, a real calendar date with
  a year from 1900 to 2100; otherwise it is stored empty and counted as "invalid date"
  (not malformed). Status is upper-cased.
- **R30.** _CSV records:_ columns are found by header name, compared without accents and
  case: `RNC` (required), `RAZON SOCIAL` (required), `ESTADO` (required),
  `ACTIVIDAD ECONOMICA`, `FECHA DE INICIO OPERACIONES`, `REGIMEN DE PAGO`. A missing
  required column fails the run. Unknown extra columns are ignored and named in the
  run's log. A record whose field count differs from the header's is malformed. LF and
  CR LF line ends are both accepted.
- **R31.** _TXT records:_ physical lines end with CR LF (a bare LF is also accepted as a
  line end, our design). A physical line with fewer than 11 fields is joined to the next
  physical line, with one space between, until the record has 11 fields; a record that
  would get more than 11 is malformed and the reading continues with the next physical
  line. Example: the two physical lines `199000072|PRUEBA PARTIDA` and
  ` SRL|PARTIDA|SERVICIOS| | | | |01/02/2020|ACTIVO|NORMAL` make one record with legal
  name `PRUEBA PARTIDA SRL` and trade name `PARTIDA` (after R29). Fields 5–8 are
  ignored.
- **R32.** _List date:_ the date of the ZIP member's timestamp (measured: the CSV member
  is dated 2026-11-28 05:00, the TXT member 2026-11-21 06:00); for a file uploaded
  without ZIP, or a ZIP member without a usable timestamp, the date of the HTTP
  `Last-Modified` header, and failing that the run's start date (our design). The list
  date is shown on the run and becomes the registry's list date when the run is applied.
- **R33.** _Duplicates in a file:_ when a number occurs twice, the later record wins and
  the run counts a duplicate (none measured).

### F. Import runs: reading, checking, applying

- **R34.** _Phases_ (our design): a run reads the whole file into a **staging area**
  first (phase 1), then checks it (phase 2), and only then changes the registry (phase
  3). Lookups (R12) never see staged data. This keeps the registry unchanged if a file
  turns out to be damaged or truncated.
- **R35.** _Phase 1, reading:_ records are read and staged in batches of 5,000 (our
  design). After each batch the run stores how many records and bytes it has read, and
  the transaction is committed (in the scheduled action through Community's
  `ir.cron._commit_progress`). If the process stops, the next run of the scheduled
  action (or **Resume** on the run) continues after the last committed batch, reading
  the same stored file. Memory use does not grow with the file: at most one batch is
  held in Python (R88).
- **R36.** _Phase 2, checks:_ the run is **failed**, and nothing is applied, when more
  than 1% of the records are malformed (our design; measured: 0 malformed after R31).
  The run is **held**, and nothing is applied until accepted (R46), when the registry
  already has listed entries and the file has fewer than 90% as many valid records as
  there are listed entries (our design: a cut-off download must not mark most taxpayers
  as gone). Otherwise phase 3 starts.
- **R37.** _Phase 3, applying:_ for each staged record, compared with the entry of the
  same number:
  1. no entry → an entry is created, listed, first listed on = list date;
  2. entry exists and at least one field that this format provides differs (R38) → the
     entry is updated; when the status changed, previous status = old status and status
     since = list date;
  3. entry exists, nothing differs → unchanged (not written, except R37.4);
  4. entry exists and was not listed → listed again, unlisted on cleared (counts as
     "listed again", also when nothing else changed).

  Then every listed entry whose number is not in the staging area becomes not listed,
  unlisted on = list date (R44). The registry's list date becomes the run's list date.
  Phase 3 may run in several transactions (our design: by number range); it must give
  the same result when interrupted and run again on the same staging area.

- **R38.** _Fields per format:_ the CSV list provides legal name, activity, start date,
  status and regime; the TXT list provides those and the trade name. A field the format
  does not provide is never changed (a CSV import keeps trade names from an earlier TXT
  import). When the format is TXT and the stored legal name or activity is longer than
  the file's value and starts with it (R21: the TXT list truncates), the stored value is
  kept (our design: so that alternating sources does not flip names back and forth).
- **R39.** _Run record:_ each run keeps: source (download of the CSV list, download of
  the TXT list, or upload), URL, who started it (or "scheduled"), start and end time,
  state (R40), file name and size, sha256 of the downloaded or uploaded file, `ETag` and
  `Last-Modified` received, detected format, list date, and the counts: records read,
  malformed, duplicates, invalid dates, created, changed, status changes, unchanged,
  listed again, no longer listed. It also keeps a log with the first 100 malformed
  records (record number, physical line number, reason, the first 200 characters). The
  staging area and the downloaded file are deleted when the run ends in states done,
  unchanged, failed or cancelled (our design; only hashes and counts are kept).
- **R40.** _States:_ queued → downloading → reading → applying → **done**; or
  **unchanged** (R26), **failed** (R25, R27, R28, R30, R36, or any error, with the
  message), **held** (R36), **cancelled** (R46). A failed run leaves the registry
  exactly as before phase 3.
- **R41.** _One at a time:_ only one run can be in states queued to applying or held. A
  request to start another (scheduled, button or upload) while one exists is refused
  with a message naming it; the scheduled action instead continues the existing run
  (R50). The check uses a database lock so that two workers cannot both start a run (our
  design).
- **R42.** _Partners are not copied:_ the module stores no copy of registry data on
  partners. The status a partner shows (R57) is read from the registry when displayed,
  so an applied run changes what every partner shows at once, without recomputation.
- **R43.** _Messages:_ when a run ends failed or held, the users of R17 who started it,
  or for scheduled runs every user of `base.group_system`, get a notification (an
  internal message on the run, which they follow) saying why (our design).
- **R44.** _Leaving the list:_ an entry that is not listed keeps its data and its last
  status. The registry check (R12) still returns it, flagged not listed; sections H–J
  treat it as "not in the current list" and mention its last status and unlisted on
  date.
- **R45.** _Counts on the settings page:_ the settings (R51) show the registry's list
  date, when the list was last checked, the number of listed entries, and the last run
  with its state, with a link to the runs.
- **R46.** _Held runs:_ a held run shows the counts and the reason. **Apply anyway**
  (users of R17) runs phase 3; **Cancel** ends it as cancelled and deletes its staging
  area. A held run blocks new runs (R41) until it is applied or cancelled.
- **R47.** _Resume:_ a run that stopped in downloading, reading or applying (its worker
  died) shows **Resume**, which continues it from its last committed point; the
  scheduled action does the same on its next run.
- **R48.** _Upload:_ a wizard lets the users of R17 upload a ZIP (checked by R27), a
  `.csv` or a `.txt` file (our design: so that an administrator who downloads the file
  by hand, or whose server has no internet access, can still load it). Upload size is
  limited by the server's own request limit; the wizard says so when the file is too
  large and suggests the ZIP. The run then proceeds as for a download, from R28.
- **R49.** _Import now:_ a button on the settings page starts a run of the configured
  source immediately, as a job of the scheduled action (Community `ir.cron._trigger`),
  so that the browser request does not wait for the download (our design).

### G. Schedule, settings and staleness

- **R50.** _Scheduled action:_ "Update DGII taxpayer list", interval one week, first
  call next Sunday 08:00 UTC (04:00 in Santo Domingo; DGII's files were dated Saturday,
  R23) (our design, Q9). Each call: continues a run that is queued, downloading, reading
  or applying (R47); does nothing while a run is held; otherwise starts a new run of the
  configured source. A call ends when the cron's time budget runs out, reporting
  progress so that Community reschedules it at once ("partially done"), until the run
  ends.
- **R51.** _Settings_ (the Invoicing/Accounting settings page, section "Dominican
  taxpayer list"; only `base.group_system` can change the global ones):
  - **Download the list every week** (global, default **off**, Q1). Switching it on
    activates the scheduled action of R50 and asks the administrator to confirm that
    they have read DGII's terms of use (a link to
    `https://dgii.gov.do/Paginas/TerminosUso.aspx`); the confirmation, user and date are
    stored. Switching it off deactivates the action.
  - **Source** (global): CSV list (default) or TXT list (R19, Q2). Each has its URL as a
    system parameter, preset to the URLs of R19, so that a changed URL can be fixed
    without a new version.
  - **Staleness limit in days** (global, default 14).
  - **Posting check for vendor documents** (per company, accounting manager): R67.
  - The information of R45 and the buttons **Import now** (R49) and **Upload a file**
    (R48).
- **R52.** _No other traffic:_ the module never sends a partner's number or name to DGII
  or anyone else. It does not use DGII's web consultation pages (R89).
- **R53.** _Stale:_ the registry is stale when it has a list date and that date is more
  than the staleness limit (R51) days before today. Stale data is still used; sections
  H–J add the list date to their messages and say it is old. A registry that has never
  had a run applied is **not loaded**: sections H–J then show nothing about status (no
  flood of "not listed" warnings), only a single hint on the settings page and in the
  606 report (R78).

### H. Partners: lookup and completion

- **R54.** On the partner form, when the user enters or changes the Tax ID of a partner
  whose country is the Dominican Republic or empty, the module runs the registry check
  (R12) on it (form onchange; our design) and shows the result in a panel under the Tax
  ID (R57).
- **R55.** _Fill the name:_ if the number is in the registry (listed or not) and the
  partner's name is empty, the onchange sets the name to the entry's legal name, as
  listed. It never replaces a name the user has typed. It does not change the Tax ID
  text, country or any other field.
- **R56.** _Different name:_ if the partner has a name that differs from both the legal
  and the trade name (compared without case, accents and repeated spaces), the panel
  says the registered name differs, shows it, and offers **Use registered name**, which
  sets the name to the legal name (on a saved partner it writes it and logs a note in
  the partner's chatter with the old name and the list date).
- **R57.** _Panel:_ for a partner with a partner number (R7), the form shows, read-only:
  - when the registry is not loaded: nothing;
  - listed entry: legal name, trade name, status with a coloured badge by group (active
    green, inactive orange, closed and other red), regime, activity, start date, "status
    since" when known, and the list date (with "old list" when stale);
  - unlisted entry: "not in DGII's current list since <unlisted on>", last status;
  - no entry, RNC: "not in DGII's taxpayer list of <list date>";
  - no entry, cédula: "not in DGII's taxpayer list of <list date>; the person may be
    registered with DGII without being a taxpayer" (R22);
  - check digit fails and the number is not listed: "the check digit of this RNC/cédula
    is wrong" (only reachable when Community's check does not block the save, e.g. a
    partner with no country);
  - wrong length: "an RNC has 9 digits and a cédula 11".

  All wording is ours, translatable.

- **R58.** _Partner list and search:_ partners get a non-stored "DGII status group"
  field (active, inactive, closed, other, not listed, not checked) with a search method,
  so that the partner list can be filtered by it; filters "DGII: not active" (inactive,
  closed, other) and "DGII: not in list" are added to the partner search. "Not checked"
  covers partners without a partner number and every partner while the registry is not
  loaded.
- **R59.** _Records created by code_ (import, API, other modules) get no name filling
  (R55 is an onchange only); their status is still shown (R57, R42).
- **R60.** The panel and the filters are visible to every internal user; **Use
  registered name** needs the right to edit the partner.

### I. Invoices and vendor bills

- **R61.** _Which moves:_ moves of a company whose country is the Dominican Republic, of
  type customer invoice or credit note (`out_invoice`, `out_refund`), vendor bill or
  credit note (`in_invoice`, `in_refund`) or purchase receipt (`in_receipt`). The
  partner is the move's commercial partner; its number is R7's.
- **R62.** _Vendor documents_ (`in_*`) get a warning banner, in draft and posted, when
  the registry is loaded and the number is 9 or 11 digits and:
  - the entry is listed with group inactive or other: "the supplier is <status> in
    DGII's list of <date>"; for `CESE TEMPORAL` it adds that a taxpayer in temporary
    cessation may not issue NCF (R15);
  - the entry is listed with group closed: same, shown as a danger banner; for
    `DADO DE BAJA` it adds that a deregistered taxpayer may not issue NCF;
  - the entry is not listed (R44): "the supplier is no longer in DGII's list (since
    <date>; last status <status>)";
  - there is no entry: "the supplier's RNC is not in DGII's list of <date>" for an RNC;
    for a cédula the R57 wording about non-taxpayers.
- **R63.** _Customer documents_ (`out_*`) get the banner when the entry is listed and
  not active, or not listed, or the number is an RNC with no entry. A cédula with no
  entry gets nothing (our design: individual customers are commonly not taxpayers, R22).
- **R64.** When the registry is stale (R53) the banner, if shown, says the list is from
  <date>. No banner is shown for status reasons when the registry is not loaded (R53),
  when the partner has no partner number, or for wrong-length numbers (other checks,
  e.g. `l10n_do_dgii_formats` R57, cover those).
- **R65.** The banner text names the partner, the number, the status and the list date,
  and links to the entry. It is computed when the form is read (not stored, R42).
- **R66.** _At posting:_ when a vendor document with a banner of R62 is posted, a note
  is logged in its chatter with the banner's text, the status and the list date, as a
  record of what was known at that time (our design). Customer documents get no note.
- **R67.** _Posting policy_ (per company, accounting manager, our design, Q4):
  - **Warn only** (default): R62 and R66, posting is never refused;
  - **Refuse closed suppliers:** posting a vendor document whose supplier entry is
    listed with group closed is refused;
  - **Refuse closed and inactive suppliers:** posting is refused when the group is
    closed, inactive or other.

  "Not listed" and "no entry" never refuse posting (the list misses recent
  registrations, R22). When posting several moves at once, one error lists every refused
  move with partner, number and status. The policy never applies while the registry is
  not loaded, and never to customer documents.

- **R68.** The status shown is the current status in the registry, not the status on the
  document's date (DGII's list has no history). When the entry's "status since" is later
  than the document's invoice date, the banner says that the status changed on that list
  date, after the document (our design).

### J. 606 pre-check (module `l10n_do_rnc_registry_dgii_formats`)

- **R69.** When a period report of format 606 of `l10n_do_dgii_formats` is generated
  (its R46), after its own rows and findings are built, this module adds **warnings** to
  the rows (its R55 findings: severity warning, the field "RNC o Cédula", the message,
  the link to the source document, our wording). It never adds errors, never changes a
  row or the file, and so never stops the file from being built (formats R60).
- **R70.** _Rows checked:_ every 606 row (first-report and withholding rows) whose
  identification type is `1` or `2` and whose identification is the **supplier's**, i.e.
  not the company's own number (formats R12: types 13 and 17 carry the company's own
  RNC). Rows of NCF type `11` (and its e-CF counterpart `41`, purchases from people who
  are not registered taxpayers, formats R4) are not checked: those suppliers are by
  definition not in the list (our design).
- **R71.** _Warnings_ (one per row at most, the first that applies):
  1. identification has no entry, RNC: "supplier RNC not in DGII's taxpayer list of
     <date>";
  2. identification has no entry, cédula: "supplier cédula not in DGII's taxpayer list
     of <date>; with NCF type <type> the supplier should be a registered taxpayer";
  3. entry not listed: "supplier no longer in DGII's list since <date> (last status
     <status>)";
  4. entry listed, group closed, inactive or other: "supplier is <status> in DGII's list
     of <date>", plus the R62 sentence on NCF for `CESE TEMPORAL` and `DADO DE BAJA`,
     plus R68's sentence when "status since" is after the row's document date.

  DGII's help answer says numbers in the list are valid for filing (R22); DGII's own
  reception of 606 raises alerts for these cases (formats R65), which this anticipates.

- **R72.** The warnings appear in the check view's problems with the other warnings and
  count in its warning total (formats R47); the "warnings" filter shows them.
- **R73.** The same supplier on many rows gets the warning on each row (so each row's
  problems are complete).
- **R74.** Regenerating the report recomputes these warnings from the registry as it is
  then (formats R46 replaces all findings).
- **R75.** A sent report (formats R51) is never changed by an import.
- **R76.** The pre-check reads the registry once per report for all identifications (one
  query, not one per row; R88).
- **R77.** 607, 608 and 609 reports are not checked (Q7).
- **R78.** _Report-level warnings:_ when the registry is not loaded, one report-level
  warning "supplier status not checked: the DGII taxpayer list has never been imported";
  when it is stale, one report-level warning "supplier status checked against the DGII
  list of <date>, older than <n> days". No row warnings of R71 are added when the
  registry is not loaded.
- **R79.** Formats R65 ("supplier-status warnings: none") holds only while this module
  is not installed; formats Q8 is answered by this module.

### K. Tests and fixtures

- **R80.** All registry and partner data in tests is fictional: RNCs from the range
  `199000000`–`199999999` and cédulas from `99900000000`–`99999999999` (measured: no
  number in either of DGII's lists begins with `19` among 9-digit numbers or with `9`
  among 11-digit numbers). Test files never contain a record copied from DGII's lists
  (AGENTS.md rule 24; DGII's terms, Q1).
- **R81.** Fixture files are generated at test time by a helper in `tests/` from the
  tables of the acceptance tests: CSV in ISO-8859-1 with the header of R20 and LF line
  ends; TXT in ISO-8859-1 with CR LF and the 11 fields of R21, including broken records;
  both zipped like DGII's (one member, the TXT under a `TMP/` folder).
- **R82.** Downloads in tests go to a fake HTTP server started by the test on
  `127.0.0.1` that serves the fixture ZIPs with `ETag` and `Last-Modified`, answers 304
  to matching conditional requests, and can answer 403, 404, 500, a redirect, a slow
  body or an oversized body. The module's source URLs are pointed at it through the
  system parameters of R51. The redirect host rule of R25 is checked with the fake
  server's host allowed by a test-only setting; it is not relaxed otherwise.
- **R83.** A test helper generates large synthetic lists (fictional numbers of R80 with
  valid check digits, random names) for the volume tests of R88.
- **R84.** Tests run phase 1 with a small batch size (e.g. 3) where they check
  resumption, set through a system parameter read by the import (default 5,000).
- **R85.** No test, and no install or update step, makes a network connection other than
  to the fake server.
- **R86.** The cron path is tested by calling the scheduled action's method directly.
  Community's test cursor refuses commits, so tests patch `ir.cron._commit_progress` to
  return a remaining time without committing, as Community's own tests do
  (`l10n_pl_edi_batch`, sources §3). Returning 0 after a given batch simulates the
  cron's time budget running out. Each batch of phase 1 and each transaction of phase 3
  runs inside a savepoint, so a batch that raises leaves the earlier batches in place,
  which is what a crash leaves after the last real commit (our design).
- **R87.** User journeys of the acceptance tests marked "tour" are run as `HttpCase`
  browser tours (standards/testing.md).
- **R88.** _Volume:_ (a) in the default test run, an import of a generated 50,000-record
  CSV list into an empty registry, then of the same list with 500 records changed, must
  each finish in under 120 s on the CI container, and the number of SQL queries of phase
  1 for 50,000 records must not exceed 10 times that for 5,000 records plus 50 (the
  query count grows by batch, not by record); peak memory growth of the Python process,
  measured with `tracemalloc`, must stay under 100 MB; (b) a test tagged
  `rnc_registry_volume`, not in the default run, does the same with 1,000,000 records
  (limits: 20 minutes for the first import, 10 minutes for the re-import with 1%
  changed, 200 MB), and the implementation PR reports its result (our design for every
  number; Q6).

### L. What the module does not do

- **R89.** The module does not query DGII's web consultation (`rnc.aspx`,
  `ciudadanos.aspx`) or any other DGII page per number. These pages are ASP.NET forms
  driven by page state (`__VIEWSTATE`, `__EVENTVALIDATION`) and postbacks, not a
  published interface, and DGII's staff answered in its help forum that the only
  channels offered are that web lookup and the list download (sources §1.5). The
  undocumented web service used by DGII's mobile application (named in `python-stdnum`,
  sources §3) is not published by DGII as an interface for third parties and is not used
  or tried (our design).
- **R90.** The module does not ship, bundle, publish or re-distribute DGII's list or any
  part of it, and does not show the registry to portal or public users (DGII's terms
  forbid distributing the files and creating derived works; Q1).
- **R91.** The module does not change partners in bulk from the registry (no automatic
  renaming).
- **R92.** The module does not check NCF authorisation (whether DGII authorised a given
  NCF for a supplier): that needs DGII's per-document services (see `l10n_do_ecf`).

## Data

All models are new, global (no company field), and named in our own terms; technical
names are the implementer's choice with the `l10n_do_rnc` prefix.

- **Registry entry** (R14): number (char, unique index), legal name (char, trigram
  index), trade name (char, trigram index), activity (char), start date (date), status
  (char), status group (selection active/inactive/closed/other, stored, indexed), regime
  (char), listed (boolean, indexed), first listed on, unlisted on, status since (dates),
  previous status (char), last import (many2one to import run). About 800,000 rows
  today. No `mail.thread` (volume).
- **Import run** (R39): source, URL, user, times, state, file name, size, sha256, ETag,
  Last-Modified, format, list date, the counts, a text log, progress (records and bytes
  read, phase-3 position), a link to the temporary file attachment while running,
  `mail.thread` for R43.
- **Staging records** (R34): run, number, the fields of R14 as read, record number;
  deleted with R39. The implementation may use a plain table created by the module
  instead of an ORM model, for speed.
- **Registry state** (system parameters): list date, last checked time, applied run, the
  source URLs (R51), batch size (R84), staleness limit, terms confirmation (user and
  date).
- **`res.company`**: posting policy for vendor documents (R67).
- **`res.partner`**: computed, non-stored fields for the partner number (R7), the
  registry check result and the status group (R57, R58, with search method). No stored
  copy of registry data (R42).
- **`account.move`**: computed, non-stored banner text and level (R62–R65).
- **Bridge module**: no new data; it adds findings to `l10n_do_dgii_formats` reports
  (R69). `l10n_do_dgii_formats` builds its findings inside its Generate action with no
  extension point; adding warning findings after its Generate has run is enough, since
  warnings never change the file (implementation note, our reading of that module).

## Acceptance tests

Common data (all fictional, R80). Today is frozen at 2026-11-30 (`freezegun`) unless a
test says otherwise. Company "Compradora Ficticia SRL", country Dominican Republic,
currency DOP, `vat` `199000099`; a second company "Segunda Ficticia SRL", `vat`
`199000137`. Unless stated, the registry is loaded from **list L1**, a CSV list with
list date 2026-11-28 and these records (shown decoded):

| #   | RNC           | RAZÓN SOCIAL             | ACTIVIDAD ECONÓMICA                           | FECHA DE INICIO OPERACIONES | ESTADO        | RÉGIMEN DE PAGO |
| --- | ------------- | ------------------------ | --------------------------------------------- | --------------------------- | ------------- | --------------- |
| 1   | `199000005`   | ALFA PRUEBA SRL          | VENTA AL POR MAYOR DE ARTÍCULOS DE FERRETERÍA | 15/03/2010                  | ACTIVO        | NORMAL          |
| 2   | `199000013`   | BETA ENSAYO SRL          | SERVICIOS DE CONSULTORÍA                      | 01/07/2015                  | SUSPENDIDO    | NORMAL          |
| 3   | `199000021`   | GAMMA FICTICIA SA        | CONSTRUCCIÓN DE EDIFICIOS                     | 20/01/2005                  | DADO DE BAJA  | NORMAL          |
| 4   | `199000031`   | DELTA MODELO EIRL        | COLMADOS                                      | 05/05/2020                  | CESE TEMPORAL | RST             |
| 5   | `199000048`   | ÉPSILON MUESTRA SRL      |                                               |                             | ANULADO       | NORMAL          |
| 6   | `199000082`   | ETA EXPERIMENTO SRL      | SERVICIOS INFORMÁTICOS                        | 00/00/0000                  | ACTIVO        | NORMAL          |
| 7   | `99900000011` | JUANA PÉREZ DE PRUEBA    | SERVICIOS PROFESIONALES                       | 10/10/2012                  | ACTIVO        | RST             |
| 8   | `99900000029` | PEDRO FICTICIO GÓMEZ     | TRANSPORTE DE CARGA                           | 02/02/2018                  | SUSPENDIDO    | NORMAL          |
| 9   | `99900000010` | LUISA LISTADA SIN DÍGITO | COMERCIO AL POR MENOR                         | 03/03/2019                  | ACTIVO        | NORMAL          |

(`99900000010` fails Luhn; R10.) Numbers in no list: RNC `199000064` (check digit
right), RNC `199000006` (wrong), cédula `99900000037` (right), cédula `99900000012`
(wrong).

**List L2** (CSV, list date 2026-12-05) is L1 with: record 1's name
`ALFA PRUEBA DOMINICANA SRL`; record 2's status `ACTIVO`; record 3 removed; a new record
`199000056`, `ZETA NUEVA SRL`, `COMERCIO`, `01/12/2026`, `ACTIVO`, `NORMAL`.

**List T1** (TXT, list date 2026-11-21), CR LF, these physical lines:

```
199000005|ALFA PRUEBA SRL|FERRETERIA ALFA|VENTA AL POR MAYOR DE ARTÍCULO| | | | |15/03/2010|ACTIVO|NORMAL
199000072|PRUEBA PARTIDA
 SRL|PARTIDA|SERVICIOS| | | | |01/02/2020|ACTIVO|NORMAL
199000013|BETA ENSAYO SRL||SERVICIOS DE CONSULTORÍA| | | | |01/07/2015|SUSPENDIDO|NORMAL
```

### Numbers (section B)

1. **(R6, R8, R9, R10, R12)** Registry check on an empty registry: `1-99-00000-5` →
   number `199000005`, RNC, check digit passes, no entry, "not loaded"; `199000006` →
   RNC, fails; `199000082`, `199000031`, `199000021` → pass (the _r_ = 0, 1 and 10 cases
   of R9); `999-0000001-1` → `99900000011`, cédula, passes; `99900000012` → cédula,
   fails; `12345` → wrong length; empty → none.
2. **(R11, R13)** With L1 applied: the registry check of `99900000010` says listed and
   check digit passes (R11). Creating a partner "Luisa" with country Dominican Republic
   and `vat` `99900000010` succeeds. With an empty registry the same create raises
   Community's `ValidationError` for an invalid tax ID. Creating a partner with `vat`
   `99900000012` (not listed) raises it in both cases.

### Import (sections D–G)

3. **(R25, R26, R28, R30, R32, R37, R39)** Fake server serves L1 zipped, `ETag "a1"`,
   `Last-Modified: Sat, 28 Nov 2026 05:01:12 GMT`. Run the scheduled action's method →
   one run, state done, format CSV, list date 2026-11-28, records read 9, malformed 0,
   invalid dates 1 (record 6), created 9. Entry `199000021`: legal name
   `GAMMA FICTICIA SA`, status `DADO DE BAJA`, group closed, listed, first listed on
   2026-11-28. Entry `199000082`: start date empty. Entry `199000048`: name
   `ÉPSILON MUESTRA SRL` (decoded from byte `C9`). The fake server received
   `User-Agent: l10n_do_rnc_registry/<version>` and no conditional headers.
4. **(R26, R24)** Run again with the same fake server → the request carries
   `If-None-Match: "a1"` and `If-Modified-Since: Sat, 28 Nov 2026 05:01:12 GMT`; the
   server answers 304 → run state unchanged; no entry written (`write_date` of every
   entry unchanged); registry list date still 2026-11-28; "last checked" updated.
   Variant: the server ignores the headers and sends the same bytes with status 200 →
   also unchanged (sha256).
5. **(R37, R44, R14)** Serve L2 → run done, list date 2026-12-05: created 1
   (`199000056`), changed 2, status changes 1, unchanged 6, no longer listed 1. Entry
   `199000005` name `ALFA PRUEBA DOMINICANA SRL`. Entry `199000013`: status `ACTIVO`,
   previous status `SUSPENDIDO`, status since 2026-12-05. Entry `199000021`: still
   exists, not listed, unlisted on 2026-12-05, status `DADO DE BAJA`. Serve L1 again →
   `199000021` listed again (counted "listed again"), unlisted on empty, `199000056` not
   listed.
6. **(R31, R21, R29, R36, R38)** Upload T1 zipped with the member `TMP/DGII_RNC.TXT`
   after L1 → format TXT; records read 3; the run is held (3 valid records < 90% of 9
   listed); **Apply anyway** → entry `199000072` created with legal name
   `PRUEBA PARTIDA SRL` and trade name `PARTIDA`; entry `199000005` trade name
   `FERRETERIA ALFA`, activity still `VENTA AL POR MAYOR DE ARTÍCULOS DE FERRETERÍA`
   (the TXT's truncated value is a prefix, R38); the six L1 entries missing from T1 are
   no longer listed. Then serve L1 (CSV) → done; those six are listed again, `199000072`
   is no longer listed, and `199000005` keeps trade name `FERRETERIA ALFA`.
7. **(R36, R46)** After L1 (9 listed), serve a CSV with only records 1–7 → 7 < 90% of 9
   → run held, no entry changed, `99900000029` and `99900000010` (records 8 and 9) still
   listed. A new scheduled call does nothing. **Apply anyway** → done, 2 entries no
   longer listed. Variant: **Cancel** → run cancelled, staging area empty, registry
   unchanged.
8. **(R36, R39, R40)** On an empty registry, a CSV of 200 records (generated) of which 3
   have the number `ABC` → malformed 3 (1.5% > 1%) → run failed, registry unchanged, the
   log lists the 3 records with their line numbers. With 1 malformed of 200 (0.5%) →
   done, created 199.
9. **(R27)** ZIP with two `.csv` members → failed "the ZIP must hold exactly one list
   file"; ZIP whose member declares 2 GB → failed before reading; ZIP with one `.pdf` →
   failed; not a ZIP → failed. Registry unchanged in each case.
10. **(R25)** Fake server answers 403 → run failed with the HTTP status in the message;
    500 → failed; a redirect to `http://127.0.0.1/…` (not HTTPS) or to another host →
    failed without following it; a body over the limit (limit lowered to 1 MB by the
    test parameter) → failed, temporary file deleted.
11. **(R35, R47, R84, R86)** Batch size 3; serve L1; the patched `_commit_progress`
    returns 0 after the second batch → the call ends, the run is in state reading with 6
    records read and nothing applied. Call the scheduled action's method again → the run
    resumes, reads records 7–9 only (the staging area has each number once), and ends
    done with created 9. Variant: phase 1 raises inside the third batch (test hook) →
    the run keeps 6 records read; **Resume** finishes it the same way.
12. **(R37)** Interrupt phase 3 after its first transaction (test hook), then resume →
    final registry identical to test 3 (same field values for all 9 entries).
13. **(R41)** With a run in state reading, **Import now** is refused with a message
    naming that run; two concurrent calls to start a run (two cursors) create exactly
    one run.
14. **(R33)** CSV with `199000005` twice (first `ACTIVO`, then `SUSPENDIDO`) → one
    entry, status `SUSPENDIDO`, duplicates 1.
15. **(R3, R50, R51)** After install: no entry, no run, the scheduled action inactive.
    Switching **Download the list every week** on without confirming the terms is
    refused; with confirmation, the action is active and the confirmation is stored with
    the user and date; switching off makes it inactive.
16. **(R17)** A user with only invoicing rights can read entries, cannot write or delete
    one (`AccessError`), cannot see runs, and has no **Import now** or upload.
17. **(R88 a)** Generated 50,000-record CSV: first import and re-import with 500 changed
    within the limits of R88; created 50,000 then changed 500; the query-count and
    memory limits hold.

### Partners (section H)

18. **(R54, R55, R57) tour.** New partner, country empty, type the Tax ID `199000005` →
    name becomes `ALFA PRUEBA SRL`; the panel shows status ACTIVO (green), regime
    NORMAL, activity, start date 15/03/2010, list date 28/11/2026. Save → partner saved
    with that name.
19. **(R56)** Partner "Alfa" with `vat` `199000005` → panel says the registered name
    differs and shows `ALFA PRUEBA SRL`; **Use registered name** → name
    `ALFA PRUEBA SRL`, chatter note with "Alfa" and 28/11/2026. Partner "Ferreteria
    Alfa" after T1 → no "differs" message (equals the trade name, case-insensitively).
20. **(R57)** Panels: `199000013` → SUSPENDIDO orange; `199000021` → red; `199000064` →
    "not in DGII's taxpayer list of 28/11/2026"; `99900000037` → the cédula wording;
    partner with country empty and `vat` `199000006` → wrong check digit; `vat` `12345`
    → wrong length; a partner with country Spain and `vat` `199000005` → no panel.
21. **(R42, R58)** Partner P with `vat` `199000013` shows SUSPENDIDO; apply L2 → P shows
    ACTIVO with no other action. Filter "DGII: not active" on partners with numbers
    `199000013`, `199000021`, `199000031`, `199000005` returns (after L1) `199000013`,
    `199000021`, `199000031`; "DGII: not in list" returns a partner with `199000064`.
22. **(R53)** With an empty registry, the panel for `199000064` shows nothing and the
    filter "DGII: not in list" returns nothing.
23. **(R59)** `res.partner.create({'vat': '199000005', 'name': 'X'})` keeps name `X`.

### Invoices and bills (section I)

24. **(R62, R65)** Vendor bill from partner `199000031` (CESE TEMPORAL) in company
    "Compradora Ficticia SRL" → warning banner with the partner, number, CESE TEMPORAL,
    28/11/2026 and the sentence on NCF. From `199000021` → danger banner. From
    `199000064` → "not in DGII's list". From `99900000037` → the cédula wording. From
    `199000005` → no banner.
25. **(R63)** Customer invoice to `99900000037` → no banner; to `199000064` → banner; to
    `99900000029` (SUSPENDIDO) → banner.
26. **(R66, R67)** Policy warn only: post the bill from `199000021` → posted, chatter
    note with DADO DE BAJA and 28/11/2026. Policy "refuse closed": posting it raises
    `UserError` naming `199000021` and DADO DE BAJA; the bill from `199000013` posts.
    Policy "refuse closed and inactive": both refused; posting both at once gives one
    error listing both. A bill from `199000064` (no entry) posts under every policy. The
    second company, policy warn only, posts the bill from `199000021` while the first
    has "refuse closed" (per-company policy, shared registry).
27. **(R64, R53)** Set the staleness limit to 1 day (list date 2026-11-28, today
    2026-11-30) → the banner for `199000013` adds "list of 28/11/2026"; with an empty
    registry, no banner and policy "refuse closed and inactive" does not refuse.
28. **(R68)** Today 2026-12-14. Apply L2, then open a bill from `199000013` dated
    2026-11-30 posted earlier under L1 → no banner (now ACTIVO). Make a CSV L3 = L2 with
    `199000005` `SUSPENDIDO`, list date 2026-12-12 → a bill from `199000005` dated
    2026-12-01 shows that the status changed on 12/12/2026, after the bill.

### 606 pre-check (section J)

Company and `l10n_do_dgii_formats` set-up as in that spec's tests, with the fictional
numbers of this spec. Posted vendor bills dated 2026-11-20 (period 202611), each with a
`B01` fiscal number unless stated: from `199000005`, `199000013`, `199000021`,
`199000064`, `99900000037`; a bill from `99900000012` with fiscal number type `11`; a
minor-expense document with type `13` (row carries the company's own number).

29. **(R69–R73)** With L1 applied, generate 606 for 202611 → the file is built (no new
    errors) and has the same bytes as with the bridge uninstalled; warnings: `199000013`
    row "supplier is SUSPENDIDO…"; `199000021` row "supplier is DADO DE BAJA…" with the
    NCF sentence; `199000064` row "supplier RNC not in DGII's taxpayer list of
    28/11/2026"; `99900000037` row the cédula warning naming type 01; no warning on
    `199000005`, on the type-11 row, or on the type-13 row. The check view's warning
    count includes them and the "warnings" filter lists them.
30. **(R71.3, R74)** Today 2026-12-07. Apply L2, regenerate → `199000021` row "no longer
    in DGII's list since 05/12/2026 (last status DADO DE BAJA)"; `199000013` row has no
    warning.
31. **(R75)** Mark the report as sent, apply L1 again → the sent report's findings are
    unchanged.
32. **(R76)** Generating a 606 with 300 rows of 300 different suppliers runs one
    registry query for the pre-check (counted with the test's query counter around the
    bridge's method).
33. **(R78)** Empty registry → one report-level warning "supplier status not checked…",
    no row warnings of R71. Stale registry (limit 1 day) → one report-level warning
    naming 28/11/2026 and the row warnings as in test 29.
34. **(R77)** A 607 report with a customer `199000021` gets no registry warning.

## Integrations

- **DGII taxpayer list downloads** (R19–R25): plain HTTPS GET of a ZIP, with standard
  HTTP conditional requests (`ETag`/`If-None-Match`,
  `Last-Modified`/`If-Modified-Since`, RFC 9110 §13 and RFC 9111) answered with `304`
  (measured). No authentication. DGII's terms of use:
  <https://dgii.gov.do/Paginas/TerminosUso.aspx> (Q1).
- **Community `base_vat`** (`check_vat_do`, R13) and **python-stdnum** (`stdnum.do.rnc`,
  `stdnum.do.cedula`, the check-digit rules and exception lists, R9–R11), version
  shipped with the Community 19.0 image (1.17).
- **Community `ir.cron`** progress API (`_commit_progress`, `_trigger`) for the batched,
  resumable import (R35, R49, R50).
- **`l10n_do_dgii_formats`** period reports and findings (section J;
  `specs/l10n_do_dgii_formats.md` R46, R47, R55, R60, R65).

## Out of scope

- Any per-number query to DGII: web consultation pages, the mobile application's
  service, or scraping (R89).
- The list of people registered without being taxpayers ("RNC de Registrados"): DGII
  publishes no file (R22).
- NCF authorisation checks and e-CF status checks (R92; `l10n_do_ecf` and
  `l10n_do_ecf_receiver` cover DGII's e-CF services).
- Registry checks on 607, 608 and 609 (Q7) and on received e-CF (could reuse R12 later).
- Creating partners from the registry by name search (typing a name and picking a
  taxpayer); only number → name and status is in scope.
- History of statuses beyond the previous status and the "status since" date.
- Purging unlisted entries.

## Open questions

Each has a default so implementation can start; the questions are also in the PR.

- **Q1. DGII's terms of use.** The terms allow downloading and copying the site's
  material "for non-commercial use", without the right to sell or distribute it or to
  "compile or create derived works", and say the downloadable files, the RNC database
  among them, are published without commercial purpose; commercial use needs DGII's
  agreement (informacion@dgii.gov.do). Whether a business keeping the list in its own
  ERP to check its own suppliers is "commercial use" is a legal question. Default: the
  project never ships or redistributes the data (R80, R90); each database downloads it
  itself from DGII; the weekly download is off until an administrator switches it on and
  confirms having read DGII's terms (R51); manual upload is always possible (R48).
  Should the maintainer ask DGII for written permission before release?
- **Q2. Default source.** Default: the CSV list (fresher on the day measured, complete
  names). Alternative: the TXT list (trade names, but names cut at 65 characters and
  dated a week earlier). Or both, CSV weekly and TXT monthly for trade names?
- **Q3. One module or two.** Default: the 606 pre-check in an auto-installed bridge,
  `l10n_do_rnc_registry_dgii_formats`, so the registry can be used without the formats
  module (and without `l10n_do_ecf`, which formats depends on). Alternative: one module
  depending on `l10n_do_dgii_formats`. The issue says "a 606 pre-check in
  `l10n_do_dgii_formats`"; putting the code in that module itself would make it depend
  on the registry, which we avoided.
- **Q4. Posting policy default.** Default: warn only (R67). Alternative: refuse closed
  suppliers by default.
- **Q5. Staleness limit.** Default 14 days (two of DGII's apparent weekly updates).
- **Q6. Safety and volume thresholds.** Defaults: fail at more than 1% malformed
  records; hold below 90% of listed entries; batch 5,000; the time and memory limits of
  R88; the 1,000,000-record test tagged out of the default run. Change any?
- **Q7. Other formats.** Default: only 606 (the issue). 607 checks (customer RNC not
  listed, which DGII also alerts on for crédito fiscal sales) could follow as another
  issue.
- **Q8. Overriding Community's check.** R13 makes `base_vat` accept listed numbers that
  fail the check digit (34 cédulas measured). Default: yes. Alternative: leave
  `base_vat` unchanged and only show the panel.
- **Q9. Schedule.** Default weekly, Sunday 08:00 UTC. DGII publishes no schedule; the
  two files measured were dated Saturdays.
- **Q10. Module name.** Default `l10n_do_rnc_registry` (and the bridge name of R1). The
  spec session could not check OCA's repositories for a clash; the implementer should
  check before adding it to `docs/module-names.md`.
- **Q11. Status meanings.** `ANULADO` and `RECHAZADO` are not described in DGII's RNC
  guide. Default: group closed (R15). They may be registrations that were annulled or
  refused, which would make "closed" right. Any status text DGII adds later gets group
  "other", treated like inactive.
- **Q12. Fictional number ranges.** R80 uses `199…` RNCs and `999…` cédulas because no
  listed number starts that way. Default: recommend these ranges to every spec of the
  project (some existing fixtures are real taxpayers' numbers; see the PR).
