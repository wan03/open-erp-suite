---
module:
  sign_oca_workflow, sign_oca_workflow_whatsapp, sale_sign_oca_workflow,
  contract_sign_oca_workflow
status: ready
spec_session: 6ecebdb2-2e02-4882-9f0c-c7c0bc4f13f4
date: 2026-12-31
---

# A signing workflow on OCA `sign_oca`: order, reminders, consent, one-time code and evidence

## Purpose

A Dominican company sends a contract, a quotation or any PDF to be signed online by its
customers, suppliers or staff. It needs the signers to sign in a set order (or in
groups), to be chased automatically until a deadline, to agree explicitly to sign
electronically, and to prove with a one-time code that they control their e-mail (or
WhatsApp). Afterwards it needs a record that shows who did what and when, fingerprints
of the document before and after signing, and a completion certificate that a third
party (a court, an auditor, the other party's lawyer) can check without trusting the
company's word.

Users: the person who sends the document (the **responsible**, a sign user), the
**signers** (usually people without an account, who sign through a link), the sign
administrator (who makes the legal choices and writes the consent text), and the third
party who checks a signed document later.

This spec covers issue #251: item T4 of `specs/office-tools-survey.md` §6. It extends
OCA's `sign_oca` (19.0, released), which already places fields on a PDF, sends a link to
each signer, draws the signatures on the PDF and keeps a basic log. It adds four modules
of ours (section 1).

"(our design)" marks behaviour that no source prescribes and that this spec chose.
"**sign_oca**" marks behaviour that OCA's module already has at the commit read (sources
§2) and that our modules rely on without re-implementing it. Where a legal rule is open
to interpretation, the spec gives a **setting** with neutral options, each with its
source, chosen by the business, with who chose it and when (section L). **Nothing in
this spec is legal advice**, and nothing in the modules may promise legal validity
(R111).

### Terms used in this spec

| Term              | Meaning                                                                                                                                                                       |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Request           | One `sign.oca.request` (**sign_oca**): a PDF, its field layout (`signatory_data`) and its signers.                                                                            |
| Signer            | One `sign.oca.request.signer` (**sign_oca**): a contact, a role, a personal link with a token.                                                                                |
| Workflow request  | A request sent while `sign_oca_workflow` is installed. Every request sent after installation is one (R1). Requests sent before installation keep `sign_oca`'s behaviour (R2). |
| Step              | A positive integer on each signer. Signers with the same step sign in parallel (a **group**); step _n_+1 starts when every active signer of step _n_ has signed (section C).  |
| Active signer     | A signer that is not replaced (R66).                                                                                                                                          |
| Open step         | The lowest step that still has an active signer who has not signed.                                                                                                           |
| Reference         | Our human reference of a workflow request, given at sending: `FIRMA-<year>-<5 digits>`, for example `FIRMA-2027-00001` (R8).                                                  |
| Original          | The PDF exactly as it was when the request was sent, with its fields placed and no value filled. Kept unchanged for ever (R52).                                               |
| Final document    | The PDF after the last signature and the completion stamp (R86).                                                                                                              |
| Fingerprint       | The SHA-256 digest of a file's exact bytes, written as 64 lower-case hexadecimal characters.                                                                                  |
| Consent text      | A versioned text, per company and language, that each signer must accept before signing (section E).                                                                          |
| Code              | A one-time code of 6 digits sent to the signer by e-mail, or by WhatsApp through the bridge (section F).                                                                      |
| Evidence event    | One entry of the request's evidence record: what happened, when, from which IP address and browser, on which document fingerprint. Events are chained by hashes (section I).  |
| Evidence package  | A JSON file that holds the whole evidence record of a completed request, with a published format (R80).                                                                       |
| Certificate       | The completion certificate: a PDF that summarises the evidence package and prints the fingerprints (R88).                                                                     |
| Verification code | A 12-character code printed on every page of the final document and on the certificate, which a third party can type on the public check page (R86, R82).                     |
| Legal choice      | One of the settings L1–L4 of section L. The business chooses; every choice is kept with the user and the time.                                                                |
| Source record     | The record a request was sent from (a quotation, a contract), kept in `sign_oca`'s `record_ref` (section M).                                                                  |
| C, U1, P1, T1, …  | The common test data of the acceptance tests.                                                                                                                                 |

---

## 0. What exists today (checked on 2026-12-31)

### 0.1 `sign_oca` 19.0 (OCA/sign, AGPL-3)

Read at commit `924cb2052b81aa1c1832c54aedb1a51c425d8616` (2026-12-26), the source of
the PyPI release `19.0.1.1.0.2` (sources §2). Facts this spec builds on:

| #   | Fact (checked in code)                                                                                                                                                                                                                                     | Consequence for this spec                                                                        |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| F1  | Request states are `1_draft`, `0_sent`, `2_signed` and `3_cancel`. `action_send()` writes a `validate` log, sets `0_sent`, gives every signer a token and e-mails **every** signer at once.                                                                | Order and groups need our own sending (section C).                                               |
| F2  | `action_sign()` rewrites the request's `data` with the PDF that holds the new signature. The PDF as sent is not kept anywhere.                                                                                                                             | We keep the original ourselves (R52).                                                            |
| F3  | The per-signature hash is SHA-1 of the PDF after that signature (`signature_hash`, `current_hash`). A SHA-256 chain links signers across the database (`inalterable_hash`) over partner, role, time, SHA-1 hash and the signer's items.                    | We add SHA-256 fingerprints and our own event chain; `sign_oca`'s fields stay as they are (R55). |
| F4  | The log (`sign.oca.request.log`) records `create`, `validate`, `view`, `sign`, `add_field`, `edit_field`, `delete_field`, `cancel` and `configure`, with user, partner, time and IP address. No browser (user agent). `view` is written at each page load. | Our evidence record (section I) is separate; we do not change the log.                           |
| F5  | No consent step, no one-time code, no reminder, no expiry, no scheduled job, no refusal. `cancel()` sets `3_cancel` in any state, even after all signed.                                                                                                   | Sections D, E, F, H.                                                                             |
| F6  | Public routes `/sign_oca/document/<id>/<token>`, `/sign_oca/content/…`, `/sign_oca/info/…` and `/sign_oca/sign/…` use Community's `_document_check_access`, which **skips the token** when the logged-in user can read the signer through access rules.    | A sign user who follows a request could sign in a customer's place. Section K closes this.       |
| F7  | `get_info()` gives every signer all items of the request (`signatory_data`), with the values other roles filled, and the signer's own name, e-mail and phone.                                                                                              | R99 filters it.                                                                                  |
| F8  | `action_sign()` takes only `value` from the browser and keeps the stored item (role, position, type, required); values are escaped before being drawn.                                                                                                     | Relied on.                                                                                       |
| F9  | Field types are `text`, `signature` and `check`. Text fields may be filled from the signer's `name`, `email` or `phone`.                                                                                                                                   | The signature page of section M uses `signature` and `text` only.                                |
| F10 | `sign_oca_send_sign_request_copy` (company) e-mails the final PDF to every signer when the request is signed, without the certificate.                                                                                                                     | R91 replaces that e-mail for workflow requests.                                                  |
| F11 | The report `sign_oca.action_report_signature_certificate` lists signers, signature times, location, the inalterability hash and the log, in English.                                                                                                       | Kept. Our certificate is a separate report (R88).                                                |
| F12 | Templates (`sign.oca.template`) hold a PDF, items with a role each, and an optional model; "Sign from template" creates one request per selected record (`_prepare_sign_oca_request_vals_from_record`).                                                    | Templates get a step per role (R14). Section M adds sending from a quotation or contract form.   |
| F13 | The signer page is an OWL component (`SignOcaPdfPortal`, template `sign_oca.SignOcaPdfPortal`, bundle `oca_sign.assets_frontend_sign`) that shows the PDF in an iframe and posts the items to `/sign_oca/sign/…`.                                          | We extend it by `patch` and `t-inherit`. We never copy its files (R6).                           |
| F14 | `ask_location` (request) asks the browser for its position when signing and stores latitude and longitude on the signer.                                                                                                                                   | Governed by legal choice L2 (R109).                                                              |

### 0.2 Open upstream work (OCA/sign, read on 2026-12-31, sources §2.2)

- **PR #177** (18.0, open): signing order in `sign_oca` itself, as a `sequence` per
  signer with an "all" or "any" policy, enforced on the server, signatures serialised
  with a row lock. It is not on 19.0. Our step (section C) uses a **different field
  name** (`sign_step`) so the two cannot clash. When an equivalent is released on 19.0,
  a follow-up issue maps our step to it and removes ours (R19).
- **PR #176** (18.0) fixes access on the download route and server-side checks of
  required fields; **#183** (18.0) and **#171** (19.0) are related fixes; **#184**
  (19.0) hides the access token in the back end. Our hardening (section K) does not
  depend on them and must keep working if they merge.

### 0.3 Community 19.0 (LGPL-3)

- `sale` lets a customer sign a quotation in the portal: it stores `signature` (image),
  `signed_by` and `signed_on` on the order and confirms it when no payment is required
  (`portal_quote_accept`, `_has_to_be_signed`). It keeps no IP address and no hash.
  Section M reuses these three fields.
- `portal.mixin` gives each signer a random token (`uuid4`, 122 random bits) and
  `_document_check_access` compares tokens in constant time.
- `res.partner` has `phone` and no `mobile` field on 19.0.

### 0.4 This repository

`mail_gateway_whatsapp_document` (merged) sends WhatsApp templates through OCA's
`mail_gateway_whatsapp`, keeps WhatsApp consent per company and number, and classifies
Meta's errors. The WhatsApp bridge (section N) reuses its consent check and its sending
helpers.

---

## 1. Modules, steps and what can run at the same time

| Module                       | What it does                                                                                                                                                                                   | `depends`                                             |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| `sign_oca_workflow`          | Order and groups, reminders and expiry, consent, code by e-mail, fingerprints and evidence, refusal, replacement, cancellation, certificate, check page, legal choices, sending from a record. | `sign_oca`                                            |
| `sign_oca_workflow_whatsapp` | Code by WhatsApp with an authentication template (optional bridge).                                                                                                                            | `sign_oca_workflow`, `mail_gateway_whatsapp_document` |
| `sale_sign_oca_workflow`     | "Enviar a firmar" on a quotation; on completion, the order gets the signature and may be confirmed.                                                                                            | `sale`, `sign_oca_workflow`                           |
| `contract_sign_oca_workflow` | "Enviar a firmar" on an OCA contract; on completion, the contract records when it was signed.                                                                                                  | `contract`, `sign_oca_workflow`                       |

Common facts for the four modules:

- Version `19.0.1.0.0`, licence **AGPL-3** (they extend AGPL-3 models of `sign_oca`,
  `contract` and `mail_gateway_whatsapp`; no OCA code is copied), author
  `"open-erp-suite contributors"`, `development_status` `"Alpha"`, `readme/` with
  DESCRIPTION.md, USAGE.md, CONTRIBUTORS.md (and CONFIGURE.md for the first two), tests
  in `tests/`, `CLEANROOM.md` naming this spec.
- No new Python library. PDFs are read and written with Community's `odoo.tools.pdf` and
  `reportlab`, as `sign_oca` does. Hashes use `hashlib`, codes use `secrets`.
- Names follow `standards/naming.md`: no module contains "Odoo" or an Enterprise app
  name (`sign` alone is one; `sign_oca` is OCA's name and our modules only add a
  suffix). PyPI has no `odoo-addon-` package with these four names, and OCA/sign has no
  module with them on 16.0–19.0 (sources §5). `docs/module-names.md` gets one line per
  module in each implementation PR.
- Every user-visible string is ours, translatable, and has a Spanish (`es`) translation
  in `i18n/es.po`. The Spanish texts this spec gives are the ones to ship; the English
  source strings are the implementer's own.
- Tests never open a network connection. E-mail is captured by Community's test mail
  mock; WhatsApp uses the fake Meta of `mail_gateway_whatsapp_document`'s tests.

**Issues and parallel work** (our design). Each line can be one issue:

1. **I1 — foundation** (`sign_oca_workflow`): reference, original copy and fingerprints,
   write protection, evidence events and chain (section I without the package), legal
   choices and setup gate (section L, A), consent text model (R28–R30), public-page
   hardening (section K), the record mixin of R115–R121. **First**: every other issue
   writes evidence events and uses the setup gate.
2. **I2 — flow** (`sign_oca_workflow`): steps and groups, invitations, reminders,
   expiry, refusal, replacement, cancellation (sections C, D, H).
3. **I3 — signer page** (`sign_oca_workflow`): consent step, code by e-mail, the front-
   end gate and refusal dialog (sections E, F; R101–R104).
4. **I4 — completion** (`sign_oca_workflow`): final stamp, certificate, evidence
   package, completion e-mails, public check page, offline check script (sections J,
   R80–R84).
5. **I5 — WhatsApp bridge** (`sign_oca_workflow_whatsapp`, section N).
6. **I6 — quotations** (`sale_sign_oca_workflow`, R122–R128).
7. **I7 — contracts** (`contract_sign_oca_workflow`, R129–R132).

I2, I3 and I4 may run **at the same time** once I1 is merged: they touch different files
of the same module (I2: `models/sign_oca_request_flow.py`, wizards, cron; I3:
`models/sign_oca_consent*.py`, `models/sign_oca_otp.py`, `controllers/`, `static/`; I4:
`models/sign_oca_request_completion.py`, `reports/`, `tools/`). Each ends with its own
tests; the browser tours of section "Acceptance tests" that need several of them (tours
60–62) go in whichever merges last. I5 needs I3. I6 and I7 need I4 and may run at the
same time as each other and as I5.

---

## 2. The legal position, and what the modules say about it

### 2.1 What the official texts say (facts, paraphrased)

These are the facts the modules rely on. Sources are in the sources file, §3. They were
read on 2026-12-31; the survey (`specs/office-tools-survey.md` §1.3) read the same texts
and its points are not repeated in full.

**Electronic documents and signatures** (Ley 126-02; Decreto 335-03; INDOTEL Res.
067-2025, annex I):

1. Information and contracts cannot be denied effect only because they are electronic
   (Ley 126-02 Arts. 4, 13, 14; Res. 067-2025 Arts. 12.1, 28). Unless the parties
   expressly agreed otherwise, an offer and its acceptance may be made by data message
   (Ley 126-02 Art. 13).
2. Electronic documents are admissible as evidence with the force of a private signed
   act (Ley 126-02 Art. 9). Their weight depends on how reliably they were made, kept
   and sent, how their integrity was kept and how their author is identified (Art. 10).
3. Where a rule **requires a signature**, a document meets it only with a _digital_
   signature that meets the law (Ley 126-02 Art. 6). Only the qualified signature (the
   law's _firma digital segura_) is the functional equivalent of a handwritten one (Res.
   067-2025 Arts. 9–10, 12.1, 29).
4. The **simple electronic signature** (Decreto 335-03 Art. 1.17; Res. 067-2025 Arts.
   6.1(t), 8) is electronic data that the parties **agree** to use to identify each
   other and that lacks one or more requirements of a digital signature. Parties may
   agree to use it to check authorship and integrity (Decreto 335-03 Art. 87.2).
5. The **advanced** level needs a signature uniquely linked to and able to identify the
   signer, made with data under the signer's sole control with a high level of
   confidence, and linked to the data so that any later change is detectable (Res.
   067-2025 Art. 7.2). _Our inference_: a server-side flow with a drawn image and an
   e-mailed or WhatsApp code cannot show the third point, so the modules claim no level
   (R111).
6. An addressee may presume that a message comes from the sender when it applied a
   checking procedure **agreed beforehand** with the sender (Ley 126-02 Art. 17).
7. **Original and integrity**: an "original" requirement is met when there is a reliable
   guarantee that the information is complete and unaltered since it was first produced
   in final form (Ley 126-02 Arts. 7–8).
8. **Retention** (Ley 126-02 Art. 11): where a law requires keeping a document, an
   electronic copy suffices if it stays accessible, is kept in the format in which it
   was made, sent or received (or one shown to reproduce it exactly), and is kept with
   the information that identifies its origin, its destination and the date and time of
   sending and receipt; data proving the transmission (such as unique message
   identifiers and exact times) must also be kept. **How long** follows the rules of
   each subject (Decreto 335-03 Art. 88.1).
9. **Time**: only a _qualified_ time stamp is presumed accurate; a non-qualified one
   cannot be refused effect only for not being qualified (Res. 067-2025 Arts. 24–25).
   The same holds for electronic ledgers: a non-qualified sequence of records cannot be
   refused effect, but only a qualified one is presumed complete and in order (Art. 46).
10. **No rule on codes or trails** for simple or advanced signatures: Res. 067-2025 sets
    no evidence-trail, one-time-code or two-factor requirement at those levels; its
    "reinforced authentication" (Arts. 6.1(d), 44) is for the qualified level only.
11. **e-CF** must be signed with a certificate from an entity authorised by INDOTEL (Ley
    32-23 Art. 6; survey §1.3 point 12).

**Tax retention** (Ley 11-92, DGII consolidated text):

12. Taxpayers must keep for **ten years**, in order, their books and records and any
    physical or electronic document about their operations and activities (Art. 50(h),
    as amended by Ley 495-06; also Art. 44(f)). The Código de Comercio could not be read
    (HTTP 403, sources §3), so any commercial retention period is not stated here.

**Personal data** (Ley 172-13):

13. The law does not cover data about legal persons, nor files that hold only the work
    details (name, position, work e-mail and phone) of people acting for them (Art.
    4.4).
14. When consent is needed, the person must first be told the purpose, the recipients,
    the identity and address of the controller, and their rights of access, correction
    and deletion (Art. 5.3); consent must be free, express and informed (Art. 5.4).
    Consent is **not** needed, among other cases, for data that come from a commercial
    or contractual relationship and are necessary for it (Art. 27.4).
15. Data must be adequate, relevant and **not excessive** for the purpose (Arts. 5.2,
    5.8) and kept secure (Art. 5.5). Giving data to a third party requires a purpose
    linked to the legitimate interest of both and, except in the Art. 27 cases, consent
    (Art. 28).
16. Deletion on request does not apply where a legal or contractual duty to keep the
    data exists (Art. 8); cancelled data are blocked and kept only as the law allows
    (Art. 15). The law sets no general retention period.

**Consumer contracts** (Ley 358-05, Pro Consumidor's published copy):

17. Adhesion contracts must be written at least in Spanish, legibly and clearly, and be
    **expressly accepted**; clauses that move the burden of proof onto the consumer are
    void (Art. 83). Sales by e-mail or internet carry information duties and reflection
    and trial periods (Art. 62), which concern the sale, not the act of signing.

**One-time codes** (NIST SP 800-63B-4, a published standard, not Dominican law):

18. Out-of-band codes: at least six digits from an approved random generator, valid at
    most 10 minutes, accepted once, failed attempts limited, and **sending a new code
    does not reset the count of failures** (§3.1.3.2, §3.2.2: at most 100 consecutive
    failures). **E-mail is not acceptable as an out-of-band authenticator** (§3.1.3.1);
    an encrypted instant-messaging service is (§3.1.3.1). _Our reading_: a code by
    e-mail confirms control of the mailbox, which is what the modules claim for it
    (§2.2); a code by WhatsApp is the stronger option.

### 2.2 What the modules say, and what they do not say

- **They say** (as facts, with the source next to each): that the signers used an
  electronic signature made of a drawn, typed or uploaded image, a personal link, a code
  when one was required, and the evidence record; that no digital certificate issued by
  an entity authorised by INDOTEL was used; which articles define the electronic
  signature and give electronic documents their evidential value; and the fingerprints
  that let anyone check the document. The wording is the certificate statement of R110,
  which the business may edit.
- **They do not say**: that a document is "legally valid", "legally binding",
  "equivalent to a handwritten signature", "qualified", "advanced" or "certified", or
  that it satisfies any particular law, in any screen, e-mail, report or help text
  (R111). They do not classify a document as one for which a law requires a signature
  (Ley 126-02 Art. 6), and they do not decide whether the parties' agreement to sign
  electronically needs a prior written agreement: that is legal choice L1.
- **What the evidence proves on its own, and what it does not** (facts about the design,
  stated in USAGE.md and on the certificate's back page, R89): the fingerprints prove
  that a file is or is not the one recorded; the event chain proves that the record was
  not changed after the certificate was sent, **as long as someone outside the company
  keeps the certificate** (the chain's last hash is printed on it); times come from the
  company's own server clock and are not certified by a time-stamping authority; the
  code proves control of an e-mail box or a WhatsApp number at that time, not the
  identity of the person (an e-mailed code is not a second factor in the sense of NIST
  SP 800-63B-4, point 18). A seal and time stamp are the later item T9
  (`sign_oca_pades`) and are out of scope here.

---

## Behaviour

### A. Installation, setup gate and general rules

- **R1. Scope.** Every request sent (`action_send`) after `sign_oca_workflow` is
  installed is a workflow request: `workflow_enabled = True` is set at sending and never
  changes afterwards.
- **R2. Existing requests.** Requests already in `0_sent`, `2_signed` or `3_cancel` at
  installation keep `workflow_enabled = False` and `sign_oca`'s behaviour; none of
  sections C–K applies to them, except R97–R98 (access checks), which apply to every
  signer page (our design: a security fix should not depend on age).
- **R3. Setup gate.** A request cannot be sent while, for its company:
  1. any of the legal choices L1–L4 (section L) is empty: «Antes de enviar documentos a
     firmar, un administrador de firmas debe elegir los ajustes legales en Ajustes >
     Firma electrónica.»;
  2. no consent text is active in Spanish (R29): «Active un texto de consentimiento en
     español antes de enviar documentos a firmar.»;
  3. a signer has no e-mail address: «El firmante %(nombre)s no tiene correo
     electrónico.»;
  4. two active signers of the same request are the same contact with the same role:
     «%(nombre)s aparece dos veces con el mismo rol.»

  The error is raised by `action_send` itself, so it applies to every path (wizard,
  "Sign from template", code).

- **R4. Request settings.** A request in draft has, besides `sign_oca`'s fields: expiry
  date (R20), reminder interval and limit (R23), for each signer a step (R13) and a code
  channel (R37), and a free message for the invitation (`sign_oca`'s wizard message).
  All are copied from the template (R14) and the company defaults (R145).
- **R5. Times.** All times are stored in UTC. Times shown to users and in e-mails are in
  the company's time zone: the `tz` of the company's partner, else the responsible
  user's `tz`, else UTC (our design; Community's companies have no time-zone field). The
  certificate shows both UTC and local time (R88).
- **R6. Front end.** The signer page is extended, not copied: our JavaScript patches
  `SignOcaPdfPortal` with `@web/core/utils/patch` and our templates inherit
  `sign_oca.SignOcaPdfPortal` with `t-inherit` / `t-inherit-mode="extension"`. Our
  assets are added to the bundle `oca_sign.assets_frontend_sign` (`sign_oca`'s name). No
  file of `sign_oca`'s `static/` folder is copied into our modules (checked by test 59).

### B. References and states

- **R7. States.** The request's `state` gets two values: `4_refused` («Rechazada») and
  `5_expired` («Vencida»). The others keep `sign_oca`'s meaning: `1_draft` (borrador),
  `0_sent` (enviada, waiting for signatures), `2_signed` (completed), `3_cancel`
  (cancelled). `2_signed`, `3_cancel`, `4_refused` and `5_expired` are **closed**: no
  signer can act on a closed request, and a closed request never changes state again
  (our design).
- **R8. Reference.** At sending, the request gets `workflow_ref` from a sequence per
  company, `FIRMA-%(year)s-` with 5 digits, year of the sending date in the company's
  time zone: `FIRMA-2027-00001`. It is shown in the request's title, in every e-mail
  subject and on the certificate.
- **R9. Signer state.** Each signer of a workflow request has `workflow_state`:
  - `waiting` («En espera»): their step is not open yet;
  - `invited` («Invitado»): their step is open and they have been sent the invitation;
  - `signed` («Firmó»);
  - `refused` («Rechazó»);
  - `replaced` («Reemplazado»).

  When the request is cancelled or expires, signers who had not signed keep their state;
  the request's state says why they can no longer act.

- **R10. Signer reference.** Each signer gets `workflow_key` `S<n>`, where _n_ counts
  the request's signers in creation order, starting at 1 (`S1`, `S2`, …). A replacement
  gets the next free number. The key is used in evidence events instead of database ids
  (R74).
- **R11. List and form.** The request list gets the reference, the expiry date and a
  «Pendiente de» column (names of the invited signers). The request form shows, per
  signer: step, state, code channel, invited on, last reminder, signed on, refused on
  and reason, replaced by; and the buttons of section H. Filters: «Esperando mi firma»,
  «Vencen esta semana», «Rechazadas», «Vencidas».
- **R12. Chatter.** Sending, each signature, refusal, replacement, cancellation, expiry
  and completion post a short note on the request's chatter (internal note, no e-mail to
  followers other than the responsible), in Spanish, without IP addresses or codes. The
  evidence record (section I) is the complete trail; the chatter is for people.

### C. Signing order and groups

- **R13. Step.** Each signer has `sign_step` (integer ≥ 1, «Paso»; default 1). Signers
  with the same step form a group and sign in parallel, in any order. If every signer
  has step 1, everyone is invited at once, as `sign_oca` does today.
- **R14. Template steps.** A template has a table «Orden de firma» with one line per
  role used in its items: role and step (default 1). Requests created from the template
  (wizard, "Sign from template", section M) give each signer the step of its role.
- **R15. Sending.** `action_send` of a workflow request keeps `sign_oca`'s effects (log
  `validate`, state `0_sent`, a token per signer) and then invites **only the signers of
  the open step** (R16). The others become `waiting` and receive nothing.
- **R16. Invitation.** Inviting a signer: sets `invited_on` and
  `workflow_state = invited`, sends the invitation e-mail (R17) and writes an `invited`
  evidence event whose data hold the destination address and the e-mail's `Message-Id`
  (Ley 126-02 Art. 11 asks to keep data that prove the transmission; R112). Reminders
  (R25) record the same. A signer who is the current user and is being sent with
  `sign_now` is invited without an e-mail (**sign_oca**'s `sign_now` behaviour).
- **R17. Invitation e-mail** (our template «Firma: invitación», Spanish, our words). To
  the signer's e-mail, not posted on the request's chatter. Subject: «Documento para
  firmar: %(documento)s (%(referencia)s)». Body:
  - «%(responsable)s, de %(empresa)s, le pide firmar «%(documento)s».»
  - the free message, if any;
  - «Paso %(paso)s de %(pasos)s» when the request has more than one step;
  - «Fecha límite: %(fecha)s» when it has an expiry date;
  - a button «Revisar y firmar» linking to the signer's URL;
  - «Huella SHA-256 del documento enviado: %(huella)s» (the original's fingerprint,
    R53);
  - «Este enlace es personal. Si no esperaba este mensaje, no lo abra y avise a
    %(correo_empresa)s.»
- **R18. Next step.** When the last active signer of the open step signs, the next step
  opens in the same transaction and its signers are invited (R16). Steps need not be
  consecutive numbers: after step 1 come the signers of the next higher step present.
- **R19. Turn enforced on the server.** A signer whose step is not open cannot view the
  document, accept the consent, ask for a code, sign or refuse, whatever the route
  (public page or back end). The page shows «Todavía no es su turno. Le avisaremos por
  correo cuando le toque firmar.» and the content route answers 403. When an upstream
  signing order (§0.2) is released on 19.0, a follow-up issue replaces `sign_step` with
  it; until then our modules do not read or write a field named `sequence` on signers.

### D. Reminders and expiry

- **R20. Expiry date.** A request may have `expiry_date` (date, «Fecha límite»). Empty
  means no expiry. Default when a request is created: today + the template's «Validez
  (días)» if set, else today + the company's default validity (R145, default 30 days); 0
  days means no expiry. It must not be before today at sending: «La fecha límite ya
  pasó.»
- **R21. When a request expires.** A request expires at the end of its expiry date in
  the company's time zone (R5): with zone `America/Santo_Domingo` (UTC−4), expiry date
  2027-03-10 means the request can be signed until 2027-03-11 03:59:59 UTC. Every signer
  action checks this itself, so a request is expired from that instant even before the
  scheduled job runs (R22).
- **R22. Expiry job.** A scheduled job «Firma: vencimientos y recordatorios» runs every
  hour. For each sent workflow request past its expiry: state `5_expired`, an `expired`
  event, a chatter note, and one e-mail «Solicitud vencida: %(documento)s
  (%(referencia)s)» to the responsible and to every invited signer who had not signed:
  «La solicitud venció el %(fecha)s sin completarse. Ya no se puede firmar. Si todavía
  necesita la firma, %(empresa)s le enviará una nueva solicitud.» (our design). The
  responsible also gets a to-do activity «Solicitud de firma vencida».
- **R23. Reminders.** A request has `reminder_interval_days` (integer ≥ 0, «Recordar
  cada (días)»; 0 = no reminders) and `reminder_limit` (integer ≥ 0, «Máximo de
  recordatorios»). Defaults from the template, else the company (R145: 3 days, 3
  reminders).
- **R24. Who gets a reminder.** In the same hourly job, an invited signer who has not
  signed, of a sent request that has not expired, gets a reminder when
  `now ≥ last contact + interval` and `reminders_sent < limit`, where _last contact_ is
  the latest of `invited_on` and `last_reminder_on`. Signers who are `waiting`,
  `refused` or `replaced` get none.
- **R25. Reminder e-mail** («Firma: recordatorio»): subject «Recordatorio: documento
  para firmar: %(documento)s (%(referencia)s)»; the invitation body (R17) preceded by
  «Todavía falta su firma.» and, when there is an expiry date, «La solicitud vence el
  %(fecha)s.». Each reminder sets `last_reminder_on`, adds 1 to `reminders_sent` and
  writes a `reminded` event.
- **R26. Manual resend.** The responsible can press «Reenviar invitación» on an invited
  signer: it sends the reminder e-mail at once, counts as a reminder and is logged, but
  is allowed even when the limit is reached (our design).
- **R27. Extending.** On a sent request, the responsible can change the expiry date to a
  later date, or clear it, with «Cambiar fecha límite» (wizard: new date, reason
  required). It writes an `expiry_changed` event with old date, new date and reason. An
  expired request cannot be reopened: «Una solicitud vencida no se puede reabrir. Cree
  una nueva.» (our design: the signers were already told it ended).

### E. Consent before signing

- **R28. Consent text.** Model `sign.oca.consent.text` («Texto de consentimiento»):
  company, language (a `res.lang` code), version (integer, given automatically: 1, 2, …
  per company and language), title, body (HTML), state (`draft` «Borrador», `active`
  «Vigente», `retired` «Retirado»), activated on, activated by, and `body_sha256` (set
  at activation).
- **R29. Life cycle.** Only drafts can be edited. «Activar» makes a draft the only
  active text of its company and language (the previous active one becomes `retired`)
  and fixes `body_sha256`. Active and retired texts cannot be edited or deleted by
  anyone: «Un texto de consentimiento usado o vigente no se puede modificar; cree una
  nueva versión.» «Nueva versión» copies a text into a new draft. Only sign
  administrators manage texts.
- **R30. Shipped draft.** Installing the module creates, for each existing company, a
  **draft** Spanish text (version 1) with the body of R36, which the business must
  review and activate (R3 step 2). Companies created later get the same draft. The
  module never activates a text by itself (our design: the text is the business's
  statement to its signers).
- **R31. Which text.** The text shown to a signer is the active text of the request's
  company in the signer's language (`partner.lang`), else the active Spanish text. It is
  fixed per signer the first time the signer opens the page, so a later new version does
  not change what that signer is asked (our design).
- **R32. Placeholders.** The body may use `{empresa}`, `{correo_empresa}`,
  `{direccion_empresa}`, `{firmante}`, `{documento}`, `{referencia}`, `{conservacion}`
  and `{datos_tecnicos}`. They are replaced with escaped plain text: company name,
  company e-mail, company address (street, city, country on one line), signer name,
  document name, reference, the retention sentence of L4 («al menos %(anos)s años desde
  que se complete o cierre la solicitud») and the data sentence of L2 (R109). Any other
  `{…}` is left as is.
- **R33. Consent step.** Before anything else on the signer page (after the identity
  line of R101), the signer sees the rendered text, a checkbox «He leído este texto y lo
  acepto» and the buttons «Aceptar y continuar» (enabled only when ticked) and «Rechazar
  la firma» (R61). The document is visible behind it but cannot be filled.
- **R34. What is kept.** Accepting creates a `sign.oca.consent.acceptance`: signer,
  request, text (version), language, the **exact rendered HTML shown**, its SHA-256
  (`rendered_sha256`), the checkbox label, accepted at, IP address, user agent, and the
  fingerprint of the document served to the signer at that moment. It writes a
  `consent_accepted` event with the version, `rendered_sha256` and `body_sha256`. One
  acceptance per signer; accepting twice does nothing more.
- **R35. Server-side gate.** Signing (R51) is refused without an acceptance for that
  signer: «Debe aceptar el texto de consentimiento antes de firmar.» A replacement
  signer accepts on their own.
- **R36. Body of the shipped draft** (Spanish, our words; the business may change it
  before activating):

  > **Acuerdo para firmar por medios electrónicos**
  >
  > {empresa} le pide firmar «{documento}» ({referencia}) en esta página.
  >
  > Al marcar la casilla y continuar, usted declara y acepta lo siguiente:
  >
  > 1. Usted es {firmante}, la persona a quien se dirigió esta solicitud, o actúa con su
  >    autorización.
  > 2. Acepta firmar este documento por medios electrónicos y que la firma que dibuje,
  >    escriba o cargue en esta página, junto con este registro, lo identifique como
  >    firmante.
  > 3. Acepta recibir por correo electrónico el documento firmado y el certificado que
  >    describe cómo se firmó.
  > 4. Sabe que {empresa} guardará un registro del proceso: fechas y horas,
  >    {datos_tecnicos}, el medio por el que recibió el código de verificación, si se
  >    usó, y las huellas digitales del documento antes y después de cada firma.
  >    {empresa} usará ese registro para mostrar cómo y cuándo se firmó el documento y
  >    lo conservará {conservacion}.
  > 5. El documento firmado y un certificado con ese registro se enviarán a todos los
  >    firmantes de esta solicitud.
  > 6. Puede rechazar la firma desde esta página e indicar el motivo. Si prefiere no
  >    firmar por medios electrónicos, no continúe y comuníquese con {empresa} en
  >    {correo_empresa}.
  >
  > Responsable de los datos: {empresa}, {direccion_empresa}, {correo_empresa}. Puede
  > pedir acceso a sus datos, su corrección o su eliminación escribiendo a esa
  > dirección; los datos que la ley obligue a conservar se conservarán durante ese
  > plazo.

  The shipped text tells the person what Ley 172-13 Art. 5.3 lists (purpose, recipients,
  controller and address, rights; §2.1 point 14) and contains no clause that makes the
  signer bear the burden of proof (Ley 358-05 Art. 83; §2.1 point 17). A test checks
  that the shipped body contains «Responsable de los datos», «acceso», «corrección» and
  «eliminación» (test 14).

### F. One-time code

- **R37. Channel.** Each signer has `otp_channel` («Código de verificación»): `none`
  («Sin código») or `email` («Por correo electrónico»); the bridge adds `whatsapp`
  (section N). Default when the signer is created: `none` if the signer's partner is the
  partner of an internal user of the request's company, else the company default (R145,
  default `email`) (our design). The responsible may change it while the signer has not
  verified a code; after sending, a change writes an `otp_channel_changed` event with
  old and new value.
- **R38. When a code is needed.** A signer with a channel other than `none` must verify
  a code (R43) before signing (R51) or refusing (R61). The code step comes right after
  consent (R33). Viewing the document and accepting the consent need no code.
- **R39. Sending a code.** The page shows «Le enviaremos un código de 6 dígitos a
  %(destino)s.» and a button «Enviar código». Sending:
  1. creates a `sign.oca.otp`: signer, channel, masked destination (R42), created at,
     expires at (created + 10 minutes), failed attempts 0, state `active`, and the code
     stored only as `code_hmac` = hex HMAC-SHA256 with key the database secret
     (`database.secret`) of the message `"<otp id>:<code>"`;
  2. sets every earlier `active` code of that signer to `superseded`;
  3. delivers the code through the channel (R40, section N);
  4. writes an `otp_sent` event with the channel, the masked destination and the code
     record's id. **The code itself never appears in the database, an event, the
     chatter, a log line or an e-mail other than the one to the signer** (test 24).
- **R40. E-mail delivery.** A `mail.mail` to the signer's e-mail, not linked to any
  chatter, sent at once (not left in the queue) and deleted after sending
  (`auto_delete`). Subject «Su código para firmar %(documento)s». Body: «Su código de
  verificación es: %(codigo)s», «Vence en 10 minutos.», «Si usted no pidió este código,
  no lo comparta con nadie y avise a %(correo_empresa)s.».
- **R41. Code.** Six decimal digits from `secrets.randbelow(1_000_000)`, zero-padded
  (`004211` is valid). Generated by one method (`_sign_workflow_new_code`) that tests
  patch.
- **R42. Masked destination.** E-mail: the first and last character of the part before
  `@`, the characters between replaced by `*` (at least one), then the domain:
  `cliente@example.com` → `c*****e@example.com`; a local part of one or two characters
  keeps its first character and adds one `*`: `a@example.com` → `a*@example.com`. Phone
  (E.164): `+`, then every digit except the last four replaced by `*`: `+18095550101` →
  `+*******0101`.
- **R43. Verifying.** The signer types the code and presses «Verificar». The code is
  accepted when an `active`, unexpired code of that signer has the same HMAC (constant-
  time comparison). Then: the code becomes `used`; the signer's `otp_verified_until` =
  now + 60 minutes and `otp_session_digest` = SHA-256 of the current HTTP session id; an
  `otp_verified` event is written. Otherwise the failed attempts of the active code grow
  by 1, an `otp_failed` event is written, and the page shows «El código no es correcto o
  ya venció.» (the same message for both cases).
- **R44. Bound to the browser session.** Signing or refusing requires that
  `otp_verified_until` is in the future and that `otp_session_digest` equals the hash of
  the current session id. Opening the link in another browser asks for a new code (our
  design: a forwarded link alone is not enough).
- **R45. Limits** (our design within NIST SP 800-63B-4 §3.1.3.2 and §3.2.2, §2.1 point
  18):
  - a code expires 10 minutes after it was sent and is accepted once;
  - after 5 failed attempts on one code, it becomes `locked`; the page shows «Demasiados
    intentos. Pida un código nuevo.»;
  - a new code may be sent 60 seconds after the previous one at the earliest: «Espere
    %(segundos)s segundos para pedir otro código.». A code whose delivery failed (R47,
    R140) does not start this wait, so the signer can ask again at once, for example
    by e-mail (R141) (#311);
  - at most 5 codes per signer in any 60 minutes, failed ones included: «Ha pedido
    demasiados códigos. Inténtelo de nuevo a las %(hora)s.»;
  - the signer's `otp_failures` counts consecutive failed attempts over **all** their
    codes. Sending a new code does not reset it; a successful verification and the
    responsible's unblocking do. At 15, the signer is `otp_blocked`: no code can be sent
    or verified, the page shows «Por seguridad, la verificación quedó bloqueada.
    %(empresa)s le contactará.», an `otp_blocked` event is written and the responsible
    gets an activity «Código de firma bloqueado». The responsible unblocks with
    «Desbloquear verificación» (event `otp_unblocked`).
- **R46. Expired codes.** The hourly job (R22) sets codes past their expiry to `expired`
  and deletes code records older than 30 days whose state is not `active` (they hold no
  secret, but nothing needs them; the events remain).
- **R47. Delivery failure.** If the channel reports a failure while sending (an
  exception from the mail server, or the bridge's errors), the code becomes `failed`, an
  `otp_delivery_failed` event is written with the reason (without the code), and the
  page shows «No pudimos enviar el código. Inténtelo de nuevo en unos minutos o avise a
  %(empresa)s.».
- **R48. Back end.** The request form shows per signer the code channel, the masked
  destination, the time of the last verification, and whether it is blocked. No screen
  shows a code or its HMAC; the field `code_hmac` is readable only by the superuser (no
  access group).
- **R49. Channel interface.** Channels are pluggable: `sign.oca.otp` delivers through a
  method `_sign_workflow_deliver_<channel>(code)` returning nothing or raising
  `SignWorkflowDeliveryError(reason)`. `_sign_workflow_destination_<channel>()` returns
  the full destination, and the channel's availability check
  `_sign_workflow_channel_available_<channel>()` returns an error message or `False`.
  Section N implements `whatsapp` this way.
- **R50. Channel availability at sending.** `action_send` refuses a signer whose channel
  is not available (for e-mail: no e-mail address; for WhatsApp: R136): «No se puede
  enviar el código a %(nombre)s por %(canal)s: %(motivo)s.» `%(canal)s` is the
  channel's short name («correo electrónico», «WhatsApp»), not the label of the field
  («Por correo electrónico», «Por WhatsApp»), which stays as it is in lists and forms
  (#311).

### G. Signing, fingerprints and document integrity

- **R51. Signing gate.** `action_sign` on a signer of a workflow request, from any
  route, is refused unless, in this order:
  1. the caller is the signer (R97, R98): «Solo el firmante puede firmar este
     documento.»;
  2. the request is `0_sent` and not past its expiry (R21): «Esta solicitud ya no se
     puede firmar.»;
  3. the signer is `invited` (R19);
  4. the consent is accepted (R35);
  5. the code is verified in this session when required (R44): «Verifique el código
     antes de firmar.»;
  6. the integrity check passes (R56).

  Each refusal raises a `ValidationError` (the page shows its text) and writes nothing.

- **R52. Original.** At sending, the request's `data` is copied, byte for byte, into
  `original_data` (binary, stored as attachment) with `original_filename` (the request's
  filename, else «<reference>.pdf»). The original cannot be changed afterwards by
  anyone.
- **R53. Fingerprints at sending.** `original_sha256` = SHA-256 of the original;
  `current_sha256` = the same value. Both are on the request form (read-only) and in the
  `sent` event.
- **R54. Fingerprints at each signature.** Signing (R51) locks the request row
  (`SELECT … FOR UPDATE`) before reading its PDF, so that two signers of a group signing
  at the same moment are serialised and the second signature is drawn on the PDF that
  already holds the first. After `sign_oca` has written the new PDF, `current_sha256` =
  SHA-256 of the new `data`, and the signer gets `sha256_before` and `sha256_after`. The
  `signed` event holds both, the signed time, the IP address, the user agent, the
  location when L2 allows it, and the names of the signer's fields with the SHA-256 of
  each value (not the value itself, our design: the value is on the PDF).
- **R55. `sign_oca`'s fields unchanged.** `signature_hash`, `current_hash` (SHA-1) and
  the inalterability chain keep being written by `sign_oca` as before. Our modules do
  not change their meaning or their computation.
- **R56. Integrity check.** Before each signature, the SHA-256 of the request's current
  `data` must equal `current_sha256`. If not: the signature is refused («El documento
  cambió después de enviarse y no se puede firmar. Avisamos a %(empresa)s.»), an
  `integrity_failure` event is written with both fingerprints, `integrity_alert` is set
  on the request (red banner on the form: «Alerta: el documento cambió fuera del proceso
  de firma.»), and the responsible gets an activity. The request stays `0_sent` so the
  responsible can cancel it (our design).
- **R57. Write protection.** Once a workflow request is sent, these cannot be written
  except by our own code paths (a context key set only inside our methods): `data`,
  `filename`, `signatory_data`, `template_id`, `record_ref`, `company_id`, `original_*`,
  `*_sha256`, `workflow_ref`; on signers `partner_id`, `role_id`, `sign_step`,
  `request_id`; adding or deleting signers. The error is «No se puede modificar un
  documento ya enviado a firmar.» Unlinking a sent request is governed by R114.
- **R58. What the signer saw.** The content route records, in a `viewed` event (at most
  one per signer per 10 minutes, our design, to keep the record readable), the SHA-256
  of the exact bytes it served. The first `viewed` event of a signer is their **receipt
  time** (Ley 126-02 Art. 11 asks to keep the time of receipt; R112).
- **R59. Download events.** Each download of the final document or the certificate
  through a signer link writes a `downloaded` event (file kind and fingerprint).
- **R60. No signing on closed requests** is already in R51 step 2; in addition the sign
  button of the signer page is not rendered when the request is closed (R103).

### H. Refusing, replacing a signer and cancelling

- **R61. Refusing.** An invited signer (code verified when required, R38) can press
  «Rechazar la firma». A dialog asks «Motivo del rechazo» (required, 3 to 1,000
  characters after trimming) and confirms with «Rechazar». Effects:
  - signer: `workflow_state = refused`, `refused_on`, `refusal_reason`;
  - request: state `4_refused`, closed (R7);
  - a `refused` event with the reason;
  - the responsible gets an e-mail «Firma rechazada: %(documento)s (%(referencia)s)»
    with the signer's name and the reason, and an activity;
  - every other signer who was invited or has signed gets «La solicitud de firma
    %(referencia)s quedó cerrada porque uno de los firmantes la rechazó.» **without**
    the reason or the name (our design: the reason may be private);
  - the page shows «Rechazó la firma. Avisamos a %(empresa)s.»
- **R62. Who may replace.** On a sent request, the responsible or a sign manager can
  press «Reemplazar firmante» on a signer who is `waiting` or `invited` (not `signed`,
  `refused` or `replaced`).
- **R63. Replacement wizard.** Fields: new contact (required, must have an e-mail), code
  channel (default: the replaced signer's), reason (required). The new contact cannot
  already be an active signer of the same role on the request: «Este contacto ya firma
  con ese rol.»
- **R64. Replacement effects.**
  1. the old signer becomes `replaced`, gets `replaced_on`, `replaced_by_id` and the
     reason, and its token is replaced by a new random value that is never sent (its old
     link answers like an unknown link, R96);
  2. a new signer is created with the same role and step, the new contact, the chosen
     channel, `workflow_key` the next free `S<n>`, and `replaces_id`;
  3. if their step is open, the new signer is invited at once (R16);
  4. a `replaced` event: old key, new key, both names, the reason, the user;
  5. the old signer gets an e-mail «Ya no se necesita su firma en %(documento)s
     (%(referencia)s). Si cree que es un error, avise a %(correo_empresa)s.» when they
     had been invited (our design).
- **R65. What carries over.** Nothing of the old signer carries over: no consent, no
  code, no field value (they had not signed).
- **R66. Completion counts active signers.** A request is complete when every active
  (not replaced) signer has signed. `sign_oca`'s `_check_signed` is extended to ignore
  replaced signers.
- **R67. Updating an e-mail address.** Correcting the e-mail of a signer's contact is
  done on the contact. If the signer was already invited, the responsible then presses
  «Reenviar invitación» (R26). The event `reminded` records the e-mail it went to
  (masked, R42). (Our design: no special flow.)
- **R68. Cancelling.** The responsible or a sign manager can cancel a request in
  `1_draft` or `0_sent` with «Cancelar solicitud», which asks a reason (required). In
  any closed state the button is hidden and `cancel()` raises «Una solicitud cerrada no
  se puede cancelar.» (this fixes F5 for workflow requests).
- **R69. Cancel effects.** State `3_cancel`; a `cancelled` event with the reason and the
  user; every signer who was invited or has signed gets «La solicitud de firma
  %(referencia)s fue cancelada por %(empresa)s.» with the reason when the canceller
  ticked «Incluir el motivo en el aviso» (default off, our design); links then show the
  cancelled page (R103).
- **R70. Programmatic cancel.** `cancel(reason=...)` is the single entry point; the
  wizard and section M's automatic cancellations call it. Called without a reason on a
  workflow request, it raises «Indique el motivo de la cancelación.»
- **R71. Signatures already given** stay on the request's PDF and in the evidence after
  refusal, cancellation or expiry. No final document or certificate is issued for a
  request that did not complete (our design), but the responsible can print the evidence
  report «Registro de evidencias» (R79) at any time.
- **R72. Delegation by the signer** (the signer naming someone else) is not offered. The
  signer refuses with a reason (for example «Debe firmar mi gerente») and the
  responsible replaces (our design).

### I. Evidence record and checking it later

- **R73. Event model.** `sign.oca.evidence.event`: request, sequence number (1, 2, … per
  request), type (R75), time (UTC, whole seconds), signer (nullable), actor, IP address,
  user agent, document fingerprint at that time (`doc_sha256`, nullable), data (JSON),
  `prev_hash`, `hash`. Events are created only by our code (with `sudo`); no access
  group may write or delete them. They are deleted only with their request (R114).
- **R74. Canonical form of an event.** The JSON object with exactly these keys: `seq`
  (integer), `type` (string), `at` (string `YYYY-MM-DDTHH:MM:SSZ`, UTC), `request` (the
  reference, R8), `signer` (`S<n>` or `null`), `actor` (`"system"`, `"signer"` or
  `"user:<display name of the user at that time>"`), `ip` (string, `""` when unknown),
  `user_agent` (string, at most 512 characters, `""` when unknown), `doc_sha256` (string
  or `null`), `data` (object). It is serialised as UTF-8 JSON with keys sorted, no
  spaces (`separators=(",", ":")`) and non-ASCII characters kept (`ensure_ascii=False`).
  The request's first event is `sent` with `seq` 1 (events before sending are not
  chained, our design: a draft has no reference yet).
- **R75. Event types:** `sent`, `invited`, `reminded`, `viewed`, `consent_accepted`,
  `otp_sent`, `otp_verified`, `otp_failed`, `otp_delivery_failed`, `otp_blocked`,
  `otp_unblocked`, `otp_channel_changed`, `signed`, `refused`, `replaced`,
  `expiry_changed`, `expired`, `cancelled`, `integrity_failure`, `completed`,
  `certificate_issued`, `downloaded`, `source_updated` (section M).
- **R76. Chain.** `hash` = SHA-256 hex of the ASCII bytes of `prev_hash`, one newline
  byte (`0x0A`), and the canonical form (R74). `prev_hash` of `seq` 1 is 64 zeros; of
  `seq` _n_ it is the `hash` of `seq` *n*−1. Events are appended under the request row
  lock of R54 (or an equivalent lock for events outside signing), so sequence numbers
  have no gaps.
- **R77. Check in the back end.** The request form has «Comprobar evidencias». It
  recomputes every hash and reports either «Registro íntegro: %(n)s eventos, último hash
  %(hash)s.» or «El registro no coincide a partir del evento %(n)s.» Test 33 changes one
  stored IP address directly in SQL and expects the second message with that event's
  number.
- **R78. Real addresses.** The IP address is the one `sign_oca` uses
  (`request.httprequest.access_route[-1]`, which relies on Odoo's proxy mode for the
  real client address), or `""` outside an HTTP request. The user agent is the request's
  `User-Agent` header. An event written while handling a webhook (R140) has both empty:
  the address and browser are the provider's, not the signer's, and must not read as
  evidence about the signer (#311).
- **R79. Evidence report.** «Registro de evidencias» (QWeb PDF, Spanish): the request's
  header data and every event in order, with all fields of R74, at any state. Internal
  users only.
- **R80. Evidence package.** At completion (R87) a JSON file «Evidencia
  %(referencia)s.json» is attached to the request. It is a JSON object (serialised as
  R74, with 2-space indentation for readability) with:
  - `format`: `"sign_oca_workflow.evidence/1"`;
  - `request`: reference, name, company name, company tax id (`vat`), responsible's
    name, sent at, completed at, expiry date, time zone used;
  - `documents`: original file name, `original_sha256`, `final_sha256`, number of pages,
    verification code (R86);
  - `signers`: for each signer in key order: key, step, role, name, e-mail, phone when a
    WhatsApp code was used, state, invited at, signed at, `sha256_before`,
    `sha256_after`, IP address and user agent at signing, location when kept (L2), the
    consent (text version, language, `body_sha256`, `rendered_sha256`, rendered HTML,
    accepted at) and the code (channel, masked destination, verified at);
  - `events`: every event in canonical form plus its `prev_hash` and `hash`;
  - `chain_head`: the `hash` of the last event included.

  The package is built after the `completed` event, so `chain_head` is that event's
  hash. Its SHA-256 (`package_sha256`) is printed on the certificate and written in the
  `certificate_issued` event (which therefore is not inside the package).

- **R81. Offline check script.** The module ships `tools/verificar_evidencia.py`, a
  Python 3 script that uses only the standard library.
  `python3 verificar_evidencia.py evidencia.json [documento.pdf]` prints, in Spanish,
  whether each event hash and the chain head are correct, and, when a PDF is given,
  whether its SHA-256 equals `final_sha256` or `original_sha256`. Exit code 0 when
  everything matches, 1 otherwise. README/USAGE explains how to use it and how to check
  a fingerprint with `sha256sum` (Linux), `shasum -a 256` (macOS) or
  `certutil -hashfile <archivo> SHA256` (Windows).
- **R82. Public check page.** `/verificar-firma` (public, no login, Spanish, company
  logo of the database's main company): a field «Código de verificación» and a file
  picker «O elija el archivo PDF». The browser computes the file's SHA-256 with the Web
  Crypto API and sends only the fingerprint (the file never leaves the visitor's
  computer); a «Huella SHA-256» text field accepts a fingerprint typed by hand. The Web
  Crypto API works only in a secure context (HTTPS or `localhost`); elsewhere the file
  picker is hidden and only the typed fingerprint and the code work. The server answers:
  - for a code or fingerprint matching the final document of a completed workflow
    request: «Coincide con el documento firmado %(referencia)s de %(empresa)s,
    completado el %(fecha)s. Firmantes: %(n)s. Huella del documento firmado:
    %(huella)s.» (no signer names or e-mails, our design);
  - otherwise: «No encontramos un documento firmado con ese código o esa huella. Esto no
    prueba que el documento sea falso: compruebe que eligió el archivo que recibió por
    correo, sin abrirlo y guardarlo de nuevo.»

  Matching the **original** fingerprint is not offered (our design: it would reveal that
  an unsigned document was sent). The answer is the same for cancelled, refused and
  expired requests as for unknown ones.

- **R83. Rate limit of the check page.** At most 10 lookups per IP address per minute;
  more answer HTTP 429 with «Demasiadas consultas. Espere un minuto.» (our design).
- **R84. How a third party checks a document** (text of USAGE.md and of the
  certificate's back page, R89):
  1. compute the SHA-256 of the signed PDF they were given and compare it with «Huella
     del documento firmado» on the certificate; or use the check page (R82);
  2. ask the company for the evidence package and run the script (R81), or recompute the
     hashes with any SHA-256 tool following R74 and R76;
  3. compare the chain head of the package with the one on a copy of the certificate
     that the signers received by e-mail.

### J. Completion, final document and certificate

- **R85. Completion trigger.** When the last active signer signs, `sign_oca` sets
  `2_signed`. In the same transaction our completion runs: R86 to R92, then the source
  record hook (R121).
- **R86. Final stamp.** A verification code is generated: 12 characters from the
  alphabet `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (no `I`, `O`, `0`, `1`), shown in groups
  of four (`K7QF-2M9X-H4TA`), unique in the database. If the company setting «Sellar las
  páginas» (R145, default on) is on, every page of the PDF gets a footer line in 7-point
  type, 12 points above the bottom edge: «Firmado electrónicamente · %(referencia)s ·
  Verificación: %(base_url)s/verificar-firma · Código %(codigo)s». The result is the
  final document: `data` is replaced by it, `final_sha256` = its SHA-256 and
  `current_sha256` = the same.
- **R87. `completed` event** with `final_sha256`, the verification code and the number
  of signers; then the evidence package (R80).
- **R88. Certificate.** QWeb PDF «Certificado de finalización» (Spanish,
  `web.external_layout` of the company), attached as «Certificado %(referencia)s.pdf».
  Front page:
  - document: name, reference, original file name, pages, verification code;
  - «Huella del documento original (SHA-256)» and «Huella del documento firmado
    (SHA-256)»;
  - company (name, tax id), responsible, sent at, completed at, expiry date;
  - per signer in step order: name, e-mail (R109 for masking), role, step, invited at,
    first viewed at, consent (version, accepted at, `rendered_sha256`), code (channel,
    masked destination, verified at, or «Sin código»), signed at (UTC and local), IP
    address and browser (R109), location when kept, `sha256_after`;
  - the evidence summary: number of events, «Último hash del registro» (chain head),
    «Huella del paquete de evidencias (SHA-256)» (`package_sha256`);
  - the certificate statement (R110) with its version.
- **R89. Back page.** «Cómo comprobar este documento» (R84 in Spanish) and «Qué prueba
  este certificado y qué no» (§2.2 third point, in Spanish, our words).
- **R90. `certificate_issued` event** with the certificate's SHA-256 and
  `package_sha256`.
- **R91. Completion e-mails.** One e-mail «Documento firmado: %(documento)s
  (%(referencia)s)» to each active signer and to the responsible, with the final
  document and the certificate attached, and the text «Todos los firmantes firmaron
  «%(documento)s». Adjuntamos el documento firmado y el certificado de finalización.
  Guarde ambos archivos: el certificado le permite comprobar más adelante que el
  documento no cambió.» Signers get the certificate version for signers (R109).
  `sign_oca`'s own copy e-mail (F10) is not sent for workflow requests, whatever the
  company flag says (our design: one e-mail, with the certificate). The company flag
  `sign_oca_send_sign_request_copy` is shown in our settings as «Enviar a los firmantes
  el documento firmado y el certificado»; when it is off, only the responsible gets the
  e-mail.
- **R92. Downloads from the signer link.** After completion, the signer's link shows
  «Documento firmado» with buttons to download the final document and the certificate,
  for the number of days set in the company (R145, default 30) after completion; later
  it shows «El enlace para descargar venció. Pida una copia a %(correo_empresa)s.» (our
  design: a forwarded link should not expose the document for ever).

### K. Public pages: guessed links, forwarded links, other signers' data, changed documents

- **R93. Tokens.** Signer tokens stay `portal.mixin`'s random `uuid4` (122 random bits).
  Our routes take the signer id and token in the path like `sign_oca`'s.
- **R94. Unknown or wrong link.** Any signer route called with an unknown id, a wrong
  token, or the token of a replaced signer answers HTTP 404 with the same page «Este
  enlace no es válido. Revise que copió el enlace completo del correo.», whatever the
  reason (no redirect to `/my`, no hint that the id exists).
- **R95. Guessing.** Failed token checks are counted per IP address. After 20 failures
  in 10 minutes from one address, every signer route answers HTTP 429 «Demasiados
  intentos. Inténtelo más tarde.» to that address for 10 minutes. Neither the token nor
  the id is logged; the address is kept for 24 hours only (our design).
- **R96. Old links.** A replaced signer's link (R64) is an unknown link (R94).
- **R97. Token required to act.** The routes that show or change a signer (page,
  content, info, consent, code, sign, refuse, downloads) require the signer's token,
  compared in constant time, **even when a user is logged in**. The only exception is a
  logged-in user whose partner is the signer's partner, who may act without the token
  (**sign_oca**'s back-end `sign()` opens the same link). A sign user or manager who can
  read the signer through access rules but is someone else gets the 404 of R94. This
  closes F6 (upstream candidate).
- **R98. Back-end signing.** `action_sign` called through RPC by a user whose partner is
  not the signer's partner is refused: «Solo el firmante puede firmar este documento.»
  (R51 step 1).
- **R99. What a signer's page receives.** `get_info` (and our state route) returns to a
  signer only: their own items with values; the other roles' items **without** `value`
  and `default_value`; their own name and masked e-mail (R42); no other signer's name,
  e-mail, phone, IP address, consent or code state. The PDF already shows what earlier
  signers wrote on it; nothing else about them is sent (our design).
- **R100. Headers.** Every signer route and the check page set
  `Cache-Control: no-store`, `Referrer-Policy: no-referrer` (the token is in the URL and
  must not leak to linked sites) and `X-Robots-Tag: noindex, nofollow`.
- **R101. Identity line.** At the top of the signer page: «Esta solicitud es para
  %(nombre)s (%(correo_enmascarado)s). Si usted no es esa persona, no continúe y avise a
  %(empresa)s.» (forwarded links).
- **R102. Forwarded links** are handled by R44 (the code is bound to the session and
  goes to the signer's own e-mail or phone), R101 and R92. A signer with channel `none`
  is only as protected as their e-mail box; the request form shows «Sin código» next to
  such signers (our design: the responsible sees the weaker choice).
- **R103. State pages.** With a valid token, the page shows, instead of the document:
  - before the signer's turn: R19's text;
  - already signed, request not complete: «Ya firmó. Le enviaremos el documento firmado
    cuando firmen todos.»;
  - completed: R92;
  - refused: «Esta solicitud fue rechazada y quedó cerrada.»;
  - cancelled: «Esta solicitud fue cancelada por %(empresa)s.»;
  - expired: «Esta solicitud venció el %(fecha)s.»;
  - the signer was replaced: R94.
- **R104. Changed documents.** R52–R57 keep the original and refuse to sign a document
  that changed outside the process; the invitation carries the original's fingerprint
  (R17), so a signer can later show which document they were asked to sign.

### L. Legal choices, statements and retention

- **R105. Where.** Settings > «Firma electrónica» (sign administrators only): the legal
  choices L1–L4 of R106, the certificate statement (R110), the defaults of R145, and
  buttons «Textos de consentimiento» and «Historial de decisiones».
- **R106. Legal choices.** Company fields with **no default**. Each option shows its
  label, its effect and its source; the help under each choice says «Elija con el
  criterio de su asesor legal. La aplicación no decide por usted y guarda quién eligió y
  cuándo.» Sending is blocked until all four are chosen (R3).

  **L1. `sign_workflow_agreement_basis`: how the parties' agreement to sign
  electronically is shown.** Label «Acuerdo de las partes para firmar electrónicamente».

  | Value             | Label (es)                                               | Effect                                                                                                        | Sources shown                                                                                                               |
  | ----------------- | -------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
  | `in_flow`         | «La aceptación del firmante en la página de firma»       | The consent step (section E) is the agreement. Nothing more is required.                                      | Ley 126-02 arts. 13 y 14; Decreto 335-03 art. 87.2; Resolución INDOTEL 067-2025 art. 8                                      |
  | `prior_agreement` | «Un acuerdo previo registrado con cada contacto, además» | Sending needs a recorded prior agreement with each external signer's company or person (R108); consent stays. | Decreto 335-03 art. 1, numeral 17 («por acuerdo entre las partes»); Ley 126-02 art. 17 (procedimiento acordado previamente) |

  **L2. `sign_workflow_technical_data`: which technical data of the signer are kept.**
  Label «Datos técnicos del firmante que se guardan».

  | Value                 | Label (es)                                                      | Effect | Sources shown                                                                                |
  | --------------------- | --------------------------------------------------------------- | ------ | -------------------------------------------------------------------------------------------- |
  | `ip_browser`          | «Dirección IP y navegador»                                      | R109   | Ley 172-13 arts. 5.2 y 5.8 (datos adecuados y no excesivos)                                  |
  | `ip_browser_location` | «Dirección IP, navegador y ubicación si el firmante la permite» | R109   | Ley 126-02 art. 10 (identificación del autor y fiabilidad); Ley 172-13 arts. 5.3, 5.4 y 27.4 |

  **L3. `sign_workflow_certificate_party_data`: what signers see about the other signers
  in the certificate they receive.** Label «Datos de los demás firmantes en el
  certificado que reciben los firmantes».

  | Value    | Label (es)                                               | Effect | Sources shown                                                                            |
  | -------- | -------------------------------------------------------- | ------ | ---------------------------------------------------------------------------------------- |
  | `full`   | «Completos: correo, dirección IP, navegador y ubicación» | R109   | Ley 126-02 arts. 10 y 11 (identificación, origen y destino); Ley 172-13 arts. 4.4 y 27.4 |
  | `masked` | «Enmascarados: parte del correo y de la dirección IP»    | R109   | Ley 172-13 arts. 5.8 (datos no excesivos) y 28 (cesión a terceros)                       |

  **L4. `sign_workflow_retention`: the minimum time requests and their evidence are
  kept.** Label «Plazo mínimo de conservación».

  | Value    | Label (es)                                         | Effect                                                                                                                             | Sources shown                                                                                            |
  | -------- | -------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
  | `10`     | «10 años»                                          | `retention_years` = 10 (R113, R114).                                                                                               | Ley 11-92 art. 50, literal h (documentos de las operaciones del contribuyente); Decreto 335-03 art. 88.1 |
  | `custom` | «Otro plazo, según la norma que indique su asesor» | Two more fields become required: «Años» (integer ≥ 1) and «Norma que fija el plazo» (text). `retention_years` = the years entered. | Decreto 335-03 arts. 88.1 y 88.3 (el plazo lo fijan las normas de cada materia); Ley 172-13 arts. 8 y 15 |

  The «Sources shown» column is shown under each option, as text, in Spanish. Changing
  L4 changes `retention_until` of requests closed afterwards only; requests already
  closed keep theirs (our design: a shorter period chosen later must not shorten what
  was promised in consent texts already accepted).

- **R107. History of decisions.** Every change of L1–L4 and of the statement creates a
  `sign.oca.workflow.legal.decision`: company, setting, old value, new value, the source
  text shown with the option at that moment, user, time, optional note. Read-only for
  everyone; listed in «Historial de decisiones».
- **R108. Effect of L1 `prior_agreement`.** Contacts get «Acuerdo de firma electrónica»
  (on the commercial partner): date, an optional attached document, a note, recorded by
  and on. With L1 = `prior_agreement`, `action_send` refuses a signer whose commercial
  partner has no such agreement: «%(nombre)s no tiene registrado un acuerdo previo para
  firmar electrónicamente.» Internal users' partners are exempt (our design: employees
  sign under their employment terms, which the company manages elsewhere). The consent
  step (section E) applies under both options.
- **R109. Effect of L2 and L3.**
  - L2 `ip_browser`: `ask_location` is forced off on workflow requests and hidden;
    `{datos_tecnicos}` = «la dirección IP y el navegador desde los que actúa».
  - L2 `ip_browser_location`: `ask_location` stays as set on the request;
    `{datos_tecnicos}` = «la dirección IP y el navegador desde los que actúa y, si usted
    lo permite en su navegador, su ubicación aproximada».
  - L3 `full`: the certificate sent to signers shows every signer's e-mail, IP address,
    browser and location as the internal one does.
  - L3 `masked`: in the certificate sent to signers, **other** signers' e-mails are
    masked (R42), their IP addresses masked (IPv4: last number replaced by `x`,
    `198.51.100.x`; IPv6: the first three groups followed by `::x`), and their browser
    and location omitted. A signer's own data is shown in full. The internal certificate
    attached to the request and the evidence package are always complete.
- **R110. Certificate statement.** A company HTML field «Declaración del certificado»,
  versioned like consent texts (draft → active; every activation recorded with R107).
  Shipped default (Spanish, our words; activated at installation because it states only
  facts with their sources, our design):

  > Este certificado describe cómo se firmó el documento indicado. Cada firmante abrió
  > un enlace personal enviado a su correo electrónico, aceptó el texto de
  > consentimiento indicado, verificó un código de un solo uso cuando así se indica, y
  > firmó con una imagen dibujada, escrita o cargada. No se usó un certificado de firma
  > digital emitido por una entidad de certificación autorizada por el INDOTEL. Las
  > huellas SHA-256 permiten comprobar que el documento no cambió después de firmarse.
  >
  > Referencias: Ley 126-02, artículos 9 y 10 (valor probatorio de los documentos
  > digitales); Decreto 335-03, artículo 1, numeral 17 (firma electrónica); Resolución
  > 067-2025 del INDOTEL, artículo 8 (firma electrónica simple).
  >
  > Este certificado no es una opinión legal.

- **R111. No promises.** No string of the four modules (Python, XML, JavaScript,
  `i18n/es.po`), no mail template and no report may contain, ignoring case and accents:
  «legalmente válid», «legalmente vinculante», «validez legal», «plena validez»,
  «equivalente a la firma manuscrita», «equivale a una firma manuscrita», «firma
  calificada», «firma avanzada», «firma digital certificada», «legally binding»,
  «legally valid», «court-admissible», «garantiza». Test 58 scans the modules' files for
  these phrases. A business that edits the statement or consent text may write what it
  wants; the edit is recorded (R107).
- **R112. Clear rules built in** (each editable only where said):
  - **Keep the document in its original format with its origin, destination and times of
    sending and receipt** (Ley 126-02 Art. 11): the original (R52), the final document,
    the e-mail address each invitation went to and its time (`invited` events), and the
    first view (receipt, R58) are kept for every signer. Not editable.
  - **e-CF are signed only with a certificate from an INDOTEL-authorised entity** (Ley
    32-23 Art. 6; survey §1.3 point 12): «Enviar a firmar» (section M) is never offered
    on `account.move`, and `action_send` refuses a request whose `record_ref` is an
    `account.move`: «Los comprobantes fiscales electrónicos se firman con el certificado
    digital de la empresa, no con este proceso.» Not editable.
  - **Retention** follows L4, editable by the business (R113).
- **R113. Retention period.** `retention_until` of a request = the date it closed
  (completed, refused, cancelled or expired) + the company's `retention_years` (L4) at
  that moment. Shown on the request form. A person's request to delete their data does
  not shorten it (Ley 172-13 Art. 8, §2.1 point 16); the business answers such requests
  itself.
- **R114. Deleting.** A sent workflow request (and so its signers, events, acceptances
  and attachments) cannot be deleted before `retention_until`, nor while it is open:
  «Esta solicitud debe conservarse hasta el %(fecha)s.». After that date a sign
  administrator may delete it. Nothing is ever deleted automatically (our design: the
  business decides). Archiving is always allowed. A draft that was never sent can be
  deleted as in `sign_oca`.

### M. Sending from a quotation or a contract

Generic part (in `sign_oca_workflow`, I1):

- **R115. Record mixin.** An abstract model `sign.oca.workflow.source.mixin` gives a
  model: a computed list of its requests (`record_ref` pointing to the record), a smart
  button «Firmas» (count, opening that list), «Enviar a firmar» (R116), and the hooks
  `_sign_workflow_report()` (the report to render), `_sign_workflow_default_signers()`
  (list of role, contact, step, channel), `_sign_workflow_watched_fields()` (R119),
  `_sign_workflow_on_completed(request)` (R121) and `_sign_workflow_document_name()`.
- **R116. «Enviar a firmar» wizard.** Shown to sign users on records of a model that
  uses the mixin, when no request of the record is `0_sent`. Fields:
  - «Documento»: «Documento del registro con página de firmas» (default) or a template
    whose model is the record's model;
  - signer lines (role, contact, step, code channel), filled from
    `_sign_workflow_default_signers()`, editable, at least one;
  - expiry date, reminder interval and limit (defaults R20, R23), message.

  «Enviar» creates the request (name = `_sign_workflow_document_name()`, `record_ref` =
  the record, company = the record's company) and calls `action_send` (R3 applies).

- **R117. Document with a signature page.** For the default option the PDF is the
  record's report (`_sign_workflow_report()`, rendered once, at the moment of sending)
  followed by one or more pages «Página de firmas» generated by our module, of the same
  size as the report's last page. Each signer gets a block, in step order: the role
  name, the contact's name, a `signature` field (required, 60 mm × 20 mm) and a `text`
  field «Nombre y cargo» (optional, filled by default with the signer's name, F9). At
  most four blocks per page. The page heading is «Página de firmas de %(documento)s»,
  and it repeats the record's reference and date so that it cannot be confused with
  another document (our design).
- **R118. Roles.** The module ships two roles: «Cliente» and «Empresa» (records of
  `sign.oca.role`, partner policy `empty`). Section M's defaults use them.
- **R119. The record changes after sending.** If a watched field of the record (R115) is
  written while one of its requests is `0_sent`, that request is cancelled (R70) with
  the reason «El documento de origen cambió después de enviarse a firmar.», the signers
  are told as in R69 (with the reason), and the user who made the change sees a
  notification «La solicitud de firma %(referencia)s se canceló porque el documento
  cambió.» (our design: what the signers see must stay what the record says).
- **R120. Not offered on invoices.** R112 second point.
- **R121. Completion hook.** After R85–R92, `_sign_workflow_on_completed(request)` is
  called on the source record, and a `source_updated` event records what it did (for
  example `{"model": "sale.order", "confirmed": true}`). A failure in the hook does not
  undo the completion: it is logged as an event with the error text and the responsible
  gets an activity «No se pudo actualizar %(documento)s después de la firma» (our
  design).

Quotations (`sale_sign_oca_workflow`, I6):

- **R122.** `sale.order` uses the mixin. «Enviar a firmar» shows on quotations in
  `draft` or `sent`. Report: `sale.action_report_saleorder`. Default signers: «Cliente»
  = the order's `partner_id`, step 1, code by the company default; and, only when the
  company setting «La empresa también firma los presupuestos» (default off) is on,
  «Empresa» = the salesperson's partner, step 2, no code. Default expiry date: the
  order's `validity_date` when set (R20 otherwise). Document name: «Presupuesto
  %(nombre)s».
- **R123. Watched fields:** `order_line`, `partner_id`, `pricelist_id`,
  `payment_term_id`, `currency_id`, `note`, `validity_date`, and what else the signer
  agreed to (#311): `client_order_ref` (the customer's reference), `date_order`,
  `partner_invoice_id`, `partner_shipping_id` and `fiscal_position_id`. The
  salesperson (`user_id`) is not watched. The order date that Community writes when it
  confirms the order (for example after a payment, R127) does not count as a change.
- **R124. Community's own signature.** While a request of the order is `0_sent`,
  `_has_to_be_signed()` returns `False`, so the portal does not offer Community's
  signature at the same time.
- **R125. Sending marks the quotation sent.** Sending a request for a `draft` order sets
  it to `sent`, as sending it by e-mail does (our design).
- **R126. On completion:** the order gets `signed_by` = the «Cliente» signer's name,
  `signed_on` = that signer's signing time, `signature` = the image of that signer's
  first signature field; a chatter message «Presupuesto firmado electrónicamente
  (%(referencia)s).» with the final document and the certificate attached.
- **R127. Confirmation.** If the company setting «Confirmar el pedido al completarse la
  firma» (default on) is on, the order is still `draft` or `sent`, it is not past its
  `validity_date`, and `_has_to_be_paid()` is `False`, the order is confirmed
  (`action_confirm`). If it is past its validity date, it is not confirmed and the
  salesperson gets an activity «La firma se completó después de la validez del
  presupuesto».
- **R128. Order form.** Smart button «Firmas»; on the order, a read-only «Firma
  electrónica» field showing the reference and state of the latest request.

Contracts (`contract_sign_oca_workflow`, I7):

- **R129.** `contract.contract` (OCA) uses the mixin. «Enviar a firmar» shows on any
  active contract. Report: `contract.report_contract`. Default signers: «Cliente» = the
  contract's `partner_id`, step 1, code by the company default; «Empresa» = the
  contract's responsible user's partner (`user_id`), step 2, no code (both on by
  default, our design: contracts usually bind both parties). Document name: «Contrato
  %(nombre)s».
- **R130. Watched fields:** `partner_id`, `invoice_partner_id`, `contract_line_ids`,
  `payment_term_id`, `fiscal_position_id`, `currency_id`, `note`, `date_end`, and
  (#311) the contract's `name`, its reference (`code`) and its `date`. The contract's
  responsible (`user_id`) is not watched.
- **R131. On completion:** the contract gets `signed_on` («Firmado el», datetime of the
  last signature) and `sign_request_id` (the completed request), and a chatter message
  «Contrato firmado electrónicamente (%(referencia)s).» with the final document and the
  certificate attached. Nothing else on the contract changes (OCA's contract has no
  state to move).
- **R132. Contract form.** Smart button «Firmas»; `signed_on` in the header area,
  read-only; a filter «Firmados» / «Sin firmar».

### N. One-time code by WhatsApp (`sign_oca_workflow_whatsapp`, I5)

- **R133. Channel.** Adds `whatsapp` («Por WhatsApp») to `otp_channel` through R49. In
  sentences (R50) the channel is called «WhatsApp».
- **R134. Settings.** Company settings «Código por WhatsApp»: the gateway (a
  `mail.gateway` of type `whatsapp` of the company, or without company) and the template
  (a `mail.whatsapp.template` of that gateway, category `authentication`, state
  `approved`). CONFIGURE.md explains, in our words, how to create a copy-code
  authentication template at Meta with a code expiry of 10 minutes and a time to live of
  10 minutes or less (Meta's public documentation, sources §6), then import it with
  OCA's template sync.
- **R135. Destination.** The signer contact's `phone`, normalised to E.164 with
  Community's `_phone_format` (contact's country, else company's). Shown masked (R42).
- **R136. Availability** (`_sign_workflow_channel_available_whatsapp`, R49, R50):
  refused with a reason when the gateway or template is not set or not approved, the
  phone is missing or cannot be normalised, or `mail_gateway_whatsapp_document`'s
  consent check (`mail.whatsapp.consent._whatsapp_block_reason` with the gateway, the
  consent found for that phone, and the template) returns a reason. The reason is shown
  as is.
- **R137. Message.** One `POST` to Meta's messages endpoint of the gateway, through
  `mail.gateway.whatsapp._whatsapp_post`, with exactly:

  ```json
  {
    "messaging_product": "whatsapp",
    "recipient_type": "individual",
    "to": "+18095550101",
    "type": "template",
    "template": {
      "name": "<template name>",
      "language": {"code": "<template language>"},
      "components": [
        {"type": "body", "parameters": [{"type": "text", "text": "<code>"}]},
        {
          "type": "button",
          "sub_type": "url",
          "index": "0",
          "parameters": [{"type": "text", "text": "<code>"}]
        }
      ]
    }
  }
  ```

  (Meta: the code appears twice; at most 15 characters; authentication templates must go
  to a phone number, never to a BSUID.)

- **R138. Nothing kept with the code.** The bridge does **not** post a message in the
  WhatsApp conversation or on any chatter, creates no `mail.notification`, and never
  stores the payload. It stores on the code record only Meta's message id (wamid) and
  the delivery status.
- **R139. Errors.** An HTTP error is classified with `_whatsapp_error`
  (`mail_gateway_whatsapp_document`) and handled as R47 with Meta's code and details in
  the event (never the code). Error 131062 cannot happen (we always send to a phone); if
  it does, it is handled the same way.
- **R140. Status webhooks.** When a status webhook (handled by
  `mail_gateway_whatsapp_document`) reports `failed` for a wamid stored on a code
  record, the code becomes `failed` and an `otp_delivery_failed` event is written with
  Meta's error code and an empty address and browser (R78); `delivered` and `read` set the code's delivery status (no event,
  our design). Other wamids are left to the WhatsApp module as before.
- **R141. Fallback.** With the company setting «Permitir pedir el código por correo si
  WhatsApp falla» (default off), the page offers «Enviar el código por correo» after a
  WhatsApp failure; using it writes `otp_channel_changed` (from `whatsapp` to `email`,
  actor `signer`). Off: the page tells the signer to contact the company.
- **R142. Without the bridge.** `sign_oca_workflow` alone never imports or calls any
  WhatsApp code.

### O. Security, multi-company and configuration

- **R143. Groups.** `sign_oca`'s groups are reused: «User: Own Documents Only» sends and
  manages own requests (replace, cancel, extend, resend on requests where they are
  responsible); «User: All Documents» does so on all requests of their companies;
  «Administrator» manages settings, legal choices, consent texts and statements,
  unblocks codes and deletes after retention.
- **R144. Multi-company.** Consent texts, statements, legal choices, decisions,
  sequences and defaults are per company. A request uses its own company's. Record rules
  on our models follow the request's company.
- **R145. Company defaults** (Settings > «Firma electrónica»): default validity (days,
  30), reminder interval (days, 3), reminder limit (3), default code channel (`email`),
  «Sellar las páginas» (on), download days after completion (30), the copy flag of R91,
  and for the glue modules their settings (R122, R127). Defaults are ordinary settings,
  not legal choices, and need no history.
- **R146. Translations.** All strings of the four modules in `i18n/es.po`; the e-mails,
  pages, certificate and evidence report are in Spanish for every signer (our design:
  the certificate must read the same for every party; other languages are a later
  issue).
- **R147. No outside call.** `sign_oca_workflow` makes no HTTP call at all; the bridge
  calls only Meta through the WhatsApp gateway, and only when a signer asks for a code.

## Data

All models are new unless stated. "Request" is `sign.oca.request`, "signer" is
`sign.oca.request.signer` (both **sign_oca**).

| Model / extension                    | Fields (our names)                                                                                                                                                                                                                                                                                                                                                    |
| ------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `sign.oca.request` (extended)        | `workflow_enabled`, `workflow_ref`, `state` (+ `4_refused`, `5_expired`), `expiry_date`, `reminder_interval_days`, `reminder_limit`, `original_data`, `original_filename`, `original_sha256`, `current_sha256`, `final_sha256`, `verification_code`, `package_sha256`, `integrity_alert`, `closed_on`, `retention_until`, `cancel_reason`, `statement_id`.            |
| `sign.oca.request.signer` (extended) | `sign_step`, `workflow_state`, `workflow_key`, `invited_on`, `last_reminder_on`, `reminders_sent`, `otp_channel`, `otp_verified_until`, `otp_session_digest`, `otp_failures`, `otp_blocked`, `consent_text_id`, `sha256_before`, `sha256_after`, `refused_on`, `refusal_reason`, `replaced_on`, `replaced_by_id`, `replaces_id`, `replace_reason`, `first_viewed_on`. |
| `sign.oca.template` (extended)       | `validity_days`, `reminder_interval_days`, `reminder_limit`, `step_ids`.                                                                                                                                                                                                                                                                                              |
| `sign.oca.template.step`             | template, role, step.                                                                                                                                                                                                                                                                                                                                                 |
| `sign.oca.consent.text`              | company, lang, version, title, body, state, activated_on, activated_by, body_sha256.                                                                                                                                                                                                                                                                                  |
| `sign.oca.consent.acceptance`        | signer, request, text, lang, rendered_html, rendered_sha256, checkbox_label, accepted_on, ip, user_agent, doc_sha256.                                                                                                                                                                                                                                                 |
| `sign.oca.otp`                       | signer, channel, destination_masked, code_hmac, created_on, expires_on, failed_attempts, state (`active`, `used`, `superseded`, `expired`, `locked`, `failed`), delivery_status, provider_message_id, failure_reason.                                                                                                                                                 |
| `sign.oca.evidence.event`            | request, seq, type, at, signer, actor, ip, user_agent, doc_sha256, data (JSON), prev_hash, hash.                                                                                                                                                                                                                                                                      |
| `sign.oca.certificate.statement`     | company, version, body, state, activated_on, activated_by.                                                                                                                                                                                                                                                                                                            |
| `sign.oca.workflow.legal.decision`   | company, setting, old_value, new_value, source_text, user, at, note.                                                                                                                                                                                                                                                                                                  |
| `res.company` (extended)             | L1–L4 fields (R106) with `retention_years` and `retention_rule` (L4 `custom`), the defaults of R145, WhatsApp gateway and template (bridge), glue settings.                                                                                                                                                                                                           |
| `res.partner` (extended)             | `sign_agreement_ids` (R108): `sign.oca.prior.agreement` (partner, date, attachment, note, recorded_by, recorded_on).                                                                                                                                                                                                                                                  |
| `sign.oca.workflow.throttle`         | kind (`token`, `check`), ip_digest (SHA-256 of the address), at. Rows older than 24 hours are deleted by the hourly job (R95, R83).                                                                                                                                                                                                                                   |
| `sale.order` (extended, I6)          | through the mixin only (plus the computed «Firma electrónica» display).                                                                                                                                                                                                                                                                                               |
| `contract.contract` (extended, I7)   | `signed_on`, `sign_request_id`.                                                                                                                                                                                                                                                                                                                                       |

Attachments on a completed request: «Original %(referencia)s.pdf» (`original_data`), the
final document (`data`), «Certificado %(referencia)s.pdf» (internal version), «Evidencia
%(referencia)s.json».

## Screens

- Request form: header buttons «Enviar» (`sign_oca`), «Reenviar invitación» (per
  signer), «Reemplazar firmante», «Cambiar fecha límite», «Cancelar solicitud»,
  «Comprobar evidencias», «Registro de evidencias», «Certificado»; tabs «Firmantes»
  (R11), «Evidencias» (events list, read-only), «Huellas» (original, current, final
  fingerprints; verification code).
- Template form: «Orden de firma» table, validity and reminder defaults.
- Settings > «Firma electrónica»: R105, R145, bridge block.
- Contact form: «Acuerdos de firma electrónica» tab when L1 = `prior_agreement`.
- Signer page: identity line, consent panel, code panel, document with fields, «Validar
  y firmar» (sign_oca's button), «Rechazar la firma», state pages.
- `/verificar-firma`.

## Acceptance tests

### Common data

- Company **C**: «Firmas de Prueba SRL», `vat` `199009101`, e-mail `firmas@example.com`,
  country DO, partner `tz` `America/Santo_Domingo`, language `es_DO` (activated).
  `web.base.url` = `https://erp.example.com`.
- Company **C2**: «Otra Empresa de Prueba SRL», `vat` `199009102`.
- Users: **U1** «Ana Prueba» (C; sign «User: All Documents»; tz
  `America/Santo_Domingo`); **U2** «Luis Administrador» (C; sign «Administrator»,
  Settings); **U3** «Marta Ventas» (C; sign «User: Own Documents Only», sales user);
  **U4** «Pedro Portal» (portal user of P1).
- Contacts: **P1** «Cliente Ficticio SRL», `cliente@example.com`, phone
  `+1 809 555 0101`, country DO, lang `es_DO`; **P2** «Gerente Ficticio»,
  `gerente@example.com`, phone `+1 829 555 0102`; **P3** «Testigo Ficticio»,
  `testigo@example.com`; **P4** «Reemplazo Ficticio», `reemplazo@example.com`; **P5**
  «Sin Correo Ficticio», no e-mail.
- Legal choices of C made by U2 on 2027-02-01 12:00 UTC: L1 `in_flow`, L2 `ip_browser`,
  L3 `masked`, L4 10 years. Consent text C/es version 1 activated by U2 (the shipped
  draft). Statement version 1 active.
- **PDF0**: a one-page Letter PDF generated by the test with `reportlab`, text «Contrato
  de servicios de prueba». Its SHA-256 **H0** is computed by the test.
- Template **T1** «Contrato de servicios»: PDF0; role «Cliente» (one required signature
  field and one text field), role «Empresa» (one required signature field); steps:
  Cliente 1, Empresa 2; validity 0.
- Request **Q1** from T1: Cliente = P1 (code by e-mail), Empresa = P2 (code none),
  expiry 2027-03-10, reminders every 3 days, limit 2, responsible U1.
- Request **Q2** (group): from PDF0 with role «Cliente» for P1 and P3 at step 1 and role
  «Empresa» for P2 at step 2; all without code; no expiry.
- Times are frozen with `freezegun`. "Send at" means 2027-03-01 13:00:00 UTC (09:00 in
  Santo Domingo) unless stated.
- Signer actions go through the public routes with an `HttpCase` session unless the test
  says "by method". Requests from the test carry `User-Agent: Mozilla/5.0 (Prueba)`; the
  IP address seen is `127.0.0.1`.
- The code generator (R41) is patched to return `482913`, then `105577`, then `730004`,
  … in that order.

### Setup and sending (I1, I2)

1. (R3) With L1 empty, U1 sends Q1: error R3.1; no event, state `1_draft`. With all
   choices made but consent text in draft: error R3.2. With P5 as Empresa: error R3.3.
2. (R1, R8, R15, R16, R17, R52, R53) U1 sends Q1. State `0_sent`; `workflow_ref`
   `FIRMA-2027-00001`; `original_sha256` = `current_sha256` = H0; `original_data` bytes
   = PDF0. Exactly one e-mail, to `cliente@example.com`, subject «Documento para firmar:
   Contrato de servicios (FIRMA-2027-00001)», body containing «Paso 1 de 2», «Fecha
   límite: 10/03/2027» and H0. P1 is `invited`, P2 `waiting`. Events: `sent` (seq 1,
   `doc_sha256` H0), `invited` (seq 2, signer `S1`, data with `cliente@example.com` and
   the `Message-Id` of that e-mail).
3. (R2) A request left in `0_sent` with `workflow_enabled` False (as installation leaves
   older requests; written directly in SQL by the test) is signed by P1 by method
   without consent or code: it succeeds as in `sign_oca`, and no evidence event is
   written. Its signer page still refuses a wrong token (R97).
4. (R14) Create a request from T1 through `sign.oca.template.generate`: Cliente has step
   1 and Empresa step 2.
5. (R18) Q1 sent; P1 signs (consent, code `482913`, fields). P2 becomes `invited` and
   gets one e-mail with «Paso 2 de 2». P1 gets no new e-mail.
6. (R13, R18) Q2 sent: P1 and P3 invited, P2 waiting. P1 signs: P2 still waiting. P3
   signs: P2 invited.
7. (R19) Q1 sent. P2 opens their link: page shows «Todavía no es su turno…»;
   `/sign_oca/content/<P2 signer>/<token>` answers 403; `action_sign` by method as P2's
   user raises the R19 error.
8. (R54) Q2: P1 and P3 sign one after the other by method. The final PDF of the request
   contains both signature images (its page, read with `odoo.tools.pdf.PdfReader`, has
   two image XObjects) and P3's `sha256_before` = P1's `sha256_after`.

### Reminders and expiry (I2)

9. (R23, R24, R25) Q1 sent at 2027-03-01 13:00 UTC. Job at 2027-03-04 12:59 UTC: no
   reminder. Job at 2027-03-04 13:00 UTC: one reminder to P1, subject starting
   «Recordatorio:», body with «La solicitud vence el 10/03/2027»; `reminders_sent` 1.
   Job at 2027-03-07 13:00: second reminder. Job at 2027-03-10 13:00: none (limit 2). P2
   never gets one.
10. (R26) After test 9, U1 presses «Reenviar invitación» on P1: one more e-mail,
    `reminders_sent` 3, a `reminded` event.
11. (R21) Q1: P1 signs at 2027-03-11 03:30 UTC: accepted. Another Q1 copy: P1 tries at
    2027-03-11 04:00 UTC: refused «Esta solicitud ya no se puede firmar.», even though
    the job has not run.
12. (R22) Job at 2027-03-11 04:05 UTC: Q1 (unsigned) becomes `5_expired`, event
    `expired`, one e-mail to U1 and one to P1 (not to P2, who was waiting), an activity
    for U1. P1's link shows «Esta solicitud venció el 10/03/2027.»
13. (R27) U1 changes Q1's expiry from 2027-03-10 to 2027-03-20 with reason «Cliente de
    viaje»: event `expiry_changed` with both dates and the reason. On an expired request
    the wizard raises «Una solicitud vencida no se puede reabrir. Cree una nueva.»

### Consent (I1, I3)

14. (R29, R30, R36) After install, C has one draft text es v1 with the R36 body, which
    contains «Responsable de los datos», «acceso», «corrección» and «eliminación».
    Activate it: state `active`, `body_sha256` set. Writing its body raises the R29
    error. «Nueva versión» → draft v2; activating v2 retires v1.
15. (R31, R32, R33, R34) Q1 sent; P1 opens the page: the consent shows «Firmas de Prueba
    SRL le pide firmar «Contrato de servicios» (FIRMA-2027-00001)» and «al menos 10 años
    desde que se complete o cierre la solicitud» and «la dirección IP y el navegador
    desde los que actúa». P1 accepts: one acceptance with version 1, `rendered_sha256` =
    SHA-256 of the stored rendered HTML, IP `127.0.0.1`, user agent
    `Mozilla/5.0 (Prueba)`, `doc_sha256` H0; one `consent_accepted` event.
16. (R31) Activate v2 after P1 opened the page but before accepting: P1 still sees and
    accepts v1.
17. (R35) P1 verifies the code but skips consent and posts to the sign route: error
    «Debe aceptar el texto de consentimiento antes de firmar.»

### One-time code (I3)

18. (R39, R40, R41, R42) P1 (consent done) presses «Enviar código»: one e-mail to
    `cliente@example.com` containing `482913`; the page says «…a c**\***e@example.com.»;
    one `sign.oca.otp` `active`, `expires_on` = now + 10 min, `code_hmac` = HMAC-SHA256
    (database secret, `"<id>:482913"`); event `otp_sent` whose data has channel `email`
    and destination `c*****e@example.com`.
19. (R43, R44) P1 enters `482913`: code `used`, signer `otp_verified_until` = now + 60
    min, event `otp_verified`. A second browser session with P1's link must send a new
    code before signing; signing from it without one raises «Verifique el código antes
    de firmar.»
20. (R43, R45) P1 enters `000000` five times: five `otp_failed` events; the code is
    `locked`; entering `482913` then fails; `otp_failures` is 6. Sending again at +30 s
    (after the first send): «Espere 30 segundos para pedir otro código.» At +60 s: new
    code `105577` sent, the old one `superseded`, `otp_failures` still 6.
21. (R45) Codes sent at 09:00, 09:01, 09:02, 09:03 and 09:04 local time; a sixth at
    09:05 answers «Ha pedido demasiados códigos. Inténtelo de nuevo a las 10:00.» (the
    first send + 60 minutes); at 10:00 it is sent.
22. (R45) Fifteen wrong entries spread over three codes (5 each, codes sent 2 minutes
    apart): after the 15th the signer is `otp_blocked`, event `otp_blocked`, activity
    for U1; sending and verifying are refused. U1 presses «Desbloquear verificación»:
    event `otp_unblocked`, `otp_failures` 0, sending works again. In another run, 4
    wrong entries then the right code: `otp_failures` back to 0.
23. (R43) Code entered at +10 min +1 s: «El código no es correcto o ya venció.»
24. (R39) After tests 18–23, search for `482913`, `105577` and `730004` in every column
    of every table of `sign_oca*` models, `mail_message`, `mail_mail` (after sending),
    `mail_notification`, and in the captured log output: no match.
25. (R47) The mail server raises on send: code `failed`, event `otp_delivery_failed`,
    page message R47.
26. (R37) P2 is the partner of U1 (internal user of C): a new signer for P2 gets channel
    `none` by default; P1 gets `email`.

### Signing and integrity (I1)

27. (R54) Q1: P1 signs. P1's `sha256_before` = H0, `sha256_after` = SHA-256 of the new
    `data` = `current_sha256`. Event `signed` has both, the field names and the SHA-256
    of the text value «Cliente Ficticio SRL», not the value.
28. (R55) After test 27, `signature_hash` is still the SHA-1 hex (40 characters) of the
    new PDF and `inalterable_hash` is set.
29. (R56) After sending Q1, change `data` directly in SQL to another PDF. P1 tries to
    sign: refused with the R56 message; event `integrity_failure` with both
    fingerprints; `integrity_alert` True; activity for U1; state still `0_sent`.
30. (R57) U1 writes `data` on sent Q1 through the ORM: «No se puede modificar un
    documento ya enviado a firmar.» Same for adding a signer and for changing P1's
    `partner_id`.
31. (R58) P1 loads the content route three times within 10 minutes: one `viewed` event
    with `doc_sha256` H0; at +11 min a second one. `first_viewed_on` is the first.

### Evidence (I1, I4)

32. (R74, R76) Unit test of the canonical form and chain with these two events of
    request `FIRMA-2027-00001`:
    - seq 1: `type` `sent`, `at` `2027-03-01T13:00:00Z`, `signer` null, `actor`
      `user:Ana Prueba`, `ip` `192.0.2.10`, `user_agent` `""`, `doc_sha256` 64×`a`,
      `data` `{"signers": 2}`. Canonical form:
      `{"actor":"user:Ana Prueba","at":"2027-03-01T13:00:00Z","data":{"signers":2},"doc_sha256":"aaaa…aaaa","ip":"192.0.2.10","request":"FIRMA-2027-00001","seq":1,"signer":null,"type":"sent","user_agent":""}`;
      `hash` = `81880aad8fe86beeabef2c8b1518f941db245cac20de92a29bd66077c8dc07e1`.
    - seq 2: `type` `consent_accepted`, `at` `2027-03-01T14:05:09Z`, `signer` `S1`,
      `actor` `signer`, `ip` `198.51.100.7`, `user_agent` `Mozilla/5.0 (Prueba)`,
      `doc_sha256` 64×`a`, `data` `{"consent_version": 1, "text_sha256": 64×"b"}`;
      `prev_hash` = the hash above; `hash` =
      `b135605343e5a45c8f7945cb9bc914390b3089e34dc0b4903e40b86512394259`.
    - Changing seq 1's `ip` to `192.0.2.11` gives
      `bfee873cb40440916e42d3ab44c01d849f8c1aed1c6ecb3e1c28a2689ab3cce9`.
33. (R77) After Q1 completes, «Comprobar evidencias» reports «Registro íntegro: N
    eventos…». Update event seq 4's `ip` in SQL: it reports «El registro no coincide a
    partir del evento 4.»
34. (R73) U2 (administrator) cannot write or unlink an event through the ORM
    (AccessError).
35. (R80, R81) Q1 completes. The package attachment parses as JSON with `format`
    `sign_oca_workflow.evidence/1`, two signers, `chain_head` = hash of the `completed`
    event, `final_sha256` = SHA-256 of the request's `data`. Running
    `tools/verificar_evidencia.py` (as a subprocess, `python3 -I`) on it and on the
    final PDF exits 0; after changing one character of one event's `ip` in the JSON, it
    exits 1 and names that event.
36. (R82) After Q1 completes, `/verificar-firma` with its verification code answers the
    «Coincide…» text with reference, company, date and «Firmantes: 2», and no signer
    name. With `final_sha256`: same. With `original_sha256` H0: the «No encontramos…»
    text. With a cancelled request's code: «No encontramos…».
37. (R83) 11 lookups in one minute from one address: the 11th answers 429.

### Completion and certificate (I4)

38. (R86) Q1 completes: `verification_code` matches
    `^[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$`; every page's extracted
    text contains «Firmado electrónicamente · FIRMA-2027-00001 · Verificación:
    https://erp.example.com/verificar-firma · Código» and the code; `final_sha256` =
    SHA-256 of `data`. With «Sellar las páginas» off: no footer, and `final_sha256` =
    P2's `sha256_after`.
39. (R87, R88, R90) The certificate's HTML (rendered with `_render_qweb_html`) contains
    H0, `final_sha256`, `package_sha256`, the chain head, «FIRMA-2027-00001», both
    signers' names, «Sin código» for P2, «c**\***e@example.com» for P1's code, the
    statement text v1. Event `certificate_issued` holds the PDF's SHA-256 and
    `package_sha256`.
40. (R91, R109) Completion e-mails: three (P1, P2, U1), each with two attachments (final
    PDF, certificate). In P1's certificate P2's e-mail shows `g*****e@example.com` and
    P2's IP `127.0.0.x`; in U1's, everything in full. No `sign_oca` «Signed document»
    e-mail is sent. With L3 `full`: P1's certificate shows `gerente@example.com`.
41. (R92) At completion +29 days P1's link offers both downloads (each writes a
    `downloaded` event); at +31 days it shows «El enlace para descargar venció…».

### Refuse, replace, cancel (I2)

42. (R61) Q1 sent; P1 (consent, code) refuses with reason «Los montos no coinciden»:
    request `4_refused`; P1 `refused`, reason stored; event `refused` with the reason;
    U1 gets an e-mail with P1's name and the reason and an activity; P2 (waiting) gets
    nothing; P1's page shows «Rechazó la firma…». A reason « a » (one character after
    trimming) is refused.
43. (R61) Q2: P1 signs, then P3 refuses: P1 gets «La solicitud de firma FIRMA-2027-00002
    quedó cerrada porque uno de los firmantes la rechazó.» without the reason or P3's
    name.
44. (R62, R63, R64, R66) Q1 sent; U1 replaces P1 by P4 with reason «Cambio de
    representante»: P1 `replaced`, P1's old link answers the R94 404; new signer `S3`
    for P4, `invited`, e-mail to `reemplazo@example.com`; event `replaced` with `S1`,
    `S3` and the reason; P1 gets «Ya no se necesita su firma…». P4 and P2 sign: request
    `2_signed`.
45. (R63) Replacing P2 by P1 when P1 is already «Cliente»: allowed (different role).
    Replacing by P5 (no e-mail): refused.
46. (R68, R69, R70) Q1 with P1 signed: U1 cancels with reason «Error en el anexo»,
    «Incluir el motivo» ticked: state `3_cancel`; event `cancelled`; P1 gets the notice
    with the reason; P2 (waiting) gets nothing. On a `2_signed` request `cancel()`
    raises «Una solicitud cerrada no se puede cancelar.»; `cancel()` without a reason
    raises R70's error.
47. (R71) After test 46, no certificate attachment exists; «Registro de evidencias»
    renders with all events.

### Public pages (I1)

48. (R94, R95, R96) `GET /sign_oca/document/<P1 signer id>/wrong` → 404 with the R94
    text; `GET /sign_oca/document/999999/x` → identical body. 20 wrong tokens from one
    address within 10 minutes, then the right token → 429. At +10 min the right token
    works.
49. (R97) U1 is logged in (can read every signer) and opens
    `/sign_oca/document/<P1 signer id>/wrong`: 404. U1 posts to
    `/sign_oca/sign/<P1 signer id>/wrong`: 404 and nothing signed. U4 (P1's portal user)
    opens `/sign_oca/document/<P1 signer id>/wrong`: the page (own signer).
50. (R98) U3, who follows Q1, calls `action_sign` on P1's signer by RPC: refused «Solo
    el firmante puede firmar este documento.»
51. (R99) Q2 after P1 signed: P3's `/sign_oca/info/…` returns P1's items without
    `value`, P3's own items with their values, `partner.email` `t*****o@example.com`,
    and no other signer's name, e-mail or phone anywhere in the JSON.
52. (R100) Every signer route and `/verificar-firma` answer with
    `Cache-Control: no-store`, `Referrer-Policy: no-referrer` and
    `X-Robots-Tag: noindex, nofollow`.
53. (R103) Each state page of R103 for Q1/Q2 in the corresponding state shows its text.

### Legal choices and retention (I1)

54. (R106, R107) U2 sets L4 from `10` to `custom` with 12 years, rule «Norma de prueba»
    and note «Criterio del asesor»: one decision row with old `10`, new `custom` (12
    años, «Norma de prueba»), the source text shown with `custom`, U2, the time and the
    note. Choosing `custom` without years raises a required-field error. U1 (not
    administrator) cannot write L4. A request closed before the change keeps its
    `retention_until`.
55. (R108) L1 `prior_agreement`: sending Q1 fails «Cliente Ficticio SRL no tiene
    registrado un acuerdo previo…». Add an agreement dated 2027-01-15 to P1: sending
    works; P2 (internal user's partner) needs none.
56. (R109) L2 `ip_browser`: Q1's `ask_location` is False even if set True on the
    template, and the signed event has no location. L2 `ip_browser_location` with
    `ask_location` True and the browser giving 18.4861, −69.9312: the event and the
    internal certificate show them.
57. (R113, R114) Q1 completes 2027-03-05 (L4 10): `retention_until` 2037-03-05. U2
    deleting it raises «Esta solicitud debe conservarse hasta el 05/03/2037.» At
    2037-03-06 U2 can delete it. A never-sent draft can be deleted at once.
58. (R111) Scan every `.py`, `.xml`, `.js` and `.po` file of the four modules, except
    their `tests/` folders (which hold the list), for the phrases of R111 (case and
    accent insensitive): none found.
59. (R6) No file under the modules' `static/` has the same relative path or the same
    SHA-256 as a file of `sign_oca/static/`.

### Browser tours (`HttpCase`, in the issue that merges last of I2–I4)

60. (R15–R18, R33, R39, R43, R51, R91) Tour «firma_en_orden»: U1 creates Q1 from T1 in
    the back end and sends; P1's link: consent, «Enviar código», types `482913`, fills
    the text, draws a signature, «Validar y firmar»; P2's link (code none): consent,
    sign. The request is `2_signed`, two completion e-mails to signers.
61. (R61) Tour «rechazo»: P1 opens the link, accepts, verifies, «Rechazar la firma»,
    types the reason, confirms; the page shows the refusal text.
62. (R82) Tour «verificar»: on `/verificar-firma`, choose the final PDF of a completed
    request: the page shows the «Coincide…» text (the hash is computed in the browser;
    the test asserts the POST body contains only the fingerprint).

### Quotations (I6)

63. (R116, R117, R122, R125) Quotation SO1 for P1: one line «Servicio de prueba» 1 ×
    10,000.00, `validity_date` 2027-03-31, salesperson U3. «Enviar a firmar» defaults:
    one line «Cliente» P1 step 1 code `email`; expiry 2027-03-31. Send: request named
    «Presupuesto <SO1 name>», `record_ref` SO1, PDF = SO1's report pages + 1 «Página de
    firmas» page whose text contains «Página de firmas de Presupuesto <SO1 name>» and
    «Cliente Ficticio SRL»; SO1 state `sent`; smart button count 1.
64. (R124) While the request is sent, `SO1._has_to_be_signed()` is False (with
    `require_signature` True).
65. (R119, R123) Change SO1's line quantity to 2 while sent: the request becomes
    `3_cancel` with reason «El documento de origen cambió después de enviarse a
    firmar.»; P1 gets the notice with the reason.
66. (R126, R127) New request for SO1; P1 signs: SO1 has `signed_by` «Cliente Ficticio
    SRL», `signed_on` = P1's signing time, a `signature` image, a chatter message with
    two attachments, and state `sale`. Event `source_updated` data
    `{"model": "sale.order", "confirmed": true}`.
67. (R127) Same with P1 signing on 2027-04-02 (validity 2027-03-31, request expiry
    cleared): SO1 not confirmed; activity for U3 «La firma se completó después de la
    validez del presupuesto».
68. (R112) `account.move` form has no «Enviar a firmar»; creating and sending a request
    with `record_ref` an invoice raises the R112 e-CF message.

### Contracts (I7)

69. (R129, R131) OCA contract K1 «Mantenimiento anual» for P1, responsible U1, one line.
    «Enviar a firmar» defaults: Cliente P1 step 1, Empresa = U1's partner step 2. Both
    sign: K1 `signed_on` = U1's signing time, `sign_request_id` set, chatter message
    with two attachments.
70. (R130) Adding a contract line while the request is sent cancels it as in test 65.

### WhatsApp bridge (I5, fake Meta of `mail_gateway_whatsapp_document`)

71. (R134, R136, R50) Gateway G1 (C, phone number id `100000000000001`), template
    `codigo_firma` (language `es`, category `authentication`, approved). P1 consent
    `opt_in`. Q1 with P1 channel `whatsapp` sends. With the template in state `pending`:
    sending Q1 fails with R50's message naming the template state. With P1 consent
    `opt_out`: fails with the WhatsApp module's opt-out reason.
72. (R137, R138) P1 asks a code: exactly one POST to `…/100000000000001/messages` with
    the JSON of R137, `to` `+18095550101`, name `codigo_firma`, language `es`, code
    `482913` twice. No new `mail.message`, `mail.notification` or `discuss.channel`
    message; the code record has wamid `wamid.OTP1` (the fake's answer). The page says
    «…a +**\*\*\***0101.»
73. (R139) The fake answers error 131026 («Message undeliverable»): code `failed`, event
    `otp_delivery_failed` with code 131026 and no `482913` in it.
74. (R140) A status webhook `failed` for `wamid.OTP1` (signed with the gateway secret):
    code `failed`, event `otp_delivery_failed`. A `delivered` status sets
    `delivery_status` `delivered`, no event.
75. (R141) Fallback on: after test 73, «Enviar el código por correo» sends `105577` by
    e-mail and writes `otp_channel_changed` (`whatsapp` → `email`, actor `signer`).
    Fallback off: the button is absent.
76. (R142) With only `sign_oca_workflow` installed, no module under
    `mail_gateway_whatsapp*` is imported (checked through `sys.modules` in a test of
    `sign_oca_workflow`).

## Integrations

- **E-mail**: Community's outgoing mail. No new service.
- **WhatsApp Cloud API** (bridge only): Meta's messages endpoint through
  `mail_gateway_whatsapp` and `mail_gateway_whatsapp_document`, with an authentication
  template of the copy-code kind (Meta's public documentation, sources §6).
- **Web Crypto API** (`crypto.subtle.digest("SHA-256", …)`) in the visitor's browser on
  the check page (W3C Web Cryptography API, sources §7).
- No time-stamping service, no certification authority, no identity provider.

## Out of scope

- PAdES seal and time stamp on the final document (T9, `sign_oca_pades`), and any
  qualified or certificate-based signature.
- Code by SMS (Community `sms` is a paid service; not requested by the issue).
- Identity checks beyond the code (ID document photos, video, government identity
  services).
- Delegation by the signer (R72), an "any one of the group" policy (upstream PR #177),
  carbon-copy recipients, envelopes of several documents, tags on requests.
- New field types (initials, date, stamp, selection) in `sign_oca`.
- Signing e-CF (R112) or any fiscal document.
- Languages other than Spanish for signer-facing texts (R146).
- Automatic deletion at the end of retention (R114).
- Legal advice: section 2 and the lawyer list of the survey (§1.3) are not answered
  here.

## Open questions

Each has a default, so implementation can start without waiting. They are repeated in
`.fleet/questions.md`.

- **Q1. Legal review of the shipped texts.** Should a lawyer review the consent draft
  (R36), the certificate statement (R110) and the option labels and sources of L1–L4
  before the first release? _Default: implement as written. The consent text ships as a
  draft that each business must activate. The statement ships active because it states
  only facts with sources. A review can change the texts later in a small PR._
- **Q2. Default code channel.** For external signers, should the default be a code by
  e-mail (R37), no code, or WhatsApp when the bridge is installed? An e-mailed code only
  shows control of the mailbox (§2.1 point 18). _Default: e-mail. With the bridge, the
  company can switch its default to WhatsApp in settings._
- **Q3. Statement active at installation.** Should the certificate statement need an
  administrator's activation, like the consent text? _Default: no, it is active at
  installation (R110), because it states facts with their sources. Any edit is recorded
  (R107)._
- **Q4. Languages for signers.** Should signer pages, e-mails and the certificate follow
  each signer's language? _Default: Spanish only (R146). Consent texts already exist per
  language (R31), so another language needs only translations, in a later issue._
- **Q5. Page stamp.** Should every page of the final document get the verification
  footer (R86)? After the stamp, the last signer's "after" fingerprint is no longer the
  final fingerprint. _Default: on, with a company switch. The certificate lists both
  fingerprints._
- **Q6. Quotations.** Should a quotation be confirmed when signing completes (R127), and
  should the company sign quotations too (R122)? _Default: confirm on, company signature
  off, both as company settings._
- **Q7. Upstream fixes.** Should R97 and R98 be proposed to OCA/sign? They require the
  token even for logged-in users and stop a user from signing as someone else. _Default:
  yes, the maintainer proposes them. Our override stays until OCA merges an equivalent._
- **Q8. Upstream signing order.** When OCA/sign PR #177 (signing order, 18.0) or an
  equivalent reaches 19.0, should we move to its `sequence` field? _Default: yes, in a
  follow-up issue with a data migration from `sign_step`. Until then our field keeps its
  own name (R19)._
- **Q9. Retention options.** L4 offers only "10 years" (Ley 11-92 Art. 50(h)) and a
  custom period. The Código de Comercio could not be read (HTTP 403). Should another
  option be added once someone reads it? _Default: no new option now. A business with
  another rule uses `custom` and names the rule._
- **Q10. Download window.** Signer links offer the final document and the certificate
  for 30 days after completion (R92). Is 30 days right? _Default: 30 days, as a company
  setting._
