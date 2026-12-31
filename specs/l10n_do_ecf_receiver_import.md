---
module: l10n_do_ecf_receiver_import
status: ready
spec_session: 6468f662-4eef-4b4a-a8a0-56186c7ff881
date: 2026-12-31
---

# Importing suppliers' e-CF XML files into draft bills

## Purpose

Suppliers who issue e-CF should deliver them to the company's reception service, which
`l10n_do_ecf_receiver` runs. In practice many of them also e-mail the signed XML, some
deliveries never reach the service, and accountants download XML files from suppliers'
portals. This module lets an accounts-payable clerk drop those XML files (one, many, or
a ZIP) on the bills screen, or have suppliers e-mail them to the purchase journal's
alias, and get the same exact draft bills the reception service builds, with no typing.
Every file goes through the receiver's checks (signature, DGII's schema, buyer,
duplicates, DGII's status) before a bill exists, and a refused file gets a reason in
plain Spanish. Importing never answers the supplier: it sends no receipt (ARECF) and no
commercial approval (ACECF) on its own. Users are accounts-payable clerks and
accountants; the accounting manager switches the import on and makes the legal choices
of section F.

This is item T1 of the office-tools survey (`specs/office-tools-survey.md`, PR #226,
§3.3 and §6). It extends `l10n_do_ecf_receiver` and reuses its checks and its bill
building rather than redefining them.

### How to read this spec

- "Receiver R33" means requirement R33 of `specs/l10n_do_ecf_receiver.md` (the _receiver
  spec_); "issuer R45" means `specs/l10n_do_ecf.md`; "606 R17" means
  `specs/l10n_do_dgii_formats.md`. What those specs define (record fields, review
  reasons, the DGII client, the tax mapping, the bill builder, the 606 fields) is reused
  as it is unless a requirement here says otherwise.
- Requirements are R1…R55. "(our design)" marks behaviour that no allowed source
  prescribes and that we chose. "(law)" marks a rule taken from a published legal text,
  cited in `specs/_sources/l10n_do_ecf_receiver_import.md`.
- Spanish names in `code` style are DGII's element names. User-visible texts are written
  in English in the code with a Spanish (`es`) translation; the Spanish texts this spec
  requires are in the table "User-visible texts" and are part of the requirements.
- All names, RNCs and amounts in examples are fictional (AGENTS.md rule 24).

### Terms

| Term             | Meaning                                                                                                                                                                                                                                       |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Entry            | One upload action (one or many files chosen at once) or one e-mail received by a purchase journal's alias.                                                                                                                                    |
| Entry company    | The company of the journal the entry came through (the upload's journal or the alias's journal).                                                                                                                                              |
| Import batch     | The record this module keeps for one entry (R47).                                                                                                                                                                                             |
| Import line      | One file of a batch: a file of the entry, a member of a ZIP, or a file embedded in a PDF (R47).                                                                                                                                               |
| e-CF file        | A well-formed XML file whose root element is `ECF` in no namespace (DGII's e-CF XSDs declare no target namespace).                                                                                                                            |
| Imported e-CF    | A received e-CF record (receiver R61) that this module created, with receipt verdict `imported` (R23).                                                                                                                                        |
| Hand-typed bill  | A vendor bill, credit note or receipt (`in_invoice`, `in_refund`, `in_receipt`) that is not linked to any received e-CF record.                                                                                                               |
| Inline           | Done while the user waits, in the upload request.                                                                                                                                                                                             |
| Background       | Done by this module's scheduled action, which is triggered as soon as the entry is committed (Community `ir.cron` trigger).                                                                                                                   |
| Legal setting    | A company setting for a tax or legal question that the sources leave open (section F). It has no default value; the business chooses it.                                                                                                      |
| Community import | Odoo Community 19.0's way of turning uploaded or e-mailed files into draft bills: `account.document.import.mixin` with its file types, unwrapping, grouping and decoders (`_get_import_file_type`, `_unwrap_attachment`, `_get_edi_decoder`). |

## Behaviour

### A. Activation and settings

- **R1.** The module `l10n_do_ecf_receiver_import` depends on `l10n_do_ecf_receiver`
  (and through it on `l10n_do_ecf`, `l10n_do_dgii_formats`, `account` and `mail`). It
  needs no new Python library: `zipfile` (standard library), `lxml` and `cryptography`
  are enough.
- **R2.** Per company, a switch "Import suppliers' e-CF from files and e-mail" (our
  design). Switching it on requires e-CF issuing on (issuer R1) and a usable signing
  certificate (issuer R4), because the DGII status check (receiver R30) uses the
  company's DGII token. It does **not** require the receiver's reception switch
  (receiver R1): a company may use only imports (our design, Q5). Missing items are
  listed in one error message.
- **R3.** Per company settings, beside the switch (our design for every value):
  - the daily limit of files taken from e-mails (R43), default 2,000;
  - the legal settings of section F, with who chose each value and when;
  - the responsible user and the tax mapping are the receiver's (receiver R2, R36); this
    module adds no second copy.

  Two system parameters hold the inline limits of R30: number of e-CF files per upload
  built inline (default 10) and time budget per upload (default 60 seconds).

- **R4.** Only users of Community's `account.group_account_manager` can change these
  settings. Invoicing users can read them.
- **R5.** When the switch is off for the entry company, nothing in this spec applies to
  that entry: e-CF files go through Community import unchanged (today that gives a draft
  bill with no lines and the XML attached).

### B. Entry points, and how they fit Community's import

- **R6. Upload.** Community's upload on the vendor bills list and on the purchase
  journal's dashboard card (`account.journal.create_document_from_attachment`) accepts
  one or many files. Every e-CF file among them, whether given directly, inside a ZIP
  (R8) or embedded in a PDF (R11), is handled by this module. Every other file goes to
  Community import exactly as today.
- **R7. E-mail.** An e-mail to a purchase journal's alias is read by Community's mail
  gateway, which creates a draft bill for it (`account.move.message_new`; we call it the
  _e-mail draft_) and posts the message with its attachments on it. Attachments are
  handled as in R6. The alias's own contact policy (Community `alias_contact`) is
  unchanged.
- **R8. ZIP.** A file is a ZIP when its first four bytes are `PK\x03\x04` (or the
  empty-archive signature `PK\x05\x06`), whatever its name or declared type. Members
  whose name ends in `.xml` are read as possible e-CF files, members ending in `.pdf` as
  PDFs for pairing (R11), and every other member gets a line in state `ignored`. Limits
  are in R42. The ZIP itself stays attached to the batch.
- **R9. Recognising files** (our design for where it plugs in; Community source §3 of
  the sources file):
  1. An XML file is an e-CF file when, parsed under R40, its root is `ECF` in no
     namespace.
  2. An XML file whose root, in no namespace, is `ARECF`, `ACECF`, `RFCE`, `ANECF` or
     `SemillaModel` is a DGII document that is not an invoice. Its line is refused with
     reason `dgii_other_document` (R18) and it is not given to Community import, so no
     empty draft is made for it.
  3. Every other XML (UBL, CII, Factur-X, anything else) and every file that is not
     well-formed XML is given to Community import unchanged, and its line gets state
     `passed_on` with a link to the draft Community made.
- **R10. Where the module plugs into Community import** (our design):
  1. It adds the file type `l10n_do_ecf` in `_get_import_file_type` and ZIP unwrapping
     in `_unwrap_attachment`.
  2. It takes e-CF files and the PDFs paired with them (R11) out of the files **before
     Community groups them**: in `_create_records_from_attachments` for uploads, and in
     `_message_post_after_hook` for the alias. Community then never creates a draft for
     them, and a ZIP with 30 e-CF gives 30 bills, not one group. The remaining files go
     to Community's own grouping and decoders unchanged.
  3. It registers a decoder for `l10n_do_ecf` in `_get_edi_decoder` with priority 30
     (above Community's UBL/CII decoders, priority 20). This decoder is used only on the
     path where Community decodes files on an existing bill (R15).
- **R11. XML and PDF together.** Within one entry, a PDF is paired with an e-CF file,
  trying in this order (our design):
  1. its file name without extension equals the e-CF file's name without extension,
     ignoring case;
  2. its file name contains the e-NCF of exactly one e-CF file of the entry;
  3. the entry has exactly one e-CF file and exactly one PDF.

  A PDF pairs with at most one e-CF file. A paired PDF follows its e-CF: it is attached
  to the bill built from it (R31), or to the existing bill when the e-CF was already
  received (R19), or kept on the refused line. An unpaired PDF goes to Community import
  (its own draft bill, as today). A PDF that has an e-CF XML embedded in it (Community's
  PDF unwrapping finds it) is paired with that embedded e-CF.

- **R12. One bill per e-CF.** Each e-CF file that passes every check gives exactly one
  draft bill (receiver R33), whichever entry it came in and however many files the entry
  had.
- **R13. What an upload returns.** When every e-CF line of the batch ended `imported`
  and no line is `refused`, `failed`, `queued` or `waiting_setting`, the upload returns
  what Community returns: the form of the single bill, or the list of all bills made
  (e-CF bills and Community's bills). Otherwise it opens the batch (R48), which lists
  every file with its result.
- **R14. The e-mail flow** (our design):
  1. In the mail gateway's transaction the module only stores the files on a new batch
     and creates its lines in state `queued`. Checks, DGII's status and bills run in the
     background (no call to DGII while mail is being fetched).
  2. When the e-mail also has files for Community import, Community handles them on the
     e-mail draft as today.
  3. Otherwise, the first e-CF line of the e-mail that ends `imported` is built **into
     the e-mail draft**, when that draft is still a draft, has no invoice lines, and is
     in the alias's journal. The e-mail then stays in that bill's chatter. Other e-CF of
     the same e-mail get new drafts, each with a chatter note linking to the batch.
  4. When no e-CF line ends `imported` and the e-mail draft is still empty (draft, no
     invoice lines, no partner set by a user), the scheduled action moves the e-mail's
     message and its attachments to the batch and deletes the e-mail draft. An e-mail
     never leaves an empty bill behind because of refused e-CF files.
  5. When a batch from an e-mail has at least one refused or failed line, an activity
     "Review e-CF import" is scheduled on the batch for the receiver's responsible user
     (receiver R2); with no responsible user, none (as receiver R50).
- **R15. A file posted on an existing bill.** When Community decodes files posted on an
  existing vendor bill (its rule: a message posted by an active internal user), an e-CF
  file goes through the same checks (section C). If the bill is a draft of the entry
  company without invoice lines, an e-CF that passes is built into that bill. If the
  bill has lines, the module returns Community's own reason ("the invoice already
  contains lines") and builds nothing. A refusal is posted in the bill's chatter with
  its Spanish message. This path has no batch; its line data are kept on the received
  record (R22) when one is created.
- **R16. Auto-posting.** Community's auto-post of bills (company setting plus a partner
  set to "always") never applies to a bill linked to a received e-CF. The bill stays a
  draft and gets the chatter note `autopost_skipped` (texts table). Without this the
  upload would fail, because receiver R49 refuses to post such a bill while DGII has not
  accepted it.

### C. Checks before a bill exists

- **R17.** Each e-CF file is checked in this fixed order (our design for the order:
  cheap checks first, and duplicates before the signature so that a repeat of a received
  file is reported as already received). The first failing step decides the result. No
  received record and no bill exist until step 13 passes.

  | Step | Check                                                                                                  | Result when it fails                                                            |
  | ---- | ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------- |
  | 1    | Size ≤ 10 MiB, known before parsing (R41)                                                              | refused `too_large`                                                             |
  | 2    | Parsed under R40 (no `DOCTYPE`)                                                                        | refused `unsafe_xml`                                                            |
  | 3    | `Encabezado/Emisor/RNCEmisor` (9 or 11 digits) and `Encabezado/IdDoc/eNCF` (13 characters) can be read | refused `unreadable`                                                            |
  | 4    | `RNCEmisor` is not the entry company's own RNC                                                         | refused `own_document`                                                          |
  | 5    | `TipoeCF` is a type a supplier delivers: 31, 32, 33, 34, 44, 45, 46 (receiver R10)                     | refused `type_not_received`                                                     |
  | 6    | The buyer is the entry company (R18)                                                                   | refused `buyer_missing`, `buyer_other_company`, `buyer_unknown`                 |
  | 7    | No earlier line of the same batch has the same sha256                                                  | state `repeated`, pointing to the first line                                    |
  | 8    | Duplicates among received e-CF records (R19)                                                           | `already_received`, or refused (R19)                                            |
  | 9    | Duplicates among hand-typed bills (R21)                                                                | refused `duplicate_manual_bill`                                                 |
  | 10   | Specification (receiver R11 checks 1–3: XSD, e-NCF shape against type, `FechaHoraFirma`)               | refused `specification`                                                         |
  | 11   | Signature structure and signature (receiver R11 check 4; receiver R12, R13)                            | refused `signature`                                                             |
  | 12   | Every legal setting the document needs has been chosen (R36)                                           | state `waiting_setting`                                                         |
  | 13   | The type-32 setting does not say "do not import" (R37)                                                 | refused `type32_refused`                                                        |
  | —    | All pass                                                                                               | received record created (R22), then DGII (section D), then the bill (section E) |

  The messages of `specification` and `signature` include the technical detail (for
  example the XSD message): unlike the public reception service (receiver R26), the
  reader here is an internal user who needs it to ask the supplier for a correct file.
  They never include the file's content.

- **R18. The buyer** (our design, using receiver R9's idea of "the company whose RNC is
  `RNCComprador`"):
  1. `Comprador/RNCComprador` absent or empty → `buyer_missing`. This is the usual case
     for type 46 (exports, foreign buyer) and for some type-32 documents.
  2. Equal to the entry company's RNC (digits of its tax ID) → passes.
  3. Equal to another company of the database → `buyer_other_company`. The message shows
     the RNC (it is in the file) and, only when the uploading user has access to that
     company, its name and the hint to upload from that company's journal. For e-mail
     the name is never shown (the alias's users may not know that company). The file is
     never moved to the other company automatically.
  4. Otherwise → `buyer_unknown`.
- **R19. Duplicates among received e-CF records.** The key is the receiver's: company,
  environment (the company's current one, issuer R89), `RNCEmisor`, `eNCF` (receiver
  R14), over records of every channel (reception service, upload, e-mail):
  1. a record with the **same sha256** and verdict `received` or `imported` → line state
     `already_received`, with links to that record and its bill. Nothing new is created.
     A PDF paired with the file is attached to that bill unless the bill already has an
     attachment with the same sha256. When that record has no bill (deleted, receiver
     R52), the line offers "Create bill" (receiver R52's action);
  2. same sha256 and verdict `unanswered` (receiver R17) → refused `waiting_receipt`:
     the reception service will finish that record when the supplier retries;
  3. same sha256 and verdict `not_received` → refused `refused_before`, with the
     receipt's reason code (1–4) in words;
  4. a **different** file with the same key whose record has verdict `received`,
     `imported` or `unanswered` → refused `duplicate_other_file`, with a link to that
     record. Records with verdict `not_received` do not block (as receiver R14).
- **R20. Concurrency.** The checks of R19 and the creation of R22 run under the
  receiver's per-document lock (the advisory lock on company, environment, supplier RNC
  and e-NCF that the reception service takes), so that two imports, or an import and a
  delivery to the reception service, of the same document cannot both create a record.
  The second one sees the first and follows R19 (or R26 for the service).
- **R21. Duplicates among hand-typed bills.** A hand-typed bill of the entry company, in
  state draft or posted (not cancelled), matches when both hold:
  1. its fiscal number (606 R14), normalised as 606 R15 does (spaces and dashes removed,
     upper case), equals the `eNCF`; when its fiscal number is empty, its `ref`
     normalised the same way is compared instead;
  2. its commercial partner's `vat`, stripped to digits, equals `RNCEmisor`.

  A match refuses the file with `duplicate_manual_bill`, listing the matching bills.
  When exactly one bill matches, the line offers "Link to the existing bill" to users of
  `account.group_account_invoice` while the line's file is stored (R51) (our design).
  That action:
  1. runs steps 10–11 again on the stored file, then creates the imported record (R22)
     with its bill set to the matching bill and bill state `created`;
  2. attaches the XML to the bill (byte-identical; it becomes the main attachment only
     when the bill has none);
  3. compares the bill with the document's totals (receiver R45) and adds
     `totals_mismatch` when they differ, and starts DGII checks (section D) on the
     record;
  4. changes nothing else on the bill: partner, lines, taxes and amounts stay as typed.
     On a posted bill the review reasons are recorded and shown, and the bill stays
     posted. On a draft, receiver R49 now governs its posting, and its fiscal number
     becomes read-only (receiver R65).

- **R22. The imported record.** A file that passes step 13 becomes a received e-CF
  record (receiver R61) with: receipt verdict `imported`; channel `upload`, `email` or
  `chatter` (R15); `received_at` = the time step 13 passed; no client IP; the uploading
  user, or the e-mail's sender address and subject; a link to the import line; the
  signer data of receiver R12; and the file's exact bytes and sha256 as the XML
  attachment, named `<RNCEmisor><eNCF>.xml` (the original file name stays on the line).
  It has no ARECF.
- **R23. "Imported" counts as "received"** everywhere the receiver acts on a received
  document: DGII status checks (receiver R30–R32), bill building (receiver R33–R47, R65,
  R66, as changed by section E), review and posting (receiver R48–R50), commercial
  approval (receiver R53–R56), retention and access (receiver R57, R58), and the
  duplicate check of the reception service (R26). The receiver's list (receiver R59)
  gets the filter "Imported" and a column "Channel".

### D. DGII's status before the bill

- **R24. The first check comes before the bill** (our design). After R22 the module asks
  DGII for the document's status once, with the receiver's client and query (receiver
  R30), then builds the bill (section E) unless the answer is "rejected" and the setting
  of R39 says not to build. Outcomes:

  | DGII's answer (receiver R30)          | Record's DGII status     | Bill                                                                                                      |
  | ------------------------------------- | ------------------------ | --------------------------------------------------------------------------------------------------------- |
  | `codigo` 1, or "Aceptado Condicional" | accepted / conditional   | built                                                                                                     |
  | `codigo` 2 (rejected), R39 = no bill  | rejected                 | none: line refused `dgii_rejected` with DGII's `estado` and `mensaje`; record bill state `not_applicable` |
  | `codigo` 2, R39 = build and flag      | rejected                 | built, with receiver reason `dgii_rejected` and its activity (receiver R49, R50)                          |
  | `codigo` 0 (not found)                | pending                  | built; DGII's last answer shown (receiver R30)                                                            |
  | transport error or unexpected answer  | pending                  | built                                                                                                     |
  | not called (R25)                      | pending or not checkable | built                                                                                                     |

  Later checks follow receiver R32's back-off, counted from the record's `received_at`.
  A later "rejected" follows the receiver (reason `dgii_rejected`, activity, posting
  refused).

- **R25. When the first call is skipped** (the bill is built without waiting):
  - the company's DGII offline mode (issuer `l10n_do_ecf_offline`) is on → status
    `pending`, first check when offline mode is switched off and the back-off is due;
  - the company's environment is certification → status `not_checkable` (receiver R32);
  - an earlier inline call of the same upload had a transport error (our design: DGII is
    treated as down for the rest of that upload, so the user does not wait once per
    file) → status `pending`, first background check at `received_at` + 1 minute;
  - the upload's inline limits are used up (R30) → the line is `queued` and the whole of
    section D and E runs in the background.
- **R26. Delivery through the reception service after an import** (our design). When the
  reception service (receiver R8) gets a document whose key already has an imported
  record:
  1. same sha256 → the service runs its own steps 8–11, and when they pass, answers
     ARECF `Estado` 0, stores the ARECF on the imported record and changes its verdict
     to `received` (its channel stays). No second record and no second bill;
  2. different file → ARECF `Estado` 1, code 3 (duplicate), as receiver R14 does for a
     received document.
- **R27. No other call.** The module calls no DGII service other than the status query,
  never calls DGII's public check URL that the QR code encodes, and never contacts the
  supplier (section I).

### E. The bill

- **R28. Built by the receiver.** The bill is built by the receiver's bill building
  (receiver R33–R47, R65, R66), with these differences only:
  1. **journal**: the entry's journal when it is a purchase journal of the entry
     company; otherwise the receiver's journal (receiver R2) (our design: the user chose
     where to upload);
  2. **when**: at once (inline or background, R24, R30), not at the receiver's next
     scheduled run. The receiver's savepoint rule holds: if building raises, no partial
     bill remains, the line becomes `failed` with the error text (shown to accountants
     only) and a "Retry" action, and the record's bill state is `failed`;
  3. **into an existing draft** when R14.3 or R15 says so, instead of a new move. Values
     set by Community's `message_new` (partner found from the sender) are replaced by
     the receiver's values;
  4. **references** (R32), **type 32** (R37) and **currency** (R38) below.
- **R29. Types.** Every type a company can receive:

  | Type       | Meaning (Ley 32-23 Art. 15)  | Bill                                                                                                                |
  | ---------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------- |
  | 31         | Credit-fiscal invoice        | `in_invoice` (receiver R34)                                                                                         |
  | 32         | Consumer invoice             | `in_invoice`; its ITBIS follows the legal setting of R37                                                            |
  | 33         | Debit note                   | `in_invoice` linked to the original with `debit_origin_id` (receiver R44, R32 here)                                 |
  | 34         | Credit note                  | `in_refund` linked with `reversed_entry_id` (receiver R44, R32 here); code 2 text corrections get `text_correction` |
  | 44         | Special tax regimes (exempt) | `in_invoice`; exempt lines map through indicator 4 (receiver R36)                                                   |
  | 45         | Government                   | `in_invoice` (a company receives it only when it is a government buyer)                                             |
  | 46         | Exports                      | `in_invoice` when `RNCComprador` is the company; usually refused `buyer_missing` (R18)                              |
  | 41, 43, 47 | Issued by the buyer itself   | refused `type_not_received` (R17 step 5; issuer R6 handles them)                                                    |

  A type-34 or type-33 note whose `NCFModificado` has type 32 (`E32…`) or is a series-B
  consumer NCF (`B02…`) follows the R37 setting too, so that a note treats ITBIS the way
  its original did.

- **R30. Inline and background** (our design). In an upload, steps 1–13 of R17 run
  inline for every file (they are local and fast). Section D and the bill then run
  inline for the first 10 e-CF lines that passed, in file order, while the upload's
  60-second budget lasts (both system parameters, R3). Each HTTP call to DGII has a
  10-second timeout. Remaining lines are `queued` and handled in the background in file
  order, one line per transaction (the receiver's `_each_isolated` pattern), and the
  uploading user gets an inbox notification when the batch has no `queued` line left.
  E-mail entries are always handled in the background (R14).
- **R31. Attachments and chatter.**
  1. The XML is attached byte-identical (receiver R51). When a PDF is paired (R11) it is
     attached too and becomes the bill's main attachment, so the side preview shows the
     supplier's printed document; otherwise the XML is the main attachment (receiver
     R51).
  2. The bill's chatter gets one note: `imported_upload` or `imported_email` (texts
     table), naming the file, the user or the sender and subject, and linking the batch.
  3. The bill's banner (receiver R48) adds the line `no_receipt_banner` (texts table):
     no receipt was sent, and what the user can do (R53).
- **R32. References of notes, extended for imports** (our design, Q2). For an imported
  type-33 or type-34 note, receiver R44's search (bills built from received e-CF) runs
  first. When it finds nothing, the module looks for hand-typed bills of the entry
  company whose commercial partner's `vat` digits equal `RNCEmisor` (or
  `RNCOtroContribuyente` when present) and whose fiscal number (606 R14, normalised), or
  `ref` when the fiscal number is empty, equals `NCFModificado`. This covers suppliers
  whose original invoice was typed by hand, including series-B paper NCF issued before
  the supplier became electronic. Exactly one match → linked as receiver R44 links.
  Several → receiver reason `reference_not_found` with a message listing them. None →
  `reference_not_found` as in the receiver. The modified fiscal number is
  `NCFModificado` in every case (receiver R65).
- **R33. Supplier, products, taxes, 606.** Supplier matching by RNC only (receiver R35),
  product matching by codes (receiver R42, R66), the tax mapping (receiver R36, R41),
  the totals check (receiver R45) and the 606 data (receiver R65) are unchanged. The
  e-mail's sender is never used to find the supplier (R44).
- **R34. Test environments, contingency replacements.** Receiver R47 (bills from
  pre-certification and certification are marked and never posted) and receiver R46 (an
  e-CF with `CodigoModificacion` 4 gets no bill) apply unchanged. For receiver R46 the
  line ends `imported` with the receiver's note, and no bill link.

### F. Legal and tax settings

- **R35. Clear rules are built in.** These rules come from published law and are applied
  without a choice. Each one is shown read-only on the settings page with its source:
  1. a bill from an e-CF is posted only once DGII has accepted the document, fully or
     conditionally (receiver R49). Ley 32-23 Art. 14 (an e-CF supports expenses and
     credits once sent and validated through the e-invoicing system), Art. 20 (a
     rejected e-CF has no tax validity; a conditionally accepted one does), and Decreto
     254-06 Art. 27 (a buyer who uses a fiscal document for ITBIS credit or for costs
     must check its validity with DGII) (law);
  2. received e-CF are kept (receiver R57). Ley 32-23 Art. 13 (law);
  3. DGII-rejected documents: R39 below, preset from Art. 20 and editable.
- **R36. How legal settings work** (our design, from the issue's rule "never pick one
  silently"):
  1. each legal setting takes one value from a closed list and has **no default**. The
     settings form shows each option with a one-line description and the source it rests
     on (the tables of R37 and R38, in Spanish);
  2. the company keeps, for each, the value, the user who chose it and the time. Every
     change also writes a history line (company, setting, old value, new value, user,
     time) that nobody can edit or delete; accounting managers can read it;
  3. while a setting is not chosen, every line whose result depends on it stops in state
     `waiting_setting` (R17 step 12). Nothing is built with a guessed value. The batch
     shows `waiting_setting` with the setting's name, and an activity "Choose the e-CF
     import settings" goes to the company's accounting managers, at most once per
     company and setting per day;
  4. when the setting is chosen, the scheduled action is triggered and runs the checks
     of the waiting lines again from step 1, in their original order (a duplicate may
     have arrived meanwhile);
  5. changing a setting never changes a bill that already exists.
- **R37. Legal setting S1: consumer invoices (type 32) from suppliers.** Applies to
  imported type-32 e-CF and to notes on them (R29).

  | Value    | Spanish label                          | Effect                                                                                                                                                                                                                                                                                                                     | Source                                                                                                                                                                                                     |
  | -------- | -------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `credit` | Registrar el ITBIS como crédito fiscal | Lines get the taxes of the receiver's mapping (receiver R36), as for type 31.                                                                                                                                                                                                                                              | Ley 32-23 Art. 14 (a validated e-CF supports expenses and credits); DGII's 606 format accepts type 32 as a purchase document (606 spec Appendix B.2).                                                      |
  | `cost`   | Llevar el ITBIS al costo               | ITBIS lines of billing indicator 1 get the company's purchase tax from `l10n_do` template `tax_18_property_cost` (goods) or `tax_18_serv_cost` (services) instead of the mapping. The 606 then reports that ITBIS as carried to cost (606 R30, field 14). Indicator 2 has no such template: `tax_unmapped` (receiver R36). | Decreto 254-06 Art. 4(b) (consumer invoices have no tax-credit value); Ley 32-23 Art. 15(1)–(2) (credit-fiscal invoices let the buyer support costs or credit; consumer invoices are for final consumers). |
  | `refuse` | No importar facturas de consumo        | Type-32 files are refused `type32_refused` (R17 step 13).                                                                                                                                                                                                                                                                  | Ley 32-23 Art. 15(1)–(2), as above: a business buyer asks for a credit-fiscal e-CF.                                                                                                                        |

  For `cost`, the module gives the two `l10n_do` "carried at cost" purchase taxes
  billing indicator 1 (issuer R77) when they have none, so that the totals check
  (receiver R45) counts them as ITBIS at 18 %.

- **R38. Legal setting S2: exchange rate of e-CF in another currency.** Applies to
  imported e-CF with `OtraMoneda` whose currency maps to an active currency (receiver
  R37). Otherwise receiver R37's DOP fallback applies and no choice is needed.

  | Value      | Spanish label                                          | Effect                                                                                                                                                                                                                                                                                   | Source                                                                                                                                                                                                                               |
  | ---------- | ------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | `document` | Usar la tasa del documento (TipoCambio)                | As receiver R37: the bill's rate is 1 / `TipoCambio`; the bill's DOP amounts equal the e-CF's DOP amounts.                                                                                                                                                                               | DGII's e-CF format: every amount is stated in DOP and `TipoCambio` is the rate the issuer used (issuer R34, Appendix A); DGII's help answer of 2025-01-16: the rate is the one agreed between the parties or BCRD's rate of the day. |
  | `company`  | Usar la tasa de la empresa para la fecha del documento | The bill keeps the document's foreign-currency prices; its rate is the one Community computes for the bill date from the company's currency rates. The settings form warns that the bill's DOP amounts, which the 606 reports, may then differ from the DOP amounts written in the e-CF. | Same DGII help answer (BCRD's rate of the day is an accepted rate); Community's currency rates (for example those `currency_rate_update_bcrd` fetches).                                                                              |

  The totals check (receiver R45) compares the foreign-currency figures in both cases.

- **R39. Setting S3: e-CF that DGII rejected.** Values `no_bill` ("No crear la factura")
  and `flag` ("Crear la factura marcada para revisión", the receiver's behaviour).
  Unlike S1 and S2 this rule is clear (Ley 32-23 Art. 20(2): a rejected e-CF is not
  received by DGII and has no tax validity), so it is preset at installation to
  `no_bill`, recorded as chosen by "module default (Ley 32-23, Art. 20)" at the
  installation time, and editable by accounting managers under R36.2.

### G. Untrusted input

- **R40. XML parsing.** Every file is parsed with the receiver's rules (receiver R27):
  entity resolution, DTD loading, network access and `huge_tree` off, comments removed;
  a file with a `DOCTYPE` declaration is refused `unsafe_xml`. Community's own parse of
  attachments (which already sets `resolve_entities=False`) is used only to recognise
  the file type; the module re-parses the bytes under these rules before any check. No
  entity is expanded by either parse, so "billion laughs" and external-entity files are
  refused quickly and their content never appears in a message.
- **R41. Sizes.** An XML file (direct, ZIP member or embedded) over 10 MiB is refused
  `too_large` before parsing (the same limit as the reception service, receiver R25). An
  entry gives at most 500 lines after unpacking; lines beyond the 500th are refused
  `batch_limit` and not read.
- **R42. ZIP archives** (our design for every value). A ZIP is read in memory with the
  standard `zipfile` module; nothing is written to disk and member names are labels
  only, never paths:
  1. an archive over 25 MiB, or one that `zipfile` cannot open, is refused as a whole
     (`too_large`, `zip_invalid`);
  2. an archive with more than 500 members (directory entries not counted) is refused as
     a whole (`zip_too_many`);
  3. each member is read through a counter that stops at 10 MiB + 1 byte whatever size
     the archive declares; reaching it refuses that member `too_large`, with at most
     that many bytes held;
  4. the bytes read from one archive add up to at most 100 MiB; members after that are
     refused `zip_too_large` without being read;
  5. a member with the encryption flag set is refused `zip_encrypted`; a member that is
     itself a ZIP (R8 signature) is refused `zip_nested` and not opened; a member with
     an unsupported compression method is refused `zip_invalid`;
  6. member names are shown with control characters removed and cut to 255 characters.
- **R43. E-mail volume.** Files taken from e-mails count against the company's daily
  limit (R3), per calendar day in America/Santo_Domingo. Files beyond it are refused
  `daily_limit` (their lines are kept, their content is not read), and the activity of
  R14.5 is created. Uploads do not count.
- **R44. A sender who is not the supplier.** An e-mail's `From` can be forged, so it is
  neither trusted nor used: the supplier comes only from `RNCEmisor` (receiver R35), and
  authenticity rests on the signature (R17 step 11) and on DGII's status (R24), which
  checks the document's security code (receiver R30, R31). The sender's address is
  stored on the batch and the record and shown on the bill. When it is neither an e-mail
  of the matched supplier or one of its contacts, nor the document's `CorreoEmisor`, the
  bill's banner shows the informational line `unknown_sender` (texts table). It is not a
  review reason and does not block posting (our design: an accountant forwarding a
  supplier's e-mail is the normal case).
- **R45. Altered or forged XML that still parses.** These cases are covered by the
  checks above, not by new ones:
  - a changed value, element or attribute after signing → digest mismatch → `signature`
    (receiver R12); re-indentation only → accepted and flagged (receiver R13);
  - an element added or removed and the document re-signed with the attacker's own
    certificate → the signature verifies (receiver R12 does not check the certificate
    chain, receiver Q4), but DGII's status query carries the security code taken from
    this signature, so DGII answers "not found" or the data differ (receiver R31). The
    bill stays `pending` and cannot be posted; after 10 days it becomes `unconfirmed`
    (receiver R32);
  - a real e-CF of another buyer → `buyer_unknown` (R18).
- **R46. Isolation.** Files are never executed, rendered or converted on the server;
  PDFs are only attached. Each line runs in its own savepoint: an unexpected error on
  one file makes that line `failed` (error text for accountants) and the others
  continue.

### H. Batches, rights, multi-company and retention

- **R47. Batch and lines.** One batch per entry, with channel (`upload` or `email`),
  company, journal, user (upload) or sender, subject and message id (e-mail), and time.
  One line per file: original file name, the archive or PDF it came from, size, sha256,
  kind (`ecf`, `pdf`, `dgii_other`, `other_xml`, `other`), state, reason code, reason
  message, supplier RNC, e-NCF and type when readable, and links to the received record,
  the bill, the existing bill (R19, R21), the paired line (R11) and the stored file.
  Line states: `queued`, `waiting_setting`, `imported`, `already_received`, `repeated`,
  `refused`, `passed_on`, `ignored`, `failed`. Reason codes are the closed list of the
  texts table.
- **R48. Screens.** A menu "e-CF imports" under Accounting › Vendors, next to the
  receiver's "Received e-CF", lists batches with filters (has refused lines, waiting,
  e-mail, upload). The batch form shows counts per state and the lines with their
  messages and links. Line actions (users of `account.group_account_invoice`): "Retry"
  on `failed` and `queued` lines, "Link to the existing bill" (R21), "Create bill"
  (R19.1). Batches and lines are not editable otherwise.
- **R49. Rights.** Uploading and alias delivery follow Community's rules (a user who can
  create vendor bills in the journal's company). Batches, lines and their stored files
  are readable by users of `account.group_account_invoice` of the batch's company
  (record rule per company). Settings, legal settings and their history: R4. The
  receiver's rules (receiver R58) apply to imported records. Checks and record creation
  run with elevated rights only for the receiver's records, after the user's own right
  to create a bill in that journal has been checked.
- **R50. Several companies.** The entry company is the journal's company (Terms).
  Batches, records and bills are never created in another company, the DGII call uses
  the entry company's token, and another company is named only under R18.3.
- **R51. Retention.** Imported e-CF follow receiver R57 (never deleted). Batches and
  lines cannot be deleted by any user. The stored content of refused, ignored and
  `passed_on` lines (`passed_on` files are kept by Community on their own draft) is
  deleted by the scheduled action 90 days after the batch (our design, like the
  receiver's log, receiver R29); the line keeps its name, size, sha256 and reason.

### I. No receipt and no approval from an import

- **R52. What an import never does.** It never sends an ARECF, an ACECF or any other
  message to the supplier, to the supplier's services, or to DGII other than the status
  query (R24). Why (sources §1–§2):
  1. Ley 32-23 Art. 20 Párrafo I makes the receipt an **automatic** answer, given by the
     means DGII sets in its technical documents. Those documents define it as the signed
     answer the reception service returns to the supplier's own delivery (receiver R6,
     R15). There is no DGII or taxpayer service that accepts a receipt sent later on its
     own (the published inbound services are authentication, e-CF reception and
     commercial approval, receiver Integrations);
  2. a file that arrived by e-mail did not arrive through that channel: DGII's help
     community says that receiving e-CF by e-mail does not make a taxpayer an electronic
     receiver;
  3. the commercial approval or rejection is a business decision (receiver R53: never
     automatic). Ley 32-23 Art. 20 Párrafo V lets DGII challenge an e-CF that the
     receiver rejected but still used for ITBIS or costs, so it must stay a person's
     choice.
- **R53. What the user can do next.** The bill banner's line `no_receipt_banner` says
  it. In short:
  1. nothing more for tax purposes: the bill can be posted once DGII accepts it
     (receiver R49);
  2. approve or reject commercially with the receiver's actions once DGII has accepted
     (receiver R53–R56): they work on imported records the same way (Q3);
  3. when the supplier needs a receipt, ask it to deliver the e-CF to the company's
     reception service. When reception is on, the banner shows the reception URL
     (receiver R2). A later delivery of the same file then gets its receipt (R26).

### J. Tests and fixtures

- **R54.** No test uses the network. DGII is the receiver's fake DGII (receiver R62);
  any other outbound request fails the test. The fake supplier approval service of the
  receiver's tests is present in every test and must receive no request (R52).
- **R55.** Fixtures are made by a committed script (extending the receiver's, receiver
  R63): e-CF signed at test time with the receiver's self-signed test certificates and
  validated against the shipped XSD of their type before use; ZIP archives built with
  `zipfile` (including the hostile ones of test 12, where the encryption flag is set
  directly in the member header); a minimal one-page PDF written by the script; e-mails
  built as MIME messages and delivered with Community's `message_process`.

## User-visible texts

Source strings are English (our wording); the Spanish column is the required `es`
translation. `%(…)s` are placeholders.

### Reason codes and line states

| Code / state            | English                                                                            | Spanish                                                                                      |
| ----------------------- | ---------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| `too_large`             | The file is larger than %(limit)s and was not read.                                | El archivo pesa más de %(limit)s y no se leyó.                                               |
| `unsafe_xml`            | The XML contains a DOCTYPE declaration or entities, which are not accepted.        | El XML contiene una declaración DOCTYPE o entidades, que no se aceptan.                      |
| `unreadable`            | The issuer's RNC or the e-NCF could not be read.                                   | No se pudo leer el RNC del emisor o el e-NCF.                                                |
| `dgii_other_document`   | This is a DGII document (%(root)s), not an invoice.                                | Es un documento de la DGII (%(root)s), no una factura.                                       |
| `own_document`          | The issuer is this company; its own e-CF are not imported as vendor bills.         | El emisor es esta misma empresa; sus propios e-CF no se importan como facturas de proveedor. |
| `type_not_received`     | Type %(type)s is issued by the buyer, not by a supplier.                           | El tipo %(type)s lo emite el comprador, no un proveedor.                                     |
| `buyer_missing`         | The document does not state the buyer's RNC.                                       | El documento no indica el RNC del comprador.                                                 |
| `buyer_other_company`   | The buyer (RNC %(rnc)s) is another company of this database.                       | El comprador (RNC %(rnc)s) es otra empresa de esta base de datos.                            |
| (hint, R18.3)           | Upload it from a journal of %(company)s.                                           | Súbalo desde un diario de %(company)s.                                                       |
| `buyer_unknown`         | The buyer (RNC %(rnc)s) is not this company.                                       | El comprador (RNC %(rnc)s) no es esta empresa.                                               |
| `repeated`              | The same file appears earlier in this import.                                      | El mismo archivo aparece antes en esta importación.                                          |
| `already_received`      | This e-CF was already received; no other bill was created.                         | Este e-CF ya se había recibido; no se creó otra factura.                                     |
| `waiting_receipt`       | This same file reached the reception service and is waiting for its receipt there. | Este mismo archivo llegó al servicio de recepción y espera allí su acuse de recibo.          |
| `refused_before`        | The reception service already refused this same file: %(reason)s                   | El servicio de recepción ya rechazó este mismo archivo: %(reason)s                           |
| `duplicate_other_file`  | Another file with e-NCF %(encf)s of this supplier was already received.            | Ya se recibió otro archivo con el e-NCF %(encf)s de este proveedor.                          |
| `duplicate_manual_bill` | A bill entered by hand already has e-NCF %(encf)s of this supplier: %(bills)s      | Ya existe una factura registrada a mano con el e-NCF %(encf)s de este proveedor: %(bills)s   |
| `specification`         | The document does not follow DGII's format: %(detail)s                             | El documento no cumple el formato de la DGII: %(detail)s                                     |
| `signature`             | The digital signature is not valid: %(detail)s                                     | La firma digital no es válida: %(detail)s                                                    |
| `dgii_rejected`         | DGII rejected this e-CF (%(answer)s); it has no tax validity.                      | La DGII rechazó este e-CF (%(answer)s); no tiene validez fiscal.                             |
| `type32_refused`        | The company chose not to import consumer invoices (type 32).                       | La empresa eligió no importar facturas de consumo (tipo 32).                                 |
| `zip_invalid`           | The ZIP file is damaged or uses a format that is not supported.                    | El archivo ZIP está dañado o usa un formato no admitido.                                     |
| `zip_nested`            | A ZIP inside the ZIP is not opened.                                                | No se abre un ZIP que está dentro de otro ZIP.                                               |
| `zip_encrypted`         | The file is encrypted inside the ZIP and cannot be read.                           | El archivo está cifrado dentro del ZIP y no se puede leer.                                   |
| `zip_too_many`          | The ZIP holds more than 500 files.                                                 | El ZIP contiene más de 500 archivos.                                                         |
| `zip_too_large`         | The ZIP's content exceeds 100 MiB; this file was not read.                         | El contenido del ZIP supera 100 MiB; este archivo no se leyó.                                |
| `batch_limit`           | This import exceeds 500 files; this one was not processed.                         | Esta importación supera 500 archivos; este no se procesó.                                    |
| `daily_limit`           | The daily limit of files received by e-mail (%(limit)s) was reached.               | Se alcanzó el límite diario de archivos recibidos por correo (%(limit)s).                    |
| `queued`                | Queued                                                                             | En cola                                                                                      |
| `waiting_setting`       | Waiting for a setting: %(setting)s                                                 | En espera de configuración: %(setting)s                                                      |
| `imported`              | Imported                                                                           | Importado                                                                                    |
| `passed_on`             | Sent to the standard import                                                        | Enviado a la importación estándar                                                            |
| `ignored`               | Ignored (neither XML nor PDF)                                                      | Ignorado (no es XML ni PDF)                                                                  |
| `failed`                | The bill could not be created                                                      | No se pudo crear la factura                                                                  |

### Other texts

| Key                 | English                                                                                                                                                                                               | Spanish                                                                                                                                                                                                                       |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| switch (R2)         | Import suppliers' e-CF from files and e-mail                                                                                                                                                          | Importar e-CF de proveedores desde archivos y correo                                                                                                                                                                          |
| settings group      | Supplier e-CF import                                                                                                                                                                                  | Importación de e-CF de proveedores                                                                                                                                                                                            |
| daily limit (R3)    | Files per day from e-mail                                                                                                                                                                             | Archivos por día recibidos por correo                                                                                                                                                                                         |
| S1 name             | Consumer invoices (type 32) from suppliers                                                                                                                                                            | Facturas de consumo (tipo 32) de proveedores                                                                                                                                                                                  |
| S2 name             | Exchange rate of e-CF in another currency                                                                                                                                                             | Tasa de cambio de e-CF en otra moneda                                                                                                                                                                                         |
| S3 name             | e-CF rejected by DGII                                                                                                                                                                                 | e-CF rechazados por la DGII                                                                                                                                                                                                   |
| not chosen          | Not chosen yet                                                                                                                                                                                        | Aún no elegido                                                                                                                                                                                                                |
| chosen by           | Chosen by %(user)s on %(date)s                                                                                                                                                                        | Elegido por %(user)s el %(date)s                                                                                                                                                                                              |
| module default      | module default (Ley 32-23, Art. 20)                                                                                                                                                                   | valor del módulo (Ley 32-23, art. 20)                                                                                                                                                                                         |
| S2 warning          | With the company's rate, the bill's amounts in pesos, which the 606 reports, may differ from the amounts in pesos written in the e-CF.                                                                | Con la tasa de la empresa, los montos en pesos de la factura, que se reportan en el 606, pueden diferir de los montos en pesos escritos en el e-CF.                                                                           |
| menu (R48)          | e-CF imports                                                                                                                                                                                          | Importaciones de e-CF                                                                                                                                                                                                         |
| action              | Link to the existing bill                                                                                                                                                                             | Vincular a la factura existente                                                                                                                                                                                               |
| action              | Create bill                                                                                                                                                                                           | Crear factura                                                                                                                                                                                                                 |
| action              | Retry                                                                                                                                                                                                 | Reintentar                                                                                                                                                                                                                    |
| filter (R23)        | Imported                                                                                                                                                                                              | Importados                                                                                                                                                                                                                    |
| column (R23)        | Channel                                                                                                                                                                                               | Canal                                                                                                                                                                                                                         |
| channels            | Reception service / Upload / E-mail / Chatter                                                                                                                                                         | Servicio de recepción / Carga de archivo / Correo / Mensaje en la factura                                                                                                                                                     |
| `imported_upload`   | Imported from %(file)s by %(user)s (import %(batch)s).                                                                                                                                                | Importado desde %(file)s por %(user)s (importación %(batch)s).                                                                                                                                                                |
| `imported_email`    | Received by e-mail from %(sender)s, subject "%(subject)s" (import %(batch)s).                                                                                                                         | Recibido por correo de %(sender)s, asunto "%(subject)s" (importación %(batch)s).                                                                                                                                              |
| `no_receipt_banner` | Imported from a file: no receipt (ARECF) was sent to the supplier. Once DGII accepts it you can post the bill. If the supplier needs a receipt, ask it to deliver the e-CF to your reception service. | Importado desde un archivo: no se envió acuse de recibo (ARECF) al proveedor. Cuando la DGII lo acepte podrá contabilizar la factura. Si el proveedor necesita el acuse, pídale que envíe el e-CF a su servicio de recepción. |
| `unknown_sender`    | The sender %(sender)s is not a known address of this supplier.                                                                                                                                        | El remitente %(sender)s no es una dirección conocida de este proveedor.                                                                                                                                                       |
| `autopost_skipped`  | Automatic posting was skipped: a bill from an e-CF is posted only after review and DGII's acceptance.                                                                                                 | Se omitió la contabilización automática: una factura de un e-CF se contabiliza solo después de su revisión y de la aceptación de la DGII.                                                                                     |
| activity (R14.5)    | Review e-CF import                                                                                                                                                                                    | Revisar importación de e-CF                                                                                                                                                                                                   |
| activity (R36.3)    | Choose the e-CF import settings                                                                                                                                                                       | Elegir la configuración de importación de e-CF                                                                                                                                                                                |
| notification (R30)  | The e-CF import %(batch)s has finished: %(imported)s imported, %(refused)s refused.                                                                                                                   | La importación de e-CF %(batch)s terminó: %(imported)s importados, %(refused)s rechazados.                                                                                                                                    |

## Data

All names are ours. New fields on existing models are prefixed `l10n_do_ecf_imp_`.

**New models**

- _e-CF import batch_ (`l10n_do_ecf.import.batch`, with `mail.thread` and
  `mail.activity.mixin`): company, channel (`upload`/`email`), journal, user, sender
  address, subject, message id, created at, lines, counts per state (computed), and the
  e-mail draft it may remove (R14.4). Not deletable. (R14, R47, R48)
- _e-CF import line_ (`l10n_do_ecf.import.line`): batch, sequence, original name,
  container name, size, sha256, kind, state, reason code, reason message, supplier RNC,
  e-NCF, type, received record, bill, existing bills (many2many, R19, R21), paired line,
  stored file (`ir.attachment`, removed after 90 days for R51 states), error text
  (accountants only). Index on (sha256). (R11, R17–R22, R47)
- _e-CF import setting history_ (`l10n_do_ecf.import.setting_log`): company, setting
  (`type32`, `currency_rate`, `dgii_rejected`), old value, new value, user, time.
  Read-only, not deletable. (R36)

**Extended models**

- `l10n_do_ecf.received` (receiver): receipt verdict gains `imported`; new fields
  channel (`service`, `upload`, `email`, `chatter`), import line, importing user, sender
  address. Existing records get channel `service` at installation. (R22, R23, R26)
- `res.company`: import switch, daily e-mail limit, and for each legal setting its
  value, chosen-by user and chosen-at time. (R2, R3, R36–R39)
- `account.move`: nothing stored; the banner lines of R31 and R44 are computed from the
  linked record.
- `account.tax`: no new field. The two `l10n_do` "carried at cost" purchase taxes may
  get billing indicator 1 (R37).

**Shipped data:** scheduled action for queued lines, waiting lines, e-mail drafts to
remove and the 90-day purge; system parameters of R3; the S3 preset (R39).

## Acceptance tests

Common data, as in the receiver spec's tests (all fictional; the RNCs pass the Dominican
check-digit rule):

- company "Receptora Ficticia SRL", RNC `199009012`, e-CF issuing on, environment
  production, import switch on, receiver's tax mapping filled, purchase journal "Bills"
  with alias `facturas@receptora.example`, responsible user "Ana Ficticia";
- accounting manager "Marta Gerente"; invoicing user "Luis Cuentas";
- supplier partner "Suministros Ficticios SRL", `vat` `199009029`, e-mail
  `ventas@suministros.example`;
- second company "Otra Ficticia SRL", RNC `199009037`, import on, Luis has no access to
  it;
- an RNC that is no company: `199009045`;
- fixture **F31**: the receiver's F31 (type 31, `eNCF` `E310000000101`, `RNCEmisor`
  `199009029`, `RNCComprador` `199009012`, `FechaEmision` `10-11-2026`, items "Resma de
  papel" 10 × 250.00 indicator 1 goods and "Mantenimiento" 1 × 1000.00 indicator 4
  services, `TotalITBIS1` 450.00, `MontoTotal` 3950.00), file name
  `199009029E310000000101.xml`; **F31b**: the same with `eNCF` `E310000000102`;
  **F31c**: `E310000000103`;
- **P31**: a one-page PDF named `199009029E310000000101.pdf`;
- the fake DGII answers `codigo` 1 (accepted) unless a test says otherwise; S1 and S2
  are not chosen unless a test says so; S3 is `no_bill` (its preset).

Unless stated, uploads are made by Luis on "Bills", and after each test the fake
supplier approval service and DGII's approval endpoint have received **no** request
(R52, R54).

1. **(R6, R12, R13, R22–R24, R28, R31) Upload one e-CF.** Upload F31 → the action opens
   one draft `in_invoice` in "Bills" with exactly the content of receiver test 13
   (partner, `ref` E310000000101, date 2026-11-10, lines, untaxed 3500.00, ITBIS 450.00,
   total 3950.00, fiscal number E310000000101). One received record: verdict `imported`,
   channel `upload`, DGII status `accepted` after one call to the fake `consultaestado`,
   no ARECF attachment, XML attachment sha256 equal to the uploaded bytes. The chatter
   has `imported_upload` naming Luis; the banner has `no_receipt_banner`. The batch has
   one line `imported`.
2. **(R11, R31) XML and PDF together.** Upload F31 and P31 at once → one bill with both
   files attached; P31 is the main attachment; no other draft exists. Same with the PDF
   renamed `factura-E310000000101.pdf` (rule 2) and renamed `scan.pdf` (rule 3) → same
   result. Upload F31, F31b and `scan.pdf` → two e-CF bills and the PDF goes to
   Community (a third draft, empty, PDF attached), line `passed_on`.
3. **(R9, R10, R13) Mixed upload.** Upload F31, F31b and `otro.xml` containing
   `<Factura><Total>10</Total></Factura>` → two e-CF bills; `otro.xml` gets Community's
   draft (no lines, file attached), line `passed_on`; the action shows the list of the
   three drafts. Upload an `ACECF` document → no draft at all, line refused
   `dgii_other_document` with "Es un documento de la DGII (ACECF), no una factura.", and
   the action opens the batch.
4. **(R8, R30) ZIP.** Upload `lote.zip` holding F31, F31b, F31c, P31 and `nota.txt` →
   three bills; P31 attached to the F31 bill; `nota.txt` line `ignored`; the ZIP is
   attached to the batch.
5. **(R7, R14, R44) E-mail.** Deliver to `facturas@receptora.example` an e-mail from
   `ventas@suministros.example`, subject "Factura noviembre", with F31 and P31 → before
   the scheduled action: one batch, two lines `queued`, the e-mail draft exists, and the
   fake DGII got no call. Run the scheduled action → the e-mail draft now is the F31
   bill (same record id), with the e-mail in its chatter, the note `imported_email`,
   both files attached, partner "Suministros Ficticios SRL"; no `unknown_sender` line.
   Same e-mail from `alguien@otro.example` → same bill, partner still "Suministros
   Ficticios SRL" (not the sender), and the banner shows `unknown_sender` with
   `alguien@otro.example`; posting after DGII accepted works (not a review reason).
6. **(R14.4, R14.5) E-mail with only refused files.** An e-mail with F31 altered after
   signing (`MontoTotal` 3951.00) → after the scheduled action: no bill exists, the
   e-mail draft is deleted, the batch holds the message and the file, its line is
   refused `signature`, and "Ana Ficticia" has the activity "Revisar importación de
   e-CF" on the batch. An e-mail with only `otro.xml` → Community's draft stays (it is
   not an e-CF).
7. **(R19) Already received.** Deliver F31 to the reception service (receiver test 1)
   and run the receiver's scheduled action; then upload F31 and P31 → no new record or
   bill; line `already_received` linking the existing bill; P31 now attached to that
   bill. Upload them again → P31 is not attached a second time. Delete the draft bill
   (receiver R52), upload F31 → line `already_received` with "Create bill"; pressing it
   builds the bill.
8. **(R19, R17 step 7) Other duplicates.** (a) Upload F31 twice in one upload → one
   bill, second line `repeated`. (b) After test 1, upload F31 with item 2 at 1001.00
   (same e-NCF, re-signed) → refused `duplicate_other_file`. (c) A record of F31 with
   verdict `unanswered` (receiver test 9) → upload F31 → refused `waiting_receipt`. (d)
   A record of a file refused by the service with code 2 → upload the same bytes →
   refused `refused_before` naming the signature error.
9. **(R21) Hand-typed duplicate.** Luis types a draft bill for "Suministros Ficticios
   SRL", fiscal number `e31-0000000101` (saved as `E310000000101`), with two lines:
   2500.00 with "18% ITBIS" and 1000.00 with "ITBIS Exempt" (total 3950.00). Upload F31
   → refused `duplicate_manual_bill` listing that bill; no record. "Link to the existing
   bill" → one imported record whose bill is that bill; XML attached; lines unchanged;
   no `totals_mismatch`; DGII checked; the fiscal number is read-only. With the exempt
   line typed as 1010.00 instead → `totals_mismatch` lists, among others, `MontoExento`
   (bill 1010.00, document 1000.00) and `MontoTotal` (bill 3960.00, document 3950.00).
   With the same typed bill already posted → reasons recorded, the bill stays posted.
10. **(R18) Buyer.** (a) F31 with `RNCComprador` `199009045` → refused `buyer_unknown`
    "El comprador (RNC 199009045) no es esta empresa.". (b) With `RNCComprador`
    `199009037` uploaded by Luis → `buyer_other_company` without the company name;
    uploaded by Marta, who has access to both → the message adds "Súbalo desde un diario
    de Otra Ficticia SRL."; no record in either company. (c) Without `Comprador` →
    `buyer_missing`.
11. **(R17 steps 4, 5, 10, 11) Other refusals.** (a) A type-41 document addressed to the
    company → `type_not_received`. (b) A type-31 document with `RNCEmisor` `199009012` →
    `own_document`. (c) F31 with `MontoTotal` `abc` (re-signed) → `specification`, and
    the message contains the XSD message. (d) F31 altered after signing → `signature`.
    (e) F31 signed compactly then indented → imported, record flagged "signature
    verified after removing indentation" (receiver R13).
12. **(R40–R42) Hostile files.** (a) A file with
    `<!DOCTYPE ECF [<!ENTITY x SYSTEM "file:///etc/passwd">]>` → `unsafe_xml`; no line
    message or stored text contains file content from `/etc/passwd`. (b) A "billion
    laughs" file with root `ECF` → `unsafe_xml` within 2 seconds. (c) A 10 MiB + 1 byte
    XML → `too_large`, the parser is never called (mock). (d) A ZIP whose member `a.xml`
    expands to 200 MiB of spaces → that member `too_large`, and the counter shows at
    most 10 MiB + 1 byte read. (e) A ZIP holding `interno.zip` → `zip_nested`. (f) A
    member with the encryption flag → `zip_encrypted`. (g) A ZIP with 501 members →
    whole archive `zip_too_many`, no bill. (h) Twelve members of 9 MiB each → the
    twelfth is `zip_too_large` (100 MiB reached after eleven). (i) Random bytes named
    `x.zip` with the ZIP signature → `zip_invalid`. (j) 501 files in one upload → the
    501st is `batch_limit`.
13. **(R24, R39) DGII rejected.** Fake DGII answers `codigo` 2 with `estado` "Rechazado"
    → no bill; line refused `dgii_rejected` containing "Rechazado"; record DGII status
    `rejected`, bill state `not_applicable`. Marta sets S3 to `flag` → the history has
    one line (S3, `no_bill` → `flag`, Marta, time); upload F31b with the same answer → a
    bill with reason `dgii_rejected`, an activity for "Ana Ficticia", posting refused.
14. **(R24, R25, R30) DGII unavailable.** The fake DGII times out. Upload F31, F31b and
    F31c → exactly one call reached the fake DGII; three bills, each with DGII status
    `pending` and next check at its `received_at` + 60 seconds; the upload returned
    within 15 seconds (one 10-second timeout). Run the scheduled action at
    `received_at` + 1 minute with the fake answering accepted → all three `accepted`.
    With the company's DGII offline mode on → no call at all, three `pending` bills. In
    certification → no call, `not_checkable`, bills marked "test environment".
15. **(R30) Inline limit.** Upload twelve distinct type-31 e-CF → the action opens the
    batch: ten lines `imported`, two `queued`. Run the scheduled action → twelve bills,
    and Luis has the inbox notification "La importación de e-CF … terminó: 12
    importados, 0 rechazados."
16. **(R36, R37) Type 32.** Fixture F32: type 32, `eNCF` `E320000000201`, supplier
    199009029, `RNCComprador` 199009012, `FechaEmision` 12-11-2026, one goods item 1 ×
    1000.00 indicator 1, `TotalITBIS1` 180.00, `MontoTotal` 1180.00. (a) S1 not chosen →
    line `waiting_setting` "En espera de configuración: Facturas de consumo (tipo 32) de
    proveedores", no record, no bill; Marta has the activity "Elegir la configuración de
    importación de e-CF"; a second type-32 upload the same day creates no second
    activity. (b) Marta chooses `cost` → the settings show "Elegido por Marta Gerente el
    …", the history has one line; the scheduled action builds the bill: tax "18% Cost
    Good" (`tax_18_property_cost`), total 1180.00, no `totals_mismatch`. Once DGII
    accepts and the bill is posted, the 606 row of `E320000000201` has field 14 (ITBIS
    llevado al costo) 180.00 and field 15 (ITBIS por adelantar) 0.00. (c) With `credit`
    → tax "18% ITBIS", 606 field 15 = 180.00. (d) With `refuse` → `type32_refused`. (e)
    A type-34 note on `E320000000201` follows the same choice. (f) Changing S1 from
    `cost` to `credit` leaves the bill of (b) unchanged.
17. **(R36, R38) Other currency.** The receiver's USD document (receiver test 16:
    `TipoCambio` 60.5000, item 100.00 USD indicator 1, `MontoTotalOtraMoneda` 118.00,
    DOP total 7139.00), and a company rate of 59.0000 DOP per USD on 2026-11-10. (a) S2
    not chosen → `waiting_setting`. (b) `document` → bill in USD, total 118.00,
    `invoice_currency_rate` 1/60.5, DOP total 7139.00. (c) `company` → bill in USD,
    total 118.00, rate 1/59.0, DOP total 6962.00, no `totals_mismatch`. (d) A document
    in `HTG` with HTG inactive → no waiting: DOP bill with `currency_unknown` (receiver
    R37).
18. **(R29, R32) Notes.** (a) After test 1, a type-34 `E340000000005` with
    `NCFModificado` E310000000101 → `in_refund` with `reversed_entry_id` = the bill of
    test 1. (b) A hand-typed bill of the supplier with fiscal number `B0100000050`; a
    type-34 `E340000000006` with `NCFModificado` `B0100000050` → linked to it. (c) Two
    such hand-typed bills → `reference_not_found` listing both. (d) A type-33
    `E330000000007` on E310000000101 → `in_invoice` with `debit_origin_id` set. (e) A
    type-46 document without `Comprador` → `buyer_missing`.
19. **(R16) Auto-post.** Company auto-post on and the supplier set to "always" → after
    test 1 the bill is a draft and its chatter has `autopost_skipped`; the upload did
    not raise.
20. **(R15) File posted on a bill.** Luis posts F31 in the chatter of an empty draft
    vendor bill → that bill becomes the F31 bill. Posting F31b on a bill that has lines
    → chatter note with Community's "already contains lines" reason; no record.
21. **(R26) Delivery after import.** After test 1, the supplier posts F31 to the
    reception service → HTTP 200, ARECF `Estado` 0; the imported record now has an ARECF
    and verdict `received`, channel still `upload`; still one bill. Posting F31 with
    item 2 at 1001.00 instead → ARECF code 3.
22. **(R20) Race.** Two transactions import F31 at the same time → one record and one
    bill; the other line is `already_received`.
23. **(R43) Daily limit.** Limit set to 3; an e-mail with F31, F31b, F31c and a fourth
    e-CF → three bills, the fourth line refused `daily_limit`. An upload of a fifth the
    same day → imported (uploads do not count).
24. **(R4, R49, R50) Rights.** Luis cannot change the switch, S1–S3 or the limit (access
    error through the ORM). A user of "Otra Ficticia SRL" only cannot read the batches
    of test 1. A user without `account.group_account_invoice` cannot upload.
25. **(R5) Import off.** Switch off, upload F31 → Community's behaviour: one draft with
    no lines and the XML attached; no batch, no record.
26. **(R46) Isolation.** A mocked error while building the second of three bills → lines
    1 and 3 `imported`, line 2 `failed` with the error text visible to Luis's manager;
    "Retry" after removing the mock → imported.
27. **(R51) Purge.** A refused line's stored file is removed by the scheduled action 91
    days after the batch; name, size, sha256 and reason stay.
28. **(R52, R53) Approval after import.** After test 1, "Approve commercially" (receiver
    R53) on the imported record → one ACECF sent to the fake supplier service and to the
    fake DGII, as in receiver test 25. Before that action, no request reached either.
29. **(texts table) Spanish.** With Spanish installed and Luis's language `es_DO` or
    `es`, the batch of test 12 shows the Spanish messages of the texts table, and the
    banner of test 1 shows the Spanish `no_receipt_banner`.

One browser tour covers the journey of tests 2 and 10: open Vendors › Bills, upload F31,
P31 and a refused file, see the batch with one `imported` and one refused line and its
Spanish reason, open the bill from the batch, see the PDF preview and the banner.

## Integrations

No new external protocol. The only outbound call is DGII's e-CF status query
(`consultaestado`), made through `l10n_do_ecf_receiver` (receiver R30, Integrations),
with DGII's authentication (issuer R45). Inbound e-mail uses Community's mail gateway.
ZIP archives follow the format `zipfile` reads (PKWARE APPNOTE).

## Out of scope

- Reading PDFs, QR codes or scans (survey items T2, T3, T8). A PDF is only paired and
  attached.
- Sending a receipt (ARECF) later, or any automatic commercial approval (R52).
- Calling DGII's public check URL of the QR code.
- Moving files to another company of the database (R18).
- Fetching XML from suppliers' portals or mailboxes; setting up incoming mail servers.
- RFCE consumer summaries and the company's own e-CF (issuer spec).
- Changing how the reception service treats type 32 and other currencies (Q1).
- Choosing withholding taxes from declared amounts (receiver R41).

## Open questions

Each has the default this spec takes until the maintainer decides. They are also in the
PR's questions.

- **Q1. Should S1 and S2 also apply to e-CF delivered through the reception service?**
  The receiver builds type-32 bills with the normal mapping and uses the document's rate
  (receiver R36, R37), without a choice. Default: the settings apply to imports only; a
  follow-up issue can extend them to the receiver.
- **Q2. Reference lookup in hand-typed bills (R32) for the reception service too?**
  Default: imports only, so the receiver's behaviour does not change in this issue.
- **Q3. Commercial approval of an imported e-CF.** DGII's receipt format describes the
  receipt as coming before the approval; an imported e-CF has no receipt. No public
  source says whether DGII or the supplier refuses an approval without one. Default: the
  receiver's approval actions stay available (R53); a refusal is shown as receiver R55
  already does.
- **Q4. Inline limits.** Default: 10 e-CF and 60 seconds per upload, 10-second timeout,
  2,000 e-mail files per day, ZIP 25 MiB / 500 members / 100 MiB. All are our design.
- **Q5. Import without the reception service.** Default: allowed when issuing is on
  (R2). Alternative: require the receiver's reception switch.
- **Q6. Hand-typed duplicates.** Default: refuse and offer a manual "Link to the
  existing bill" (R21). Alternative: link automatically when exactly one bill matches.
- **Q7. Module-name register.** `standards/naming.md` rule 5 asks to add
  `l10n_do_ecf_receiver_import` to `docs/module-names.md`; a spec session may write only
  spec files, so the implementation PR should add it.
