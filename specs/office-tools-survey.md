---
module: office-tools-survey
status: ready
spec_session: 8c10dfbe-81b6-4f77-b6f3-4aaac4e199c7
date: 2026-12-31
---

# Survey: office tools for Odoo Community 19.0: signing, document storage and vendor bill reading

## Purpose

Companies leaving Odoo Enterprise lose three office tools that small and medium
businesses use every day: signing documents online, a shared document store, and reading
vendor bills from PDFs, photos and emails. This survey finds what Community 19.0 and OCA
already cover, says how ready each OCA module is for 19.0, and ranks what we would need
to port or build. For Dominican companies it covers two more things. First, what Law
126-02 and its rules say about simple and certified electronic signatures. Second, when
a bill needs to be read at all, given that suppliers' e-CF reach us as exact XML through
`l10n_do_ecf_receiver`. Knowledge base, spreadsheets and approvals are covered only
briefly: does OCA cover them on 19.0 or not. The maintainer uses this survey to plan
work. An implementation session uses it to add a profile to `distribution/`. Each ranked
item (T1–T11) may become its own issue.

This is a survey, not a module spec. Sections 1–7 are findings. The numbered
requirements (R1–R14) cover what an implementation session builds from them: the profile
and catalogue entries, the checks on them, and the follow-up issues.

### Conventions

This survey uses the conventions of `specs/oca-replacements.md` ("Conventions"),
unchanged:

- **Usage**: our judgement of how widely a typical small or medium Dominican business
  uses the feature. **H** means most such companies, **M** some, **L** few.
- **19.0 status**: _released_ (on OCA's `19.0` branch and on PyPI with a 19.0 version),
  _PR #n_ (a 19.0 migration PR is open, and 18.0 is released), _18.0 only_, or _older_.
- **Last activity**: the date of the last commit on `19.0` that touched the module, or
  for PR-only modules the date of the PR's last commit.
- **Maintainers**: the manifest's `maintainers` key. "—" means none, so the repository's
  OCA team maintains the module.
- **Licence**: the manifest's `license`.

Further conventions for this survey:

- Each table says whether a fact was **checked** (read in a source listed in
  `specs/_sources/office-tools-survey.md`) or **inferred** (our reading). Anything not
  marked is checked.
- "(our design)" marks a choice that no source prescribes.
- Data is as of **2026-12-31**. The OCA commits, PR heads and PyPI versions it was read
  from are in sources §3–§4.

### What this survey does not repeat

- `specs/oca-replacements.md` already covers vendor bill digitisation (its A15),
  editable spreadsheets (A21, `spreadsheet_oca` and `spreadsheet_dashboard_oca`, both
  pinned in `do-accounting`) and the profiles `do-accounting`, `inventory`, `sales` and
  `website`. Its method is reused here: the editions page, Odoo's public 19.0 user
  documentation for _what a feature does_, and Community 19.0 source.
- `l10n_do_ecf_receiver` (in this repository, `specs/l10n_do_ecf_receiver.md`) already
  receives suppliers' signed e-CF XML through DGII's reception protocol, answers with
  the receipt, checks DGII's status and builds draft vendor bills. Its spec leaves two
  things out of scope: importing an e-CF by hand (file upload or e-mail alias), and
  printed representations from non-electronic suppliers. §3.3 says what remains.
- `l10n_do_ecf` (issuer spec R83–R84) defines the QR code on the printed e-CF. §3.3
  reuses that definition.

### How "Enterprise-only" was established

1. **Editions page** (sources §1.1). It marks these Community ✗ / Enterprise ✓:
   _Documents_, _Spreadsheet_ (as a sub-item of Documents), _Sign_, _Approvals_,
   _Knowledge_, "Vendor Bill OCR" (inside Accounting), and "Expense Digitalization
   (OCR)". Checked.
2. **Community 19.0 source** (sources §2):
   - `base/data/ir_module_module.xml` lists `sign` and `knowledge` as apps that are not
     in Community: they are marked to buy and carry the OEEL-1 licence.
   - Community's accounting settings screen renders "Document Digitization" as an
     upgrade toggle that installs a module absent from Community.
   - Expenses settings offer "Send bills to OCR to generate expenses" in the same way.

   Checked.

3. **Odoo's 19.0 user documentation** (sources §1.2), read for _what each feature does_:
   the Sign pages, Documents, Document digitization, Knowledge, Approvals and
   Spreadsheet. The digitization page says reading a bill is a paid in-app service at
   one credit per document, sent to Odoo's servers. Checked.

No Enterprise source, instance, screenshot or remembered internal was used. Features are
described in our own words. Enterprise technical names appear only where Community's own
code names them (`sign`, `knowledge`), so that `standards/naming.md` rule 2 can be
checked.

### Already in Community 19.0 (checked in source, sources §2)

- **Signing quotations online**: the `sale` portal lets the customer sign a quotation by
  drawing, typing or uploading a signature. Community keeps the signature image, the
  signer's name and the time on the order, and can confirm the order on signature
  (company setting).
- **Attachments outside the database**: by default Community stores every attachment's
  bytes in a filestore on disk, not in PostgreSQL (`ir_attachment.location` defaults to
  `file`).
- **Attachments in a vendor's cloud**: `cloud_storage` plus `cloud_storage_azure` or
  `cloud_storage_google` (LGPL-3). Files that users upload from the web client above a
  size limit go to Azure Blob or Google Cloud Storage and are served through signed
  URLs. This sends files to a third party.
- **Search inside files**: `attachment_indexation` extracts text from PDF, DOCX, XLSX,
  PPTX and ODF attachments into the attachment's indexed content, and the attachment
  search can filter on it. PDF indexing needs the `pdfminer.six` library. **That library
  is not in the CI image or in `distribution/requirements.txt`** (checked 2026-12-31),
  so today PDFs are not indexed.
- **Vendor bills from files and e-mail**: each purchase journal has an upload button and
  an e-mail alias. Every PDF or XML attachment becomes a draft vendor bill with the file
  attached. Embedded structured invoices (UBL, CII, Factur-X) are decoded by
  `account_edi_ubl_cii` (auto-installed). A PDF without embedded XML gives an empty
  draft bill with the PDF attached. Nothing reads the PDF.
- **Spreadsheet engine and read-only dashboards**: `spreadsheet`,
  `spreadsheet_dashboard_*`.

## 1. Document signing

### 1.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                                                | Usage | Community 19.0                                         | OCA / other cover                                                                                                                                                                                        | Gaps against the feature                                                                                                                                                                                                                                                                                                                    |
| --- | ------------------------------------------------------------------------------------------------------------------ | ----- | ------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| G1  | Templates: a PDF with fields placed on pages, each field assigned to a signer role                                 | M     | no                                                     | `sign_oca` (released): templates with fields placed by right-click, roles that pick the partner from the linked record (fixed, default or expression), optional link to a model                          | Field types are only text, signature and checkbox: no initials, date, selection, radio or stamp. Auto-fill is limited to the signer's name, e-mail and phone (checked in `sign_oca` data).                                                                                                                                                  |
| G2  | Send a one-off document or a template to several signers                                                           | M     | no                                                     | `sign_oca`: request from a template or a PDF, and "Sign from template" on any list or form view to create one request per selected record                                                                | Covered.                                                                                                                                                                                                                                                                                                                                    |
| G3  | Signing order (signer 2 gets the link only after signer 1 signs)                                                   | M     | no                                                     | none                                                                                                                                                                                                     | `sign_oca` e-mails every signer at the same time when the request is sent (checked in `action_send`). **Gap**: T4.                                                                                                                                                                                                                          |
| G4  | Sign by link without an account                                                                                    | H     | only for quotations                                    | `sign_oca`: each signer gets a tokenised link (`/sign_oca/document/<id>/<token>`); portal users also see their requests in the portal                                                                    | Covered. The link does not expire (G6).                                                                                                                                                                                                                                                                                                     |
| G5  | Evidence trail: who did what and when, from where, proof the document did not change, and a completion certificate | H     | quotations: chatter message and signature image only   | `sign_oca`: a log of create, send, view, sign, field edits, configure and cancel, each with the user, time and IP; optional geolocation; a hash chain over signers; a PDF "signature certificate" report | Weak points (checked in code): the document hash is **SHA-1** of the PDF after each signature; there is no hash of the original document and no user agent; there is no explicit consent step; there is no seal on the PDF itself, so the proof stays inside the database; there is no time stamp. **Gap**: T4 (trail, consent), T9 (seal). |
| G6  | Reminders and expiry of a request                                                                                  | M     | no                                                     | none                                                                                                                                                                                                     | `sign_oca` has no scheduled job (checked). **Gap**: T4.                                                                                                                                                                                                                                                                                     |
| G7  | Extra signer checks beyond the link: one-time code by e-mail or SMS                                                | M     | no                                                     | none (`sign_oca` ROADMAP mentions OTP)                                                                                                                                                                   | **Gap**: T4 (code by e-mail; SMS optional through Community `sms`, which is a paid Odoo service, so it is off by default).                                                                                                                                                                                                                  |
| G8  | Certificate-based signature or seal on the PDF (PAdES), optionally time-stamped                                    | L     | no                                                     | `report_qweb_signer` (reporting-engine) signs _generated reports_ with a PKCS#12 file: 18.0 only, PR #1201                                                                                               | Nothing seals a signed `sign_oca` document. **Gap**: T9.                                                                                                                                                                                                                                                                                    |
| G9  | Sign quotations online                                                                                             | H     | **yes** (`sale` portal signature, confirms on signing) | —                                                                                                                                                                                                        | Covered by Community. The evidence is the signature image, the name, the time and a chatter line: no IP and no hash (checked in `sale_order.py`). Good enough for routine quotations _(our judgement)_. Use `sign_oca` (G1–G5) when a quotation needs a full trail.                                                                         |
| G10 | Sign contracts linked to a record (OCA `contract`, `agreement`)                                                    | M     | no                                                     | `sign_oca` "Sign from template" works on any model, and the request keeps a reference to the record; `agreement_sign_oca` PR #180                                                                        | The record is not updated when signing completes (for example, a contract's state or a "signed on" date). Not ranked: wait for PR #180, and use the generic action meanwhile.                                                                                                                                                               |
| G11 | Send each party a copy of the signed document                                                                      | H     | quotations: portal PDF                                 | `sign_oca`: company setting to e-mail the final PDF to all signers                                                                                                                                       | Covered. The completion certificate is not attached automatically (T4).                                                                                                                                                                                                                                                                     |
| G12 | Template access by group, default terms in request e-mails, tags on requests                                       | L     | no                                                     | none                                                                                                                                                                                                     | Not ranked.                                                                                                                                                                                                                                                                                                                                 |

### 1.2 OCA module facts (signing)

| Module                  | Repository       | 19.0 status         | Licence | Maintainers      | Last activity | Notes                                                                              |
| ----------------------- | ---------------- | ------------------- | ------- | ---------------- | ------------- | ---------------------------------------------------------------------------------- |
| `sign_oca`              | sign             | released 19.0.1.1.0 | AGPL-3  | etobella         | 2026-12-26    | Depends on `portal` only. Five open 19.0 PRs (fixes and forward ports, #171–#181). |
| `agreement_sign_oca`    | sign             | PR #180             | AGPL-3  | miquelalzanillas | 2026-12-10    | Needs `agreement` (released 19.0.2.3.0, Beta).                                     |
| `crm_sign_oca`          | sign             | 18.0 only           | AGPL-3  | —                | —             | Sign from leads.                                                                   |
| `project_task_sign_oca` | sign             | 18.0 only           | AGPL-3  | WesleyOliveira98 | —             | Sign from tasks.                                                                   |
| `maintenance_sign_oca`  | sign             | older (17.0)        | AGPL-3  | —                | —             | Sign from equipment.                                                               |
| `report_qweb_signer`    | reporting-engine | PR #1201            | AGPL-3  | —                | 2026-09-23    | Signs generated PDF reports with a PKCS#12 certificate; not linked to `sign_oca`.  |

### 1.3 Dominican law on electronic signatures

Sources: sources §5 (Ley 126-02 from DGII's site, Decreto 335-03, INDOTEL Res. 067-2025
and its predecessor Res. 071-19, Ley 32-23, and INDOTEL's public lists). All of it is
paraphrased. **This is not legal advice.** Odoo's own page on the Dominican Republic
(sources §1.2) was read only to find the official URL of the law. Nothing else from it
is used.

**What the texts say (checked, article by article):**

1. **No discrimination**: a document or contract cannot be denied effect, validity or
   binding force just because it is electronic (Ley 126-02 Arts. 4, 13, 14; Res.
   067-2025 Art. 28). Unless the parties agreed otherwise, an offer and its acceptance
   may be exchanged electronically (Ley 126-02 Art. 13).
2. **Evidence**: electronic documents are admissible in court. They have the probative
   force of a private signed act (_acto bajo firma privada_) (Ley 126-02 Art. 9). Their
   weight depends on how reliably they were created, kept and protected from change, and
   on how the author is identified (Art. 10).
3. **Where a law requires a signature**, only a _digital_ signature that meets the law's
   requirements satisfies it (Art. 6). A digital signature has the force of a
   handwritten one when it is unique to the signer, verifiable, under the signer's sole
   control, bound to the data so that any change invalidates it, and compliant with the
   regulations (Art. 31).
4. **Simple electronic signature** (_firma electrónica_): any electronic identification
   the parties **agree** to use that falls short of a digital signature (Decreto 335-03
   Art. 1.17). Parties may agree to use it (Art. 87). Res. 067-2025 Art. 8 renames it
   _Firma Electrónica Simple_, still subject to the parties' agreement.
5. **Three levels** (Res. 067-2025, aligned with the EU model): simple, advanced and
   qualified. The law's _firma digital_ corresponds to the advanced level (Art. 7), and
   _firma digital segura_ to the qualified level (Arts. 9–10). Simple and advanced
   signatures cannot be refused effect or admission as evidence. **But only the
   qualified signature counts as equal to a handwritten one** (Arts. 10, 12.1, 29).
6. **A qualified signature** needs a certificate from an entity INDOTEL has authorised.
   The entity must check the signer's identity in person (Decreto 335-03 Art. 31). The
   signature must be made with a qualified creation device (Res. 067-2025 Arts. 6, 9).
   Only a qualified provider may hold signing keys on the signer's behalf (remote
   signing, Art. 16). Qualified signatures use the XAdES, CAdES or PAdES formats (Art.
   35.5).
7. **Presumption of intent**: once a signature that follows the regulations' procedure
   is attached, the signer is presumed to intend to be bound (Ley 126-02 Arts. 33–34).
   INDOTEL's 2019 norm said that this presumption applies only at the qualified level.
   That norm has since been repealed (point 4 of the lawyer list below).
8. **Origin of an unsigned message** is presumed when the recipient applied a checking
   procedure agreed beforehand with the sender (Ley 126-02 Art. 17).
9. **Time stamps** cannot be refused effect. Only a _qualified_ time stamp carries a
   presumption that its date and time are correct and that the data is intact (Res.
   067-2025 Arts. 24–25).
10. **Retention**: keep the document in its original format (or one shown to reproduce
    it exactly), accessible for later consultation, with its origin, destination and
    sending and receipt times (Ley 126-02 Art. 11). How long to keep it is set by the
    rules for each kind of transaction (Decreto 335-03 Art. 88).
11. **Exclusions in the law itself** are only two: obligations under international
    treaties, and warnings that other laws require to be printed on products (Ley 126-02
    Art. 1). Wills, real estate and notarial acts are **not** excluded by this law; any
    such limit would come from other laws (point 4 of the lawyer list).
12. **e-CF are separate**: Ley 32-23 Art. 6 requires e-CF to be signed with a
    certificate from an INDOTEL-authorised entity. `l10n_do_ecf` does this. A document
    signing module must not try to sign e-CF.
13. **Providers** (INDOTEL's public lists on 2026-12-31):
    - eight authorised certification entities;
    - seven electronic-signature providers. Their certificates do not have the legal
      value of a digital signature (Decreto 335-03 Art. 6);
    - three registration units: DGII, Banreservas and DGA.

    Names are in sources §5. Several entries show an authorisation date that has already
    passed while the page says "in force". Their status is not confirmed.

**What this means for the suite (our inference):** a simple-signature tool such as
`sign_oca` has legal effect in the Dominican Republic and its documents are admissible.
How much they weigh as evidence depends on the trail (point 2). It rests on the parties'
agreement (point 4). So the tool should record an explicit consent and keep a strong
evidence trail (T4). Where a law requires a signature, or the parties want the strongest
standing, the signer needs a qualified certificate from an authorised entity. Our module
can at most carry a PAdES seal made with a certificate the company already holds (T9).
It cannot make a signature qualified by itself.

**Needs a lawyer's reading** (the texts do not settle these):

1. Whether a drawn or typed signature, together with an e-mailed link, a one-time code
   and the evidence trail, gives a quotation or sales contract the force of a private
   signed act. Art. 9 speaks of documents in general, while Art. 6 asks for a _digital_
   signature where a law requires a signature. It is also not stated who must prove what
   when a signer denies signing.
2. Whether the "agreement between the parties" behind a simple signature (Decreto 335-03
   Arts. 1.17 and 87; Res. 067-2025 Art. 8) needs a framework agreement made beforehand,
   or whether accepting the terms inside the signing flow is enough. This matters for
   one-off customers who sign by link.
3. Civil Code formalities: duplicate originals for two-sided contracts, and handwritten
   amounts on unilateral promises. Do they apply to electronic contracts? The Civil Code
   was not read.
4. Acts governed by other laws:
   - wills, real-estate transfers, family acts, guarantees, powers of attorney and
     notarial acts;
   - labour documents under the Labour Code;
   - consumer contracts under Ley 358-05 (Ley 126-02 Art. 62 keeps consumer rules in
     force).

   None of these laws was read.

5. Retention periods by document type. Decreto 335-03 Art. 88 defers to the rules for
   each subject. INDOTEL cited a 10-year DGII rule as an example, but that rule itself
   was not read.
6. Whether INDOTEL's 2019 reading, that the presumption of Arts. 33–34 applies only to
   qualified signatures, still holds now that Res. 067-2025 has repealed that norm.
7. Personal data in the evidence trail (IP address, location, device) under Ley 172-13.
   Not read.
8. Recognition of foreign qualified certificates (Res. 067-2025 Art. 11; Decreto 335-03
   Art. 38).
9. Later laws that we could not confirm from a primary text:
   - Ley 339-22 (digital means in court proceedings): its official PDF answered HTTP
     403, so we stopped;
   - a reported "Ley 87-26";
   - a reported 2026 INDOTEL resolution on notarial signatures.
10. Whether a company may use its DGII tax certificate (the one that signs its e-CF) to
    seal contracts (T9, Q4).

## 2. Document storage

### 2.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                     | Usage | Community 19.0                                                                                                                                                           | OCA / other cover                                                                                                                                                                                                                                                                          | Gaps against the feature                                                                                              |
| --- | --------------------------------------------------------------------------------------- | ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------- |
| D1  | Folders and sub-folders with access by group (read, create, edit, delete), inherited    | H     | no                                                                                                                                                                       | `dms` (released, LGPL-3): root and sub-directories, access groups with create/write/unlink rights (read implied), inheritance from the parent, starred folders                                                                                                                             | Covered. No personal "my files" space and no "shared with me" view _(inferred from the models: no owner-based rule)_. |
| D2  | Tags to classify and filter files                                                       | M     | no                                                                                                                                                                       | `dms`: tags grouped in categories, on directories and files                                                                                                                                                                                                                                | Covered.                                                                                                              |
| D3  | Versions of a file (keep, list, download and restore earlier contents)                  | M     | no                                                                                                                                                                       | none on 19.0. `dms` has lock/unlock and a SHA-1 checksum, but replacing the content overwrites it (checked: no version model)                                                                                                                                                              | **Gap**: T10.                                                                                                         |
| D4  | Share by link, also with people who have no account; portal access                      | M     | attachments only through record access                                                                                                                                   | `dms`: a "Share" action gives a tokenised link to a directory or file; portal users in an access group see their directories in the portal                                                                                                                                                 | No expiry date on a link, and no per-person viewer or editor invitation. Not ranked (L).                              |
| D5  | Documents of a record (a partner's, an invoice's) and attaching stored files to records | H     | chatter attachments                                                                                                                                                      | `dms` storage type "attachment": a record's attachments appear as DMS files in a folder per record, optionally with the record's access rules; `dms_field` (PR #576) embeds a record's folder in its form; `mail_attach_existing_attachment` (released) reuses a record's files in e-mails | `dms_field` is not released. **Port**: T5.                                                                            |
| D6  | Search inside files (full text)                                                         | M     | **partly**: `attachment_indexation` indexes attachment content, which the attachment search can filter on (PDF only with `pdfminer.six`, which is missing from our lock) | `dms` has no content search (checked: no use of indexed content). Files kept as attachments are indexed by Community, but the DMS search does not look at that text                                                                                                                        | **Gap**: T6 (search) and R5 (add `pdfminer.six`). Scans have no text layer: T8.                                       |
| D7  | Store files outside the database, including object storage the company runs itself      | H     | **yes** for local disk (filestore); `cloud_storage` for Azure or Google (vendor clouds)                                                                                  | `fs_attachment` + `fs_attachment_s3` (released, AGPL-3): put attachments on any S3-compatible store, including a self-hosted one; `dms` storage types "file" (filesystem) and "attachment"                                                                                                 | Covered. For privacy, prefer the filestore or a self-hosted S3 store over `cloud_storage` _(our judgement)_.          |
| D8  | E-mail files into a folder                                                              | M     | journal aliases only (bills)                                                                                                                                             | `dms`: an alias per directory that stores the attachments as files or as a sub-folder per e-mail                                                                                                                                                                                           | Covered.                                                                                                              |
| D9  | Turn a stored document into a vendor bill, a task or another record                     | M     | bills from uploads and e-mail aliases                                                                                                                                    | `dms_action` (server actions as buttons on DMS files): 17.0 only                                                                                                                                                                                                                           | **Gap**: T7 (port `dms_action`, and add a "Create vendor bill" action that feeds §3's pipeline).                      |
| D10 | Lock a file; trash with automatic deletion after a delay                                | L     | no                                                                                                                                                                       | `dms`: lock/unlock; archive (no delayed purge)                                                                                                                                                                                                                                             | Not ranked.                                                                                                           |
| D11 | Preview files                                                                           | M     | attachment viewer in the chatter                                                                                                                                         | `dms`: preview of images and PDFs in the file form and kanban; `dms_preview_pane` (new module, PR #483); `attachment_preview` PR #588 / #671                                                                                                                                               | Covered for common types.                                                                                             |
| D12 | Split or merge PDFs; ask someone to upload a missing file by a date                     | L     | no                                                                                                                                                                       | none                                                                                                                                                                                                                                                                                       | Not ranked.                                                                                                           |
| D13 | Download several files as one ZIP; keep links (URLs) as documents                       | L     | no                                                                                                                                                                       | `attachment_zipped_download`, `document_url` (released)                                                                                                                                                                                                                                    | Covered.                                                                                                              |

### 2.2 OCA module facts (documents and storage)

| Module                                       | Repository   | 19.0 status          | Licence | Maintainers  | Last activity | Notes                                                                      |
| -------------------------------------------- | ------------ | -------------------- | ------- | ------------ | ------------- | -------------------------------------------------------------------------- |
| `dms`                                        | dms          | released 19.0.1.3.1  | LGPL-3  | —            | 2026-12-15    | Only module on the 19.0 branch. Storage types: database, attachment, file. |
| `dms_field`                                  | dms          | PR #576 (also #486)  | LGPL-3  | CarlosRoca13 | 2026-12-24    | Folder per record, shown inside the record's form.                         |
| `dms_user_role`                              | dms          | PR #488              | AGPL-3  | victoralmau  | 2026-09-08    | Access groups from user roles.                                             |
| `dms_auto_classification`                    | dms          | 18.0 only            | AGPL-3  | victoralmau  | —             | Sort files from a ZIP into folders by rules.                               |
| `dms_action`                                 | dms          | older (17.0)         | AGPL-3  | —            | —             | Server actions as buttons on files.                                        |
| `dms_attachment_link`                        | dms          | older (17.0)         | AGPL-3  | —            | —             | Wizard to attach a DMS file to a record.                                   |
| `dms_storage`                                | dms          | older (17.0)         | AGPL-3  | —            | —             | DMS files on OCA storage backends.                                         |
| `dms_preview_pane`                           | dms          | PR #483 (new module) | —       | —            | 2026-09-07    | Side preview in list and kanban views. Licence not read.                   |
| `fs_storage`                                 | storage      | released 19.0.1.1.3  | LGPL-3  | —            | 2026-12-08    | Beta. Needs `fsspec`.                                                      |
| `fs_attachment`                              | storage      | released 19.0.1.1.12 | AGPL-3  | lmignon      | 2026-12-16    | Beta. Needs `fsspec`, `python-slugify`.                                    |
| `fs_attachment_s3`                           | storage      | released 19.0.1.2.1  | AGPL-3  | lmignon      | 2026-09-25    | Needs `fsspec[s3]` (`s3fs`).                                               |
| `fs_folder`                                  | storage      | released 19.0.1.0.0  | LGPL-3  | lmignon      | 2026-10-01    | Browse a storage folder from a record. Not recommended (overlaps `dms`).   |
| `attachment_zipped_download`                 | knowledge    | released 19.0.1.0.0  | AGPL-3  | —            | 2026-06-26    |                                                                            |
| `document_url`                               | knowledge    | released 19.0.1.0.0  | AGPL-3  | —            | 2026-11-11    |                                                                            |
| `attachment_preview`                         | knowledge    | PR #588, #671        | AGPL-3  | —            | 2026-11-15    |                                                                            |
| `attachment_category`                        | knowledge    | PR #637              | AGPL-3  | —            | 2026-08-25    | No 18.0 release on PyPI.                                                   |
| `mail_attach_existing_attachment`            | mail         | released 19.0.1.0.0  | AGPL-3  | —            | 2026-07-14    |                                                                            |
| `attachment_unindex_content`                 | server-tools | released 19.0.1.0.1  | AGPL-3  | —            | 2026-10-27    | Turns indexing **off**. Must not be combined with D6 (R7).                 |
| `attachment_queue`, `attachment_synchronize` | server-tools | PR #3614, #3615      | AGPL-3  | —            | 2026-11-20    | Process files dropped in storages. Not needed here.                        |
| `document_quick_access`                      | server-ux    | released 19.0.1.0.0  | AGPL-3  | —            | 2026-09-07    | Open a record by scanning its QR code. Not needed here.                    |

## 3. Vendor bill reading

### 3.1 Feature map _(usage: our judgement)_

| #   | Feature (our words)                                                                  | Usage | Community 19.0                                                    | OCA / other cover                                                                                                                                                                                                                                                                                                                                         | Gaps against the feature                                                                                                                             |
| --- | ------------------------------------------------------------------------------------ | ----- | ----------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| V1  | Dominican e-CF delivered electronically become draft bills with exact data           | H     | no                                                                | **this repo**: `l10n_do_ecf_receiver` (reception service, ARECF, DGII status, draft bill)                                                                                                                                                                                                                                                                 | Covered for e-CF that arrive through the reception service.                                                                                          |
| V2  | Import a supplier's e-CF XML by hand (upload) or from an e-mail                      | H     | upload/alias makes a bill, but does not decode e-CF XML           | none                                                                                                                                                                                                                                                                                                                                                      | Out of scope in the receiver spec. **Gap**: T1.                                                                                                      |
| V3  | Structured invoices from abroad (UBL, CII, Factur-X XML, alone or embedded in a PDF) | L     | **yes** (`account_edi_ubl_cii`)                                   | `account_invoice_import` + `base_ubl` (released) as an alternative framework                                                                                                                                                                                                                                                                              | Covered by Community.                                                                                                                                |
| V4  | Bills from e-mail and upload, one draft bill per file                                | H     | **yes** (journal alias and upload button, PDF and XML)            | `base_import_pdf_by_template_account` hooks into the same alias                                                                                                                                                                                                                                                                                           | Community decodes only PDF and XML files (checked in `account.document.import.mixin`): a photo gets no decoder. T8 handles images.                   |
| V5  | Read data from the text of a born-digital PDF (supplier, number, dates, totals, tax) | H     | no                                                                | `base_import_pdf_by_template` + `_account` (released, AGPL-3): per-layout templates with regular expressions, text extracted with `pypdf`, registered as a PDF decoder in Community's import chain, so it works for uploads and the alias (checked); `account_invoice_import_simple_pdf` (PR #1414): per-supplier field rules, text from PyMuPDF (AGPL-3) | No Dominican rules: RNC, NCF or e-NCF, ITBIS, and the 606 fields filled by `l10n_do_dgii_formats` (checked: neither module knows them). **Gap**: T2. |
| V6  | Read the e-CF QR code on a printed bill or photo                                     | M     | no                                                                | none                                                                                                                                                                                                                                                                                                                                                      | **Gap**: T3.                                                                                                                                         |
| V7  | Read scans and phone photos (OCR)                                                    | M     | no (the Enterprise service is remote and paid)                    | none in OCA                                                                                                                                                                                                                                                                                                                                               | **Gap**: T8 (local OCR).                                                                                                                             |
| V8  | Read bills with no template (a model reads any layout)                               | M     | no                                                                | `ai_oca_bridge` / `ai_connection_openai` (released, Beta) only call an outside AI service; they have no bill reader                                                                                                                                                                                                                                       | **Gap**: T11 (local model, opt-in). The `ai` repository's modules are not recommended because they send data out.                                    |
| V9  | Match a read bill to a purchase order                                                | M     | **yes** (bill from purchase order lines, auto-complete from a PO) | —                                                                                                                                                                                                                                                                                                                                                         | Covered. Receipt matching is in `account_bill_receipt_match` (this repo).                                                                            |
| V10 | Post bills automatically for trusted suppliers                                       | L     | no                                                                | none                                                                                                                                                                                                                                                                                                                                                      | Not ranked. Every read bill stays a draft for review (our design).                                                                                   |
| V11 | Expense receipts from employees (photo → expense)                                    | M     | no OCR (`hr_expense` upgrade toggle)                              | none                                                                                                                                                                                                                                                                                                                                                      | Out of scope (Expenses survey). T8 and T3 would serve it later.                                                                                      |

### 3.2 Local and paid ways to read a bill (sources §6)

Only public documentation was read. **No document was sent to any service.** "Local"
means it runs on the customer's own server.

| Option                                           | Kind                          | Licence (code; weights)                                        | Local                                         | Hardware                                                                       | Cost                                                                                                            | Accuracy evidence (who measured it)                                                                                                                                                   | Privacy                                                                                |
| ------------------------------------------------ | ----------------------------- | -------------------------------------------------------------- | --------------------------------------------- | ------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------- |
| `pdfminer.six`, `pypdf`, `pdfplumber`            | text layer of a digital PDF   | MIT; BSD-3; MIT                                                | yes                                           | CPU, negligible                                                                | free                                                                                                            | No metric: the text is exact (no recognition step). Accuracy is the accuracy of the rules _(inferred)_.                                                                               | stays local                                                                            |
| PyMuPDF                                          | text layer                    | **AGPL-3** or commercial                                       | yes                                           | CPU                                                                            | free (AGPL)                                                                                                     | as above                                                                                                                                                                              | stays local; an AGPL module only                                                       |
| poppler `pdftotext`                              | text layer                    | **GPL**                                                        | yes                                           | CPU                                                                            | free                                                                                                            | as above                                                                                                                                                                              | **not allowed** as a dependency (`licences.md`)                                        |
| invoice2data                                     | templates over any reader     | MIT                                                            | yes                                           | CPU                                                                            | free                                                                                                            | none published                                                                                                                                                                        | local; its optional LLM fallback may call out (off by default)                         |
| Tesseract 5 (+ Spanish data) / OCRmyPDF          | OCR                           | Apache-2.0 / MPL-2.0                                           | yes                                           | CPU only                                                                       | free                                                                                                            | No invoice key-field metric found. A vendor-run document-parsing benchmark scores Tesseract 5.9 (OmniParseBench, Datalab, a paid vendor).                                             | stays local; needs deb packages not in the CI image                                    |
| docTR                                            | OCR                           | Apache-2.0; weights licence not confirmed                      | yes                                           | CPU (ONNX/8-bit option)                                                        | free                                                                                                            | Word recall/precision on CORD receipts: best docTR 85.95 / 80.17. Same table: AWS Textract 87.5 / 66.0, Azure 89.6 / 88.9 (measured by Mindee, docTR's maintainer and a paid vendor). | stays local                                                                            |
| PaddleOCR (PP-OCRv6, PP-StructureV3)             | OCR, layout                   | Apache-2.0; Apache-2.0                                         | yes                                           | CPU or GPU, heavy framework                                                    | free                                                                                                            | Project's own OmniDocBench claims. Vendor table: PP-StructureV3 58.4.                                                                                                                 | stays local                                                                            |
| Surya / Marker                                   | OCR, layout                   | Apache-2.0; **weights free only under USD 5M revenue/funding** | yes                                           | GPU for best results                                                           | conditional                                                                                                     | Vendor-run: Marker 78.6–85.9                                                                                                                                                          | **not allowed** as a default (weights terms not on `licences.md`)                      |
| Donut (CORD fine-tune)                           | end-to-end key fields         | MIT; MIT                                                       | yes                                           | small model                                                                    | free                                                                                                            | CORD receipts: tree-edit accuracy 91.3, field F1 84.1 (authors). Would need training on Dominican bills _(inferred)_.                                                                 | stays local; project inactive since 2024                                               |
| LayoutLMv3; Qwen2.5-VL-3B                        | key fields / vision model     | **non-commercial** weights                                     | yes                                           | —                                                                              | —                                                                                                               | FUNSD F1 0.906 (LayoutLMv3 base, authors)                                                                                                                                             | **not allowed**                                                                        |
| Qwen2.5-VL-7B, Qwen3-VL (2–8B), Pixtral-12B      | vision language model         | Apache-2.0                                                     | yes                                           | GPU (7B: ≥3.3 GB at 4-bit, ≥13 GB at BF16); CPU speed: **no published figure** | free (hardware)                                                                                                 | Qwen2.5-VL-7B: DocVQA 95.7, OCRBench 864/1000 (authors' claims; general documents, not invoices)                                                                                      | stays local through Ollama (MIT), llama.cpp (MIT) or vLLM (Apache-2.0)                 |
| Llama 3.2 Vision                                 | vision language model         | custom licence                                                 | yes                                           | GPU                                                                            | free                                                                                                            | not read                                                                                                                                                                              | licence not on `licences.md`                                                           |
| Google Document AI, invoice parser               | paid service                  | proprietary                                                    | no                                            | —                                                                              | USD 0.10 per 10 pages                                                                                           | none independent                                                                                                                                                                      | Google states customer data is not used for training; batch inputs deleted after 1 day |
| AWS Textract AnalyzeExpense                      | paid service                  | proprietary                                                    | no                                            | —                                                                              | USD 0.01 per page (first 1M/month)                                                                              | docTR table above; invoice fields stated for English only                                                                                                                             | **AWS may store and use inputs to improve its services unless the customer opts out**  |
| Azure AI Document Intelligence, prebuilt invoice | paid service                  | proprietary                                                    | no (container still reports billing to Azure) | —                                                                              | price **not readable** (page renders by script)                                                                 | docTR table above; Spanish listed for Spain only                                                                                                                                      | kept 24 h, then deleted                                                                |
| Mindee, Veryfi, Nanonets                         | paid services                 | proprietary                                                    | no (on-premise only on enterprise plans)      | —                                                                              | Veryfi from USD 0.08/document; Nanonets under USD 2/invoice; Mindee about 0.044 per credit (currency not shown) | vendor claims only                                                                                                                                                                    | retention not found for Mindee                                                         |
| Klippa, Rossum                                   | paid services                 | proprietary                                                    | no                                            | —                                                                              | **no public price read**                                                                                        | —                                                                                                                                                                                     | —                                                                                      |
| Odoo's digitisation                              | paid service (in-app credits) | proprietary                                                    | no                                            | —                                                                              | one credit per document                                                                                         | —                                                                                                                                                                                     | documents go to Odoo's servers; Enterprise feature, not usable                         |

**No independent accuracy figure on Spanish or Dominican bills was found for any
option.** The only comparable numbers (CORD, FUNSD) come from model authors or from
vendors who sell a competing service. Before T11, an evaluation on a fictional set of
Dominican bills is needed (T11's main risk).

**Our reading of the evidence (inferred):**

- Most bills of a Dominican SMB are either e-CF (exact XML) or born-digital PDFs from a
  handful of regular suppliers. Text-layer rules are exact and cheap for those.
- OCR is needed only for paper and photos.
- A local vision model is the only local option that reads unknown layouts. It needs a
  GPU to be practical.
- Paid services read better out of the box, but they send the customer's bills to a
  third party. Their accuracy claims cannot be compared on Dominican bills. Their
  privacy terms differ: AWS reuses inputs unless the customer opts out.

**So our pipeline is local-first** (§3.3), and any paid service would be an explicit
per-company opt-in. None is proposed here.

### 3.3 Dominican bills: when does a PDF need reading at all?

**Facts (checked):**

- An e-CF delivered to our reception service arrives as signed XML. It contains every
  field the 606 report needs: issuer, e-NCF, dates, amounts by rate, ITBIS and
  withholdings. `l10n_do_ecf_receiver` builds the bill from that XML. **Nothing needs
  reading.**
- DGII requires every electronic issuer to also be an electronic receiver (receiver
  spec, Purpose). A supplier that issues e-CF must deliver types 31, 33, 34, 44, 45 and
  46 to a buyer listed in DGII's directory (issuer spec R63–R64).
- The printed e-CF carries a QR code (issuer spec R83–R84):
  - a full e-CF encodes DGII's check URL with the issuer RNC, the buyer RNC (when there
    is one), the e-NCF, the issue date, the total, the signature time and the six-letter
    security code;
  - a type-32 consumer invoice under RD$250,000 encodes only the issuer RNC, the e-NCF,
    the total and the security code;
  - neither carries the ITBIS amount, the split between taxable and exempt amounts,
    withholdings or the lines. **So the QR identifies a document but cannot build a
    complete bill for the 606.**
- Type-32 documents under RD$250,000 are never delivered to the buyer: DGII gets only a
  summary, and the buyer gets the printed document (issuer R58, R62, R67).
- Small taxpayers, micro-businesses and unclassified taxpayers are **not yet required**
  to issue e-CF:
  - DGII extended their deadline by six months from 2026-05-15 (DGII news of
    2026-05-06);
  - on 2026-11-30 DGII said it would announce new deadlines for corner shops, small and
    micro businesses and unclassified taxpayers in the first quarter of 2027.

  So paper and PDF fiscal receipts with an NCF of series B keep arriving from such
  suppliers into 2027.

**When reading is needed (inferred from the facts above):**

| Case                                                                                | What arrives                           | What to do                                                                                                                                     | Covered by  |
| ----------------------------------------------------------------------------------- | -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ----------- |
| Electronic supplier, delivered to our reception service                             | signed XML                             | nothing to read                                                                                                                                | V1 (done)   |
| Electronic supplier who e-mails the XML, or whose delivery failed                   | XML file (by e-mail or download)       | import the XML through the receiver's checks                                                                                                   | T1          |
| Electronic supplier who sends only the PDF                                          | PDF with QR                            | read the QR to identify the document and check for duplicates; flag "XML missing" and ask the supplier for it; read the text layer for amounts | T3, then T2 |
| Consumer e-CF (type 32) under RD$250,000: fuel, supermarkets, restaurants           | printed receipt or PDF with a short QR | QR for the e-NCF and total; text or OCR for the ITBIS and date                                                                                 | T3, T2, T8  |
| Supplier not yet electronic (series B NCF)                                          | paper or PDF                           | text layer (digital PDF) or OCR (scan/photo), then Dominican rules                                                                             | T2, T8      |
| Foreign supplier (no e-CF; the buyer may issue its own type 47 for payments abroad) | PDF, sometimes UBL/CII                 | Community decoders for XML; text rules for PDF                                                                                                 | V3, T2      |
| Informal supplier or minor expense (the buyer issues type 41 or 43 itself)          | handwritten or till receipt, photo     | OCR, then a person checks it                                                                                                                   | T8          |

**How this fits `l10n_do_ecf_receiver`** (our design):

- T1 extends the receiver module and reuses its checks and its bill building. It sends
  no ARECF, because DGII's channel for the receipt is the reception service.
- T2 and T3 never create a second bill for an e-NCF that the receiver already holds.
  They match by issuer RNC and e-NCF and attach the PDF to the existing bill.
- No module calls DGII's public check URL on its own. Opening it stays a user action,
  because the survey and the issue forbid calling government services by default.

## 4. Knowledge base, spreadsheets and approvals (brief)

| #   | Feature (our words)                                                                           | Usage | Community 19.0                                 | OCA on 19.0                                                                                                                                                                                                                                                                    | Verdict                                                                                                                                        |
| --- | --------------------------------------------------------------------------------------------- | ----- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| O1  | Knowledge base: pages in a tree, history of changes, access by group, tags, approval of edits | M     | no                                             | `document_page` (pages, categories, history), `document_page_tag`, `document_page_access_group`, `document_page_approval`, `document_page_project`, `document_page_partner`, `document_page_reference`, all released, AGPL-3                                                   | **Covered on 19.0.** No collaborative live editing and no item lists or properties inside pages _(inferred from the module list)_. Not ranked. |
| O2  | Editable spreadsheets and dashboards                                                          | M     | read-only dashboards                           | `spreadsheet_oca`, `spreadsheet_dashboard_oca` (released, pinned in `do-accounting`); `spreadsheet_dashboard_purchase_oca` (released)                                                                                                                                          | **Covered** (oca-replacements A21).                                                                                                            |
| O3  | Approvals of documents (bills, purchase orders, quotations, transfers, contacts) by tiers     | M     | no (purchase double validation by amount only) | `base_tier_validation` (released, Mature) + `account_move_tier_validation`, `purchase_tier_validation`, `sale_tier_validation`, `stock_picking_tier_validation`, `partner_tier_validation`, `hr_expense_tier_validation`, all released in the new `tier-validation` repository | **Covered on 19.0.** Offered as optional add-ons (§5.3), because tiers change how users work.                                                  |
| O4  | General requests by category (borrow an item, a trip, a purchase), each approved by managers  | L     | no                                             | `purchase_request` (released, LGPL-3) covers purchase requests only                                                                                                                                                                                                            | **Not covered** for other categories on 19.0. Not ranked (L).                                                                                  |

OCA facts for O1 and O3:

| Module                         | Repository        | 19.0 status         | Licence | Maintainers    | Last activity |
| ------------------------------ | ----------------- | ------------------- | ------- | -------------- | ------------- |
| `document_knowledge`           | knowledge         | released 19.0.1.0.1 | AGPL-3  | —              | 2026-11-25    |
| `document_page`                | knowledge         | released 19.0.1.0.3 | AGPL-3  | —              | 2026-11-11    |
| `document_page_tag`            | knowledge         | released 19.0.1.0.0 | AGPL-3  | —              | 2026-11-11    |
| `document_page_access_group`   | knowledge         | released 19.0.1.0.1 | AGPL-3  | —              | 2026-11-11    |
| `document_page_approval`       | knowledge         | released 19.0.1.0.0 | AGPL-3  | —              | 2026-11-11    |
| `base_tier_validation`         | tier-validation   | released 19.0.1.8.1 | AGPL-3  | LoisRForgeFlow | 2026-12-10    |
| `account_move_tier_validation` | tier-validation   | released 19.0.1.0.1 | AGPL-3  | —              | 2026-10-31    |
| `purchase_tier_validation`     | tier-validation   | released 19.0.1.1.0 | AGPL-3  | —              | 2026-11-06    |
| `sale_tier_validation`         | tier-validation   | released 19.0.1.1.0 | AGPL-3  | —              | 2026-12-10    |
| `purchase_request`             | purchase-workflow | released 19.0.1.0.4 | LGPL-3  | —              | 2026-12-10    |

`tier-validation` has no `18.0` branch. Its modules appear to have moved there from
`server-ux` for 19.0 _(inferred from the title of the repository's PR #132, "no more
install note for server-ux")_.

## 5. Recommended pinned set

The pin is the newest 19.0 release on PyPI on 2026-12-31. As in `oca-replacements`, †
marks modules that fill a common need without replacing an Enterprise feature (our
judgement).

### 5.1 New profile `office` (10 modules)

The name and contents are our design (Q1). The profile is for any company, with or
without accounting, and does not install `account` (checked: the `off` run of §7 has no
`account`).

| Module                              | Pin (PyPI)   | Replaces                    |
| ----------------------------------- | ------------ | --------------------------- |
| `sign_oca`                          | 19.0.1.1.0.2 | G1, G2, G4, G5, G11         |
| `dms`                               | 19.0.1.3.1   | D1, D2, D4, D5, D7, D8, D11 |
| `attachment_indexation` (Community) | —            | D6 (with R5)                |
| `document_page`                     | 19.0.1.0.3.2 | O1                          |
| `document_page_tag`                 | 19.0.1.0.0.4 | O1                          |
| `document_page_access_group`        | 19.0.1.0.1   | O1                          |
| `document_page_approval`            | 19.0.1.0.0.4 | O1                          |
| `document_url` †                    | 19.0.1.0.0.5 | D13                         |
| `attachment_zipped_download` †      | 19.0.1.0.0.4 | D13                         |
| `mail_attach_existing_attachment` † | 19.0.1.0.0.3 | D5                          |

This brings in `document_knowledge` (19.0.1.0.1.4). External Python dependency:
`pdfminer.six` (MIT), so that `attachment_indexation` indexes PDFs.

### 5.2 Addition to `do-accounting` (1 module)

| Module                                | Pin (PyPI)   | Replaces           |
| ------------------------------------- | ------------ | ------------------ |
| `base_import_pdf_by_template_account` | 19.0.1.0.0.2 | V5 (template part) |

This brings in `base_import_pdf_by_template` (19.0.1.0.1.2). External Python dependency:
`pypdf` (BSD-3). It is chosen over a port of `account_invoice_import_simple_pdf` (PR
#1414) because:

- it is released;
- it reads text with `pypdf` instead of PyMuPDF (AGPL-3) and does not fall back to
  poppler (GPL);
- it already hooks into the journal's e-mail alias.

`simple_pdf` is easier to set up for a non-technical accountant, but it is unreleased
(Q2).

### 5.3 Optional add-ons (in the catalogue, in no profile)

| Module                         | Pin (PyPI)   | For | External Python                                      |
| ------------------------------ | ------------ | --- | ---------------------------------------------------- |
| `account_move_tier_validation` | 19.0.1.0.1   | O3  | —                                                    |
| `purchase_tier_validation`     | 19.0.1.1.0   | O3  | —                                                    |
| `sale_tier_validation`         | 19.0.1.1.0.1 | O3  | —                                                    |
| `fs_attachment_s3`             | 19.0.1.2.1.4 | D7  | `fsspec[s3]`, `s3fs` (BSD-3), `python-slugify` (MIT) |

They bring in `base_tier_validation` (19.0.1.8.1.1), and `fs_attachment` (19.0.1.1.12)
with `fs_storage` (19.0.1.1.3.6). `sale_tier_validation` also brings in
`sale_report_salesman`, which the `sales` profile already pins.

**Not recommended**:

- `cloud_storage*`: Community modules that send attachments to a vendor's cloud;
- the `ai` repository's modules: they send data to an outside AI service;
- `fs_folder`: overlaps `dms`;
- `attachment_unindex_content`: the opposite of D6.

## 6. Ranked ports and new modules

Ranking follows the same scheme as `oca-replacements` §6: (usage × companies affected) ÷
size, with Dominican needs first when they touch `do-accounting` (our judgement).

- **Size**: S is up to about 3 person-days, M up to about 2 weeks, L more.
- **Port** means making an OCA module work on 19.0 in this repository, as was done for
  `stock_barcodes` and `sale_rental`.
- **New** means a module of ours, named under `standards/naming.md`.

The names are proposals. Each was checked against OCA's module lists on 16.0–19.0 for
the repositories in sources §3. None equals an Enterprise technical name that Community
exposes (`sign`, `knowledge`, `account_extract`, `account_invoice_extract`,
`hr_expense_extract`).

| Rank | Item                                                                                                                                                                                                                                                                                                                             | What the user gets                                                                                                     | Kind       | Size | Depends on                                                   | Why this rank                                                                                                                                                                                               | Main risk                                                                                                                                                                                                                                   |
| ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- | ---------- | ---- | ------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| T1   | `l10n_do_ecf_receiver_import`: import a supplier's e-CF XML from an upload or from the purchase journal's e-mail alias, through the receiver's checks (signature, buyer RNC, duplicates, DGII status) and its bill building                                                                                                      | Exact draft bills from e-CF that suppliers e-mail or that never reached the reception service, with no typing          | New        | S    | `l10n_do_ecf_receiver`                                       | V2 (H). Exact data for every Dominican company. Small, because it reuses the receiver and can plug into Community's XML decoder chain, as `base_import_pdf_by_template_account` does for PDFs (our design). | Importing unsigned or altered XML. It must verify the signature and DGII's status, and never send an ARECF (the receiver spec gives the reason).                                                                                            |
| T2   | `l10n_do_bill_pdf_text`: read Dominican bills from a PDF's text layer: RNC (9 or 11 digits) → supplier (with `l10n_do_rnc_registry` when installed), NCF or e-NCF, dates, taxable and exempt amounts, ITBIS, total; fills the 606 fields of `l10n_do_dgii_formats`; per-supplier templates through `base_import_pdf_by_template` | Draft bills from born-digital PDFs of non-electronic and foreign suppliers, ready for the 606                          | New        | M    | `l10n_do_dgii_formats`, `base_import_pdf_by_template` (§5.2) | V5 (H). Series-B suppliers stay on paper/PDF into 2027 (§3.3).                                                                                                                                              | Layouts vary; amounts in words or several tax lines. Mitigation: always a draft, keep the extracted text and a confidence per field (our design).                                                                                           |
| T3   | `l10n_do_bill_qr`: find and decode the e-CF QR code in a PDF or photo on the server; fill issuer, e-NCF, date and total; match an existing received e-CF or flag "XML missing"; detect duplicate e-NCF                                                                                                                           | Bills from printed e-CF identified at once, without double entry when the XML arrives later                            | New        | M    | T2 (shared intake); `l10n_do_ecf_receiver` for matching      | V6 (M). Consumer e-CF (type 32) and PDF-only senders.                                                                                                                                                       | Rendering PDF pages to images needs `pypdfium2` (BSD-3/Apache-2.0, bundles PDFium) or similar, and a QR decoder: `zxing-cpp` (Apache-2.0) or OpenCV (Apache-2.0); `pyzbar` wraps zbar (LGPL-2.1, not on `licences.md`). Low-quality photos. |
| T4   | `sign_oca_workflow`: signing order, reminders and expiry, an explicit consent step, a one-time code by e-mail, SHA-256 of the original and final document, user agent in the log, the completion certificate attached to the final e-mail                                                                                        | Contracts signed in sequence, chased automatically, with a stronger evidence trail under Ley 126-02 Arts. 10–11 and 17 | New        | M    | `sign_oca`                                                   | G3, G5, G6, G7 (M–H). The legal reading (§1.3) makes the consent step and the trail the main value.                                                                                                         | `sign_oca` 19.0 still moves (5 open PRs). Its OWL front end must be extended, not copied.                                                                                                                                                   |
| T5   | Port `dms_field` (dms PR #576)                                                                                                                                                                                                                                                                                                   | A document folder inside each partner, invoice or project form                                                         | Port       | S    | `dms`                                                        | D5 (H). The PR was updated 2026-12-24.                                                                                                                                                                      | Two competing PRs (#486, #576). Pick #576 (newer).                                                                                                                                                                                          |
| T6   | `dms_file_search`: search DMS files by their content, using Community's attachment index (files stored as attachments) and indexing the other storage types the same way                                                                                                                                                         | "Find the contract that mentions X" across the document store                                                          | New        | S    | `dms`, `attachment_indexation`, R5 (`pdfminer.six`)          | D6 (M). Small once the library is in the lock.                                                                                                                                                              | Index size and indexing time on large stores; scans have no text (T8).                                                                                                                                                                      |
| T7   | Port `dms_action` (17.0) and add `dms_account_bill`: a "Create vendor bill" action on DMS files that hands the file to Community's bill creation and T1–T3, and links the bill back                                                                                                                                              | Bills (and, with other server actions, tasks) created from stored documents                                            | Port + new | M    | `dms`; T1–T3 when installed                                  | D9 (M).                                                                                                                                                                                                     | Duplicated attachments when a DMS storage of type attachment also mirrors the bill's attachments. Untested (§7, finding 4).                                                                                                                 |
| T8   | `attachment_ocr_local`: add a text layer to scanned PDFs and photos on the server (OCRmyPDF + Tesseract with Spanish data) in a background job, so that T2, T6 and `attachment_indexation` work on scans                                                                                                                         | Scans and phone photos become searchable and readable, without leaving the server                                      | New        | M    | none (feeds T2, T6)                                          | V7, D6 (M).                                                                                                                                                                                                 | Deb packages (`tesseract-ocr`, `tesseract-ocr-spa`, `ghostscript`) in the image; Ghostscript is AGPL-3, used as a program (licence review, Q5). CPU time. Accuracy on photos unmeasured.                                                    |
| T9   | `sign_oca_pades`: seal each fully signed document with a company certificate as a PAdES signature (pyHanko, MIT), with an optional RFC 3161 time stamp from a time-stamp service the company chooses (off by default)                                                                                                            | A signed PDF that proves on its own, in any PDF reader, that it has not changed since signing                          | New        | M    | T4 (evidence summary in the seal)                            | G8 (L). Res. 067-2025 names PAdES for qualified signatures; our seal is not qualified unless the certificate and device are.                                                                                | Certificate handling, and whether the DGII tax certificate may be used (Q4). A time-stamp service is an outside call (opt-in only).                                                                                                         |
| T10  | `dms_file_version`: keep earlier contents when a file is replaced; list, download and restore versions                                                                                                                                                                                                                           | Version history of documents                                                                                           | New        | M    | `dms`                                                        | D3 (M).                                                                                                                                                                                                     | Storage growth; three storage types to handle.                                                                                                                                                                                              |
| T11  | `account_bill_local_model`: for bills with no rule, ask a vision-language model **run by the customer** (Ollama, llama.cpp or vLLM URL) for the bill fields; results go to a draft with a confidence per field; refuses non-local endpoints unless an administrator allows them                                                  | Reading any layout without templates and without sending bills to a vendor                                             | New        | L    | T2 (intake and draft logic), T8 (text for the prompt)        | V8 (M). Last because it needs a GPU to be practical and its accuracy on Dominican bills is unknown.                                                                                                         | No published accuracy on Spanish or Dominican bills: first build a fictional evaluation set and measure. Model licences (only Apache-2.0/MIT weights, §3.2).                                                                                |

**Not ranked:**

- `agreement_sign_oca` (PR #180, G10): wait for upstream.
- `report_qweb_signer` (PR #1201, G8 for generated reports): an alternative to T9 for
  quotations and invoices.
- `attachment_preview` (PR #588/#671, D11): `dms` already previews files.
- `account_invoice_import_simple_pdf` (PR #1414): Q2.
- Requests by category (O4).
- PDF split/merge and file requests (D12).
- Link expiry and per-person sharing (D4).
- Automatic posting of read bills (V10).
- Expense receipts (V11).

## 7. Install test

**What ran.** On 2026-12-31, in this session's container (the OCA CI image, Odoo 19.0 at
`/opt/odoo`, Python 3.10):

- We started a scratch PostgreSQL 16.2 server from the `pgserver` wheel, because the
  spec role has no Postgres sidecar (sources §7).
- We installed with `pip --no-deps` into a scratch addons directory:
  - every `odoo-addon-*` pin of `distribution/requirements.txt`;
  - `automation_oca` from its pinned commit
    (`distribution/requirements-unreleased.txt`);
  - the modules of §5 at their §5 pins.
- This repository's modules were on the addons path from `/work`.
- The external Python libraries missing from the image went into a scratch directory
  appended to the end of `sys.path`, so that the image's own packages win: `pypdf`,
  `pdfminer.six`, `fsspec`, `s3fs`, `python-slugify`, plus `openupgradelib`,
  `python-barcode`, `numpy`, `numpy-financial` and `easypost` for the existing profiles.

Each run was `odoo -i <set> --stop-after-init` on a fresh database. We then read the log
and `ir_module_module`.

**Odoo 19 no longer loads demo data by default.** The flag is `--with-demo`. Our first
round of runs (`off`, `acc`, `opt`, `all`, `allnd`) therefore ran **without** demo data,
which we checked with `ir_module_module.demo` = false everywhere. The second round
(`offd`, `accd`, `optd`, `alld`) ran with `--with-demo`, which we checked with demo =
true for every installed module. `all` and `allnd` are the same run twice (both without
demo).

| Run     | Modules requested                                                      | Demo | Requested installed | Installed in total | OCA modules in closure | Repo modules | ERROR/CRITICAL (excluding `pg_trgm`) |
| ------- | ---------------------------------------------------------------------- | ---- | ------------------- | ------------------ | ---------------------- | ------------ | ------------------------------------ |
| `off`   | §5.1 (10)                                                              | no   | 10/10               | 43                 | 10                     | 0            | 0                                    |
| `offd`  | §5.1 (10)                                                              | yes  | 10/10               | 43                 | 10                     | 0            | 0                                    |
| `acc`   | `do-accounting` (33) + §5.2 + `account_move_tier_validation` (35)      | no   | 35/35               | 101                | 39                     | 4            | 0                                    |
| `accd`  | same (35)                                                              | yes  | 35/35               | 103                | 39                     | 4            | 0                                    |
| `opt`   | `fs_attachment_s3`, `purchase_tier_validation`, `sale_tier_validation` | no   | 3/3                 | 65                 | 7                      | 0            | 0                                    |
| `optd`  | same (3)                                                               | yes  | 3/3                 | 67                 | 7                      | 0            | 0                                    |
| `all`   | the six existing profiles (83) + §5.1 + §5.2 + §5.3 (98)               | no   | 98/98               | 224                | 96                     | 5            | 0                                    |
| `allnd` | same (98), repeated                                                    | no   | 98/98               | 224                | 96                     | 5            | 0                                    |
| `alld`  | same (98)                                                              | yes  | 98/98               | 226                | 96                     | 5            | 0                                    |

The combined demo run installed 226 modules:

- by licence: 87 AGPL-3 and 139 LGPL-3, and no other licence;
- the two extra modules compared with the run without demo are `l10n_us` and
  `l10n_us_account`, which the demo company pulls in;
- apart from the environment's `pg_trgm` line, no WARNING, ERROR or CRITICAL line was
  logged.

**Conflicts and findings.**

1. **No install conflict.** Every proposed module installs alone, with `do-accounting`,
   and together with all six existing profiles, with and without demo data.
2. **Missing Python libraries.** These are needed and are neither in the CI image nor in
   `distribution/requirements.txt`:
   - `pdfminer.six` (MIT): Community's `attachment_indexation` does not index PDFs
     without it, and logs a warning at start (checked in its code);
   - `pypdf` (BSD-3): `base_import_pdf_by_template` refuses to install without it;
   - `fsspec`, `s3fs` (BSD-3) and `python-slugify` (MIT): for the §5.3 storage add-on.

   R5 adds them.

3. **Outside services already installed.** Community's `iap` and `partner_autocomplete`
   are auto-installed even by the `office` set alone (checked in `off`).
   `partner_autocomplete` completes company data through Odoo's in-app service (checked:
   it is auto-installed and uses `iap`; when exactly it calls out was not read). It is
   not a document reader, so it is outside this survey. A separate issue is proposed in
   `.fleet/questions.md` (Q6).
4. **Untested behaviour.** These modules install together, but their behaviour together
   was not exercised:
   - `base_import_pdf_by_template_account` hooks into the purchase journal's e-mail
     alias, alongside Community's own bill creation and the e-CF receiver;
   - `dms` "attachment" storages mirror record attachments.

   The acceptance tests (below) cover each one alone.

5. **Environment-only error.** The scratch PostgreSQL has no `pg_trgm` extension, so
   every run logs
   `ERROR odoo.sql_db: bad query: CREATE EXTENSION IF NOT EXISTS pg_trgm`. It is
   excluded from the counts, as in `oca-replacements` §7.
6. **Not run.** No module's own tests were run; the issue asks for an install test.
   These were not installed:
   - `cloud_storage*` (not recommended);
   - modules that exist only as PRs or older branches (`dms_field`,
     `agreement_sign_oca`, `account_invoice_import_simple_pdf`, `report_qweb_signer`,
     `dms_action`);
   - `attachment_unindex_content` (excluded by R7).

## Behaviour

These requirements are for the implementation session that adds §5 to `distribution/`
and its checks. They follow the format of `specs/distribution.md` (R20–R26) and of
`specs/oca-replacements.md` R1–R16.

### A. Profile and catalogue

- **R1.** A new profile file `distribution/profiles/office.toml` lists exactly the 10
  modules of §5.1, under the name `office` and the title "Office: signing, documents and
  knowledge" (our design).
- **R2.** The `do-accounting` profile gains `base_import_pdf_by_template_account`
  (§5.2). No other existing profile changes.
- **R3.** Every OCA module of §5.1–§5.3, and each OCA module they bring in, gets a
  catalogue entry in `distribution/modules.toml` with:
  - its source (PyPI `odoo-addon-<module>`);
  - the version of §5 or a newer 19.0 release;
  - its licence;
  - a comment naming the feature codes it covers (for example `# D1, D2`).

  `attachment_indexation` gets a Community entry.

- **R4.** The §5.3 add-ons are in the catalogue but in no profile, grouped under a
  comment naming O3 or D7.
- **R5.** The external Python dependencies are added to the distribution's requirements
  and lock: `pdfminer.six` (for `office`), `pypdf` (for `do-accounting`), and `fsspec`,
  `s3fs` and `python-slugify` (for the D7 add-on). Each one's licence is on
  `standards/licences.md` (MIT or BSD-3).

### B. Checks

- **R6.** Installing the seven profiles together on a fresh 19.0 database, once with
  `--with-demo` and once without, ends with every listed module in state `installed`.
  The log has no `ERROR` or `CRITICAL` line other than those `checklog-odoo.cfg`
  ignores.
- **R7.** The mutually exclusive check of oca-replacements R9 gains two pairs:
  - `attachment_indexation` / `attachment_unindex_content`;
  - `cloud_storage` / `fs_attachment` (both change where attachments are stored; our
    design).
- **R8.** The licence check of oca-replacements R12 covers the new profile. Every module
  in its dependency closure is AGPL-3 or LGPL-3.
- **R9.** Installing the `office` profile alone does not install `account` (our design:
  usable by any company).
- **R10.** No profile lists:
  - `cloud_storage`, `cloud_storage_azure` or `cloud_storage_google`;
  - any module of OCA's `ai` repository;
  - any module whose manifest depends on `iap`, directly or through its closure, except
    modules that Community auto-installs (`iap`, `iap_mail`, `partner_autocomplete`).

  A profile change that breaks this fails the check, naming the module (our design; "a
  customer's bills should be able to stay on their own server").

### C. Follow-up issues

- **R11.** Each row T1–T11 of §6 becomes one GitHub issue. Its title starts with the
  rank. Its body gives the kind, the size, the feature codes it closes, its dependencies
  and, for ports, the OCA PR or branch to start from. New modules start with a spec
  issue. T2, T3 and T11 specs must keep every read bill as a draft (our design).
- **R12.** When an OCA module listed here as "PR #n" or "older" is released for 19.0 and
  closes a gap of §1–§4 (`dms_field`, `agreement_sign_oca`, `report_qweb_signer`,
  `attachment_preview`, `account_invoice_import_simple_pdf`), the matching T row is
  dropped or shrunk through a PR that also updates this survey.

### D. Rules for the ranked modules

- **R13.** No module ranked in §6 sends a document, an image of one or text taken from
  one to a service outside the customer's server unless an administrator has switched
  that on for the company. This applies to T9's time stamp and to T11's endpoint when it
  is not local. The switch is off by default and its form warns that documents will
  leave the server (our design).
- **R14.** No module ranked in §6 calls a DGII service on its own to look up a document
  read from a QR code or a PDF. Opening DGII's check page stays an explicit user action.
  Received e-CF keep the status checks the receiver spec defines (our design).

## Data

No new models. R1–R5 add one profile file and catalogue and requirements entries. The
checks of R6–R10 read the profile files, the catalogue, the installed addons' manifests
(licence, dependencies) and `ir_module_module`.

## Acceptance tests

Unless stated otherwise, the tests run on the database of R6 (all seven profiles, with
demo data).

- Company: the fictional Dominican company "Prueba Oficina SRL", RNC 199009001, currency
  DOP, chart `l10n_do`.
- Customer: "Cliente Ficticio SRL" (RNC 199009002, e-mail `cliente@example.com`).
- Vendor: "Suplidor Ficticio SRL" (RNC 199009003).
- Users: "Ana Prueba" (internal) and "Pedro Portal" (portal).
- Tax: ITBIS 18 % purchase from `l10n_do`.
- Dates: 2027. Amounts: DOP. PDFs are generated by the test (for example with
  `reportlab`).

Tests 6–14 check that the pinned modules do what §1–§4 say. They are `TransactionCase`
tests, plus one `HttpCase` tour (test 8), in a test-only module (Q3).

1. (R1, R3) Read `office.toml` and the catalogue. The profile's set equals §5.1 (10
   modules). Every OCA module in it has a catalogue entry with a PyPI source, a 19.0
   version, a licence and a feature-code comment.
2. (R2) `do-accounting.toml` contains `base_import_pdf_by_template_account`. The
   `inventory`, `sales`, `website`, `crm-marketing` and `base` profiles are unchanged
   from `19.0` before this change.
3. (R6) Fresh database, install all seven profiles with `--with-demo`. All listed
   modules are `installed`, and the log has no `ERROR`/`CRITICAL` line outside
   `checklog-odoo.cfg`'s ignores. Repeat without demo: same result.
4. (R7) Add `attachment_unindex_content` to the `office` profile. The check fails,
   naming `attachment_indexation` and `attachment_unindex_content`. Remove it and the
   check passes.
5. (R9, R10) Install `office` alone on a fresh database: `account` is not `installed`.
   Add `cloud_storage_google` to `office`: the R10 check fails, naming
   `cloud_storage_google`.
6. (G1, G2, G4, G5, `sign_oca`) A one-page PDF template "Acuerdo de confidencialidad"
   with one signature field and one text field for the role "Customer". Create a request
   from it for "Cliente Ficticio SRL" and send it.
   - The request's state is "sent".
   - The signer's access URL has the form `/sign_oca/document/<id>/<token>` with a
     non-empty token.
   - A log line with action "validate" exists.
7. (G5, `sign_oca`) Sign the request of test 6 through the signer's `action_sign`, with
   the signature value and text "Cliente Ficticio SRL".
   - The request state becomes "signed".
   - The signer's `signed_on` is set.
   - The signer's signature hash equals the SHA-1 hex digest of the request's new PDF
     (40 hex characters).
   - A log line with action "sign" and a non-empty IP exists.
   - Signing again raises an error saying the partner has already signed.
8. (G4, `sign_oca`, `HttpCase`) Open the signer's access URL without logging in, fill
   the fields and sign. The page reports the document as signed, and the request is
   "signed".
9. (D1, D4, `dms`) Storage "Archivo" (save type database). Root directory "Contratos"
   with the access group "Lectura" (Ana Prueba; no create, write or delete rights). A
   file `contrato.pdf` in it.
   - As Ana Prueba, reading the file works.
   - Writing its name raises an access error.
   - The directory's share action gives a URL with an access token, and opening it
     without a session lists `contrato.pdf`.
10. (D8, `dms`) The directory "Facturas recibidas" has the alias "facturas" with "single
    files". An e-mail with two PDF attachments sent to that alias creates two files in
    the directory.
11. (D6, `attachment_indexation`, R5) Attach a generated PDF whose text contains
    "servicio de mantenimiento 2027" to "Suplidor Ficticio SRL". Searching attachments
    whose indexed content contains "mantenimiento" finds it. The test asserts that
    `pdfminer.six` is importable.
12. (O1, `document_page_approval`) The category "Procedimientos" has the approver group
    "Aprobadores" (Ana Prueba). The page "Cierre de caja" in that category has an
    approved version with the content "Paso 1".
    - Another user edits the content to "Paso 2". This creates a new history entry in
      state draft. The user sends it for approval, and the entry's state becomes "to
      approve". The page reports changes pending approval, and readers still see "Paso
      1".
    - Ana Prueba approves the entry. Its state becomes "approved", the page shows "Paso
      2", and the page has two approved history entries.
13. (V5, `base_import_pdf_by_template_account`) Template "Suplidor Ficticio":
    - model: vendor bills;
    - auto-detect pattern `199009003`;
    - header lines: invoice reference by pattern `NCF:\s*(B01\d{8})`, date by pattern
      `Fecha:\s*(\d{2}/\d{2}/\d{4})` with format `%d/%m/%Y`.

    An e-mail to the purchase journal's alias carries a generated PDF with the text "RNC
    199009003", "NCF: B0100000123" and "Fecha: 15/01/2027". It creates a draft vendor
    bill whose reference is `B0100000123` and whose date is 2027-01-15.

14. (O3, `account_move_tier_validation`) Tier definition on vendor bills: amount total
    above 50,000.00 needs a review by Ana Prueba. A vendor bill of 59,000.00 (50,000.00
    - ITBIS 9,000.00) cannot be posted before the review: an error mentions the
      validation. After Ana Prueba validates, posting works and the bill is "posted".

## Integrations

- PyPI JSON API (`https://pypi.org/pypi/<package>/json`), public, read at CI time only
  to check pinned versions (as in oca-replacements).
- No other external service. The checks of R10 and R13–R14 exist to keep it that way.

## Out of scope

- Writing any module or port of §6 (each is its own issue, R11).
- Expenses (receipt reading for employees), HR documents and payroll. These belong to a
  separate survey.
- Legal advice. §1.3 lists the questions for a lawyer, but does not answer them.
- Calling DGII, INDOTEL or any provider's service, and testing paid reading services
  with real documents.
- `partner_autocomplete` and Community's in-app services in general (Q6).
- Running the OCA modules' own tests.

## Open questions

Each question has a default, so implementation can start without waiting. They are
repeated in `.fleet/questions.md`.

- **Q1. New profile.** Add a seventh profile `office` (§5.1), or spread its modules over
  `base` and the others? _Default: a new `office` profile._
- **Q2. PDF template engine.** Pin `base_import_pdf_by_template_account` (released;
  regular-expression templates; `pypdf`), or port `account_invoice_import_simple_pdf`
  (PR #1414; field rules an accountant can set up; PyMuPDF, AGPL-3)? _Default: the
  released template modules; T2 adds the Dominican rules on top._
- **Q3. Where the acceptance tests 6–14 live.** _Default: in the test-only module that
  oca-replacements Q7 proposes, extended with the `office` profile._
- **Q4. Certificate for the PAdES seal (T9).** May a company use its DGII tax
  certificate (the one `l10n_do_ecf` holds) to seal signed contracts, or must it use a
  separate certificate? _Default: a separate certificate uploaded for signing; the e-CF
  certificate is never reused without a lawyer's confirmation._
- **Q5. OCR stack (T8).** OCRmyPDF needs Ghostscript (AGPL-3) and Tesseract as programs
  in the image. Is running AGPL-3 programs, rather than linking them, acceptable under
  `standards/licences.md`, or should T8 use Tesseract alone? _Default: Tesseract alone
  (Apache-2.0) through its command-line program, PDF pages rendered with `pypdfium2`;
  OCRmyPDF only after the maintainer's OK._
- **Q6. In-app services already installed.** Community auto-installs `iap` and
  `partner_autocomplete`, which completes company data through Odoo's in-app service.
  Open a separate issue to disable or uninstall them in the distribution? _Default: yes,
  a separate issue; this survey does not change it._
- **Q7. Legal review.** Should the maintainer have §1.3's lawyer list reviewed before T4
  and T9 are specified? _Default: T4 may be specified now (simple signature, consent
  step, trail). T9's legal claims wait for the review._
