---
module: l10n_do_bill_pdf_text
status: ready
spec_session: cca190df-090d-431d-8c75-9f150429c6d4
date: 2026-12-31
---

# Reading Dominican vendor bills from PDF text and e-CF QR codes

This one spec covers three modules (section 1): `l10n_do_bill_pdf_text` (survey item
T2), `l10n_do_bill_qr` (survey item T3) and a small bridge to the RNC registry. T2 and
T3 share one intake, one record per file read, one review screen and one set of
duplicate rules. The CLEANROOM.md of each module names this spec.

## Purpose

Many Dominican suppliers still send a PDF, a paper receipt or a phone photo instead of
the e-CF XML: suppliers that are not yet electronic and use series-B fiscal numbers,
electronic suppliers that send only the printed representation, consumer e-CF (type 32)
from fuel stations, supermarkets and restaurants, and foreign suppliers. Today Odoo
Community turns each such file into an empty draft bill, and a clerk types everything.
These modules read the PDF's text layer and the e-CF QR code **on the company's own
server**, propose the supplier, fiscal number, dates, taxable, exempt and ITBIS amounts
and the total, say where each proposed value came from, show what does not add up (tax,
total, RNC check digit, QR against text), and catch a fiscal number that is already
booked. A proposed value is only a suggestion until a person confirms it, and no bill is
ever posted by the modules. When the XML of the same e-CF arrives, before or after the
PDF, there is still one bill, and the XML's data win. Users are accounts-payable clerks
(upload, review, confirm) and accountants (posting, DGII checks); the accounting manager
switches reading on, maintains supplier layouts and makes the legal choices of section
J.

### How to read this spec

- "Receiver R33" is requirement R33 of `specs/l10n_do_ecf_receiver.md`; "import R21" is
  `specs/l10n_do_ecf_receiver_import.md` (merging now); "issuer R84" is
  `specs/l10n_do_ecf.md`; "606 R14" is `specs/l10n_do_dgii_formats.md`; "registry R12"
  is `specs/l10n_do_rnc_registry.md`; "survey" is `specs/office-tools-survey.md`. What
  those specs define is reused as it is unless a requirement here says otherwise.
- Requirements are R1…R72. "(our design)" marks behaviour no allowed source prescribes.
  "(law)" marks a rule taken from a published legal text, cited in
  `specs/_sources/l10n_do_bill_pdf_text.md`.
- User-visible texts: source strings are English, our wording; the Spanish (`es`)
  translation in the section "User-visible texts" is part of the requirements. Every
  user-visible string has an `es` translation in `i18n/es.po`.
- All names, RNCs, fiscal numbers and amounts are fictional (AGENTS.md rule 24). RNCs
  start with `199`.

### Terms

| Term                | Meaning                                                                                                                                      |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Entry               | One upload action, one e-mail received by a purchase journal's alias, or one message posted on a bill (as in import, Terms).                 |
| Entry company       | The company of the journal the entry came through.                                                                                           |
| Reading             | The record these modules keep for one file they read (R8).                                                                                   |
| Value               | One field of a reading (the closed list of R18) with its source, confidence and state.                                                       |
| Source              | Where a value came from: `xml`, `user`, `qr`, `layout`, `text`, `registry`, `partner`, `computed`, `default` (R17).                          |
| Suggested           | The state of a value that no person has confirmed or edited yet.                                                                             |
| Read bill           | A vendor bill or credit note linked to a reading whose state is `to_review` or `confirmed` (R10).                                            |
| XML-backed bill     | A bill linked to a received e-CF record of the receiver (receiver R61), whatever its channel.                                                |
| Hand-typed bill     | As import Terms: a vendor document not linked to a received e-CF record. A read bill is **not** treated as hand-typed by import R21 (R62.4). |
| Fiscal number       | The NCF or e-NCF of a document, in the normalised form of 606 R15 (spaces and dashes removed, upper case).                                   |
| Document key        | (entry company, issuer RNC digits, fiscal number) (R55).                                                                                     |
| Fiscal type         | The two digits after the series letter: `01` in `B0100000123`, `31` in `E310000000101`.                                                      |
| Check               | A coded finding on a reading that something is missing or does not add up (R44), with a severity: `error`, `warning`, `info`.                |
| Legal setting       | A company setting for a question the sources leave open (section J). It has no default value.                                                |
| Rule value          | A company value that comes from a clear published rule and is preset, shown with its source and editable (R43).                              |
| DGII check record   | A person's statement, kept on the bill, that they looked the document up on DGII's public pages, with the result and time (R49).             |
| Inline / background | As import Terms: in the upload request / in this module's scheduled action, triggered when the entry is committed.                           |
| Community import    | Odoo Community 19.0's `account.document.import.mixin` chain and the journal's upload and alias entry points (sources §3).                    |

## 1. Modules, steps and what can run at the same time

| Module                               | What it does                                                                                                                                                         | `depends`                                       | External Python                                     |
| ------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------- | --------------------------------------------------- |
| `l10n_do_bill_pdf_text`              | Intake, readings, the PDF text layer, Dominican text rules, supplier layouts, draft bills, checks, confirmation, posting gate, legal settings, duplicates, XML wins. | `l10n_do_ecf_receiver_import`                   | `pypdf` (BSD-3)                                     |
| `l10n_do_bill_qr`                    | Images as input, finding and decoding the e-CF QR code in PDFs and photos, QR values and checks.                                                                     | `l10n_do_bill_pdf_text`                         | `zxing-cpp` (Apache-2.0); `pypdfium2` optional (Q2) |
| `l10n_do_bill_pdf_text_rnc_registry` | Supplier name and status from the local DGII taxpayer list; "create supplier from the registry" (R30). `auto_install: True`.                                         | `l10n_do_bill_pdf_text`, `l10n_do_rnc_registry` | none                                                |

Common facts (our design unless stated):

- Version `19.0.1.0.0`, licence **LGPL-3** (every dependency in the chain is LGPL-3:
  this repository's modules and Odoo Community; no OCA code is used or copied), author
  `"open-erp-suite contributors"`, `development_status` `"Alpha"`, `readme/` with
  DESCRIPTION.md, USAGE.md, CONTRIBUTORS.md and CONFIGURE.md, tests in `tests/`,
  `CLEANROOM.md` naming this spec and its sources file.
- `l10n_do_bill_pdf_text` depends on `l10n_do_ecf_receiver_import` (which brings the
  receiver, `l10n_do_ecf`, `l10n_do_dgii_formats`, `account` and `mail`), because the
  intake must run after the e-CF import has taken its files (R7) and the XML-wins rules
  change how the receiver and the import treat a read bill (section L). The import's
  switch need not be on: reading works for companies that do not issue e-CF (Q3).
- The survey proposed per-supplier templates through OCA's
  `base_import_pdf_by_template`. These modules use their own supplier layouts (section
  E) instead, because that module writes extracted values straight into the record's
  fields, with no source, no confidence and no confirmation step, and is AGPL-3. The two
  can be installed together (R7.4). This departs from the survey's T2 row; Q1 asks the
  maintainer.
- Names follow `standards/naming.md`: no "Odoo", no Enterprise app name; checked against
  OCA's module lists by the survey for the first two names (survey §6) and by this
  session for the third (sources §4). Each implementation PR adds its module to
  `docs/module-names.md`.
- The distribution needs `pypdf` (already planned by survey R5) and `zxing-cpp`, plus
  `pypdfium2` if Q2 is answered yes. Adding them to `distribution/requirements.in` and
  the lock is part of step I5.

**Implementation steps (issues).** Each line can be one issue. "Can run with" names the
steps that touch different files and may be done at the same time by different sessions.

| Step | Content                                                                                                                                                                              | Module(s)                            | Requirements                 | Tests                           | Depends on               | Can run with |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------ | ---------------------------- | ------------------------------- | ------------------------ | ------------ |
| I1   | Skeleton, settings and switch, readings and values, intake (upload, alias, chatter), inline/background, isolation and limits, fixture script, retention                              | `l10n_do_bill_pdf_text`              | R1–R16, R67–R72              | 1 (intake part), 24, 25, 27, 32 | the import module merged | I2, I5       |
| I2   | Text extraction and normalisation, built-in Dominican rules, supplier layouts: pure functions in `tools/` with unit tests on text, plus the layout model                             | `l10n_do_bill_pdf_text`              | R17–R29                      | 9, 10, 23 (rule part)           | skeleton of I1           | I1, I5       |
| I3   | Draft bill building, checks, rule values, confirmation, posting gate, DGII check record and link, XML-missing banner, request-the-XML composer, legal settings with history, screens | `l10n_do_bill_pdf_text`              | R36–R54                      | 1–8, 11–13, 26, 28, 29, 31      | I1, I2                   | —            |
| I4   | Duplicates and XML wins: document key, lock, outcomes, late detection, hooks in the receiver's bill building and in import R21, "rebuild from XML"                                   | `l10n_do_bill_pdf_text`              | R55–R66                      | 14–18, 30                       | I3                       | I6, I7       |
| I5   | QR finder and parser as pure functions (`tools/qr.py`): images in PDFs, optional rendering, photos, DGII URL parsing; distribution requirements and lock                             | `l10n_do_bill_qr`                    | R31, R32 (parser), R1 (deps) | 19, 20 (unit part), 22 (parser) | nothing                  | I1, I2       |
| I6   | QR in the intake: images as input, QR values, QR checks, test environments                                                                                                           | `l10n_do_bill_qr`                    | R6.4, R31–R35, R65           | 19–23                           | I3, I5                   | I4, I7       |
| I7   | Registry bridge                                                                                                                                                                      | `l10n_do_bill_pdf_text_rnc_registry` | R30                          | 33                              | I3                       | I4, I6       |
| I8   | Browser tours, Spanish translations completed, readme, `docs/module-names.md`                                                                                                        | all three                            | texts tables                 | 34, tours                       | I4, I6, I7               | —            |

I1, I2 and I5 can start together: I2 and I5 are pure functions with their own unit tests
and touch no model. After I3, the steps I4, I6 and I7 can run at the same time: I4 works
in `models/account_move_xml.py`, `models/l10n_do_ecf_received.py` and the import hook,
I6 in the QR module, I7 in its own module.

## Behaviour

### A. Activation and settings

- **R1. Modules.** As section 1. `l10n_do_bill_pdf_text` declares `pypdf` in
  `external_dependencies`. `l10n_do_bill_qr` declares `zxing-cpp` there (import name
  `zxingcpp`) and imports `pypdfium2` only when it is present (R31.3). Pillow, `lxml`
  and the standard library come with Community.
- **R2. Switches.** Per company (our design):
  1. "Read vendor bills from PDF files" (`l10n_do_bill_pdf_text`). No prerequisite: a
     company that does not issue e-CF can use it, because series-B bills are its main
     use (survey §3.3).
  2. "Read the QR code of printed e-CF" (`l10n_do_bill_qr`). Requires switch 1; trying
     to switch it on without switch 1 gives the error `qr_needs_pdf` (texts).
- **R3. Settings beside the switches** (our design for every value):
  1. the default kind of a read purchase, goods or services, preset "services" (R41);
  2. the rule values of R43 with their sources;
  3. the legal settings of section J, each with who chose it and when;
  4. system parameters, readable and editable by administrators only:
     `l10n_do_bill.inline_files` (5), `l10n_do_bill.inline_seconds` (30),
     `l10n_do_bill.max_file_mib` (20), `l10n_do_bill.max_pages` (20),
     `l10n_do_bill.max_text_chars` (200000), `l10n_do_bill.child_cpu_seconds` (30),
     `l10n_do_bill.child_memory_mib` (1024), `l10n_do_bill.max_image_megapixels` (40).
- **R4. Rights.** Only users of `account.group_account_manager` can change the switches,
  settings, rule values, legal settings and supplier layouts. Users of
  `account.group_account_invoice` can read them.
- **R5. Switch off.** When switch 1 is off for the entry company, nothing in this spec
  applies to that entry: files go through the e-CF import (when its switch is on) and
  Community import exactly as today.

### B. Intake

- **R6. Which files are read.** In an entry of a company with switch 1 on, a file is
  taken by this module when all of these hold:
  1. it is a PDF: its first 1,024 bytes contain `%PDF-`, whatever its name or declared
     type;
  2. the e-CF import did not take it (import R10–R11: e-CF files and the PDFs paired
     with them) and it is not a member of a ZIP (ZIP members other than e-CF and paired
     PDFs stay with the import);
  3. Community's `extract_pdf_embedded_files` finds **no** embedded file whose parsed
     XML is not empty (our design: a PDF carrying UBL, CII, Factur-X or an e-CF is left
     to the decoders of that XML;
  4. or, instead of 1 and 3 and only with switch 2 on, it is an image: its first bytes
     are a JPEG (`FF D8 FF`), PNG (`89 50 4E 47 0D 0A 1A 0A`) or WebP (`RIFF` … `WEBP`)
     signature.

  Every other file goes to Community import unchanged.

- **R7. Where the module plugs in, and in which order** (our design, as import R10):
  1. upload: `account.journal._create_document_from_attachment`; e-mail:
     `account.move._message_post_after_hook` with `from_alias`; chatter: the same hook
     on an existing bill (R12);
  2. order in one entry: (a) the e-CF import takes its files when its switch is on, (b)
     this module takes the files of R6, (c) the remaining files go to Community's
     grouping and decoders. Taken files are removed **before** Community groups files,
     so Community never makes an empty draft for them;
  3. the module also registers a decoder in `_get_edi_decoder` for file type `pdf` (and
     `l10n_do_image`, added by `l10n_do_bill_qr` in `_get_import_file_type`) with
     priority 25, used only on paths where Community decodes a file on an existing bill
     and the file was not taken under 1–2;
  4. with OCA `base_import_pdf_by_template_account` also installed, its decoder
     (priority 20) never sees a file taken here; for files of companies with switch 1
     off it works as before.
- **R8. One reading per taken file.** A reading is created with: entry company, journal,
  channel (`upload`, `email`, `chatter`), an entry reference shared by the readings of
  one entry, the uploading user or the e-mail's sender address and subject, original
  file name, size, sha256, kind (`pdf`, `image`), state `queued`, and the file stored as
  an attachment of the reading. Then section C reads it.
- **R9. Inline and background** (our design, as import R30). In an upload, the first
  `inline_files` readings, in file order, are read inline while `inline_seconds` last;
  the rest stay `queued` and the scheduled action reads them one per transaction. E-mail
  entries are always read in the background. A chatter entry is read inline. When an
  upload's last queued reading ends, the uploading user gets the inbox notification
  `readings_done` (texts).
- **R10. Outcomes of a reading.** After section C and the duplicate checks of section K,
  each reading ends in exactly one state:

  | State          | Meaning                                                             | Bill                                                                              |
  | -------------- | ------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
  | `to_review`    | values read; a draft bill exists and waits for a person             | new draft built from the values (section G)                                       |
  | `confirmed`    | a person confirmed every value used (R46)                           | the same draft, or posted later                                                   |
  | `attached`     | the document is already booked or received (R56)                    | none created; the file is attached to the existing bill or received record        |
  | `repeated`     | the same file (sha256) was already read in the company              | none created; link to the earlier reading                                         |
  | `superseded`   | the XML of the same e-CF arrived and rebuilt the bill (R62)         | the same bill, now XML-backed                                                     |
  | `nothing_read` | no text layer and no QR code: nothing could be read                 | an empty draft with the file attached, as Community does today; a hand-typed bill |
  | `refused`      | a reason of R11 forbids a bill from this file                       | none                                                                              |
  | `failed`       | an unexpected error or a limit of R15                               | an empty draft with the file attached; "Read again" on the reading                |
  | `discarded`    | its bill was deleted, or a person attached it to another bill (R58) | none                                                                              |
  | `queued`       | not read yet                                                        | none yet                                                                          |

- **R11. Refusals.** A reading is `refused`, with a reason code of the texts table,
  when: `own_document` (the QR code's `RncEmisor` is the entry company's RNC, or the
  text has labelled RNCs (R20) and every one of them is the entry company's RNC);
  `qr_test_environment` (R33.3); `consumer_refused` (setting S1 is `refuse` and the
  fiscal type is `02` or `32`, R51); `duplicate_several` (R56.4). A refused reading
  keeps its file and values for 90 days (R71).
- **R12. Upload result and e-mail flow** (as import R13–R14, our design):
  1. an upload returns Community's result (the form of one bill, or the list of bills,
     including bills that readings attached to) when no reading of the entry is
     `queued`, `refused` or `failed`; otherwise it opens the list of the entry's
     readings;
  2. for an e-mail, the first reading of the e-mail that needs a new bill (it ends
     `to_review`, `nothing_read` or `failed`) is built **into the e-mail draft** when
     that draft is still a draft without invoice lines in the alias's journal; later
     ones get new drafts, each with a chatter note linking the e-mail draft;
  3. when no reading of the e-mail needs a new bill and the e-mail draft is still empty
     (draft, no invoice lines, no partner set by a user), the scheduled action moves the
     e-mail's message and attachments to the first reading and deletes the e-mail draft;
  4. a file posted in the chatter of an existing draft vendor bill without invoice
     lines, by an active internal user (Community's rule), is read into that bill; on a
     bill with lines, the chatter gets Community's reason ("the invoice already contains
     lines") and nothing is read.
- **R13. No automatic posting.** Community's auto-post of bills (company setting and
  partner set to "always") never applies to a read bill; the bill stays a draft and its
  chatter gets the note `autopost_skipped` (texts). No scheduled action, server action
  or automation shipped by these modules posts a bill.

### C. Reading a file

- **R14. Isolation** (our design). Text extraction, QR search and image decoding run in
  a child process started for the reading, with `RLIMIT_CPU` = `child_cpu_seconds`,
  `RLIMIT_AS` = `child_memory_mib`, and a wall-clock limit of twice the CPU limit. The
  child receives the file's bytes on standard input and returns JSON on standard output:
  per page, the normalised lines (R16) and, for T3, the decoded QR texts with page
  numbers. It never writes files, opens sockets or imports Odoo. A child that exceeds a
  limit, crashes or returns invalid JSON makes the reading `failed` with reason
  `too_complex` (limits) or `unreadable_file` (anything else). Each reading runs in its
  own savepoint; one failure never stops the others of the entry.
- **R15. Sizes and limits.** Before reading: a file over `max_file_mib` → `failed`
  `too_large`, not opened. A PDF is opened with `pypdf.PdfReader(strict=False)`; an
  encrypted PDF is tried with the empty password only; if that fails → `nothing_read`
  with info `encrypted`. Only the first `max_pages` pages are read; a longer document
  gets info `pages_cut`. Extracted text beyond `max_text_chars` is cut and gets info
  `text_cut`. An image larger than `max_image_megapixels` → `failed` `too_large` before
  decoding its pixels (Pillow's size check runs on the header).
- **R16. Text layer and normalisation.** For each page, the text is
  `page.extract_text()` (pypdf's default mode), then:
  1. Unicode NFKC; non-breaking and other Unicode spaces → space; tabs → space;
  2. runs of spaces → one space; spaces at line ends removed; empty lines removed;
  3. lines are numbered from 1 per page.

  A document whose pages hold, together, fewer than 20 characters other than spaces has
  **no text layer**. With no text layer and (with T3) no QR code, the reading is
  `nothing_read` with info `no_text` (texts: scans need OCR, survey T8). The normalised
  text is kept on the reading and shown to accountants.

- **R17. Sources and their order.** Each value of R18 has at most one **current** value,
  chosen by the first source that gives one, in this order (our design): `xml` (section
  L) > `user` > `qr` (T3) > `layout` (section E) > `text` (section D) > `registry`
  (R30) > `partner` > `computed` (R27) > `default`. Values from lower sources are kept
  as **alternatives** and shown beside the current one. Each value stores its source and
  a **source detail** in words (texts table "Source details"): for `text`, the page,
  line number and the line itself; for `layout`, the layout name and rule; for `qr`, the
  page (or "photo"); for `computed`, the formula; for `user`, the user and time.
- **R18. The values.** The closed list (our design; Spanish labels in texts):

  | Key                      | Meaning                                                      | Used for                                                |
  | ------------------------ | ------------------------------------------------------------ | ------------------------------------------------------- |
  | `supplier_rnc`           | issuer RNC or cédula, digits only                            | supplier (R40), key (R55), checks                       |
  | `supplier_name`          | issuer name                                                  | creating a supplier only (R30, R40)                     |
  | `buyer_rnc`              | buyer RNC or cédula, digits only                             | check `buyer_other`                                     |
  | `fiscal_number`          | NCF or e-NCF, normalised                                     | fiscal number and `ref` of the bill, key, document kind |
  | `modified_fiscal_number` | NCF the note modifies                                        | modified fiscal number (606 R14), note linking (R42)    |
  | `invoice_date`           | issue date                                                   | `invoice_date`                                          |
  | `ncf_expiry`             | expiry date of the fiscal number's sequence                  | check `ncf_expired`                                     |
  | `due_date`               | payment due date                                             | `invoice_date_due`                                      |
  | `currency`               | ISO code                                                     | `currency_id`                                           |
  | `taxable_<r>`            | taxable amount at ITBIS rate _r_ (one key per rate of R43.1) | bill lines                                              |
  | `itbis_<r>`              | ITBIS at rate _r_                                            | checks                                                  |
  | `exempt`                 | exempt amount                                                | bill line                                               |
  | `tip`                    | legal tip                                                    | check `tip_present`                                     |
  | `other_taxes`            | selective consumption tax and other taxes or charges         | check `other_taxes_present`                             |
  | `total`                  | total of the document                                        | checks                                                  |
  | `purchase_kind`          | `goods` or `services`                                        | products of the lines (R41)                             |
  | `security_code`          | e-CF security code (T3)                                      | DGII link (R37), comparison with the XML (R61)          |
  | `signature_time`         | e-CF digital signature time (T3)                             | DGII link (R37)                                         |

  Amount values are decimals with 2 places in the document currency.

- **R19. Confidence** (our design). Each value has one of: `high` — from `xml`, `user`,
  `qr`, or from a `layout` or `text` rule that found exactly one candidate after its
  label; `medium` — a `text` rule with a label that found several candidates and chose
  one by its rule, a `registry` or `partner` value, or a `computed` value whose inputs
  are all `high`; `low` — a `text` value found by its pattern without a label, any other
  `computed` value, and every `default` value. Confidence is shown as a coloured badge
  (green, amber, red) with the word.

### D. Built-in Dominican text rules

These rules run on the normalised lines of R16. Labels are matched after folding case
and accents (`á`→`a`, `é`→`e`, `í`→`i`, `ó`→`o`, `ú`→`u`, `ü`→`u`, `ñ` kept) and
treating `.` and `:` after a label as optional. Appendix A lists every label (our
design: based on the layout DGII prescribes, Norma 06-2018 Art. 7, and on the data
Decreto 254-06 Art. 8 requires on each fiscal document; law).

- **R20. RNC.** A **labelled RNC** is a number of 9 digits (written `1-99-00902-9`,
  `199-00902-9`, `19900902-9` or `199009029`) or 11 digits (written `999-0000000-1` or
  plain) that follows an RNC label of Appendix A.1 on the same line within 25
  characters. Candidates are taken in reading order (page, line, position). Then:
  1. a candidate equal to the entry company's RNC (its `vat` digits) is the buyer
     (`buyer_rnc`, `high`);
  2. the first other candidate is the issuer (`supplier_rnc`): `high` when it is the
     only other candidate, else `medium`;
  3. a further other candidate after an RNC label containing "cliente", "comprador" or
     "adquiriente" is `buyer_rnc` (`high`) when no buyer was found by rule 1;
  4. with no labelled candidate, the first 9- or 11-digit number of page 1 that passes
     the check digit (Community `check_vat_do`) and is not the company's RNC is the
     issuer, `low`.
- **R21. Fiscal number.** A candidate is a token that, after removing spaces and dashes
  inside it, matches the 606 pattern of 606 Appendix B.3
  (`^(?:[APQ]\d{8}(?:0[1-4]|1[1-5])\d{8}|B(?:0[1-4]|1[1-5]|17)\d{8}|E(?:3[1-4]|4[1345]|47)\d{10})$`),
  or the same pattern with fiscal type `16` for B (kept so that check
  `fiscal_number_invalid` can name it). Then:
  1. a candidate after a modified-number label of Appendix A.2 on the same line or the
     next line is `modified_fiscal_number`;
  2. among the others, the first after a fiscal-number label of Appendix A.2 (same line
     or next line) is `fiscal_number`, `high` when all other candidates are the same
     number, else `medium` and check `several_fiscal_numbers`;
  3. with no labelled candidate, the first candidate in reading order, `low`.
- **R22. Dates.** Dates are written `dd/mm/yyyy`, `dd-mm-yyyy`, `dd.mm.yyyy` (day first;
  our design: Dominican usage), `yyyy-mm-dd`, or `d de <mes> de yyyy` with Spanish month
  names (`enero`…`diciembre`, also abbreviated to three letters). Two-digit years are
  not read. An impossible date (31/02/2027) is not a candidate.
  1. `ncf_expiry`: the first date after an expiry label of Appendix A.3 ("válido hasta",
     "vencimiento de la secuencia", …). A date after the bare label "vencimiento" or
     "fecha de vencimiento" is `ncf_expiry` when it is a 31 December (sequences expire
     on 31 December, Norma 06-2018 Art. 6 and DGII help answer CA222; law) and
     `due_date` otherwise;
  2. `due_date`: the first date after a due-date label of Appendix A.3;
  3. `invoice_date`: the first date after an issue-date label of Appendix A.3 that is
     not used by 1 or 2; with none, the first date of page 1 not used by 1 or 2, `low`.
- **R23. Amounts.** An amount is a number with an optional currency mark before it
  (`RD$`, `$`, `DOP`, `US$`, `USD`, `EUR`, `€`) and an optional minus sign, written
  `1,234.56`, `1234.56`, `1.234,56` (read as 1234.56 only when the last separator is a
  comma followed by exactly two digits), or `1234` (an integer). A number followed by
  `%` is a rate, not an amount. For each amount label of Appendix A.4, in the table's
  order (specific labels before general ones):
  1. the label's occurrences are searched from the **end** of the document backwards
     (our design: totals are printed last);
  2. the value is the last amount on the label's line after the label, or else the first
     amount on the next line;
  3. a line used by one label is not used by a later label of the table.

  A label naming a rate ("ITBIS 18%", "Gravado 16 %") gives `itbis_<r>` or `taxable_<r>`
  for that rate when _r_ is a rate of R43.1. A label without a rate gives the
  provisional values `taxable_any` and `itbis_any`, which R27 splits by rate.

- **R24. Currency.** `USD` when the text holds `US$`, `USD` or `dólares`; `EUR` when it
  holds `EUR` or `€`; otherwise `DOP` (`default`, `low`). A currency that is not active
  in the company → check `currency_unknown` and the bill stays in DOP.
- **R25. Supplier name, security code and signature time.**
  1. `supplier_name`: the first line of page 1 that is not a label line and has at least
     3 letters, `low`. Used only when the person creates a supplier (R40);
  2. `security_code`: the first token of exactly 6 characters other than spaces after
     the label "Código de Seguridad" (issuer R83 prints it under the QR code), `high`;
  3. `signature_time`: the first `dd-mm-yyyy HH:MM:SS` after the label "Fecha de Firma
     Digital" (issuer R83), `high`.
- **R26. Document kind.** From the fiscal type of `fiscal_number`: `03`, `33` → debit
  note; `04`, `34` → credit note; `02`, `32` → consumer invoice; `11`, `13`, `17`, `41`,
  `43`, `47` → issued by the buyer itself (law: Norma 05-2019 and Ley 32-23 Art. 15, as
  summarised in 606 Appendix B.1 and issuer Appendix A.4); every other type → invoice.
  With no fiscal number → invoice.
- **R27. Computed amounts and the split by rate** (our design). After R20–R26 (and, with
  T3, R33), in this order:
  1. a `taxable_any` read together with exactly one `itbis_<r>` and no `taxable_<r>`
     becomes `taxable_<r>`, keeping its source and confidence; likewise an `itbis_any`
     with exactly one `taxable_<r>` and no `itbis_<r>` becomes `itbis_<r>`;
  2. `taxable_any`/`itbis_any` are split: when exactly one rate _r_ of R43.1 satisfies
     |`itbis_any` − round(`taxable_any` × _r_ / 100, 2)| ≤ 1.00, they become
     `taxable_<r>` and `itbis_<r>` (`computed`, formula shown); otherwise check
     `itbis_rate_unknown`;
  3. when `itbis_any` was read but no taxable amount, and `total` was read:
     `taxable_any` = `total` − `exempt` (0 when not read) − `itbis_any` − `tip` −
     `other_taxes`, `computed`, then step 2;
  4. when exactly one of {taxable amounts, `exempt`} is missing and the others and
     `total` are known, the missing one = `total` − the others (`computed`);
  5. when `total` is missing and some amounts are known, `total` = their sum
     (`computed`).

  Computed values never replace a value read from the document; they fill gaps.

### E. Supplier layouts

- **R28. Layouts** (our design). A layout belongs to a company (or to all companies when
  empty) and holds: name, active, supplier (a partner with an RNC), an optional
  detection text, and rules. Each rule names one value key of R18 and gives a regular
  expression with **exactly one** capturing group, plus, for dates, a format of R22 and,
  for amounts, the decimal separator (`.` or `,`). On save, each expression must compile
  with Python `re`, have exactly one group and be at most 500 characters; otherwise the
  save is refused with `layout_invalid` (texts).
- **R29. Using a layout.** A layout applies to a reading when its company matches, it is
  active, and either its supplier's `vat` digits equal the `supplier_rnc` found by R20,
  or its detection text occurs in the normalised text (folded as in section D). The most
  specific applies: company before all companies, then the most recently changed. Each
  rule runs on the whole normalised text with `re.MULTILINE`; the first match gives the
  value with source `layout`, `high` when the expression matches once, `medium` when
  more than once. A layout always sets `supplier_rnc` to its supplier's RNC (`layout`,
  `high`) and may set a default `purchase_kind` (`layout`, `high`). The layout form has
  a "Test" button that runs its rules on the text of a chosen reading and shows, per
  rule, the value found and its line.
- **R30. Registry bridge** (`l10n_do_bill_pdf_text_rnc_registry`). With
  `l10n_do_rnc_registry` installed, the module calls registry R12 for `supplier_rnc` and
  `buyer_rnc`:
  1. a listed entry gives `supplier_name` its legal name (`registry`, `medium`), with
     the registry's list date in the source detail;
  2. a number the registry lists passes the check digit (registry R11), so
     `rnc_check_digit` is not raised for it;
  3. on a reading with `supplier_not_found`, the action "Create supplier from the
     registry" creates a company partner with the registry's name, the RNC as `vat` and
     country Dominican Republic, sets it on the bill and clears the check. It is never
     done automatically (as receiver R35).

  The registry's own warnings on bills (registry section I) apply to read bills
  unchanged; this module adds none of its own about supplier status.

### F. The e-CF QR code, and e-CF printouts

R31–R35 belong to `l10n_do_bill_qr`. R36–R38 belong to `l10n_do_bill_pdf_text`, because
an e-NCF, its security code and its signature time can also be read from the printed
text (R21, R25).

- **R31. Where the QR code is searched** (our design). Only QR Code symbols are decoded
  (`zxingcpp.read_barcodes` with formats restricted to QR Code):
  1. in a PDF, every image XObject of pages 1…`max_pages` at least 100 × 100 pixels,
     taken with `pypdf` (`page.images`) and decoded with Pillow, in page order;
  2. in an image file, the whole image; if nothing is found, the image again in
     grayscale with auto-contrast (Pillow `ImageOps.autocontrast`);
  3. when step 1 finds no recognised QR code (R32) and `pypdfium2` is importable, page 1
     and the last page are rendered at 200 dpi (`page.render(scale=200/72)`) and
     decoded; without `pypdfium2` this step is skipped and the reading gets info
     `qr_drawn_not_searched` (texts). Rendering happens only in the child process (R14).
- **R32. Recognising a DGII QR code.** A decoded text is a DGII QR code when it parses
  (Python `urllib.parse.urlsplit`) as an `https` URL whose host is `ecf.dgii.gov.do` or
  `fc.dgii.gov.do` (exactly, lower case, no user, no port), whose path is
  `/<env>/ConsultaTimbre` or `/<env>/ConsultaTimbreFC` (compared ignoring case) with
  `<env>` one of `ecf`, `certecf`, `testecf` (issuer R84, R89), and whose query
  parameters (names compared ignoring case; values percent-decoded once) are:
  - full form (`ConsultaTimbre`): `RncEmisor`, `ENCF`, `FechaEmision`, `MontoTotal`,
    `FechaFirma`, `CodigoSeguridad`, and `RncComprador` when the document has a buyer;
  - short form (`ConsultaTimbreFC`): `RncEmisor`, `ENCF`, `MontoTotal`,
    `CodigoSeguridad`.

  Each value must be valid: RNC 9 or 11 digits; `ENCF` an e-NCF of the 606 pattern;
  `FechaEmision` `dd-MM-yyyy`; `FechaFirma` `dd-MM-yyyy HH:mm:ss`; `MontoTotal` a
  decimal with at most 2 decimals; `CodigoSeguridad` exactly 6 characters. A text that
  fails any of these is **not recognised**; it is listed on the reading (escaped, cut to
  300 characters) and never used, opened or fetched.

- **R33. Values from the QR code.** The first recognised QR code (page order) gives,
  with source `qr` and `high`: `supplier_rnc`, `fiscal_number`, `total`,
  `security_code`, and for the full form also `buyer_rnc`, `invoice_date` and
  `signature_time`. Then:
  1. two recognised QR codes with different `ENCF` → check `several_qr`;
  2. any QR codes found, none recognised → check `qr_not_dgii`;
  3. `<env>` `certecf` or `testecf` → the reading is `refused` `qr_test_environment`, no
     bill (our design, as issuer R86 and receiver R47: a test document is never a fiscal
     one);
  4. a type-32 short-form QR gives no date: the date comes from the text, or is missing
     (check `date_missing`).
- **R34. QR against text.** For `supplier_rnc`, `buyer_rnc`, `fiscal_number`,
  `invoice_date` and `total`, a text or layout value that differs from the QR value is
  kept as an alternative and raises check `qr_text_mismatch`, which lists each field
  with both values (our design: a printed text that disagrees with its own QR code may
  be an altered printout).
- **R35. An image as input.** An image reading has no text layer. Values come from the
  QR code only; with no recognised QR code the reading is `nothing_read` with info
  `no_text`. The image is attached to the bill like a PDF and is its main attachment.
- **R36. XML missing.** A read bill whose `fiscal_number` is an e-NCF and that is not
  XML-backed shows the banner line `xml_missing` (texts) and has info check
  `xml_missing`. Posting it is governed by setting P1 (R52).
- **R37. DGII check link.** On a read bill with an e-NCF, the action "Check on DGII's
  page" opens a dialog that shows the check URL **rebuilt** from the bill's current
  values with issuer R84's rules (parameter order, percent-encoding of the security
  code, `%20` in `FechaFirma`, `RncComprador` only when `buyer_rnc` is known), the
  environment `ecf`, and either the full form (when `invoice_date`, `signature_time` and
  `security_code` are known) or the short form (type 32 with `security_code`). With no
  security code the dialog says it cannot build the link (`dgii_link_missing_code`). The
  URL is never the decoded QR text itself. The dialog's link opens in the user's browser
  in a new tab (`rel="noopener noreferrer"`); the server makes no request. The same
  dialog records the DGII check (R49).
- **R38. Request the XML.** On a read bill with `xml_missing`, the action "Ask the
  supplier for the XML" opens Community's e-mail composer, addressed to the supplier's
  e-mail when it has one, with the subject and body `request_xml` (texts), and **no
  attachment**. Nothing is sent unless the user presses Send. The module never sends it
  by itself (our design).

### G. The draft bill

- **R39. When a bill is built.** A reading that ends `to_review` gets one draft bill (or
  fills the e-mail draft, R12.2, or the chatter bill, R12.4) in the entry's journal when
  it is a purchase journal of the entry company, else in the company's first purchase
  journal. The file is attached and set as the bill's main attachment, so the side
  preview shows it. The chatter gets the note `read_upload`, `read_email` or
  `read_chatter` (texts), naming the file and the user or sender.
- **R40. Header** (our design):

  | Bill field (Community `account.move`)   | Value                                                                                                                                                                                                                                                                 |
  | --------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `move_type`                             | `in_refund` for a credit note (R26); otherwise `in_invoice`                                                                                                                                                                                                           |
  | `partner_id`                            | receiver R35's matching on `supplier_rnc` (partners visible to the company whose `vat` digits equal it; one commercial entity → that partner, source `partner`); none → empty and check `supplier_not_found`; several entities → empty and check `supplier_ambiguous` |
  | `ref`, fiscal number (606 R14)          | `fiscal_number`                                                                                                                                                                                                                                                       |
  | modified fiscal number (606 R14)        | `modified_fiscal_number` (notes)                                                                                                                                                                                                                                      |
  | `invoice_date`                          | `invoice_date`                                                                                                                                                                                                                                                        |
  | `invoice_date_due`                      | `due_date` when read; otherwise Community's computation from payment terms                                                                                                                                                                                            |
  | `currency_id`                           | `currency` (R24); the rate is Community's for the bill date                                                                                                                                                                                                           |
  | expense type (606 R22)                  | 606 R23's computation, with the receiver's company fallback "default expense type for received e-CF" (receiver R65.2)                                                                                                                                                 |
  | `reversed_entry_id` / `debit_origin_id` | R42                                                                                                                                                                                                                                                                   |
  | link to the reading                     | always                                                                                                                                                                                                                                                                |

  The supplier is never created automatically. The bill and the reading offer "Create
  supplier from document" (name `supplier_name`, `vat` `supplier_rnc`, country Dominican
  Republic), and, with the registry bridge, R30.3. Community's `base_vat` check still
  applies to the new partner.

- **R41. Lines** (our design; survey T2 reads amounts, not item lines, Q5). One line per
  amount, in this order, each with quantity 1 and the amount as unit price:

  | Line                   | Label (texts `line_*`)                | Taxes                                                                                                                    |
  | ---------------------- | ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
  | each `taxable_<r>` > 0 | "Taxable at %(rate)s %% – %(number)s" | receiver R36's mapping for the billing indicator of rate _r_ (R43.1) and the line's kind; consumer types follow S1 (R51) |
  | `exempt` > 0           | "Exempt – %(number)s"                 | mapping for billing indicator 4                                                                                          |
  | only `total` known     | "Document total – %(number)s"         | none; check `tax_breakdown_missing` when the fiscal type is Dominican (B or E series), else info `no_tax_breakdown`      |

  `%(number)s` is the fiscal number, else the file name. The line's kind is
  `purchase_kind` (layout, else the company default of R3.1, source `default`): goods →
  the receiver's goods product (receiver R66); services → no product. Accounts come from
  Community's defaults (product, else journal). Taxes the mapping does not give → check
  `tax_unmapped`. Tip and other taxes are not turned into lines (checks `tip_present`,
  `other_taxes_present`).

- **R42. Notes.** For a debit or credit note, the original is looked for as import R32
  does: first bills built from received e-CF of the same supplier RNC with that e-NCF,
  then hand-typed or read bills of the company whose commercial partner's `vat` digits
  equal `supplier_rnc` and whose fiscal number (else `ref`) equals
  `modified_fiscal_number`. Exactly one → `reversed_entry_id` (credit) or
  `debit_origin_id` (debit); none or several → check `reference_not_found` listing any
  candidates.
- **R43. Rule values** (clear published rules, preset and editable by accounting
  managers; every change writes a history line as R50.2; law):
  1. **ITBIS rates and billing indicators**: rows (rate, billing indicator, source),
     preset `18` → indicator `1` and `16` → indicator `2`. Sources: Ley 11-92 (Código
     Tributario) Art. 345 as modified by Ley 253-12 Art. 23 (general rate 18 %, reduced
     rate 16 %), DGII's ITBIS page and help answer CA1836; issuer R77 for the
     indicators;
  2. **fiscal types whose sequences do not expire**: preset `02`, `04`, `12`, `32`,
     `34`. Sources: Norma General 06-2018 Art. 6 (sequences are valid for up to two
     calendar years) and Art. 7(c) (the expiry date is printed only on documents with
     fiscal value); DGII help answer CA222 (consumer invoices, credit notes and the
     single income record do not expire). Applying the same to `32` and `34` is our
     reading;
  3. **ITBIS separately on every fiscal document**: Decreto 254-06 Art. 8(3); used by
     check `tax_breakdown_missing`. Shown read-only.

  The settings page shows each row with its source in Spanish.

### H. Checks

- **R44. The checks.** Each check is a line on the reading with code, severity, a
  message in words (texts), the values concerned, open/closed and, when closed by a
  person, the user and time. Checks are computed when the reading ends and again each
  time the bill or a value is saved. A check closes by itself when its condition no
  longer holds (our design, as receiver R48):

  | Code                     | Severity      | Raised when                                                                                                                               | Closes when                                                                                |
  | ------------------------ | ------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
  | `rnc_missing`            | error         | no `supplier_rnc` and the bill has no partner                                                                                             | a partner is set                                                                           |
  | `rnc_check_digit`        | warning       | `supplier_rnc` or `buyer_rnc` fails Community `check_vat_do` (registry R11 also passes listed numbers)                                    | the value passes                                                                           |
  | `supplier_not_found`     | error         | R40, no partner                                                                                                                           | a partner is set                                                                           |
  | `supplier_ambiguous`     | error         | R40, several commercial entities                                                                                                          | a partner is set                                                                           |
  | `supplier_differs`       | error         | the bill's commercial partner's `vat` digits differ from `supplier_rnc`                                                                   | they are equal                                                                             |
  | `own_document`           | (refusal R11) | —                                                                                                                                         | —                                                                                          |
  | `fiscal_number_missing`  | warning       | no `fiscal_number`                                                                                                                        | a fiscal number is set                                                                     |
  | `fiscal_number_invalid`  | error         | `fiscal_number` or `modified_fiscal_number` does not match the 606 pattern (606 Appendix B.3), for example `B1600000001`                  | they match                                                                                 |
  | `type_from_buyer`        | error         | the fiscal type is one the buyer issues itself (R26)                                                                                      | the value changes                                                                          |
  | `several_fiscal_numbers` | warning       | R21.2                                                                                                                                     | the value is confirmed                                                                     |
  | `buyer_other`            | error         | `buyer_rnc` is set and differs from the company's RNC                                                                                     | it equals it, or is cleared                                                                |
  | `buyer_missing`          | warning       | fiscal type `01` or `31` and no `buyer_rnc` (Norma 06-2018 Art. 7 prints the buyer's RNC)                                                 | a buyer RNC is set                                                                         |
  | `date_missing`           | error         | no `invoice_date`                                                                                                                         | set                                                                                        |
  | `date_future`            | error         | `invoice_date` after today (America/Santo_Domingo)                                                                                        | not after today                                                                            |
  | `ncf_expired`            | P2 (R53)      | the fiscal type is not in R43.2, `ncf_expiry` is set, and `invoice_date` > `ncf_expiry` (Norma 06-2018 Art. 6)                            | the dates no longer satisfy it                                                             |
  | `itbis_mismatch`         | error         | for a rate _r_: \|`itbis_<r>` − round(`taxable_<r>` × _r_ / 100, 2)\| > 1.00                                                              | within 1.00                                                                                |
  | `itbis_rate_unknown`     | error         | R27.2 found no single rate                                                                                                                | the person enters the split values                                                         |
  | `total_mismatch`         | error         | \|Σ `taxable_<r>` + `exempt` + Σ `itbis_<r>` + `tip` + `other_taxes` − `total`\| > 0.05                                                   | within 0.05                                                                                |
  | `tax_breakdown_missing`  | error         | R41, Dominican fiscal number with only a total (Decreto 254-06 Art. 8(3))                                                                 | a taxable or exempt amount is set                                                          |
  | `tip_present`            | error         | `tip` > 0                                                                                                                                 | the bill's tax lines whose tax has DGII category `legal_tip` (606 R28) sum to `tip` ± 0.05 |
  | `other_taxes_present`    | error         | `other_taxes` > 0                                                                                                                         | the bill's tax lines of category `isc` or `other` sum to `other_taxes` ± 0.05              |
  | `tax_unmapped`           | error         | a taxable or exempt line got no tax from the mapping (R41, R51); not for lines R51 leaves without tax while S1 is not chosen              | the line has a tax                                                                         |
  | `bill_differs`           | error         | the bill's untaxed amount, tax amount or total differ by more than 0.05 from (Σ taxable + exempt), (Σ ITBIS + tip + other taxes), `total` | within 0.05 (each figure listed with both values)                                          |
  | `currency_unknown`       | warning       | R24                                                                                                                                       | the bill's currency is set by a person                                                     |
  | `reference_not_found`    | warning       | R42                                                                                                                                       | the note is linked                                                                         |
  | `setting_needed`         | error         | a legal setting this bill needs is not chosen (R50.3)                                                                                     | it is chosen                                                                               |
  | `several_qr`             | error         | R33.1                                                                                                                                     | `fiscal_number` is confirmed                                                               |
  | `qr_not_dgii`            | warning       | R33.2                                                                                                                                     | —                                                                                          |
  | `qr_text_mismatch`       | error         | R34                                                                                                                                       | each listed value is confirmed or edited                                                   |
  | `xml_missing`            | info          | R36                                                                                                                                       | the bill becomes XML-backed                                                                |
  | `possible_duplicate`     | warning       | R60                                                                                                                                       | —                                                                                          |
  | `duplicate_found`        | error         | R58                                                                                                                                       | the key no longer matches another document                                                 |
  | `dgii_check_failed`      | error         | the latest DGII check record says "not valid" or "not found" (R49)                                                                        | a newer record says "valid"                                                                |
  | `pdf_differs_from_xml`   | warning       | R61                                                                                                                                       | —                                                                                          |
  | `security_code_differs`  | warning       | R61: the QR's security code differs from the XML's (receiver R61)                                                                         | —                                                                                          |

  Info-only codes (`encrypted`, `no_text`, `pages_cut`, `text_cut`,
  `qr_drawn_not_searched`, `no_tax_breakdown`) are shown and never block.

- **R45. Showing what does not add up.** The bill's banner lists the open errors and
  warnings in words. The tab "Document reading" (texts) on the bill shows, per value:
  label, current value, value on the bill when different, source and source detail,
  confidence badge, state (`suggested`, `confirmed`, `edited`, `replaced_by_xml`),
  alternatives, and a "Confirm" button; below, the checks with their messages; below,
  the normalised text (accountants only). Amounts in messages use the bill currency with
  two decimals.

### I. Confirmation and posting

- **R46. Confirming.** A person confirms values on the reading tab, one by one or with
  "Confirm values" (users of `account.group_account_invoice`):
  1. confirming is refused while any error check is open; the message lists them;
  2. "Confirm values" opens a dialog listing the open warnings; pressing "Confirm" there
     records that the user saw them (user, time, codes) and confirms every `suggested`
     value used by the bill;
  3. editing a value on the tab, or the matching field on the bill (partner, `ref` or
     fiscal number, dates, currency), makes it `edited` with source `user`; an edited
     value counts as confirmed;
  4. when every value used by the bill is `confirmed` or `edited` and no error is open,
     the reading becomes `confirmed`; a later edit that opens an error puts it back to
     `to_review`;
  5. editing an amount value rebuilds the bill's lines from the values while no line was
     changed by a person; otherwise the tab offers "Rebuild lines from values", which
     asks before replacing the lines (`rebuild_lines_confirm`, texts).
- **R47. Posting gate.** Posting a read bill (any state other than `superseded`) is
  refused, with a message naming each cause (texts `post_*`), while:
  1. the reading is not `confirmed`;
  2. a legal setting the bill needs is not chosen (R50.3);
  3. the fiscal number is an e-NCF, the bill is not XML-backed, and P1 is `wait_xml`, or
     P1 is `manual_check` and the latest DGII check record is not "valid";
  4. the fiscal number is a B or legacy NCF, P3 is `required`, and the latest DGII check
     record is not "valid";
  5. check `ncf_expired` is open and P2 is `block`.

  An XML-backed bill follows the receiver's rules (receiver R49) instead. Community's
  own rules and 606 R17 (duplicate NCF on posting) still apply.

- **R48. Nothing posts by itself.** R13. A user's "Post" is the only way a read bill is
  posted.
- **R49. DGII check record** (our design, from Decreto 254-06 Art. 27; law). On a read
  bill, users of `account.group_account_invoice` can record a check: result (`valid`,
  `not_valid`, `not_found`), an optional note of up to 500 characters, user and time
  (set by the server). Records are kept on the bill, cannot be edited or deleted, and
  the latest one counts. For an e-NCF the dialog of R37 shows the DGII link; for a B or
  legacy NCF it shows the text `check_ncf_hint` and, when the system parameter
  `l10n_do_bill.ncf_check_url` is set by an administrator, that URL as a link (empty by
  default; Q6).

### J. Legal and tax settings

- **R50. How legal settings work** (as import R36, with one difference; our design):
  1. each takes one value from a closed list and has **no default**; the settings form
     shows each option with a one-line description and its source, in Spanish (texts:
     "Legal settings and rule values on the settings form");
  2. the company keeps the value, the user who chose it and the time; every change also
     writes a history line (company, setting, old value, new value, user, time) that
     nobody can edit or delete; accounting managers can read it. Rule values (R43) use
     the same history;
  3. **difference from the import:** readings and draft bills never wait for a setting.
     A bill that needs an unchosen setting gets check `setting_needed` naming it, and
     its posting is refused; an activity "Choose the bill reading settings" goes to the
     company's accounting managers, at most once per company and setting per day;
  4. when a setting is chosen, draft read bills whose `setting_needed` named it are
     updated where the setting decides something the module built (S1: the taxes of
     ITBIS lines the module created and no person changed), with the chatter note
     `setting_applied`; nothing else changes;
  5. changing a setting never changes a posted bill.
- **R51. S1, consumer invoices: extended.** The import's setting S1 (import R37, values
  `credit`, `cost`, `refuse`) also governs read bills whose fiscal type is `02` (series
  B consumer invoice) or `32`, with the same effects: `credit` → the mapping's taxes;
  `cost` → the `l10n_do` "carried at cost" purchase taxes for rate 18,
  `tax_18_property_cost` for goods and `tax_18_serv_cost` for services (no such tax for
  16: `tax_unmapped`); `refuse` → the reading is `refused` `consumer_refused`. This
  module adds the line `s1_scope` (texts) to S1's description on the settings form.
  While S1 is not chosen, a consumer read bill is built with **no** tax on its taxable
  lines and gets `setting_needed` (R50.3). Sources: as import R37 (Decreto 254-06 Art.
  4(a)–(b), Ley 32-23 Art. 14 and Art. 15(1)–(2); law).
- **R52. P1: e-CF printouts whose XML has not arrived.** Applies to read bills with an
  e-NCF that are not XML-backed.

  | Value          | Spanish label                                                          | Effect                                                                                                        | Source                                                                                                                                                                                                                                                                                                           |
  | -------------- | ---------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `wait_xml`     | Esperar el XML del e-CF antes de contabilizar                          | Posting refused until the bill is XML-backed; then the receiver's rule (DGII accepted, receiver R49) applies. | Ley 32-23 Art. 14 (an e-CF supports expenses and credits once sent and validated through the e-invoicing system) and Art. 8 Párrafo II (the printed representation is given, as an exception, to receivers that are not electronic, or to electronic receivers in contingency).                                  |
  | `manual_check` | Contabilizar con la representación impresa tras verificarla en la DGII | Posting allowed once the reading is confirmed and the latest DGII check record (R49) is "valid".              | Ley 32-23 Art. 8 Párrafo II (the printed representation lets its receiver prove and report the purchase and support tax credit or consumption) and Art. 20 Párrafo II (it carries graphic elements so that the buyer can verify it with DGII); Decreto 254-06 Art. 27 (the buyer must check validity with DGII). |

- **R53. P2: a fiscal number used after its printed expiry date.** Applies when check
  `ncf_expired` is raised.

  | Value   | Spanish label                                                   | Effect                                                                          | Source                                                                                                                                                                                                                                           |
  | ------- | --------------------------------------------------------------- | ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | `block` | No contabilizar comprobantes emitidos después de su vencimiento | `ncf_expired` is an error; posting refused (R47.5).                             | Norma General 06-2018 Art. 6 (sequences may be issued only within their validity period) and Art. 12 (its duties are formal duties, sanctioned under the Código Tributario).                                                                     |
  | `warn`  | Advertir y permitir contabilizar tras revisarlo                 | `ncf_expired` is a warning; the person acknowledges it at confirmation (R46.2). | Norma General 06-2018 Art. 6 and Art. 12 address the **issuer's** duty; neither says what happens to the buyer's credit or cost. Decreto 254-06 Art. 27 Párrafo I: a buyer who does not check validity bears the risk of DGII's later objection. |

  While P2 is not chosen, an open `ncf_expired` is shown as an error together with
  `setting_needed` (P2).

- **R54. P3: record of the DGII validity check for series-B and legacy NCF.** Applies to
  read bills whose fiscal number is a B or legacy NCF.

  | Value          | Spanish label                                                          | Effect                                                               | Source                                                                                                                                                                       |
  | -------------- | ---------------------------------------------------------------------- | -------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `required`     | Exigir el registro de la verificación en la DGII antes de contabilizar | Posting refused until the latest DGII check record (R49) is "valid". | Decreto 254-06 Art. 27 (buyers who use fiscal documents to support ITBIS credit, costs or expenses must check their validity through DGII's means).                          |
  | `not_recorded` | La empresa verifica por sus propios medios; no se registra aquí        | No record needed to post.                                            | Decreto 254-06 Art. 27 sets the duty to check but not how to evidence it; Art. 27 Párrafo I leaves the consequences of not checking with the buyer ("a su cuenta y riesgo"). |

  This spec builds in no default for S1, P1, P2 or P3 and does not wait for a legal
  answer: the settings page states that the choice is the business's.

### K. Duplicates: how a fiscal number already booked is caught

- **R55. The document key.** (entry company, `supplier_rnc` digits, `fiscal_number`
  normalised by 606 R15). It is complete only when both values are known. Values come
  from the reading (any source); after a person edits them, the key is recomputed.
- **R56. At intake, in this order** (our design), after section C and before a bill is
  built, under the lock of R57:
  1. **same file**: a reading of the same company with the same sha256, not `discarded`
     → `repeated`, linking that reading and its bill; nothing else happens;
  2. **received e-CF** (key complete, e-NCF): a received e-CF record (receiver R61) of
     the company and its current environment with the same supplier RNC and e-NCF and
     verdict `received`, `imported` or `unanswered` → `attached`. The file goes to that
     record's bill (unless the bill already has an attachment with the same sha256);
     when the record has no bill yet, the file is linked to the record and the receiver
     attaches it, as main attachment, when it builds the bill (R61). Records with
     verdict `not_received` are ignored (as receiver R14);
  3. **existing bills** (key complete): vendor bills, credit notes and receipts
     (`in_invoice`, `in_refund`, `in_receipt`) of the company, draft or posted (not
     cancelled), whose fiscal number (else `ref`), normalised, equals the fiscal number
     and whose commercial partner's `vat` digits equal `supplier_rnc` (as import R21 and
     606 R17). Exactly one → `attached` to it: the file is attached (unless the same
     sha256 is already there), nothing on the bill changes, and when its amounts differ
     from the values read (untaxed, tax, total beyond 0.05) a chatter note
     `attached_differs` lists them;
  4. several bills match → `refused` `duplicate_several`, listing them;
  5. otherwise a new draft (section G).

  For an `attached` reading the upload result (R12.1) includes the existing bill.

- **R57. Lock.** Steps 2–5 of R56, the bill's creation and the late checks of R58 run
  under a PostgreSQL transaction-level advisory lock on the document key. For an e-NCF
  it is the **same** lock the receiver takes for (company, environment, supplier RNC,
  e-NCF) (import R20), so that a PDF and its XML arriving at the same time cannot both
  make a bill. For other fiscal numbers the lock is on (company, supplier RNC, fiscal
  number) in this module's own lock namespace.
- **R58. Late detection.** When a person edits `supplier_rnc`, `fiscal_number` or the
  bill's partner, and when values are confirmed, R56.2–R56.3 run again excluding the
  reading's own bill. A match opens error `duplicate_found` listing the documents, and
  the reading offers "Attach to the existing bill and discard this draft", which (users
  of `account.group_account_invoice`) moves the file to that bill, deletes the draft
  (Community rules) and sets the reading to `discarded` with a link to that bill.
- **R59. Database guarantee.** A partial unique index on readings (company, supplier
  RNC, fiscal number) where state is `to_review` or `confirmed`, so that two read drafts
  of one document cannot exist even if a code path misses the lock.
- **R60. Fiscal number without RNC.** When only `fiscal_number` is known, bills of the
  company with that fiscal number (else `ref`) and any partner are listed in warning
  `possible_duplicate`; nothing is attached automatically (a B number repeats across
  suppliers).

### L. When the XML arrives: one bill, and the XML wins

- **R61. XML before the PDF.** R56.2 applies. A read file linked to a received record
  that has no bill yet is attached to the bill when the receiver builds it (receiver
  R33, or receiver R52's "Create bill"), and becomes its main attachment. In addition,
  when the reading had values, they are compared with the record's `MontoTotal`,
  `FechaEmision`, `RNCComprador` and, with T3, the security code: differences are listed
  in a chatter note on the XML-backed bill and in warnings `pdf_differs_from_xml` and
  `security_code_differs` on the reading. The XML-backed bill's data do not change.
- **R62. XML after the PDF, read bill still a draft.** When the receiver is about to
  build a bill for a received e-CF record (receiver R33, through the reception service
  or the import, import R28), it first looks, under the lock of R57, for a read bill of
  the company with the same document key that is not cancelled:
  1. found and in draft → the receiver builds **into that bill** instead of a new one,
     the way import R28.3 builds into an existing draft: header, lines, taxes and 606
     data come from the XML (receiver R34–R47, R65, R66) and replace the read values;
     the XML is attached; the read file stays attached and becomes the main attachment
     (as a paired PDF, import R31.1); the record's bill is this bill;
  2. the reading becomes `superseded`; each value gets state `replaced_by_xml` and the
     XML's value is recorded beside it with source `xml`;
  3. the chatter gets the note `rebuilt_from_xml`, listing each value a person had
     confirmed or edited that differs from the XML (field, confirmed value, XML value),
     and each bill line that a person had changed (label, account, amount);
  4. the import does **not** treat a read bill as hand-typed: import R21's refusal
     `duplicate_manual_bill` is not raised for it; the import goes on to R22 and builds
     into it as in 1.
- **R63. XML after the PDF, read bill already posted** (our design, Q4):
  1. the received record is linked to the posted bill as import R21's "Link to the
     existing bill" does (record bill state `created`, XML attached, the receiver's
     totals check, receiver R45, and the DGII checks); nothing on the bill changes; the
     reading becomes `superseded`;
  2. differences found by the totals check give the receiver's review reason
     `totals_mismatch` and its activity (receiver R50);
  3. the bill offers "Rebuild from the XML" to users of `account.group_account_invoice`:
     it resets the bill to draft with Community's `button_draft` (so Community's lock
     dates and hash rules apply), then rebuilds it as R62.1–R62.3. The bill is then a
     draft governed by receiver R49.
- **R64. One bill.** Under these rules a document key never has two bills made by these
  modules, the receiver or the import: the PDF first then the XML (R62–R63), the XML
  first then the PDF (R56.2), or both in one entry (the import pairs them, import R11,
  and the PDF is never read).
- **R65. QR in the XML case.** A reading whose QR gave a security code keeps it; R61
  compares it with the record's security code (receiver R61).
- **R66. No other change to the receiver.** The receiver's duplicate rules among
  received records (receiver R14), its ARECF and its approval flow are unchanged.

### M. Nothing leaves the server, and untrusted input

- **R67. No outbound connection.** These modules make no network request of any kind: no
  HTTP, DNS or socket from the server, no call to DGII (survey R14), to the supplier, or
  to any reading service. The QR's URL is never fetched. The only things that can leave
  are an e-mail the user writes and sends with Community's composer (R38) and the user's
  own browser opening DGII's page (R37), both explicit user actions.
- **R68. Untrusted text.** Extracted text, QR texts, file names and values are stored as
  plain text and rendered escaped. File names are shown with control characters removed
  and cut to 255 characters. Values never become HTML, domain, code or URL except the
  URL R37 rebuilds from validated values.
- **R69. Regular expressions.** Built-in rules are fixed patterns written to run in
  linear time on one line at a time. Layout expressions (R28) run on text cut to
  `max_text_chars`, inside the reading's savepoint, and an expression that raises is
  reported as `layout_rule_failed` on the reading without stopping the other rules.

### N. Access, companies and retention

- **R70. Rights and companies.** Readings, values, checks and DGII check records are
  readable by users of `account.group_account_invoice` of the reading's company (record
  rule per company). Layouts follow R4. Readings are created in the entry company only
  and never moved to another company. Reading files and entering values run with the
  user's rights, after Community's check that the user may create a bill in the journal;
  the scheduled action runs as the user who made the entry, with that user's companies.
- **R71. Retention.** Readings cannot be deleted. Deleting a read bill (Community rules)
  sets its reading to `discarded`. The stored file and the normalised text of `refused`,
  `repeated`, `discarded` and `failed` readings are removed by the scheduled action 90
  days after the reading (our design, as import R51); the reading keeps name, size,
  sha256, values, checks and history. Files attached to bills are Community's
  attachments and are never removed by these modules.
- **R72. Tests and fixtures.**
  1. No test opens a network connection: the test base class replaces
     `socket.socket.connect` and `socket.create_connection` with a function that fails
     the test (our design); DGII is the receiver's fake DGII (receiver R62) for XML
     tests.
  2. Fixtures are made by a committed script (`tests/fixtures/make_fixtures.py`) with
     `reportlab` (text PDFs, Helvetica, A4, one line per text line of Appendix B, at the
     given order), `qrcode` (raster QR images placed in PDFs), reportlab's own QR widget
     (`reportlab.graphics.barcode.qr`, a QR drawn as vector paths), and Pillow (the
     photo fixture). They are generated at test time into a temporary directory; e-CF
     XML fixtures come from the receiver's fixture script (receiver R63).

## User-visible texts

Source strings are English (our wording); the Spanish column is the required `es`
translation. `%(…)s` are placeholders.

### States, sources and confidence

| Key                                    | English                               | Spanish                                           |
| -------------------------------------- | ------------------------------------- | ------------------------------------------------- |
| state `queued`                         | Queued                                | En cola                                           |
| state `to_review`                      | To review                             | Por revisar                                       |
| state `confirmed`                      | Confirmed                             | Confirmada                                        |
| state `attached`                       | Attached to an existing document      | Adjuntada a un documento existente                |
| state `repeated`                       | Same file already read                | Archivo ya leído                                  |
| state `superseded`                     | Replaced by the e-CF XML              | Sustituida por el XML del e-CF                    |
| state `nothing_read`                   | Nothing could be read                 | No se pudo leer nada                              |
| state `refused`                        | Refused                               | Rechazada                                         |
| state `failed`                         | Failed                                | Falló                                             |
| state `discarded`                      | Discarded                             | Descartada                                        |
| value state `suggested`                | Suggested                             | Sugerido                                          |
| value state `confirmed`                | Confirmed                             | Confirmado                                        |
| value state `edited`                   | Edited                                | Editado                                           |
| value state `replaced_by_xml`          | Replaced by the XML                   | Sustituido por el XML                             |
| source `xml`                           | e-CF XML                              | XML del e-CF                                      |
| source `user`                          | Entered by a person                   | Ingresado por una persona                         |
| source `qr`                            | QR code                               | Código QR                                         |
| source `layout`                        | Supplier layout                       | Plantilla del proveedor                           |
| source `text`                          | PDF text                              | Texto del PDF                                     |
| source `registry`                      | DGII taxpayer list                    | Registro de contribuyentes de la DGII             |
| source `partner`                       | Existing contact                      | Contacto existente                                |
| source `computed`                      | Calculated                            | Calculado                                         |
| source `default`                       | Company default                       | Valor predeterminado de la empresa                |
| confidence `high` / `medium` / `low`   | High / Medium / Low                   | Alta / Media / Baja                               |
| channel `upload` / `email` / `chatter` | Upload / E-mail / Message on the bill | Carga de archivo / Correo / Mensaje en la factura |

### Source details

| Key        | English                                  | Spanish                                            |
| ---------- | ---------------------------------------- | -------------------------------------------------- |
| `text`     | Page %(page)s, line %(line)s: «%(text)s» | Página %(page)s, línea %(line)s: «%(text)s»        |
| `layout`   | Layout «%(layout)s», rule for %(field)s  | Plantilla «%(layout)s», regla de %(field)s         |
| `qr_page`  | QR code on page %(page)s                 | Código QR en la página %(page)s                    |
| `qr_photo` | QR code in the photo                     | Código QR en la foto                               |
| `computed` | Calculated: %(formula)s                  | Calculado: %(formula)s                             |
| `registry` | DGII taxpayer list of %(date)s           | Registro de contribuyentes de la DGII del %(date)s |
| `partner`  | Contact %(partner)s with RNC %(rnc)s     | Contacto %(partner)s con RNC %(rnc)s               |
| `user`     | %(user)s, %(time)s                       | %(user)s, %(time)s                                 |
| `default`  | Company setting                          | Configuración de la empresa                        |
| `xml`      | Received e-CF %(encf)s                   | e-CF recibido %(encf)s                             |

### Values

| Key                      | English                 | Spanish                     |
| ------------------------ | ----------------------- | --------------------------- |
| `supplier_rnc`           | Supplier RNC            | RNC del proveedor           |
| `supplier_name`          | Supplier name           | Nombre del proveedor        |
| `buyer_rnc`              | Buyer RNC               | RNC del comprador           |
| `fiscal_number`          | NCF or e-NCF            | NCF o e-NCF                 |
| `modified_fiscal_number` | Modified NCF            | NCF modificado              |
| `invoice_date`           | Issue date              | Fecha de emisión            |
| `ncf_expiry`             | Sequence expiry date    | Vencimiento de la secuencia |
| `due_date`               | Payment due date        | Fecha límite de pago        |
| `currency`               | Currency                | Moneda                      |
| `taxable_<r>`            | Taxable at %(rate)s %%  | Gravado al %(rate)s %%      |
| `itbis_<r>`              | ITBIS at %(rate)s %%    | ITBIS al %(rate)s %%        |
| `exempt`                 | Exempt                  | Exento                      |
| `tip`                    | Legal tip               | Propina legal               |
| `other_taxes`            | Other taxes and charges | Otros impuestos y cargos    |
| `total`                  | Total                   | Total                       |
| `purchase_kind`          | Goods or services       | Bienes o servicios          |
| `security_code`          | Security code           | Código de seguridad         |
| `signature_time`         | Digital signature time  | Fecha de firma digital      |

### Checks and reasons

| Code                     | English                                                                                                    | Spanish                                                                                                       |
| ------------------------ | ---------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| `rnc_missing`            | The supplier's RNC was not found; choose the supplier.                                                     | No se encontró el RNC del proveedor; elija el proveedor.                                                      |
| `rnc_check_digit`        | The RNC or cédula %(rnc)s has a wrong check digit.                                                         | El RNC o cédula %(rnc)s tiene el dígito verificador incorrecto.                                               |
| `supplier_not_found`     | No contact has the RNC %(rnc)s.                                                                            | Ningún contacto tiene el RNC %(rnc)s.                                                                         |
| `supplier_ambiguous`     | Several contacts have the RNC %(rnc)s: %(partners)s                                                        | Varios contactos tienen el RNC %(rnc)s: %(partners)s                                                          |
| `supplier_differs`       | The bill's supplier has RNC %(partner_rnc)s, but the document says %(rnc)s.                                | El proveedor de la factura tiene el RNC %(partner_rnc)s, pero el documento dice %(rnc)s.                      |
| `own_document`           | The issuer is this company; its own documents are not read as vendor bills.                                | El emisor es esta misma empresa; sus propios comprobantes no se leen como facturas de proveedor.              |
| `fiscal_number_missing`  | No NCF or e-NCF was found; this bill will not be reported in the 606 without one.                          | No se encontró NCF ni e-NCF; sin él esta factura no se reportará en el 606.                                   |
| `fiscal_number_invalid`  | %(number)s is not a valid NCF or e-NCF for purchases.                                                      | %(number)s no es un NCF ni un e-NCF válido para compras.                                                      |
| `type_from_buyer`        | Fiscal type %(type)s is issued by the buyer itself, not by a supplier.                                     | El tipo de comprobante %(type)s lo emite el propio comprador, no un proveedor.                                |
| `several_fiscal_numbers` | The document shows several fiscal numbers: %(numbers)s. Check the one chosen.                              | El documento muestra varios comprobantes: %(numbers)s. Verifique el elegido.                                  |
| `buyer_other`            | The document is addressed to RNC %(rnc)s, not to this company.                                             | El documento está dirigido al RNC %(rnc)s, no a esta empresa.                                                 |
| `buyer_missing`          | A credit-fiscal document should show the buyer's RNC; none was found.                                      | Un comprobante de crédito fiscal debe mostrar el RNC del comprador; no se encontró.                           |
| `date_missing`           | The issue date was not found.                                                                              | No se encontró la fecha de emisión.                                                                           |
| `date_future`            | The issue date %(date)s is later than today.                                                               | La fecha de emisión %(date)s es posterior a hoy.                                                              |
| `ncf_expired`            | The NCF was issued on %(date)s, after its sequence expired on %(expiry)s.                                  | El NCF se emitió el %(date)s, después del vencimiento de su secuencia el %(expiry)s.                          |
| `itbis_mismatch`         | ITBIS at %(rate)s %%: the document says %(itbis)s; %(rate)s %% of %(base)s is %(expected)s.                | ITBIS al %(rate)s %%: el documento dice %(itbis)s; el %(rate)s %% de %(base)s es %(expected)s.                |
| `itbis_rate_unknown`     | The ITBIS %(itbis)s does not match any rate on %(base)s; enter the amounts per rate.                       | El ITBIS %(itbis)s no corresponde a ninguna tasa sobre %(base)s; ingrese los montos por tasa.                 |
| `total_mismatch`         | The amounts add up to %(sum)s, but the document's total is %(total)s.                                      | Los montos suman %(sum)s, pero el total del documento es %(total)s.                                           |
| `tax_breakdown_missing`  | Only the total was found; enter the taxable, exempt and ITBIS amounts.                                     | Solo se encontró el total; ingrese los montos gravado, exento e ITBIS.                                        |
| `no_tax_breakdown`       | Only the total was found.                                                                                  | Solo se encontró el total.                                                                                    |
| `tip_present`            | The document has a legal tip of %(amount)s; add it with the legal tip tax.                                 | El documento tiene una propina legal de %(amount)s; agréguela con el impuesto de propina legal.               |
| `other_taxes_present`    | The document has other taxes or charges of %(amount)s; add them with their taxes.                          | El documento tiene otros impuestos o cargos por %(amount)s; agréguelos con sus impuestos.                     |
| `tax_unmapped`           | No purchase tax is set for this kind of amount; choose the tax on the line.                                | No hay un impuesto de compra configurado para este tipo de monto; elija el impuesto en la línea.              |
| `bill_differs`           | The bill does not match the document: %(figures)s                                                          | La factura no coincide con el documento: %(figures)s                                                          |
| `currency_unknown`       | The currency %(currency)s is not active; the bill was left in pesos.                                       | La moneda %(currency)s no está activa; la factura quedó en pesos.                                             |
| `reference_not_found`    | The document modified by this note (%(number)s) was not found.                                             | No se encontró el comprobante que modifica esta nota (%(number)s).                                            |
| `setting_needed`         | Choose the setting "%(setting)s" before posting.                                                           | Elija la configuración «%(setting)s» antes de contabilizar.                                                   |
| `several_qr`             | The file has QR codes for different e-NCF: %(numbers)s.                                                    | El archivo tiene códigos QR de distintos e-NCF: %(numbers)s.                                                  |
| `qr_not_dgii`            | A QR code was found, but it is not a DGII verification code; it was ignored.                               | Se encontró un código QR, pero no es un código de verificación de la DGII; se ignoró.                         |
| `qr_text_mismatch`       | The QR code and the printed text disagree: %(fields)s                                                      | El código QR y el texto impreso no coinciden: %(fields)s                                                      |
| `qr_test_environment`    | The QR code belongs to a DGII test environment (%(env)s); this is not a fiscal document.                   | El código QR pertenece a un ambiente de pruebas de la DGII (%(env)s); no es un comprobante fiscal.            |
| `qr_drawn_not_searched`  | QR codes drawn as vector graphics were not searched (renderer not installed).                              | No se buscaron códigos QR dibujados como gráficos vectoriales (no está instalado el renderizador).            |
| `xml_missing`            | The XML of this e-CF has not been received.                                                                | No se ha recibido el XML de este e-CF.                                                                        |
| `possible_duplicate`     | Other bills have the fiscal number %(number)s: %(bills)s                                                   | Otras facturas tienen el comprobante %(number)s: %(bills)s                                                    |
| `duplicate_found`        | This document is already booked: %(documents)s                                                             | Este documento ya está registrado: %(documents)s                                                              |
| `duplicate_several`      | Several bills already have %(number)s of this supplier: %(bills)s                                          | Varias facturas ya tienen el comprobante %(number)s de este proveedor: %(bills)s                              |
| `consumer_refused`       | The company chose not to book consumer invoices (B02 or type 32).                                          | La empresa eligió no registrar facturas de consumo (B02 o tipo 32).                                           |
| `dgii_check_failed`      | The last DGII check recorded "%(result)s".                                                                 | La última verificación en la DGII registró «%(result)s».                                                      |
| `pdf_differs_from_xml`   | The PDF and the received XML differ: %(fields)s. The XML's data are used.                                  | El PDF y el XML recibido difieren: %(fields)s. Se usan los datos del XML.                                     |
| `security_code_differs`  | The security code of the PDF (%(pdf)s) differs from the XML's (%(xml)s).                                   | El código de seguridad del PDF (%(pdf)s) difiere del del XML (%(xml)s).                                       |
| `encrypted`              | The PDF is password-protected and could not be read.                                                       | El PDF está protegido con contraseña y no se pudo leer.                                                       |
| `no_text`                | The file has no readable text (a scan or photo needs character recognition).                               | El archivo no tiene texto legible (un escaneo o una foto necesitan reconocimiento de caracteres).             |
| `pages_cut`              | Only the first %(pages)s pages were read.                                                                  | Solo se leyeron las primeras %(pages)s páginas.                                                               |
| `text_cut`               | The text was cut at %(chars)s characters.                                                                  | El texto se cortó a los %(chars)s caracteres.                                                                 |
| `too_large`              | The file is larger than %(limit)s and was not read.                                                        | El archivo supera %(limit)s y no se leyó.                                                                     |
| `too_complex`            | Reading the file took too long or used too much memory.                                                    | La lectura del archivo tardó demasiado o usó demasiada memoria.                                               |
| `unreadable_file`        | The file could not be read.                                                                                | No se pudo leer el archivo.                                                                                   |
| `layout_rule_failed`     | The rule for %(field)s of layout «%(layout)s» failed: %(error)s                                            | Falló la regla de %(field)s de la plantilla «%(layout)s»: %(error)s                                           |
| `layout_invalid`         | The rule for %(field)s must be a valid regular expression with exactly one group (at most 500 characters). | La regla de %(field)s debe ser una expresión regular válida con exactamente un grupo (máximo 500 caracteres). |
| `qr_needs_pdf`           | Turn on reading vendor bills from PDF files first.                                                         | Active primero la lectura de facturas de proveedores desde PDF.                                               |

### Posting refusals

| Key                  | English                                                                                  | Spanish                                                                                                |
| -------------------- | ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `post_not_confirmed` | Confirm the values read from the document before posting.                                | Confirme los valores leídos del documento antes de contabilizar.                                       |
| `post_setting`       | Choose the setting "%(setting)s" before posting.                                         | Elija la configuración «%(setting)s» antes de contabilizar.                                            |
| `post_wait_xml`      | The company waits for the e-CF XML before posting; it has not been received.             | La empresa espera el XML del e-CF antes de contabilizar; aún no se ha recibido.                        |
| `post_needs_check`   | Record a valid check of this document on DGII's page before posting.                     | Registre una verificación válida de este comprobante en la página de la DGII antes de contabilizar.    |
| `post_expired`       | The NCF was issued after its sequence expired; the company does not post such documents. | El NCF se emitió después del vencimiento de su secuencia; la empresa no contabiliza esos comprobantes. |

### Legal settings and rule values on the settings form

Each option of R52–R54 and each rule value of R43 is shown with these two lines (our
wording of the cited texts; the law is cited, not quoted).

| Item              | Description (Spanish)                                                                                            | Source line (Spanish)                                                                                                                                                                                                                                                                                      |
| ----------------- | ---------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| P1 `wait_xml`     | La factura no se contabiliza hasta recibir el XML del e-CF y que la DGII lo acepte.                              | Ley 32-23, art. 14: el e-CF sustenta gastos y créditos una vez remitido y validado por el sistema de facturación electrónica. Art. 8, párrafo II: la representación impresa se entrega, de forma excepcional, a receptores no electrónicos o en contingencia.                                              |
| P1 `manual_check` | La factura se contabiliza con la representación impresa después de registrar una verificación válida en la DGII. | Ley 32-23, art. 8, párrafo II: la representación impresa permite al receptor probar y reportar la compra y sustentar crédito fiscal o consumo; art. 20, párrafo II: contiene elementos gráficos para verificarla ante la DGII. Decreto 254-06, art. 27: el comprador debe consultar la validez en la DGII. |
| P2 `block`        | Un comprobante emitido después del vencimiento de su secuencia no se contabiliza.                                | Norma General 06-2018, art. 6: las secuencias solo pueden emitirse dentro de su vigencia; art. 12: estas obligaciones son deberes formales sancionables.                                                                                                                                                   |
| P2 `warn`         | Se advierte y la persona que confirma decide; puede contabilizarse.                                              | Norma General 06-2018, arts. 6 y 12: regulan el deber del emisor y no dicen qué ocurre con el crédito o el costo del comprador. Decreto 254-06, art. 27, párrafo I: el comprador que no verifica asume el riesgo de la objeción de la DGII.                                                                |
| P3 `required`     | Antes de contabilizar se registra una verificación válida en la DGII.                                            | Decreto 254-06, art. 27: quien usa comprobantes para sustentar crédito de ITBIS, costos o gastos debe consultar su validez por los medios de la DGII.                                                                                                                                                      |
| P3 `not_recorded` | La empresa verifica por sus propios medios; no se registra en el sistema.                                        | Decreto 254-06, art. 27: establece el deber de verificar, no la forma de dejar constancia; párrafo I: si no verifica, lo hace a su cuenta y riesgo.                                                                                                                                                        |
| R43.1 rate 18     | Tasa general del ITBIS: 18 %, indicador de facturación 1.                                                        | Ley 11-92 (Código Tributario), art. 345, modificado por la Ley 253-12, art. 23; página del ITBIS de la DGII.                                                                                                                                                                                               |
| R43.1 rate 16     | Tasa reducida del ITBIS: 16 %, indicador de facturación 2.                                                       | Ley 11-92, art. 345, modificado por la Ley 253-12, art. 23; respuesta CA1836 de la DGII.                                                                                                                                                                                                                   |
| R43.2             | Tipos 02, 04, 12, 32 y 34: sus secuencias no vencen.                                                             | Norma General 06-2018, art. 6 (vigencia de hasta dos años calendario) y art. 7(c) (la fecha de vencimiento solo figura en comprobantes con valor fiscal); respuesta CA222 de la DGII. Aplicarlo a los tipos 32 y 34 es nuestra lectura.                                                                    |
| R43.3             | El ITBIS se consigna por separado en todo comprobante fiscal.                                                    | Decreto 254-06, art. 8, numeral 3.                                                                                                                                                                                                                                                                         |

### Settings, actions and other texts

| Key                        | English                                                                                                                                                      | Spanish                                                                                                                                                                     |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| switch 1 (R2)              | Read vendor bills from PDF files                                                                                                                             | Leer facturas de proveedores desde archivos PDF                                                                                                                             |
| switch 2 (R2)              | Read the QR code of printed e-CF                                                                                                                             | Leer el código QR de los e-CF impresos                                                                                                                                      |
| settings group             | Vendor bill reading                                                                                                                                          | Lectura de facturas de proveedores                                                                                                                                          |
| default kind (R3.1)        | Default kind of purchase for read bills                                                                                                                      | Tipo de compra predeterminado para facturas leídas                                                                                                                          |
| kinds                      | Goods / Services                                                                                                                                             | Bienes / Servicios                                                                                                                                                          |
| rule values (R43)          | Published rules used in the checks                                                                                                                           | Reglas publicadas que se usan en las verificaciones                                                                                                                         |
| R43.1                      | ITBIS rates                                                                                                                                                  | Tasas de ITBIS                                                                                                                                                              |
| R43.2                      | Fiscal types whose sequences do not expire                                                                                                                   | Tipos de comprobante cuyas secuencias no vencen                                                                                                                             |
| R43.3                      | ITBIS is shown separately on every fiscal document                                                                                                           | El ITBIS se muestra por separado en todo comprobante fiscal                                                                                                                 |
| P1 name                    | e-CF printouts whose XML has not arrived                                                                                                                     | Representaciones impresas de e-CF sin XML recibido                                                                                                                          |
| P2 name                    | NCF issued after its sequence expired                                                                                                                        | NCF emitido después del vencimiento de su secuencia                                                                                                                         |
| P3 name                    | Record of the DGII validity check (series B and older NCF)                                                                                                   | Registro de la verificación de validez en la DGII (NCF serie B y anteriores)                                                                                                |
| `s1_scope` (R51)           | Also applies to consumer invoices read from PDF files or photos (B02 and type 32).                                                                           | También se aplica a las facturas de consumo leídas desde PDF o fotos (B02 y tipo 32).                                                                                       |
| business choice note (R54) | These choices are the company's. Each option shows the rule it relies on; the system does not choose for you.                                                | Estas decisiones son de la empresa. Cada opción muestra la norma en que se basa; el sistema no elige por usted.                                                             |
| not chosen                 | Not chosen yet                                                                                                                                               | Aún no elegido                                                                                                                                                              |
| chosen by                  | Chosen by %(user)s on %(date)s                                                                                                                               | Elegido por %(user)s el %(date)s                                                                                                                                            |
| menu readings (R45)        | Read documents                                                                                                                                               | Documentos leídos                                                                                                                                                           |
| menu layouts (R28)         | Supplier layouts                                                                                                                                             | Plantillas de proveedores                                                                                                                                                   |
| bill tab (R45)             | Document reading                                                                                                                                             | Lectura del documento                                                                                                                                                       |
| action                     | Confirm                                                                                                                                                      | Confirmar                                                                                                                                                                   |
| action                     | Confirm values                                                                                                                                               | Confirmar valores                                                                                                                                                           |
| action                     | Read again                                                                                                                                                   | Leer de nuevo                                                                                                                                                               |
| action                     | Rebuild lines from values                                                                                                                                    | Rehacer líneas desde los valores                                                                                                                                            |
| `rebuild_lines_confirm`    | The bill's lines will be replaced by lines built from the values. Continue?                                                                                  | Las líneas de la factura se reemplazarán por líneas creadas desde los valores. ¿Continuar?                                                                                  |
| action                     | Create supplier from document                                                                                                                                | Crear proveedor desde el documento                                                                                                                                          |
| action (R30)               | Create supplier from the registry                                                                                                                            | Crear proveedor desde el registro                                                                                                                                           |
| action (R37)               | Check on DGII's page                                                                                                                                         | Verificar en la página de la DGII                                                                                                                                           |
| `dgii_link_missing_code`   | The link cannot be built without the security code.                                                                                                          | No se puede crear el enlace sin el código de seguridad.                                                                                                                     |
| `check_ncf_hint`           | Look up this NCF on DGII's website, then record what you saw.                                                                                                | Consulte este NCF en el sitio web de la DGII y luego registre lo que vio.                                                                                                   |
| DGII check results         | Valid / Not valid / Not found                                                                                                                                | Válido / No válido / No encontrado                                                                                                                                          |
| action                     | Record the check                                                                                                                                             | Registrar la verificación                                                                                                                                                   |
| action (R38)               | Ask the supplier for the XML                                                                                                                                 | Pedir el XML al proveedor                                                                                                                                                   |
| `request_xml` subject      | XML of e-CF %(encf)s                                                                                                                                         | XML del e-CF %(encf)s                                                                                                                                                       |
| `request_xml` body         | Hello, we received the printed representation of e-CF %(encf)s dated %(date)s for %(total)s. Please send us its XML file.                                    | Saludos. Recibimos la representación impresa del e-CF %(encf)s del %(date)s por %(total)s. Por favor, envíenos su archivo XML.                                              |
| action (R58)               | Attach to the existing bill and discard this draft                                                                                                           | Adjuntar a la factura existente y descartar este borrador                                                                                                                   |
| action (R63)               | Rebuild from the XML                                                                                                                                         | Reconstruir desde el XML                                                                                                                                                    |
| `read_upload`              | Read from %(file)s, uploaded by %(user)s. The values are suggestions until a person confirms them.                                                           | Leída desde %(file)s, cargado por %(user)s. Los valores son sugerencias hasta que una persona los confirme.                                                                 |
| `read_email`               | Read from %(file)s, received by e-mail from %(sender)s ("%(subject)s"). The values are suggestions until a person confirms them.                             | Leída desde %(file)s, recibido por correo de %(sender)s («%(subject)s»). Los valores son sugerencias hasta que una persona los confirme.                                    |
| `read_chatter`             | Read from %(file)s, posted by %(user)s. The values are suggestions until a person confirms them.                                                             | Leída desde %(file)s, publicado por %(user)s. Los valores son sugerencias hasta que una persona los confirme.                                                               |
| `attached_differs`         | %(file)s was attached to this bill; its amounts differ: %(figures)s                                                                                          | Se adjuntó %(file)s a esta factura; sus montos difieren: %(figures)s                                                                                                        |
| `rebuilt_from_xml`         | The bill was rebuilt from the XML of e-CF %(encf)s. Values a person had confirmed that differ from the XML: %(values)s. Lines changed by a person: %(lines)s | La factura se reconstruyó desde el XML del e-CF %(encf)s. Valores confirmados por una persona que difieren del XML: %(values)s. Líneas cambiadas por una persona: %(lines)s |
| `setting_applied`          | The setting "%(setting)s" was applied to this draft.                                                                                                         | Se aplicó la configuración «%(setting)s» a este borrador.                                                                                                                   |
| `autopost_skipped`         | Automatic posting was skipped: a bill read from a document is posted only by a person.                                                                       | Se omitió la contabilización automática: una factura leída de un documento solo la contabiliza una persona.                                                                 |
| activity (R50.3)           | Choose the bill reading settings                                                                                                                             | Elegir la configuración de lectura de facturas                                                                                                                              |
| `readings_done`            | Reading of %(count)s files finished: %(review)s to review, %(attached)s attached, %(refused)s refused.                                                       | Terminó la lectura de %(count)s archivos: %(review)s por revisar, %(attached)s adjuntados, %(refused)s rechazados.                                                          |
| banner title               | Read from a document: check the values before posting                                                                                                        | Leída de un documento: verifique los valores antes de contabilizar                                                                                                          |
| `line_taxable`             | Taxable at %(rate)s %% – %(number)s                                                                                                                          | Gravado al %(rate)s %% – %(number)s                                                                                                                                         |
| `line_exempt`              | Exempt – %(number)s                                                                                                                                          | Exento – %(number)s                                                                                                                                                         |
| `line_total`               | Document total – %(number)s                                                                                                                                  | Total del documento – %(number)s                                                                                                                                            |
| warnings dialog (R46.2)    | Before confirming, review these warnings:                                                                                                                    | Antes de confirmar, revise estas advertencias:                                                                                                                              |

## Data

All names are ours. New fields on existing models are prefixed `l10n_do_bill_`.

**New models** (`l10n_do_bill_pdf_text` unless stated)

- _Reading_ (`l10n_do_bill.reading`, with `mail.thread`): company, journal, channel,
  entry reference, user, sender, subject, file name, size, sha256 (indexed), kind
  (`pdf`, `image`), stored file (`ir.attachment`), state, reason code, normalised text
  (accountants only), pages read, bill, existing documents (many2many to bills, R56),
  received e-CF record (R56.2), the earlier reading (R56.1), QR texts not recognised
  (T3), environment of the QR (T3), warnings acknowledged (user, time, codes). Not
  deletable. Partial unique index of R59. (R8, R10, R56, R71)
- _Reading value_ (`l10n_do_bill.reading.value`): reading, key, current value (text,
  typed by key: digits, fiscal number, date, decimal, code), source, source detail,
  confidence, state, confirmed or edited by and at, alternatives (JSON list of value,
  source, detail). (R17–R19, R46)
- _Reading check_ (`l10n_do_bill.reading.check`): reading, code, severity, message,
  open, closed by and at. (R44)
- _DGII check record_ (`l10n_do_bill.dgii_check`): bill, result, note, URL shown (T3),
  user, time. Not editable, not deletable. (R49)
- _Supplier layout_ (`l10n_do_bill.layout`) and _layout rule_
  (`l10n_do_bill.layout.rule`): company, name, active, supplier, detection text, default
  purchase kind; rule: value key, expression, date format, decimal separator. (R28–R29)
- _ITBIS rate row_ (`l10n_do_bill.itbis_rate`): company, rate, billing indicator, source
  text. Presets per company at installation. (R43.1)
- _Setting history_ (`l10n_do_bill.setting_log`): company, setting (`p1_printout`,
  `p2_expired`, `p3_check_record`, `itbis_rates`, `non_expiring_types`), old value, new
  value, user, time. Read-only, not deletable. S1's history stays the import's. (R43,
  R50)

**Extended models**

- `res.company`: the two switches, default purchase kind, non-expiring fiscal types
  (text list, preset `02,04,12,32,34`), and for P1–P3 the value, chosen-by user and
  chosen-at time. (R2, R3, R43, R52–R54)
- `account.move`: link to the reading (many2one, indexed), "lines changed by a person"
  flag, DGII check records (one2many). The banner, the tab and the posting gate are
  computed from the reading. (R39–R49)
- `l10n_do_ecf.received` (receiver): the read files linked before its bill exists
  (many2many to `ir.attachment`, R56.2). (R56, R61–R63)
- `account.journal` and `account.move`: the intake overrides of R7.

**Shipped data:** scheduled action (queued readings, the 90-day purge, the daily
activity of R50.3), system parameters of R3.4, ITBIS rate presets, the empty
`l10n_do_bill.ncf_check_url` parameter.

## Acceptance tests

Common data (all fictional; RNCs pass the check digit unless stated):

- Company **"Compradora Ficticia SRL"**, RNC `199009012`, currency DOP, chart `l10n_do`,
  e-CF issuing on, environment production, import switch on, receiver tax mapping:
  (indicator 1, any) "18% ITBIS" (`tax_18_purch`), (2, any) "16% ITBIS"
  (`tax_16_purch`), (4, any) "ITBIS Exempt" (`tax_0_purch`). Purchase journal
  **"Facturas de proveedores"** with alias `facturas@compradora.example`. Switch 1 on;
  switch 2 on in tests that need `l10n_do_bill_qr`.
- Users **"Marta Gerente"** (accounting manager) and **"Luis Cuentas"** (invoicing
  user). Uploads are made by Luis on "Facturas de proveedores" unless stated.
- Supplier **"Suministros Ficticios SRL"**, `vat` `199009029`, e-mail
  `ventas@suministros.example`. Supplier **"Servicios Raros SRL"**, `vat` `199009053`.
  Second company **"Otra Ficticia SRL"**, RNC `199009037`; Luis has no access to it. An
  RNC with no contact: `199009045`. An RNC with a wrong check digit: `199009020`.
- Settings S1, P1, P2, P3 not chosen unless a test says so. Today is **2027-01-20** in
  America/Santo_Domingo (time frozen in tests).
- PDF and image fixtures are those of Appendix B. The test base class blocks every
  socket (R72.1).

1. **(R6–R10, R16–R23, R27, R39–R41, R45) Upload a series-B credit-fiscal invoice.**
   Upload **B01** → the action opens one draft `in_invoice` in "Facturas de
   proveedores": partner "Suministros Ficticios SRL", `ref` and fiscal number
   `B0100000123`, `invoice_date` 2027-01-15, lines "Gravado al 18 % – B0100000123"
   2,500.00 with "18% ITBIS" and "Exento – B0100000123" 1,000.00 with "ITBIS Exempt";
   untaxed 3,500.00, tax 450.00, total 3,950.00; main attachment `b01.pdf`; chatter note
   `read_upload` naming Luis. The reading is `to_review` with these values (all
   `suggested`): `supplier_rnc` 199009029 (`text`, high, detail "Página 1, línea 2:
   «RNC: 1-99-00902-9»"), `buyer_rnc` 199009012 (text, high), `fiscal_number`
   B0100000123 (text, high), `ncf_expiry` 2027-12-31, `invoice_date` 2027-01-15,
   `taxable_18` 2,500.00, `itbis_18` 450.00, `exempt` 1,000.00, `total` 3,950.00,
   `currency` DOP (default, low), `purchase_kind` services (default, low). No error or
   warning check is open. No Community empty draft exists for the file.
2. **(R46, R47, R49, R54) Confirm and post.** On the bill of test 1, "Post" → refused
   with `post_not_confirmed`. "Confirm values" (no warnings) → reading `confirmed`.
   "Post" → refused with `post_setting` naming P3. Marta sets P3 to `required` → the
   history has one line (P3, empty → `required`, Marta, time); "Post" → refused with
   `post_needs_check`. Luis records a DGII check "Válido" → posting works; the bill is a
   606 document with reported NCF `B0100000123` and ITBIS facturado 450.00 (606 R4, R21,
   R28). With P3 `not_recorded` instead, posting works right after confirmation.
3. **(R46.3, R46.5) Edits.** On a new upload of B01 (after deleting test 1's bill), Luis
   sets the bill's `invoice_date` to 2027-01-16 → the value is `edited`, source `user`,
   detail naming Luis. On the tab Luis changes `exempt` to 900.00 → lines are rebuilt
   (exempt line 900.00) and `total_mismatch` opens ("Los montos suman 3,850.00, pero el
   total del documento es 3,950.00."). Luis changes a line's account by hand, then edits
   `exempt` back to 1,000.00 → lines are not rebuilt; the tab offers "Rehacer líneas
   desde los valores".
4. **(R44 `itbis_mismatch`, `bill_differs`, R46.1) Tax does not add up.** Upload
   **B01-ITBIS** → open checks: `itbis_mismatch` "ITBIS al 18 %: el documento dice
   460.00; el 18 % de 2,500.00 es 450.00." and `bill_differs` (bill tax 450.00, document
   460.00; bill total 3,950.00, document 3,960.00). "Confirm values" → refused, listing
   both. Luis edits `itbis_18` to 450.00 and `total` to 3,950.00 → both close. Upload
   **B01-TOTAL** → `total_mismatch` "Los montos suman 3,950.00, pero el total del
   documento es 3,905.00."
5. **(R20, R40, R44 `rnc_check_digit`, `supplier_not_found`) Wrong check digit.** Upload
   **B01-DIGIT** (issuer `1-99-00902-0`) → warning `rnc_check_digit` "El RNC o cédula
   199009020 tiene el dígito verificador incorrecto." and error `supplier_not_found`;
   the bill has no partner. Luis edits `supplier_rnc` to 199009029 → both close and the
   partner becomes "Suministros Ficticios SRL".
6. **(R44 `buyer_other`, R11 `own_document`) Wrong buyer, own document.** Upload
   **B01-BUYER** (customer RNC 199009037) → `supplier_rnc` 199009029, `buyer_rnc`
   199009037 is not the company: error `buyer_other` "El documento está dirigido al RNC
   199009037, no a esta empresa." Upload **OWN** (only RNC 199009012) → reading
   `refused` `own_document`, no bill.
7. **(R21, R26, R40, R42) Credit note.** A posted bill of "Suministros Ficticios SRL"
   with fiscal number `B0100000123` exists. Upload **B04** → draft `in_refund`, fiscal
   number `B0400000007`, modified fiscal number `B0100000123`, `reversed_entry_id` =
   that bill, lines 500.00 at 18 %, tax 90.00, total 590.00. Without that bill →
   `reference_not_found`.
8. **(R22, R43.2, R44 `ncf_expired`, R47.5, R53) Expired sequence.** Upload
   **B01-EXPIRED** (valid until 31/12/2026, dated 15/01/2027) → `ncf_expired` "El NCF se
   emitió el 15/01/2027, después del vencimiento de su secuencia el 31/12/2026." and
   `setting_needed` (P2); confirm refused. Marta sets P2 `warn` → `ncf_expired` is a
   warning; "Confirm values" shows it in the dialog; after confirming (P3
   `not_recorded`), posting works and the acknowledgement (Luis, time, `ncf_expired`) is
   stored. With P2 `block` → posting refused with `post_expired`. Upload **B02-OLD**
   (type 02, "Válido hasta 31/12/2026", dated 15/01/2027) → no `ncf_expired` (02 does
   not expire).
9. **(R22) Date rules.** Unit tests on text lines: "Fecha: 15/01/2027" → 2027-01-15;
   "Fecha de emisión: 2027-01-15" → 2027-01-15; "Fecha: 15 de enero de 2027" →
   2027-01-15; "Fecha: 15-ene-2027" → not read; "Fecha de vencimiento: 31/12/2027" →
   `ncf_expiry`; "Fecha de vencimiento: 14/02/2027" → `due_date`; "Fecha: 31/02/2027" →
   no candidate; "Fecha: 15/01/27" → not read.
10. **(R23) Amount rules.** Unit tests: "Total a pagar: RD$ 3,950.00" → 3950.00; "Total:
    3.950,00" → 3950.00; "Total: 3950" → 3950.00; "ITBIS 18%: 450.00" → `itbis_18`
    450.00 (18 is a rate, not an amount); a document with "Total gravado: 2,500.00" and
    later "Total: 3,950.00" → `taxable_any` 2,500.00 and `total` 3,950.00 (the specific
    label wins its line); "Subtotal: 3,500.00 / ITBIS: 450.00 / Total: 3,950.00" with no
    exempt label → `taxable_any` 3,500.00 from `Subtotal` (`low`), then R27.2 finds no
    single rate (18 % of 3,500.00 = 630.00; 16 % = 560.00) → `itbis_rate_unknown`.
11. **(R27, R41, R43.1) Two rates.** Upload **B01-MIXED** → `taxable_18` 1,000.00,
    `itbis_18` 180.00, `taxable_16` 500.00, `itbis_16` 80.00, `total` 1,760.00; two
    lines, with "18% ITBIS" and "16% ITBIS"; bill total 1,760.00; no check. Upload
    **B01-16** (only "ITBIS: 160.00", "Gravado: 1,000.00") → split to rate 16
    (`computed`, detail "Calculado: 160.00 = 16 % de 1,000.00"), line with "16% ITBIS".
12. **(R50, R51) Consumer invoice.** Upload **B02** → draft with line "Gravado al 18 % –
    B0200000456" 1,000.00 with **no** tax, `setting_needed` (S1), and Marta has the
    activity "Elegir la configuración de lectura de facturas"; a second B02 upload the
    same day adds no second activity. Marta sets S1 `cost` → the draft's line (kind
    services, the default) gets "18% Cost Serv." (`tax_18_serv_cost`), total 1,180.00,
    chatter note `setting_applied`; `bill_differs` is closed. With S1 `credit` → "18%
    ITBIS". With S1 `refuse` → a new upload of B02 is `refused` `consumer_refused`, no
    bill.
13. **(R16, R10 `nothing_read`, R15) Nothing to read.** Upload **SCAN** → an empty draft
    with `scan.pdf` attached, reading `nothing_read` with info `no_text`; posting it
    needs no confirmation (it is a hand-typed bill). Upload **LOCKED** (user password
    set) → `nothing_read` with info `encrypted`. A 21 MiB PDF → reading `failed`
    `too_large`, the file is never opened (mock asserts `PdfReader` is not called), an
    empty draft with the file exists.
14. **(R56.1, R56.3) Same file, booked document.** Upload B01 twice in one upload → one
    bill; the second reading `repeated` linking the first. Luis types a posted bill for
    "Suministros Ficticios SRL" with fiscal number `b01-00000124` (saved `B0100000124`)
    and total 3,950.00; upload **B01-124** → no new bill; reading `attached`; `b01.pdf`
    attached to the typed bill; the upload opens the typed bill; no `attached_differs`
    note. With the typed total 3,960.00 → the note lists "Total: factura 3,960.00,
    documento 3,950.00".
15. **(R56.4, R60) Several matches, number only.** Two draft bills of the supplier with
    fiscal number `B0100000124`, and a third one cancelled → upload B01-124 → `refused`
    `duplicate_several` listing the two drafts (the cancelled one is not counted). A
    bill of another supplier with `B0100000125` and a PDF **NO-RNC** showing only "NCF:
    B0100000125" → warning `possible_duplicate` listing that bill; a new draft is built.
16. **(R56.2, R61, R64) XML first.** The receiver receives the receiver's fixture F31
    (`E310000000101`, total 3,950.00) through the reception service and builds its bill.
    Upload **E31** (text only, QR module not installed) → no new bill, reading
    `attached`, `e31.pdf` attached to the F31 bill; the bill's lines and amounts are
    unchanged. Upload **E31-TEXT3960** (same e-NCF, printed total 3,960.00) → attached,
    warning `pdf_differs_from_xml` on the reading and a chatter note on the bill. Before
    the receiver's scheduled action built the bill: the PDF is linked to the record, and
    after the action the bill has `e31.pdf` as main attachment.
17. **(R62, R64) XML after the PDF, draft.** Upload E31 → read draft (record id _m_)
    with lines "Gravado al 18 % – E310000000101" 2,500.00 and "Exento – E310000000101"
    1,000.00; Luis confirms values and changes the first line's label. Then F31 is
    delivered to the reception service and the receiver's scheduled action runs → still
    one bill, id _m_, now with the receiver's lines "Resma de papel" and
    "Mantenimiento", the XML attached, `e31.pdf` main attachment; reading `superseded`;
    chatter note `rebuilt_from_xml` listing the changed line. Same with F31 uploaded
    through the import instead → no `duplicate_manual_bill` refusal; the import line is
    `imported` and its bill is _m_.
18. **(R63) XML after the PDF, posted.** P1 `manual_check`; Upload E31, confirm, record
    DGII check "Válido", post. F31 arrives → the record's bill is that posted bill, the
    XML is attached, the bill is still posted, no `totals_mismatch`. Repeat with the
    read total edited to 3,960.00 before posting (exempt 1,010.00) → `totals_mismatch`
    with the receiver's activity; "Reconstruir desde el XML" → the bill is a draft with
    the XML's lines and total 3,950.00.
19. **(R31.1, R32, R33, R37) QR in a PDF (raster).** With `l10n_do_bill_qr`: upload
    **E31-QR** → values with source `qr` and high: `supplier_rnc` 199009029, `buyer_rnc`
    199009012, `fiscal_number` E310000000101, `invoice_date` 2026-11-10, `total`
    3,950.00, `security_code` `Xy7+pQ`, `signature_time` 10-11-2026 09:15:00; amounts by
    rate from the text; check `xml_missing` (info); banner `xml_missing`. "Verificar en
    la página de la DGII" shows exactly
    `https://ecf.dgii.gov.do/ecf/ConsultaTimbre?RncEmisor=199009029&RncComprador=199009012&ENCF=E310000000101&FechaEmision=10-11-2026&MontoTotal=3950.00&FechaFirma=10-11-2026%2009:15:00&CodigoSeguridad=Xy7%2BpQ`.
    No socket was opened.
20. **(R31.3) QR drawn as vectors.** Upload **E31-VECTOR** → with `pypdfium2`
    importable: the same QR values as test 19; with its import made to fail (mock): no
    QR values, info `qr_drawn_not_searched`, values from the text only.
21. **(R34, R44 `qr_text_mismatch`) QR against text.** Upload **E31-QR-3960** (QR
    `MontoTotal` 3950.00, printed "Total: 3,960.00") → `total` 3,950.00 (source `qr`)
    with alternative 3,960.00 (`text`); error `qr_text_mismatch` "El código QR y el
    texto impreso no coinciden: Total (QR 3,950.00; texto 3,960.00)". Luis confirms
    `total` → the check closes.
22. **(R32, R33.2, R33.3, R68) Untrusted and test QR codes.** Unit tests of the parser:
    `https://ecf.dgii.gov.do.evil.example/ecf/ConsultaTimbre?…` → not recognised;
    `http://ecf.dgii.gov.do/ecf/ConsultaTimbre?…` → not recognised;
    `javascript:alert(1)` → not recognised;
    `https://ecf.dgii.gov.do/ecf/consultatimbre?rncemisor=199009029&…` with all
    parameters → recognised (case ignored); `CodigoSeguridad=Xy7+p` (5 characters) → not
    recognised. Upload **QR-EVIL** → warning `qr_not_dgii`, the text is listed escaped,
    values from the text only, no URL offered from it. Upload **E31-TESTENV**
    (`/testecf/`) → `refused` `qr_test_environment` "… (testecf) …", no bill.
23. **(R35, R31.2, R27) Photo of a consumer e-CF.** Upload **PHOTO-E32** (PNG) → reading
    kind `image`; values `supplier_rnc` 199009029, `fiscal_number` E320000000201,
    `total` 1,180.00, `security_code` `Ab3dE9` (all `qr`); no date → `date_missing`; one
    line "Total del documento – E320000000201" 1,180.00 without tax; error
    `tax_breakdown_missing`; `setting_needed` (S1). Luis enters `taxable_18` 1,000.00
    and `itbis_18` 180.00 and the date 2026-11-12 → lines rebuilt; with S1 `credit`, tax
    "18% ITBIS", total 1,180.00; the checks close. A 50-megapixel PNG → `failed`
    `too_large` before its pixels are decoded.
24. **(R12.2, R12.3, R9) E-mail.** Deliver to `facturas@compradora.example` an e-mail
    from `ventas@suministros.example`, subject "Facturas enero", with B01 and B01-MIXED
    → before the scheduled action: two readings `queued`, the e-mail draft exists, no
    other bill. Run it → the e-mail draft is now the B01 bill (same id) with note
    `read_email`; a second draft for B01-MIXED. An e-mail with only OWN → after the
    action, no bill exists, the e-mail draft is deleted and the message is on the
    reading.
25. **(R12.4) Chatter.** Luis posts B01 in the chatter of an empty draft vendor bill →
    that bill is filled as in test 1. Posting B01-MIXED on a bill with lines → note with
    Community's "already contains lines" reason; no reading values.
26. **(R28, R29) Supplier layout.** Upload **ODD** (Servicios Raros SRL) without a
    layout → `fiscal_number` B0100000999 `low` (no NCF label), `taxable_any` and
    `itbis_any` not found, `total` not found. Marta creates layout "Servicios Raros"
    (supplier Servicios Raros SRL) with rules `taxable_18` `Base:\s*([\d.,]+)`,
    `itbis_18` `Imp\. 18:\s*([\d.,]+)`, `total` `Neto a cobrar:\s*([\d.,]+)`; "Test" on
    the reading shows 500.00, 90.00 and 590.00 with their lines. "Leer de nuevo" → those
    values with source `layout`, high, detail "Plantilla «Servicios Raros», regla de
    Total". A rule `(a)(b)` cannot be saved (`layout_invalid`).
27. **(R13) Auto-post.** Company auto-post on and Suministros set to "always" → after
    uploading B01 the bill is a draft with note `autopost_skipped`; the upload did not
    raise.
28. **(R4, R50.2, R70) Rights.** Luis cannot change the switches, P1–P3, the ITBIS rates
    or layouts (access error through the ORM); Marta can, and each change writes a
    history line; the history cannot be edited or deleted by Marta. A user of "Otra
    Ficticia SRL" only cannot read test 1's reading. A user without
    `account.group_account_invoice` cannot upload.
29. **(R5) Switch off.** Switch 1 off, upload B01 → Community's behaviour: one empty
    draft with the PDF; no reading.
30. **(R57, R59, R64) Race.** Two transactions read B01-124-like PDFs of the same new
    key at the same time → one bill; the other reading is `attached`. A direct insert of
    a second reading `to_review` with the same key fails on the unique index.
31. **(R38) Ask for the XML.** On the bill of test 19, "Pedir el XML al proveedor" opens
    the composer to `ventas@suministros.example` with subject "XML del e-CF
    E310000000101" and the `request_xml` body containing "E310000000101", "10/11/2026"
    and "3,950.00"; no attachment; no mail is queued until Send.
32. **(R14, R71) Isolation and purge.** A mocked child that sleeps beyond its wall-clock
    limit → reading `failed` `too_complex`; the other readings of the upload continue.
    The file and text of a `refused` reading are removed by the scheduled action 91 days
    later; name, size, sha256, values and checks stay.
33. **(R30) Registry bridge.** With `l10n_do_bill_pdf_text_rnc_registry` and a registry
    entry 199009045 "Proveedora Listada SRL" (status `ACTIVO`): upload **B01-LISTED**
    (issuer 199009045) → `supplier_name` "Proveedora Listada SRL" (`registry`, detail
    with the list date), `supplier_not_found`; "Crear proveedor desde el registro" →
    partner created and set, check closed. A registry entry for 199009020 makes
    B01-DIGIT pass the check digit (no `rnc_check_digit`).
34. **(texts) Spanish.** With Spanish installed and Luis's language `es_DO`, the tab,
    the banner and the checks of tests 4, 8 and 21 show the Spanish texts of the tables.

**Browser tours** (`HttpCase`): (a) tests 1, 4 and 2 as one journey: upload B01-ITBIS,
open the bill, see the tab with sources and the two errors in Spanish, fix `itbis_18`
and `total`, confirm, record a DGII check, post; (b) test 19's journey: upload E31-QR,
see the QR values and the `xml_missing` banner, open the DGII dialog and see the link.

## Integrations

- No external service. Nothing is sent from the server (R67). DGII's verification URL
  format is issuer R84; it is only parsed and rebuilt, never called.
- `pypdf` (text layer), `zxing-cpp` (QR decoding), optionally `pypdfium2` (rendering
  drawn QR codes); licences in sources §5. Pillow, `reportlab` and `qrcode` come with
  Community's environment.
- Community import chain (sources §3) and the receiver and import of this repository
  (section L).

## Out of scope

- Reading scans and photos with OCR (survey T8): an image is read for its QR code only.
- Reading item lines; bills are built from the amounts (Q5).
- A layout editor that learns from corrections; layouts are written by a manager.
- Calling DGII (status, NCF validity, directory) or any reading service; automatic
  e-mails to suppliers.
- Withholdings (the buyer adds its own withholding taxes, 606 R37).
- Expense receipts of employees (survey V11).
- Changing the receiver's or the import's behaviour other than section L.
- `docs/module-names.md` and distribution requirements: changed by the implementation
  PRs (a spec session writes only spec files).

## Open questions

Each has the default this spec takes; they are also in the PR's questions.

- **Q1. Own supplier layouts instead of OCA `base_import_pdf_by_template`.** The
  survey's T2 row named the OCA module. It writes values straight into fields (no
  source, no confidence, no confirmation) and is AGPL-3. Default: our own layouts
  (section E); the OCA module may stay pinned in `do-accounting` and keeps working for
  companies with switch 1 off (R7.4).
- **Q2. `pypdfium2`.** It bundles PDFium, whose wheel ships "dependency licenses" beyond
  BSD-3 and Apache-2.0 (sources §5). Default: optional; the QR module works without it
  (images embedded in PDFs and photos) and reports `qr_drawn_not_searched`. Adding it to
  the distribution needs the maintainer's OK after the bundled licences are reviewed
  against `standards/licences.md`.
- **Q3. Dependency on the import.** Default: `l10n_do_bill_pdf_text` depends on
  `l10n_do_ecf_receiver_import`. Alternative: a lighter base module plus a bridge module
  for the XML rules; more modules for the same result.
- **Q4. A posted read bill when the XML arrives.** Default: linked automatically, with
  the receiver's totals check and a manual "Rebuild from the XML" (R63). Alternative: no
  link until a person links it (as import Q6).
- **Q5. Item lines.** Default: one line per rate and one exempt line. Reading item lines
  could follow as a separate issue once layouts exist.
- **Q6. NCF check page.** No allowed source gave the exact public URL of DGII's NCF
  validity page for series-B numbers. Default: no link; an administrator may set
  `l10n_do_bill.ncf_check_url`.
- **Q7. Tolerances and limits.** Default: ITBIS 1.00 per rate (after DGII's tolerance of
  one peso per line, issuer Appendix A.5), totals 0.05, 5 inline files and 30 seconds,
  20 MiB, 20 pages, 200,000 characters, 30 CPU seconds and 1 GiB per child, 40
  megapixels. All are our design.
- **Q8. QR codes of test environments.** Default: refused with no bill (R33.3).
  Alternative: a draft marked "test environment" that can never be posted, as receiver
  R47.

## Appendix A. Labels of the built-in rules

Labels are matched case- and accent-insensitively at a word boundary; `\s*` between
words; an optional `.` or `:` after the label. Our design, based on the layout that
Norma General 06-2018 Art. 7 prescribes and the data Decreto 254-06 Art. 8 requires.

### A.1 RNC labels

`RNC`, `R.N.C.`, `RNC/Cédula`, `RNC o Cédula`, `Cédula`, `RNC Cliente`,
`RNC del cliente`, `RNC Comprador`, `RNC del comprador`, `RNC Adquiriente`,
`RNC Emisor`.

### A.2 Fiscal-number labels

- fiscal number: `NCF`, `e-NCF`, `eNCF`, `No. Comprobante`, `Comprobante Fiscal`,
  `Número de Comprobante`;
- modified number: `NCF modificado`, `NCF Afectado`, `Modifica al NCF`,
  `Comprobante modificado`, `e-NCF modificado`.

### A.3 Date labels

- issue date: `Fecha`, `Fecha de emisión`, `Fecha emisión`, `Fecha factura`;
- expiry: `Válido hasta`, `Valida hasta`, `Vencimiento de la secuencia`,
  `Fecha de vencimiento de la secuencia`, `Vence secuencia`; and the bare `Vencimiento`,
  `Fecha de vencimiento` under R22.1;
- due date: `Fecha límite de pago`, `Pagar antes de`, `Fecha de pago`.

### A.4 Amount labels, in matching order

| Order | Labels                                                                               | Value                                           |
| ----- | ------------------------------------------------------------------------------------ | ----------------------------------------------- |
| 1     | `Total a pagar`, `Total general`, `Monto total`, `Total factura`, `Gran total`       | `total`                                         |
| 2     | `ITBIS <r>%`, `ITBIS (<r>%)`, `ITBIS <r> %`                                          | `itbis_<r>`                                     |
| 3     | `Gravado <r>%`, `Monto gravado <r>%`, `Subtotal gravado <r>%`, `Base imponible <r>%` | `taxable_<r>`                                   |
| 4     | `Total ITBIS`, `ITBIS facturado`, `ITBIS`                                            | `itbis_any`                                     |
| 5     | `Subtotal gravado`, `Total gravado`, `Monto gravado`, `Gravado`, `Base imponible`    | `taxable_any`                                   |
| 6     | `Subtotal exento`, `Total exento`, `Monto exento`, `Exento`                          | `exempt`                                        |
| 7     | `Propina legal`, `Propina`, `10% Ley`                                                | `tip`                                           |
| 8     | `ISC`, `Impuesto selectivo`, `Otros impuestos`, `CDT`                                | `other_taxes`                                   |
| 9     | `Total`                                                                              | `total` (when 1 found none)                     |
| 10    | `Subtotal`                                                                           | `taxable_any` when 5 and 6 found nothing, `low` |

## Appendix B. Fixtures

Each PDF is one A4 page written by the fixture script (R72.2), one text line per line
below, in this order, with Helvetica 10 pt. Fixtures not listed are variants of B01 with
the stated changes. All data are fictional.

**B01** (`b01.pdf`):

```
Suministros Ficticios SRL
RNC: 1-99-00902-9
FACTURA DE CRÉDITO FISCAL
NCF: B0100000123
Válido hasta: 31/12/2027
Fecha: 15/01/2027
Cliente: Compradora Ficticia SRL
RNC Cliente: 199009012
Resma de papel 10 x 250.00 2,500.00
E Mantenimiento 1 x 1,000.00 1,000.00
Subtotal gravado: RD$ 2,500.00
Exento: RD$ 1,000.00
ITBIS 18%: RD$ 450.00
Total a pagar: RD$ 3,950.00
```

Variants of B01:

| Fixture      | Change                                                                                                                                                      |
| ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B01-ITBIS    | `ITBIS 18%: RD$ 460.00`, `Total a pagar: RD$ 3,960.00`                                                                                                      |
| B01-TOTAL    | `Total a pagar: RD$ 3,905.00`                                                                                                                               |
| B01-DIGIT    | `RNC: 1-99-00902-0`                                                                                                                                         |
| B01-BUYER    | `RNC Cliente: 199009037`                                                                                                                                    |
| B01-EXPIRED  | `Válido hasta: 31/12/2026`                                                                                                                                  |
| B01-124      | `NCF: B0100000124`                                                                                                                                          |
| B01-LISTED   | `RNC: 199009045`, first line `Proveedora Listada SRL`                                                                                                       |
| B01-MIXED    | amount lines replaced by `Gravado 18%: 1,000.00`, `ITBIS 18%: 180.00`, `Gravado 16%: 500.00`, `ITBIS 16%: 80.00`, `Total a pagar: 1,760.00`; no exempt line |
| B01-16       | amount lines replaced by `Gravado: 1,000.00`, `ITBIS: 160.00`, `Total a pagar: 1,160.00`                                                                    |
| OWN          | `RNC: 199009012` and no `RNC Cliente` line                                                                                                                  |
| B02          | `FACTURA DE CONSUMO`, `NCF: B0200000456`, no `Válido hasta`, no customer lines, `Gravado: 1,000.00`, `ITBIS: 180.00`, `Total: 1,180.00`                     |
| B02-OLD      | B02 with `Válido hasta: 31/12/2026`                                                                                                                         |
| B04          | `NOTA DE CRÉDITO FISCAL`, `NCF: B0400000007`, `NCF modificado: B0100000123`, `Gravado 18%: 500.00`, `ITBIS 18%: 90.00`, `Total: 590.00`                     |
| NO-RNC       | only the lines `Factura`, `NCF: B0100000125`, `Total: 100.00`                                                                                               |
| E31          | `FACTURA DE CRÉDITO FISCAL ELECTRÓNICA`, `e-NCF: E310000000101`, `Fecha: 10/11/2026`; same amounts as B01; no `Válido hasta`                                |
| E31-TEXT3960 | E31 with `Total a pagar: RD$ 3,960.00`                                                                                                                      |

QR fixtures (T3) are E31 plus a QR image of 300 × 300 pixels (raster, `qrcode`, error
correction M, placed at bottom left, 25 × 25 mm) encoding:

- **E31-QR**:
  `https://ecf.dgii.gov.do/ecf/ConsultaTimbre?RncEmisor=199009029&RncComprador=199009012&ENCF=E310000000101&FechaEmision=10-11-2026&MontoTotal=3950.00&FechaFirma=10-11-2026%2009:15:00&CodigoSeguridad=Xy7%2BpQ`;
- **E31-VECTOR**: the same URL drawn with reportlab's QR widget (no image object);
- **E31-QR-3960**: E31-QR's QR with the text total changed to `RD$ 3,960.00`;
- **E31-TESTENV**: E31-QR's URL with `/testecf/` instead of `/ecf/`;
- **QR-EVIL**: E31 with a QR encoding
  `https://ecf.dgii.gov.do.evil.example/ecf/ConsultaTimbre?RncEmisor=199009029&ENCF=E310000000101&MontoTotal=1.00&CodigoSeguridad=AAAAAA`.

**PHOTO-E32**: a PNG of 1,200 × 1,600 pixels, light grey background, holding a QR of
about 400 × 400 pixels rotated by 7 degrees, encoding
`https://fc.dgii.gov.do/ecf/ConsultaTimbreFC?RncEmisor=199009029&ENCF=E320000000201&MontoTotal=1180.00&CodigoSeguridad=Ab3dE9`.

**ODD** (`odd.pdf`): lines `Servicios Raros SRL`, `RNC 1-99-00905-3`,
`Comprobante No. B0100000999`, `Base: 500.00`, `Imp. 18: 90.00`,
`Neto a cobrar: 590.00`.

**SCAN**: a PDF page holding only a raster image of text (no text layer, no QR).
**LOCKED**: B01 encrypted with user password `clave`.
