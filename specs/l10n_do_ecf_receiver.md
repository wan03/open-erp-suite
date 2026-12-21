---
module: l10n_do_ecf_receiver
status: ready
spec_session: 9f963bec-4fb8-4b18-befd-5d9e7a4afa33
date: 2026-11-24
revised_by: e06fa8a4-03f0-4740-ad16-3564b340307f
revised: 2026-11-30
---

# Dominican electronic fiscal documents (e-CF): receiving from suppliers

## Purpose

DGII requires every electronic issuer to also act as an _electronic receiver_: it must
publish a web service where its suppliers deliver the signed e-CF they issue to it, must
answer each delivery at once with a signed receipt (ARECF), and may later tell the
supplier, with a copy to DGII, whether it accepts or rejects the transaction
commercially (ACECF). This module adds that side to a company on Odoo Community 19.0
that already issues e-CF with `l10n_do_ecf`: it exposes the reception service, checks
every incoming e-CF, answers with the receipt, checks the document's status with DGII,
turns each received e-CF into a draft vendor bill with the original XML attached, flags
anything it cannot match for a person to review, and lets an accountant send the
commercial approval or rejection. Users are the company's accounts-payable clerks and
accountants; the accounting manager configures reception, the journal and the tax
mapping.

Requirements are numbered R1…R66 (R65 and R66 were added in the revision of 2026-11-30
and sit in section F, where they belong). "(maintainer decision)" marks a rule the
maintainer set (issue #27, decisions of 2026-11-28/29). "(our design)" marks behaviour
that no allowed source prescribes and that we chose. Spanish terms are DGII's names for
protocol elements, kept because the implementation must read or write them literally.
This spec builds on `specs/l10n_do_ecf.md` (the _issuer spec_); "issuer R45" means
requirement R45 of that spec, and "issuer Appendix A" its field reference. Everything
the issuer spec defines (certificate, signing, DGII authentication and tokens,
environments, the directory cache, the inbound authentication service, the shipped XSDs)
is reused, not redefined.

### Terms used in this spec

The terms of the issuer spec apply (e-CF, e-NCF, type, ARECF, ACECF, environment,
billing indicator, security code). In addition:

| Term                 | Meaning                                                                                                                                                                                               |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Receiving company    | The company of this database to which an incoming e-CF is addressed (`Comprador/RNCComprador` equals its RNC).                                                                                        |
| Supplier             | The issuer of a received e-CF (`Emisor/RNCEmisor`).                                                                                                                                                   |
| Received e-CF record | The record this module keeps for every e-CF delivered to the reception service (R60).                                                                                                                 |
| Receipt verdict      | The `Estado` the module put in its ARECF: 0 received, 1 not received (with a reason code).                                                                                                            |
| DGII status          | Where DGII's status query (`consultaestado`) leaves a received e-CF: pending, accepted, conditionally accepted, rejected, unconfirmed, or not checkable (R30, R32).                                   |
| Review reason        | A coded note that the bill built from a received e-CF needs a person, because some data could not be matched or does not add up (R60).                                                                |
| Inbound services     | The four web services a company publishes for other taxpayers: seed and seed validation (authentication), reception (this module) and commercial approval (issuer R68).                               |
| Base URL             | The public URL prefix under which the company's inbound services are published and registered with DGII (issuer R92). DGII allows any host and prefix; the part from `/fe/` onwards is fixed by DGII. |

## Behaviour

### A. Activation and settings

- **R1.** The module depends on `l10n_do_ecf` and on `l10n_do_dgii_formats` (R65).
  Reception applies only to companies that have e-CF issuing switched on (issuer R1)
  **and** the company setting "Receive e-CF from suppliers" switched on (our design).
  DGII defines an electronic receiver as a taxpayer that is also authorised to issue
  e-CF, so reception cannot be switched on while issuing is off; the settings form says
  why. Switching reception on requires a usable signing certificate (issuer R4) and a
  purchase journal (R2); missing items are listed in one error message.
- **R2.** Per company the settings hold (our design): the reception switch; the purchase
  journal in which bills from received e-CF are created (default: the company's first
  purchase journal by sequence); an optional "responsible for received e-CF" user who
  gets the review activities of R50; the default expense type for received e-CF (R65;
  preset `02`); and the tax mapping of R36. The settings page also shows the full
  reception URL for the selected environment next to the URLs the issuer module already
  lists (issuer R92), ready to register with DGII.
- **R3.** Only the accounting manager (Community `account.group_account_manager`) can
  change these settings, the tax mapping and the rate limits of R23.

### B. The reception service

- **R4.** The module publishes `POST <base>/fe/recepcion/api/ecf`. As DGII requires for
  all inbound services, the path is matched case-insensitively; the form with an
  accented `ó` (`/fe/recepción/api/ecf`, percent-encoded `recepci%C3%B3n`), which DGII's
  technical description also prints, is accepted as the same path (our design). Any
  other method on this path answers HTTP 405 with an `Allow: POST` header. The service
  runs without an Odoo session (no login, no session cookie set, no CSRF token) on the
  database Odoo's database filter selects for the request host.
- **R5.** A request carries the e-CF as `multipart/form-data` with one file part named
  `xml` (DGII names the field `xml`; the file name is normally `<RNCEmisor><eNCF>.xml`,
  but the module does not rely on it). A request that is not multipart, has no `xml`
  part, has more than one `xml` part, or has an empty one is answered HTTP 400 (R26).
  Other parts are ignored and never stored.
- **R6.** When the module can build an ARECF (R8), it answers **HTTP 200** with the
  signed ARECF as body, content type `application/xml; charset=utf-8`, whatever the
  receipt verdict is (our design: the verdict travels in the ARECF, as DGII's
  description of the service says the output is the signed receipt). The body is the
  exact signed bytes (issuer R40), not re-serialised.
- **R7.** When the receiving company has the inbound authentication service switched on
  (issuer R70), reception requires the header `Authorization: Bearer <token>` with a
  token issued by that service and not expired, and the document must be signed by the
  certificate that obtained the token (R20). A missing, unknown or expired token, or a
  document signed by another certificate, is answered HTTP 401 with the header
  `WWW-Authenticate: Bearer` (RFC 6750), no ARECF, and nothing is stored. When the
  company has it switched off, the header is ignored (DGII makes authentication
  optional).
- **R8.** An incoming document is processed in this fixed order (our design for the
  order). The first failing step decides the answer:

  | Step | Check                                                                                                                                                                                            | On failure                                                         |
  | ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ |
  | 1    | Rate limits (R23, R24)                                                                                                                                                                           | HTTP 429                                                           |
  | 2    | Size limit (R25)                                                                                                                                                                                 | HTTP 413                                                           |
  | 3    | Request shape (R5)                                                                                                                                                                               | HTTP 400                                                           |
  | 4    | The file is well-formed XML under the parser rules of R27, its root element is `ECF`, and `Encabezado/Emisor/RNCEmisor` (9 or 11 digits) and `Encabezado/IdDoc/eNCF` (13 characters) can be read | HTTP 400 (an ARECF cannot be built without these values)           |
  | 5    | A receiving company can be determined (R9)                                                                                                                                                       | HTTP 400                                                           |
  | 6    | Authentication, if the company requires it: token valid, and the document's signer is the token's certificate (R7, R20)                                                                          | HTTP 401                                                           |
  | 7    | Duplicate check (R14)                                                                                                                                                                            | earlier ARECF repeated, or ARECF `Estado` 1, code 3                |
  | 8    | `Comprador/RNCComprador` is present and equals the receiving company's RNC                                                                                                                       | ARECF `Estado` 1, code 4 (RNC of the buyer does not correspond)    |
  | 9    | Specification: type accepted (R10), XSD and format rules (R11)                                                                                                                                   | ARECF `Estado` 1, code 1 (specification error)                     |
  | 10   | Signature (R12, R13)                                                                                                                                                                             | ARECF `Estado` 1, code 2 (digital signature error)                 |
  | 11   | The company can sign the ARECF (R17)                                                                                                                                                             | HTTP 503; the document is stored as `unanswered`                   |
  | —    | All checks pass                                                                                                                                                                                  | ARECF `Estado` 0 (received), no `CodigoMotivoNoRecibido`, HTTP 200 |

  Steps 7–11 and the success case store the document (R16) before answering; steps 1–6
  store nothing except the request log line of R29.

  Step 6 needs the document's signer, so when authentication is required the module runs
  R12 checks 1 and 4 (with the retry of R13) at step 6 to find it. If no signer can be
  found, the answer is HTTP 401 rather than an ARECF with code 2 (our design: a caller
  that authenticated can only deliver documents it signed itself). When authentication
  is not required, signature errors are found at step 10 as before.

- **R9.** Receiving company (our design): among the companies of the database with
  reception switched on, the one whose RNC (digits of its tax ID) equals
  `Comprador/RNCComprador`. If none matches (or the element is absent) and exactly one
  company has reception on, that company answers, and step 8 gives code 4. If none
  matches and several companies have reception on, the answer is HTTP 400, identical to
  any other HTTP 400 (R26), so that a caller cannot learn which RNCs the database holds.
  The receiving company's environment (issuer R89) is the environment of the document.
- **R10.** Types accepted for reception (our design, see Q3): 31, 32, 33, 34, 44, 45
  and 46. Types 41, 43 and 47 are issued by the buyer itself (issuer Appendix A.1), so a
  supplier never delivers them; they get code 1.
- **R11.** Specification checks:
  1. the document validates against DGII's XSD for its `TipoeCF`, using the files
     `l10n_do_ecf` ships (the patched copy where one exists, issuer R22 and Q3);
  2. `eNCF` matches `^E(31|32|33|34|41|43|44|45|46|47)[0-9]{10}$` and its two digits
     equal `TipoeCF` (issuer Appendix A.3.9 D23);
  3. `FechaHoraFirma` is present and parses as `dd-MM-yyyy HH:mm:ss`;
  4. there is exactly one `Signature` element in namespace
     `http://www.w3.org/2000/09/xmldsig#`, and it is the last child of the root.

  A failure of 1–3 gives code 1; a failure of 4 gives code 2. The XSD message is stored
  on the record (R16) but never sent back (R26).

- **R12.** Signature verification (code 2 on any failure). The module verifies, with
  `lxml` C14N and `cryptography` (no new library):
  1. `SignedInfo` uses canonicalisation
     `http://www.w3.org/TR/2001/REC-xml-c14n-20010315` and signature method
     `http://www.w3.org/2001/04/xmldsig-more#rsa-sha256` (the algorithms DGII
     prescribes, issuer R39); any other algorithm is refused;
  2. exactly one `Reference`, with `URI=""`, the enveloped-signature transform (and at
     most a C14N transform after it), and digest method
     `http://www.w3.org/2001/04/xmlenc#sha256`;
  3. the digest of the document without its `Signature` element, canonicalised, equals
     `DigestValue`;
  4. `KeyInfo` holds one or more certificates (`X509Certificate` elements, in one or
     several `X509Data` elements): the signer's certificate and, often, the certificates
     of its chain (maintainer decision). At most 10 are read (our design; more gives
     code 2), and every one must parse as an X.509 certificate. The **signer** is the
     certificate whose public key verifies `SignatureValue` over the canonical
     `SignedInfo`; it must be an RSA key of at least 2048 bits. Certificates are tried
     in document order. When none verifies, the signature fails. When more than one
     verifies (for example a renewed certificate on the same key), the signer is the
     first of them, in document order, that also passes check 5 (our design);
  5. the signing time `FechaHoraFirma`, read in America/Santo_Domingo time, lies inside
     the signer's validity period.

  The other certificates in `KeyInfo` play no part in the verdict and are not stored
  (our design). The module does not check the certificate chain or revocation (DGII
  publishes no list of trusted roots on its public pages, see Q4), and it does not
  compare the certificate's subject with `RNCEmisor`: DGII lets a delegated person sign
  for an RNC (issuer R4), so the subject `serialNumber` is often a personal cédula.
  Authenticity of the issuer is confirmed later by DGII's status (R30).

- **R13.** Many issuers sign the compact XML and indent it before sending; strict
  XMLDSig then fails although no value changed (the `dgii-ecf` library reports this for
  about a quarter of the documents one receiver got). When steps 3 or 4 of R12 fail, the
  module repeats them once (step 4 with every certificate of `KeyInfo` again) on a copy
  from which only whitespace-only text nodes **between elements** have been removed
  (text inside a value is never touched). If that succeeds, the document is received and
  the record is flagged "signature verified after removing indentation" (our design, see
  Q5). The stored XML is always the original bytes.
- **R14.** Duplicates are detected per receiving company and environment on the pair
  (`RNCEmisor`, `eNCF`) (our design for the key):
  - if any record (whatever its verdict) has stored XML with the same sha256 as the new
    file and already has an ARECF, the stored ARECF bytes are sent again, unchanged,
    with HTTP 200, and nothing new is stored except the log line (an issuer retrying
    after a lost answer gets the same receipt);
  - if that record exists but is `unanswered` (R17), processing continues from step 8 on
    the stored record and, if signing now works, its ARECF is created and sent;
  - if a record with verdict "received" or `unanswered` exists with a different file,
    the new file is stored as a separate record with verdict "not received", code 3
    (duplicate submission), and no bill is ever created from it; the earlier record is
    unchanged.

  Records with verdict "not received" do not block a different file, so an issuer can
  correct a refused document and send it again with the same e-NCF.

- **R15.** ARECF content (_Formato Acuse de Recibo_ v1.0, ARECF XSD; issuer Appendix
  A.9): root `ARECF`, element `DetalleAcusedeRecibo` with, in this order: `Version`
  `1.0`; `RNCEmisor` from the e-CF; `RNCComprador` = the receiving company's RNC (DGII
  defines it as the RNC of the taxpayer that issues the receipt; our reading, see Q6);
  `eNCF` from the e-CF; `Estado` 0 or 1; `CodigoMotivoNoRecibido` only with `Estado` 1;
  `FechaHoraAcuseRecibo` = time of the answer in America/Santo_Domingo, 24-hour,
  `dd-MM-yyyy HH:mm:ss`. No empty element is written. The result validates against the
  shipped ARECF XSD.
- **R16.** Before answering steps 7–11 (and the success case), the module stores the
  received e-CF record (R60) with the request's file exactly as received
  (byte-identical, with its sha256), and commits it in the same request. The ARECF it
  sends is stored on the same record. A failure while storing answers HTTP 503 and sends
  no ARECF (the issuer will retry).
- **R17.** The ARECF is signed with the receiving company's certificate by the issuer
  module's signing routine (issuer R39–R41, R44; root `ARECF`). If the company has no
  usable certificate at that moment (missing, expired, not yet valid), the answer is
  HTTP 503 (R26), the record is kept with receipt state `unanswered`, and an activity is
  created for the company's accounting managers (our design). A retry of the same file
  then follows R14.
- **R18.** The request does no network call and no bill creation: DGII's status check
  (R30), bill creation (R33) and notifications run afterwards in a scheduled action
  started right after the commit (Community `ir.cron` trigger) (our design: the answer
  stays fast and an attacker cannot make the server call third parties).

### C. Authentication and approval services (shared with the issuer module)

- **R19.** The seed (`GET <base>/fe/autenticacion/api/semilla`), seed validation
  (`POST <base>/fe/autenticacion/api/validacioncertificado`) and commercial-approval
  (`POST <base>/fe/aprobacioncomercial/api/ecf`) services are defined by the issuer
  module (issuer R68–R70) and are not redefined here. This module applies to them the
  protections of section D (rate limits, size limits, parser rules, error bodies and
  logging), so that all four inbound services behave the same way (our design, see Q1).
- **R20.** A token issued by the seed validation service is accepted by the reception
  service under the same conditions as by the approval service (issuer R70). The shapes
  are, per DGII's _Descripción Técnica Emisores Electrónicos_: the seed is a
  `SemillaModel` XML with `valor` and `fecha`; validation takes the signed seed as
  multipart field `xml` and returns `token`, `expira`, `expedido` (UTC,
  `yyyy-MM-ddTHH:mm:ssZ`) as JSON, or as XML root `RespuestaAutenticacion` when the
  request's `Accept` header asks for XML. The seed validation service must answer XML
  when asked, not only JSON (our completion of issuer R70).

  A token is tied to the certificate that signed the seed it was exchanged for (issuer
  R70a; kept by maintainer decision, 2026-11-29). The module keeps the SHA-256
  fingerprint of that certificate's DER bytes with the token. Reception accepts the
  token only for a document whose signer (R12 check 4) has the same fingerprint; any
  other document is answered HTTP 401 (R7) and nothing is stored. A token works for any
  number of documents signed by its certificate until it expires.

- **R21.** Every seed handed out is single-use: once a signed seed has been exchanged
  for a token it cannot be exchanged again (our design; issuer R70 already limits a seed
  to 5 minutes).
- **R22.** Requests to the approval service go through the same company resolution as
  R9, using `RNCEmisor` of the ACECF (the company is the issuer of the approved e-CF);
  the approval-specific checks stay those of issuer R69.

### D. Protection of the public services

- **R23.** Rate limits are counted per client IP address and per service in sliding
  windows (our design for every value). Defaults, editable as system parameters by the
  accounting manager (R3):

  | Service                              | Per IP per minute | Per IP per hour |
  | ------------------------------------ | ----------------- | --------------- |
  | Seed (GET)                           | 30                | 300             |
  | Seed validation (POST)               | 10                | 60              |
  | Reception (POST)                     | 120               | 3,000           |
  | Commercial approval (POST)           | 60                | 1,000           |
  | All four together, whole database    | 1,200             | —               |
  | Failed requests (any 4xx except 429) | 20 per 10 minutes | —               |

  A request over any limit is answered HTTP 429 with a `Retry-After` header giving the
  seconds until the window allows it again (at least 1). An IP that reaches the
  failed-request limit gets HTTP 429 on all four services for 15 minutes. Requests
  rejected with 429 are not counted again as failures.

- **R24.** The client IP is the remote address Odoo gives the request. Behind a reverse
  proxy this is the proxy's address unless Odoo runs with `proxy_mode` on (then
  Community takes the first `X-Forwarded-For` hop). The settings page warns when
  reception is on, `proxy_mode` is off and the base URL is not the server's own address
  (our design).
- **R25.** Size limits on the request body (our design for the values; a 10,000-line
  credit note is a few megabytes): reception 10 MiB; approval 256 KiB; seed validation
  64 KiB; seed 1 KiB. They are enforced on the route (Community's route option
  `max_content_length`) before the body is read, so a larger body is refused HTTP 413
  without being stored or parsed. The limits hold whether or not the request declares
  its length (maintainer decision): a `Content-Length` above the limit is refused before
  anything is read; a request without `Content-Length` (for example
  `Transfer-Encoding: chunked`) is read through a counter that stops at limit + 1 byte,
  and reaching it gives the same HTTP 413, with nothing stored or parsed and at most
  limit + 1 byte held in memory. The implementation must not rely on a framework default
  here; a test proves it (acceptance test 11).
- **R26.** Error answers never reveal internal information. Every non-200 answer has
  content type `application/json` and the body
  `{"mensaje": "<text>", "referencia": "<id>"}`, where `<text>` is one of the fixed
  texts below (our wording) and `<id>` is a random 12-character reference also written
  to the log line of R29, so that support can find the details:

  | HTTP | `mensaje`                                    | Used for                                  |
  | ---- | -------------------------------------------- | ----------------------------------------- |
  | 400  | `Solicitud no válida.`                       | every request-shape, XML or company error |
  | 401  | `Autenticación requerida o token no válido.` | R7                                        |
  | 404  | `Recurso no encontrado.`                     | unknown path under `/fe/`                 |
  | 405  | `Método no permitido.`                       | wrong method                              |
  | 413  | `El archivo excede el tamaño permitido.`     | R25                                       |
  | 429  | `Demasiadas solicitudes. Intente más tarde.` | R23                                       |
  | 503  | `Servicio no disponible temporalmente.`      | storing or signing failed, database busy  |

  No answer contains a stack trace, exception text, XSD or parser message, Odoo or
  Python version, database or company name, record id, file path, or whether a given RNC
  or e-NCF exists in the database. Unexpected exceptions are caught and answered 503.
  The approval service's own HTTP 400 answer (issuer R69) uses the same body with the
  400 text.

- **R27.** XML from the network is parsed with entity resolution, DTD loading, network
  access and `huge_tree` switched off and comments removed; a document containing a
  `DOCTYPE` declaration is refused at step 4 (HTTP 400). The same rule applies to XML
  the module reads from DGII and from suppliers' approval services (our design).
- **R28.** No inbound service calls another server while answering (R18). Rate-limit and
  log bookkeeping uses its own short transaction so that a refused request leaves no
  lock behind (our design).
- **R29.** Every request to the four services adds one line to an inbound request log:
  time, service, client IP, HTTP status, receipt verdict and reason code when there is
  one, receiving company and e-NCF when known, duration, the reference of R26, and the
  internal reason for a 400 (for example the XSD message). Bearer tokens,
  `Authorization` headers and request bodies are never logged. Lines older than 90 days
  are deleted by a scheduled action (our design). Only accounting managers can read the
  log.

### E. DGII status of a received e-CF

- **R30.** For every received e-CF with verdict "received", the scheduled action asks
  DGII's status service: GET
  `https://ecf.dgii.gov.do/{env}/consultaestado/api/consultas/estado?rncemisor=<RNCEmisor>&ncfelectronico=<eNCF>&rnccomprador=<RNCComprador>&codigoseguridad=<security code>`,
  with the company's DGII token (issuer R45–R48). The security code is the first six
  characters of the received document's `SignatureValue` (issuer R42), percent-encoded
  as a query value. The DGII status of a record with verdict "received" is one of
  `pending` (the start), `accepted`, `accepted_conditional`, `rejected`, `unconfirmed`
  (R32) and `not_checkable` (R32). The answer's `codigo` maps to: 1 accepted, 2
  rejected; an `estado` text "Aceptado Condicional" (DGII returns it only for consumer
  invoices under DOP 250,000) maps to `accepted_conditional`. `codigo` 0 (DGII does not
  find the document) is not a final answer: the status stays `pending`, and the record
  and the bill's banner show DGII's last answer (its `estado` and `mensaje` texts and
  the time of the check) (maintainer decision; there is no separate "not found" status).
  Checks continue under R32. Anything else is an error, retried like a transport
  failure; it does not replace the last answer shown.
- **R31.** When DGII answers accepted, the module compares the answer's `montoTotal`,
  `fechaEmision` and `codigoSeguridad` with the received XML; a difference adds review
  reason `dgii_data_mismatch` (R60) and DGII's values are shown next to the document's.
  Such a difference may mean the delivered document is not the one DGII accepted, so
  this reason is cleared only by a user of Community `account.group_account_manager`,
  through a "Clear DGII mismatch" action that requires a written reason (1–500
  characters, our design for the length). The reason, the user, the time and the
  mismatched values (document and DGII) are posted in the bill's chatter and kept on the
  review reason line. "Mark as reviewed" (R48) does not close it, saving the bill does
  not re-evaluate it, and while it is open posting is refused (R49) (maintainer
  decision).
- **R32.** Checks follow a back-off per document (our design for the intervals; DGII
  requires progressive back-off and an explicit stop): after 1, 5, 15 and 60 minutes,
  then every 6 hours, stopping after 10 days without a final answer (DGII lets an e-CF
  issued in contingency reach it up to 72 hours after the issuer reconnects). The first
  check is due at exactly the record's stored `received_at` + 1 minute: the module
  computes that next check time from the stored value, not from a second reading of the
  clock, so the two never differ by the time the request took (maintainer decision). A
  check runs at the first run of the scheduled action at or after its due time. On
  stopping, the record gets DGII status `unconfirmed` and review reason
  `dgii_unconfirmed`. A user can ask for one more check at any time with a button. In
  the certification environment DGII does not publish this service; there the DGII
  status is `not_checkable` and no call is made. The calls share the issuer module's
  outbound rate and session (issuer R95, R102).

### F. Turning a received e-CF into a draft vendor bill

- **R33.** For every received e-CF with verdict "received", the scheduled action creates
  exactly one draft vendor bill (our design: it does not wait for DGII's status, so that
  people can start matching; posting waits, R49). It is never done for records with
  verdict "not received" or for the case of R46. The work for one document runs in a
  savepoint: if anything raises, no partial bill remains, the record's bill state
  becomes `failed` with the error text (visible to accountants only), and a "Retry"
  button runs it again.
- **R34.** Bill header (our design where DGII is silent):

  | Bill field (Community `account.move`)   | Value                                                                                            |
  | --------------------------------------- | ------------------------------------------------------------------------------------------------ |
  | `move_type`                             | `in_refund` for type 34; `in_invoice` for 31, 32, 33, 44, 45, 46                                 |
  | `company_id`, `journal_id`              | receiving company; journal of R2                                                                 |
  | `partner_id`                            | R35; empty when not matched                                                                      |
  | `ref`                                   | the `eNCF`                                                                                       |
  | `invoice_date`                          | `FechaEmision`                                                                                   |
  | `invoice_date_due`                      | `FechaLimitePago` when present; otherwise computed by Community from the partner's payment terms |
  | `currency_id`, `invoice_currency_rate`  | R37                                                                                              |
  | `narration`                             | `TerminoPago` when present                                                                       |
  | `reversed_entry_id` / `debit_origin_id` | for 34 / 33, the bill of the referenced document (R44)                                           |
  | fiscal number (606 spec R14)            | the `eNCF` (R65)                                                                                 |
  | modified fiscal number (606 spec R14)   | for 34 / 33, `NCFModificado` (R65)                                                               |
  | expense type (606 spec R22)             | proposed under R65                                                                               |
  | link to the received e-CF record        | always (R61)                                                                                     |

  The bill gets no e-CF type (`l10n_latam_document_type_id` stays empty) and never
  enters the issuer module's sending flow: issuer R6 reserves e-CF types on vendor bills
  for the documents the company issues itself (41, 43, 47). See Q7.

- **R35.** Supplier matching uses only the RNC (our design; Community's generic matcher
  also falls back to e-mail, phone and name, which this module does not use, because
  unmatched data must go to review rather than be guessed). Candidates are partners
  visible to the receiving company whose `vat`, stripped of everything but digits,
  equals `RNCEmisor`. If all candidates belong to one commercial entity, the bill gets
  that commercial partner. If there is none, the bill has no partner and review reason
  `supplier_not_found`; if candidates belong to several commercial entities, review
  reason `supplier_ambiguous` lists them. The record and the bill offer a button "Create
  supplier from document" that creates a company partner with name `RazonSocialEmisor`,
  `vat` `RNCEmisor`, country Dominican Republic, street `DireccionEmisor`, e-mail
  `CorreoEmisor` and website `WebSite` when present, sets it on the bill and clears the
  reason. The supplier is never created automatically.
- **R36.** Tax mapping (our design). A per-company table maps (billing indicator,
  goods/services) to one purchase tax of the company, where goods/services is the line's
  `IndicadorBienoServicio` (1 goods, 2 services) or "any". The most specific row wins.
  At installation and when reception is switched on, the table is filled from the
  company's `l10n_do` purchase taxes when they exist:

  | Billing indicator | Goods/services | Purchase tax (`l10n_do` template)     |
  | ----------------- | -------------- | ------------------------------------- |
  | 1 (ITBIS 18 %)    | goods (1)      | `tax_18_purch` "18% ITBIS"            |
  | 1 (ITBIS 18 %)    | services (2)   | `tax_18_purch_serv` "18% ITBIS Serv." |
  | 2 (ITBIS 16 %)    | any            | `tax_16_purch` "16% ITBIS"            |
  | 4 (exempt)        | any            | `tax_0_purch` "ITBIS Exempt"          |

  Indicator 3 (ITBIS 0 %) has no `l10n_do` purchase template and is left unmapped until
  the manager adds a row (a 0 % rate and an exemption are reported differently, issuer
  R30). Indicator 0 (not billable) is handled by R40. A line whose indicator has no row
  gets no tax and review reason `tax_unmapped` naming the line number and indicator.

- **R37.** Currency: without `OtraMoneda`, the bill is in DOP with the DOP amounts. With
  `OtraMoneda`, `TipoMoneda` is mapped to an active `res.currency` (DGII codes are ISO
  codes except `CHY` → CNY and `VEF` → VES, issuer Appendix A.3.9 D17), the bill is in
  that currency, line prices are `PrecioOtraMoneda`, and `invoice_currency_rate` is set
  to 1 / `TipoCambio` so that the bill's DOP amounts follow the document's rate. If the
  currency is unknown or inactive, the bill stays in DOP with the DOP amounts and gets
  review reason `currency_unknown`.
- **R38.** Lines: one bill line per `Item`, in `NumeroLinea` order:
  - label: `NombreItem`, plus a new line and `DescripcionItem` when present;
  - quantity: `CantidadItem`; unit of measure: the Community unit whose DGII unit code
    (issuer R79) equals `UnidadMedida`, else the product's or the default unit;
  - unit price: `PrecioUnitarioItem` (or `PrecioOtraMoneda`, R37);
  - discount: when `DescuentoMonto` or `RecargoMonto` is present, the line's discount
    percentage is set so that the line's subtotal equals `MontoItem` (or
    `MontoItemOtraMoneda`): discount % = (1 − amount / (price × quantity)) × 100,
    rounded to Community's "Discount" precision; a surcharge gives a negative discount
    (our design);
  - taxes: R36 and R39;
  - product: R42, or the goods product of R66; account: the matched product's expense
    account, otherwise the journal's default account (Community behaviour; the goods
    product of R66 never changes the account).
- **R39.** When `IndicadorMontoGravado` is 1, the document's prices include ITBIS, and
  so do the amounts of its global discounts and surcharges (R43) (maintainer decision;
  DGII's format computes `MontoGravadoI1` as (Σ `MontoItem` − global discounts + global
  surcharges of indicator 1) ÷ 1.18, FMT p.20, issuer Appendix A.5). The module then
  divides the unit price of each ITBIS-taxed line (indicators 1 and 2), and the price of
  each discount or surcharge line on those indicators, by (1 + rate), and keeps the
  tax-excluded purchase tax of R36 (our design; it avoids needing tax-included copies of
  every purchase tax). Discount and surcharge prices are rounded half-up to 2 decimals
  after the division. Example: one item at 1,180.00 (indicator 1, goods) and a global
  discount of 118.00 on indicator 1 give a line at 1,000.00 and a discount line at
  −100.00, so the bill shows untaxed 900.00, ITBIS 162.00, total 1,062.00, which are the
  document's `MontoGravadoI1`, `TotalITBIS1` and `MontoTotal`; treating the discount as
  tax-excluded would give untaxed 882.00. Additional taxes are never included in prices
  (issuer Appendix A.5), so they are not divided out. Indicators 3 (rate 0) and 4
  (exempt) are not divided.
- **R40.** Lines with billing indicator 0 (not billable) are not part of `MontoTotal`;
  the module adds them as note lines (Community `display_type` `line_note`) showing the
  label and `MontoItem`, and adds review reason `non_billable_lines` (our design).
- **R41.** Additional taxes and withholdings:
  - each code in a line's `TablaImpuestoAdicional` that is 001–005 is mapped to the
    company's purchase tax whose additional-tax code (issuer R77) equals it, added to
    the line's taxes. The module presets the code on `l10n_do` purchase templates whose
    meaning is clear: `tax_tip_purch` → 001, `tax_2_telco` → 002, `tax_10_telco` → 004
    (our design). An unmapped code gives review reason `tax_unmapped`;
  - codes 006–039 (selective tax on alcohol and tobacco) are not mapped (out of scope
    like issuer Q7); such a line gets review reason `additional_tax_unsupported`;
  - when a line carries a `Retencion` block, or the totals carry `TotalITBISRetenido` or
    `TotalISRRetencion`, the supplier declares that the company must withhold. The
    module does not choose withholding taxes; it records the declared amounts on the
    record, shows them on the bill and adds review reason `withholding_declared`.
- **R42.** Product matching uses only exact codes (our design). For each line, the
  `CodigoItem` values of `TablaCodigosItem` are tried in document order against: the
  supplier's own product codes (Community supplier info `product_code` for the matched
  supplier), then product barcodes, then internal references (`default_code`). Only
  products of the line's kind are candidates (R66): types Goods and Combo for
  `IndicadorBienoServicio` 1, type Service for 2; a code that matches only products of
  the other kind counts as no match. The first code that matches exactly one active
  purchasable product of the company sets the product. No name matching. A line without
  a match gets the goods product of R66 when it is a goods line and no product when it
  is a services line; neither is a review reason. When a product is set, the bill line
  keeps the document's label, quantity, price and taxes (the product does not override
  them).
- **R43.** Global discounts and surcharges (`DescuentosORecargos`). Each entry has an
  amount A (`MontoDescuentooRecargo`, or `MontoDescuentooRecargoOtraMoneda` when R37
  applies) and an indicator k (`IndicadorFacturacionDescuentooRecargo`). It is spread
  across the document's `Item` lines of billing indicator k, goods and services alike,
  in proportion to their `MontoItem` (maintainer decision):
  1. the lines of indicator k are grouped by the purchase tax they got under R36 and by
     goods/services (`IndicadorBienoServicio`). With the default mapping, indicator 1
     gives at most two groups (goods with "18% ITBIS", services with "18% ITBIS Serv.").
     Where one tax covers both goods and services lines (a row "any"), they form two
     groups, so that the 606 split of R66 stays right (our design, see Q13);
  2. each group gets A × (Σ `MontoItem` of the group) ÷ (Σ `MontoItem` of the indicator
     k lines), rounded half-up to 2 decimals; the group with the largest share (the one
     with the lowest first line number on a tie) gets A minus the other parts instead,
     so that the parts add up to A exactly (our design);
  3. each part becomes one bill line: quantity 1, label `DescripcionDescuentooRecargo`
     (or "Descuento"/"Recargo"), price −part for `TipoAjuste` D and +part for R, divided
     by (1 + rate) under R39, the group's tax, and the group's kind (R66);
  4. when no `Item` line has indicator k, the entry becomes one services line with the
     tax mapped from (k, "any") (R36; no row gives `tax_unmapped`); when the entry has
     no indicator, it becomes one services line without tax and review reason
     `tax_unmapped` naming the entry's `NumeroLinea` (our design);
  5. an entry without an amount, or with amount 0.00, adds no line.

  An entry with `IndicadorNorma1007` = 1 adds review reason `special_discount` (our
  design).

- **R44.** Credit and debit notes (34, 33) and references: the module looks for a bill
  of the same company created from a received e-CF with the same supplier RNC (or
  `RNCOtroContribuyente` when present) and `eNCF` = `NCFModificado`. If found, the note
  is linked (`reversed_entry_id` for 34, `debit_origin_id` for 33); if not, review
  reason `reference_not_found`. `CodigoModificacion` and `RazonModificacion` are shown
  on the bill. A 34 with code 2 (text correction, all amounts 0) gets review reason
  `text_correction` so a person decides whether to keep it.
- **R45.** After the lines are built, the module checks the bill against the document's
  own totals (maintainer decision for the list of figures). Each bill figure is computed
  from the bill's product lines (`display_type` `product`) and taxes, grouped by the
  billing indicator (issuer R77) of the tax each line carries:

  | Document figure                                      | Bill figure                                                         |
  | ---------------------------------------------------- | ------------------------------------------------------------------- |
  | `MontoGravadoI1`, `MontoGravadoI2`, `MontoGravadoI3` | untaxed amount of the lines whose tax has billing indicator 1, 2, 3 |
  | `TotalITBIS1`, `TotalITBIS2`, `TotalITBIS3`          | tax amount of the taxes with billing indicator 1, 2, 3              |
  | `MontoExento`                                        | untaxed amount of the lines whose tax has billing indicator 4       |
  | `MontoGravadoTotal` + `MontoExento`                  | untaxed amount of the bill                                          |
  | `MontoTotal`                                         | total of the bill                                                   |

  A figure absent from the document counts as 0.00. Under R37 the document's
  `OtraMoneda` mirrors (`MontoGravado1OtraMoneda` … `MontoGravado3OtraMoneda`,
  `TotalITBIS1OtraMoneda` … `TotalITBIS3OtraMoneda`, `MontoExentoOtraMoneda`,
  `MontoGravadoTotalOtraMoneda`, `MontoTotalOtraMoneda`) are compared with the bill's
  amounts in its currency; when R37 kept the bill in DOP, the DOP figures are used. Each
  comparison allows 0.01 × the number of `Item` lines (our design, far inside DGII's own
  tolerance of one peso per line, issuer Appendix A.5). Any larger difference adds
  review reason `totals_mismatch`, whose message lists every figure that differs with
  the bill's and the document's values. The module never changes amounts to force a
  match.

- **R46.** An e-CF with `InformacionReferencia/CodigoModificacion` 4 replaces a paper
  NCF issued during the supplier's contingency. DGII says such replacements go only to
  DGII and the receiver keeps the paper document for its costs. If one is delivered
  anyway, the module receives it (ARECF 0) but creates **no** bill; the record gets bill
  state `not_applicable` with a note naming the replaced NCF, and, if a bill of the same
  supplier has `ref` equal to `NCFModificado`, the XML is attached to that bill as well
  (our design).
- **R47.** In the pre-certification and certification environments bills are created
  like in production but are marked "test environment" with a banner and can never be
  posted (our design, mirroring issuer R86: a test document must never become a fiscal
  one).
- **R65.** _606 data (maintainer decision, issue #27)._ Bills built from received e-CF
  are vendor documents of DGII's 606 purchase report, which spec `l10n_do_dgii_formats`
  (the _606 spec_) builds. This module depends on that module and fills, on every bill
  it creates under R33, what the 606 reads:
  1. the **fiscal number** (606 spec R14) = the `eNCF`, so that it is the bill's
     reported NCF (606 spec R21) and the bill is a 606 document once posted (606 spec
     R4). For types 33 and 34, the **modified fiscal number** (606 spec R14, R18) =
     `NCFModificado`, also when R44 finds no referenced bill. Both are written in the
     606 spec's normalised form (R15 there; a valid e-NCF already is). On a bill linked
     to a received e-CF the fiscal number is read-only (our design: it is the number of
     the signed document); the modified fiscal number stays editable while the bill is a
     draft, as the 606 spec allows;
  2. a **proposed expense type** (606 spec R22): the value the 606 spec computes (R23
     there: products, product categories, accounts, then the partner's default) and,
     when that gives nothing, the company's "default expense type for received e-CF"
     (R2; preset `02`, work, supplies and services, the broadest code of the 606 spec's
     Appendix B.4) (our design). The fallback is part of the computation, so it holds
     while the bill is a draft and its lines change. The user may change the value as
     the 606 spec R24 allows;
  3. **goods or services per line** from `IndicadorBienoServicio` (R66).

  `ref` keeps the `eNCF` as well (R34).

- **R66.** _Goods and services, in the form the 606 reads._ The 606 spec (R27) counts a
  product line as goods when its product is of type Goods or Combo, and as services when
  its product is of type Service or it has no product. The module therefore makes each
  line's product agree with the line's `IndicadorBienoServicio` (our design):
  - product matching (R42) only accepts products of the line's kind;
  - a goods line (1) without a matched product gets the module's **goods product**
    ("Goods received by e-CF", our wording): type Goods, purchasable, no taxes, no
    company (shared by all companies), shipped as data and kept active. It changes
    nothing else on the line: label, quantity, price and taxes stay as R38 sets them,
    and the account stays the journal's default account;
  - a services line (2) without a matched product has no product;
  - discount and surcharge lines (R43) take the kind of their group the same way;
  - note lines (R40) are not product lines and carry no product.

  The module sets products only when it builds the bill. If a user later changes a
  line's product, the 606 reads the new one. The goods product has no expense type; a
  manager may give it one, which then takes part in the 606 spec R23 computation.

### G. Review, posting and the original XML

- **R48.** Review state. A bill built from a received e-CF has "needs review" set while
  it has at least one open review reason (R60). The bill form shows a banner listing the
  reasons in words, the DGII status and the receipt verdict. A user with Community
  `account.group_account_invoice` can resolve the bill (edit partner, taxes, lines) and
  press "Mark as reviewed", which closes all open reasons except `dgii_data_mismatch`
  (closed only under R31) and records user and time in the chatter. Reasons that the
  module itself can re-check (`supplier_not_found`, `supplier_ambiguous`,
  `tax_unmapped`, `currency_unknown`, `totals_mismatch`) are re-evaluated when the bill
  is saved and closed automatically when no longer true.
- **R49.** Posting a bill linked to a received e-CF is refused, with a message naming
  the cause, while: it needs review (in particular while a `dgii_data_mismatch` reason
  is open, R31); the DGII status is not `accepted` or `accepted_conditional` (that is,
  `pending`, which includes documents DGII does not find yet, `rejected`, `unconfirmed`,
  `not_checkable`); it is from a test environment (R47); or the commercial approval
  state is `rejected` (R56) (our design: a bill is booked only when DGII confirms the
  document gives fiscal effect). When DGII answers rejected, review reason
  `dgii_rejected` is added and an activity goes to the responsible user (R50).
- **R50.** When a bill is created with at least one review reason, when DGII rejects the
  document, or when R32 stops without an answer, an activity "Review received e-CF" is
  scheduled on the bill for the responsible user of R2; with no responsible user set, no
  activity is created and the bill is found through the "Needs review" filter (our
  design).
- **R51.** The original XML is attached to the bill as an `ir.attachment` with name
  `<RNCEmisor><eNCF>.xml`, mimetype `application/xml`, and the exact bytes received
  (same sha256 as on the record); it is set as the bill's main attachment so that the
  side preview shows it. The module never re-serialises the stored XML.
- **R52.** Deleting a draft bill linked to a received e-CF is allowed (Community rules);
  the record then returns to bill state `none`, keeps its XML, and offers "Create bill",
  which runs R33 again. Running R33 again never creates a second bill while one exists.

### H. Commercial approval or rejection (ACECF)

- **R53.** On a received e-CF record and on its bill, users of
  `account.group_account_invoice` see two actions, "Approve commercially" and "Reject
  commercially", when: the receipt verdict is "received"; the DGII status is accepted or
  conditionally accepted (DGII only takes approvals for e-CF it has accepted); the
  environment is the company's current one; and no decision has been made yet. Reject
  asks for a reason of 1–250 characters (required). There is no automatic approval (our
  design).
- **R54.** ACECF content (_Formato Aprobación Comercial_ v1.0, ACECF XSD; issuer
  Appendix A.9): root `ACECF`, element `DetalleAprobacionComercial` with, in this order:
  `Version` `1.0`; `RNCEmisor` = the supplier's RNC from the e-CF; `eNCF`;
  `FechaEmision` = the exact text of the e-CF's `FechaEmision`; `MontoTotal` = the exact
  text of the e-CF's `MontoTotal`; `RNCComprador` = the company's RNC; `Estado` 1
  (approved) or 2 (rejected); `DetalleMotivoRechazo` only with `Estado` 2, the reason
  with XML special characters escaped (issuer R25); `FechaHoraAprobacionComercial` = now
  in America/Santo_Domingo, `dd-MM-yyyy HH:mm:ss`. It is signed with the company's
  certificate (issuer R39–R44, root `ACECF`), validated against the shipped (patched)
  ACECF XSD, stored on the record, and named `<RNCComprador><eNCF>.xml` (DGII's
  file-name rule for approvals).
- **R55.** The signed ACECF is sent twice, independently (DGII: the receiver answers the
  issuer and sends a copy to DGII):
  1. **to the supplier**: the module looks the supplier's RNC up in DGII's directory
     with the issuer module's lookup and cache (issuer R63) and POSTs the ACECF as
     multipart field `xml` to `<urlAceptacion>/fe/aprobacioncomercial/api/ecf`,
     authenticating first through `urlOpcional` when the directory gives one (issuer
     R64). HTTP 200 means delivered; HTTP 400 means the supplier refused it (body stored
     and shown); other answers and transport errors are retried with the back-off of
     issuer R51 and flagged "needs review" after 72 hours. A supplier missing from the
     directory gives delivery state `not_listed` (no send); so does the certification
     environment, where DGII publishes no directory (issuer Integrations);
  2. **to DGII**: POST
     `https://ecf.dgii.gov.do/{env}/aprobacioncomercial/api/aprobacioncomercial`,
     multipart field `xml`, with the company's DGII token. The JSON answer has `mensaje`
     (list of texts), `estado` and `codigo`; `codigo` 1 (also written `01`) means DGII
     registered the approval, 2 (`02`) means DGII refused it (for example e-CF not
     found, or approval not required for this type), and its messages are shown. Other
     answers are retried like issuer R51.
- **R56.** The record keeps, separately: the decision (`approved` / `rejected`), the
  supplier delivery state (`to_send`, `sent`, `refused`, `not_listed`, `failed`) and the
  DGII state (`to_send`, `registered`, `refused`, `failed`), each with the raw answers.
  A decision cannot be changed or sent again once either send has succeeded (our design,
  see Q8). A rejected decision also puts the bill in "commercially rejected" (posting
  refused, R49) with a note that the supplier is expected to cancel it with a credit
  note (DGII: a rejected e-CF is voided by the issuer with a credit note).

### I. Data kept and access

- **R57.** The received XML, the ARECF and the ACECF are kept for at least 10 years: the
  module never deletes them, and a received e-CF record cannot be deleted by anyone
  through the ORM (our design, in line with issuer R76 and DGII's ten-year retention).
- **R58.** Received e-CF records are readable by users of
  `account.group_account_invoice` of the same company (record rule per company) and are
  never editable through the UI except by the actions above. The tax mapping, the
  settings and the inbound log are reserved to `account.group_account_manager`.
- **R59.** A menu "Received e-CF" under Accounting › Vendors lists the records with
  filters: received / not received / unanswered, DGII status, needs review, approval
  pending, test environment.
- **R60.** Review reasons are a closed list of codes (our design), each stored as a line
  with the code, the line number when it concerns one line, a message in words, and
  open/closed with user and time: `supplier_not_found`, `supplier_ambiguous`,
  `tax_unmapped`, `additional_tax_unsupported`, `withholding_declared`,
  `non_billable_lines`, `currency_unknown`, `reference_not_found`, `text_correction`,
  `special_discount`, `totals_mismatch`, `dgii_rejected`, `dgii_data_mismatch`,
  `dgii_unconfirmed`. A closed `dgii_data_mismatch` line also keeps the reason written
  by the manager who cleared it (R31).
- **R61.** Each received e-CF record keeps: company, environment, supplier RNC and name,
  receiving RNC as written in the document, type, e-NCF, issue date, `MontoTotal` (text
  as written and as a number), currency, security code, `FechaHoraFirma`, the original
  XML attachment and its sha256, file name, received at, client IP, receipt verdict
  (`received` / `not_received` / `unanswered`) and reason code, the internal reason text
  for a refusal, ARECF attachment, "signature verified after removing indentation" flag,
  signer certificate subject, serial number, validity and SHA-256 fingerprint (R12,
  R20), DGII status, last and next check time, check count, DGII's last answer body and
  its time (R30), declared withholding amounts, bill, bill state (`none`, `created`,
  `failed`, `not_applicable`), review reasons, and the approval fields of R56 with the
  ACECF attachment.

### J. Tests and fixtures

- **R62.** No test calls DGII or a real supplier. Tests use a fake DGII
  (`consultaestado`, `aprobacioncomercial`, directory, authentication) and a fake
  supplier approval service following the shapes above, as issuer R103 does.
- **R63.** Incoming e-CF fixtures are built by a committed script from fictional data
  and signed at test time with a self-signed certificate made by the script
  (`standards/testing.md` §6); every fixture validates against the shipped XSD of its
  type before it is used. A second self-signed certificate signs the "wrong key" cases.
- **R64.** Every ARECF and ACECF the module produces in tests is validated against the
  shipped XSD and its signature verified by the independent verifier of issuer R43.

## Data

All names below are ours. New fields on existing models are prefixed `l10n_do_ecf_rcv_`.

**New models**

- _Received e-CF_ (`l10n_do_ecf.received`): one per delivered document (also refused
  ones); fields as R61. Attachments through `ir.attachment` with `res_model` = this
  model. Unique index on (company, environment, supplier RNC, e-NCF, sha256). (R14, R16,
  R30–R33, R53–R57)
- _Review reason_ (`l10n_do_ecf.received.reason`): received record, bill, code (R60),
  line number, message, open flag, closed by, closed at.
- _Received tax mapping_ (`l10n_do_ecf.received.tax_map`): company, billing indicator
  (0–4), goods/services (goods / services / any), purchase tax. Unique on (company,
  indicator, goods/services). (R36)
- _Inbound request log_ (`l10n_do_ecf.inbound_log`): time, service, client IP, HTTP
  status, verdict, reason code, company, e-NCF, duration, reference, internal reason.
  Index on (client IP, service, time). Also the source for the rate-limit counts (R23),
  following the pattern of Community `auth_totp`'s rate-limit log. (R23, R29)
- _Used seeds_: the issuer module's issued-seed table (issuer Data) gains a "used at"
  value (R21); if the issuer module already marks seeds used, nothing is added.
- _Inbound tokens_: each token keeps the SHA-256 fingerprint of the certificate that
  obtained it (R20; issuer R70a). If the issuer module already keeps it, nothing is
  added.

**Extended Community models**

- `res.company`: reception enabled, bill journal, responsible user, default expense type
  for received e-CF. (R1, R2, R65)
- `account.move`: link to the received e-CF record; related fields for the receipt
  verdict, DGII status, DGII's last answer, approval decision and states; "needs review"
  (computed from open reasons, stored, searchable); "test environment" flag. The fiscal
  number, modified fiscal number and expense type are the 606 module's fields (606 spec
  R14, R22), filled under R65. (R34, R47–R49, R65)
- `account.tax`: no new field; the issuer module's billing indicator and additional-tax
  code are reused, and this module presets them on the `l10n_do` purchase templates
  listed in R36 and R41.

**Dependencies (Odoo Community 19.0, LGPL-3):** `l10n_do_ecf` (which brings `l10n_do`,
`l10n_latam_invoice_document`, `base_vat`, `certificate`, `account_debit_note`),
`l10n_do_dgii_formats` (this repository, LGPL-3; R65), `account`, `mail`. No new Python
library: `lxml` (parsing, C14N, XSD), `cryptography` (signature verification, X.509),
`requests` (outbound calls) are Odoo requirements already. Community's `certificate.key`
offers `_verify_with_key`, which the implementation may use for step 4 of R12.

**Shipped data:** the purchase-tax presets of R36 and R41 (applied through the chart
template's tax XML ids, only where the tax exists); the goods product of R66; the
default rate limits of R23 as system parameters; scheduled actions for processing (R18),
DGII checks (R32) and log purge (R29). The XSDs come from `l10n_do_ecf` (nothing new to
ship).

## Acceptance tests

All tests use a fake DGII and a fake supplier service (R62) and certificates made at
test time (R63). Common data (all fictional; the RNCs pass the Dominican check-digit
rule and were generated for this spec, AGENTS.md rule 24):

- receiving company "Receptora Ficticia SRL", RNC `199009012`, e-CF issuing and
  reception on, environment production unless stated, purchase journal "Bills",
  responsible user "Ana Ficticia";
- supplier partner "Suministros Ficticios SRL", `vat` `199009029`;
- a second company "Otra Ficticia SRL", RNC `199009037` (reception off unless stated);
- an RNC no partner has: `199009045`;
- base e-CF fixture **F31**: type 31, `eNCF` `E310000000101`, `RNCEmisor` `199009029`,
  `RazonSocialEmisor` "Suministros Ficticios SRL", `RNCComprador` `199009012`,
  `FechaEmision` `10-11-2026`, `IndicadorMontoGravado` 0, two items: (1) "Resma de
  papel" 10 × 250.00, indicator 1, goods, `MontoItem` 2500.00; (2) "Mantenimiento" 1 ×
  1000.00, indicator 4, service, `MontoItem` 1000.00; `MontoGravadoTotal` 2500.00,
  `MontoGravadoI1` 2500.00, `MontoExento` 1000.00, `ITBIS1` 18, `TotalITBIS1` 450.00,
  `TotalITBIS` 450.00, `MontoTotal` 3950.00; signed by the supplier test certificate.

Requests are made with Community's HTTP test client against the real routes.

1. **(R4–R6, R8, R15–R17) Happy path.** POST F31 as multipart field `xml` to
   `/fe/recepcion/api/ecf` → HTTP 200, content type `application/xml`, body is an
   `ARECF` that validates against the ARECF XSD and whose signature verifies with the
   company certificate; `RNCEmisor` 199009029, `RNCComprador` 199009012, `eNCF`
   E310000000101, `Estado` 0, no `CodigoMotivoNoRecibido`, `FechaHoraAcuseRecibo`
   matching `dd-MM-yyyy HH:mm:ss` within 5 seconds of now in America/Santo_Domingo. One
   received record exists with verdict `received`, its XML attachment's sha256 equals
   the sha256 of the posted bytes, and the ARECF attachment equals the response body.
2. **(R4) Path variants.** The same post to `/FE/Recepcion/API/ECF` and to
   `/fe/recepci%C3%B3n/api/ecf` → HTTP 200 and the same handling (the second is a
   duplicate of the first, test 7). GET `/fe/recepcion/api/ecf` → HTTP 405 with
   `Allow: POST`.
3. **(R5, R8, R26) Malformed requests.** (a) body `<ECF>` sent as `text/xml` (not
   multipart) → 400; (b) multipart without `xml` → 400; (c) `xml` part containing
   `not xml` → 400; (d) well-formed XML with root `Factura` → 400; (e) F31 with
   `RNCEmisor` removed → 400. Every body is exactly
   `{"mensaje": "Solicitud no válida.", "referencia": "<12 chars>"}`; no record is
   created; one log line per request holds the reference and an internal reason.
4. **(R8, R9) Wrong buyer.** F31 with `RNCComprador` `199009045`, single receiving
   company → HTTP 200, ARECF `Estado` 1, `CodigoMotivoNoRecibido` 4, `RNCComprador`
   199009012; record with verdict `not_received`; no bill after the scheduled action.
   Switch reception on for "Otra Ficticia SRL" and post the same file → HTTP 400 with
   the generic body (cannot tell which company). Post F31 with `RNCComprador`
   `199009037` → ARECF signed with the second company's certificate, `Estado` 0, record
   in the second company.
5. **(R10, R11) Specification errors.** (a) F31 with `MontoTotal` `abc` (signed after
   the change) → `Estado` 1, code 1, record's internal reason contains the XSD message,
   the response body does not; (b) F31 renumbered `E320000000101` while `TipoeCF` stays
   31 → code 1; (c) a type-41 document addressed to the company → code 1; (d) F31 with a
   second `Signature` element → code 2.
6. **(R12, R13) Signature.** (a) F31 with `MontoTotal` changed to 3951.00 after signing
   → `Estado` 1, code 2; (b) F31 signed with the second test key but carrying the
   supplier certificate in `KeyInfo` → code 2; (c) F31 signed with `rsa-sha1` → code 2;
   (d) F31 signed with a certificate whose validity ended the day before
   `FechaHoraFirma` → code 2; (e) F31 signed compactly then re-indented with CRLF line
   breaks → `Estado` 0 and the record's "verified after removing indentation" flag is
   set; the stored attachment is the indented original; (f) like (e) but a space added
   inside `NombreItem` → code 2. KeyInfo with several certificates (R12 check 4; the
   test script makes a test root and intermediate CA and a supplier certificate issued
   by them): (g) `KeyInfo` holds the supplier certificate, then the intermediate, then
   the root → `Estado` 0, and the record's signer subject and fingerprint are the
   supplier certificate's; (h) the same three in the order root, intermediate, supplier
   → `Estado` 0, same signer; (i) only the intermediate and the root (the signer's
   certificate left out) → code 2; (j) the supplier certificate and ten more → code 2;
   (k) the supplier certificate plus a `X509Certificate` holding `not base64` → code 2.
7. **(R14) Duplicates.** Post F31 twice → both HTTP 200 with byte-identical bodies; one
   record; two log lines. Post F31 with item 2 changed to 1001.00 (same e-NCF,
   re-signed) → ARECF `Estado` 1, code 3; a second record with verdict `not_received`;
   the first record and its bill are unchanged. Post a refused document (test 5a) twice
   → the same code-1 ARECF both times and one record; then a correct F31 with the same
   e-NCF → `Estado` 0 (refused records do not block a different file).
8. **(R7, R20, R21) Authentication on.** Switch on inbound authentication for the
   company. POST F31 without `Authorization` → HTTP 401, `WWW-Authenticate: Bearer`, no
   record. GET the seed, sign it with the supplier certificate, POST it to
   `/fe/autenticacion/api/validacioncertificado` with `Accept: application/xml` → XML
   `RespuestaAutenticacion` with `token`, `expira`, `expedido`; post the same signed
   seed again → refused. POST F31 with `Authorization: Bearer <token>` → HTTP 200,
   `Estado` 0. With the same token, POST a document (different e-NCF) signed with the
   second test certificate → HTTP 401 with `WWW-Authenticate: Bearer`, no record; POST
   F31 with its `SignatureValue` damaged → HTTP 401, no record (R8 step 6, Q15). Move
   time 61 minutes ahead and post F31 again with the same token → 401.
9. **(R17) Company cannot sign.** Company certificate expired → POST F31 → HTTP 503,
   generic body; record with verdict `unanswered`; an activity for the accounting
   managers. Replace the certificate and post the same F31 again → HTTP 200 with an
   ARECF `Estado` 0, and still one record.
10. **(R23, R24) Rate limits.** With the reception limit set to 3 per minute, four posts
    from the same IP within a minute → the fourth gets HTTP 429 with `Retry-After` ≥ 1
    and the 429 body; a post from another IP → 200. Twenty-one malformed posts (test 3c)
    within 10 minutes from one IP → from the 21st on, also a valid F31 and a seed GET
    from that IP get 429 for 15 minutes.
11. **(R25) Size.** A 10 MiB + 1 byte body to reception → HTTP 413 with the 413 body, no
    record, and the controller never parses it (a mock on the parser is not called). The
    same body sent with `Transfer-Encoding: chunked` and no `Content-Length` (64 KiB
    chunks) → HTTP 413, no record, parser not called. F31 sent chunked without
    `Content-Length` → HTTP 200, `Estado` 0. A 70 KiB body to seed validation → 413,
    with and without `Content-Length`.
12. **(R26, R27) No leaks, no entities.** A file with
    `<!DOCTYPE ECF [<!ENTITY x SYSTEM "file:///etc/passwd">]>` → HTTP 400, body without
    any file content; a "billion laughs" document → 400 within 2 seconds. Force an
    exception inside processing (mock) → HTTP 503 with the generic body; the body
    contains none of: "Traceback", "odoo", the database name, the company name.
13. **(R33–R38, R51) Bill from F31.** Run the scheduled action → one draft `in_invoice`
    in "Bills": partner "Suministros Ficticios SRL", `ref` E310000000101, `invoice_date`
    2026-11-10, currency DOP; line 1 "Resma de papel", quantity 10, price 250.00, tax
    "18% ITBIS" (`tax_18_purch`); line 2 "Mantenimiento", quantity 1, price 1000.00, tax
    "ITBIS Exempt"; untaxed 3500.00, tax 450.00, total 3950.00; not "needs review"; main
    attachment `199009029E310000000101.xml` with the posted bytes' sha256; no e-CF type
    on the bill. Line 1 (goods) carries the goods product of R66 and the journal's
    default account; line 2 (services) has no product. The bill's fiscal number is
    E310000000101 and read-only; its expense type is `02` (the test data gives no
    product, category, account or partner a default expense type). Running the action
    again creates nothing new.
14. **(R35) Supplier matching.** (a) Supplier partner's `vat` written `199-00902-9` →
    matched. (b) No partner with that RNC but a partner named "Suministros Ficticios
    SRL" → bill without partner, reason `supplier_not_found`; "Create supplier from
    document" creates a partner with `vat` 199009029 and clears the reason. (c) Two
    unrelated companies with `vat` 199009029 → no partner, reason `supplier_ambiguous`
    naming both; a contact under the supplier with the same `vat` does not count as a
    second entity.
15. **(R36, R39) Tax mapping.** (a) Item 1 changed to services (2) → tax "18% ITBIS
    Serv.". (b) Item with indicator 3 → no tax, reason `tax_unmapped` "line 1, ITBIS 0
    %"; after the manager maps 3/any to a 0 % purchase tax and the user saves the bill
    with that tax, the reason closes. (c) F31 with `IndicadorMontoGravado` 1, item 1
    priced 295.00 with `MontoItem` 2950.00 → bill line price 250.00 with "18% ITBIS",
    total 3950.00.
16. **(R37) Foreign currency.** F31 in USD: `TipoMoneda` USD, `TipoCambio` 60.5000, item
    1 `PrecioOtraMoneda` 100.00 × 1, indicator 1, `MontoTotalOtraMoneda` 118.00, DOP
    totals 6050.00 + 1089.00 = 7139.00 → bill in USD, line price 100.00, total 118.00
    USD, `invoice_currency_rate` 1/60.5, DOP total 7139.00. With `TipoMoneda` `CHY` and
    CNY active → bill in CNY. With `HTG` inactive → DOP bill with DOP amounts and reason
    `currency_unknown`.
17. **(R38, R39, R43) Discounts and surcharges.** Every fixture here has consistent
    totals, and no bill gets `totals_mismatch`. (a) Item 1 "Resma de papel" 10 × 100.00,
    indicator 1, goods, `DescuentoMonto` 100.00, `MontoItem` 900.00 → discount 10 %,
    subtotal 900.00. (b) The same item plus item 2 "Instalación" 1 × 300.00, indicator
    1, services, and a global `DescuentoORecargo` D 50.00 on indicator 1; document
    `MontoGravadoI1` 1150.00, `TotalITBIS1` 207.00, `MontoTotal` 1357.00 → two discount
    lines: −37.50 with "18% ITBIS" and the goods product, −12.50 with "18% ITBIS Serv."
    and no product; bill untaxed 1150.00, ITBIS 207.00, total 1357.00. (c) Goods item
    100.00 and services item 200.00, both indicator 1, global D 10.00 → −3.33 (goods)
    and −6.67 (services, the largest share, takes the remainder). (d) One exempt
    services item 1000.00 and a global R 30.00 on indicator 4 → one line +30.00 with
    "ITBIS Exempt", no product; `MontoExento` 1030.00 matches. (e) Tax-included:
    `IndicadorMontoGravado` 1, one goods item 1 × 1180.00, indicator 1, `MontoItem`
    1180.00, global D 118.00 on indicator 1; document `MontoGravadoI1` 900.00,
    `TotalITBIS1` 162.00, `MontoTotal` 1062.00 → line price 1000.00 and discount line
    −100.00, both "18% ITBIS"; bill untaxed 900.00, ITBIS 162.00, total 1062.00.
18. **(R40, R41) Special lines.** (a) An item with indicator 0, `MontoItem` 200.00 → a
    note line mentioning 200.00 and reason `non_billable_lines`. (b) An item with
    `TipoImpuesto` 001 (10 %) → line taxes "18% ITBIS" and "10% Propina". (c) An item
    with `TipoImpuesto` 006 → reason `additional_tax_unsupported`. (d) A type-31 item
    with `Retencion` `MontoITBISRetenido` 135.00 and `TotalITBISRetenido` 135.00 → the
    amount shown on the bill, reason `withholding_declared`, no withholding tax added.
19. **(R42) Products.** Product "Papel A4" with supplier info for the supplier, product
    code `PAP-01`; F31 item 1 with `CodigoItem` `PAP-01` → product set, label stays
    "Resma de papel", price stays 250.00. An item whose `NombreItem` equals a product's
    name but has no code → not that product (a goods item gets the goods product of
    R66), no review reason. A service product "Asesoría" with internal reference
    `ASE-01` and a goods item with `CodigoItem` `ASE-01` → not matched; the line gets
    the goods product.
20. **(R44) Notes.** After test 13, a type-34 e-CF `E340000000005` with `NCFModificado`
    E310000000101, `CodigoModificacion` 3 → draft `in_refund` with `reversed_entry_id` =
    the bill of test 13. A 34 referencing `E310000000999` → reason
    `reference_not_found`. A 33 referencing E310000000101 → `in_invoice` with
    `debit_origin_id` set.
21. **(R45) Totals mismatch.** (a) F31 where `MontoTotal` says 3960.00 (re-signed, XSD
    valid) → bill total 3950.00, reason `totals_mismatch` showing 3950.00 and 3960.00;
    amounts not changed. (b) Per rate: the manager maps indicator 4/any to a purchase
    tax "ITBIS 0 %" (rate 0, billing indicator 3); F31 → untaxed 3500.00 and total
    3950.00 match, but `totals_mismatch` lists `MontoGravadoI3` (bill 1000.00, document
    0.00) and `MontoExento` (bill 0.00, document 1000.00). (c) F31 with `TotalITBIS1`
    460.00, `TotalITBIS` 460.00 and `MontoTotal` 3960.00 → `totals_mismatch` lists
    `TotalITBIS1` (bill 450.00, document 460.00) and `MontoTotal`. (d) Test 16's USD
    document with `TotalITBIS1OtraMoneda` 19.00 and `MontoTotalOtraMoneda` 119.00 →
    `totals_mismatch` lists `TotalITBIS1` (bill 18.00, document 19.00) and `MontoTotal`.
22. **(R46, R47) No-bill and test cases.** F31 with `InformacionReferencia`
    `NCFModificado` `B0100000123`, `CodigoModificacion` 4 → ARECF `Estado` 0, bill state
    `not_applicable`, no new bill; if a bill of the supplier has `ref` B0100000123, it
    gets the XML attached. In pre-certification, F31 → bill with the "test environment"
    banner; posting it is refused.
23. **(R30–R32, R49) DGII status.** After receiving F31, the record's next check time
    equals its stored `received_at` + 60 seconds exactly. Fake DGII answers `codigo` 0
    with `estado` "No encontrado" (a fictional text) three times, then 1 → after each of
    the first three checks the status is still `pending` and the record and the bill's
    banner show the last answer's `estado` and the time of that check; the status
    becomes `accepted` at the 4th check (1, 5, 15, 60 minutes); at no point does the
    record have a status other than `pending` or `accepted`. Posting the reviewed bill
    before the 4th check is refused naming the DGII status; after it, posting succeeds.
    A transport error after a `codigo` 0 answer leaves that answer shown. With answer 2
    → status `rejected`, reason `dgii_rejected`, activity for "Ana Ficticia", posting
    refused. With no final answer for 10 days → status `unconfirmed`, reason
    `dgii_unconfirmed`. In certification → no call, status `not_checkable`. The query
    string carries `codigoseguridad` with `+` and `/` percent-encoded.
24. **(R48) Review flow.** Bill with reason `withholding_declared` → posting refused; an
    invoicing user presses "Mark as reviewed" → reason closed with user and time,
    chatter line, posting (with DGII accepted) succeeds.
25. **(R53–R56) Approve.** DGII status accepted, supplier listed in the fake directory
    with `urlAceptacion` and no `urlOpcional`. "Approve commercially" → one ACECF that
    validates against the patched ACECF XSD and verifies: `RNCEmisor` 199009029, `eNCF`
    E310000000101, `FechaEmision` 10-11-2026, `MontoTotal` 3950.00, `RNCComprador`
    199009012, `Estado` 1, no `DetalleMotivoRechazo`; the fake supplier receives it at
    `/fe/aprobacioncomercial/api/ecf` as field `xml` with file name
    `199009012E310000000101.xml`; fake DGII receives it at
    `/{env}/aprobacioncomercial/api/aprobacioncomercial` with a Bearer token and answers
    `{"mensaje": [], "estado": "...", "codigo": "01"}` → supplier state `sent`, DGII
    state `registered`; the buttons disappear.
26. **(R53–R56) Reject.** "Reject commercially" with reason
    `Precio "incorrecto" & tarde` → ACECF `Estado` 2 with the reason escaped and
    parsable; supplier answers HTTP 400 → supplier state `refused` with the body shown;
    DGII answers `codigo` 2 with a message → DGII state `refused` with the message; the
    bill is "commercially rejected" and posting is refused. Reject with an empty reason
    or 251 characters → refused by the form. Before DGII status is accepted, both
    actions are hidden.
27. **(R55) Supplier with authentication and transport errors.** Directory gives
    `urlOpcional`; the fake supplier requires its token → the module fetches the seed,
    signs, validates and sends with the token. Supplier service down → retries at the
    issuer R51 intervals; after 72 hours, "needs review".
28. **(R57, R58) Retention and access.** Unlinking a received record (also as superuser
    through the ORM) raises an error. An invoicing user of the second company cannot
    read records of the first. An invoicing user cannot read the inbound log or edit the
    tax mapping.
29. **(R29) Log.** After tests 1, 3a and 8 (401): three log lines with status 200, 400,
    401; none contains the bearer token or the request body.
30. **(R65, R66) 606 row.** Receive F31, run the scheduled action, let the fake DGII
    answer accepted, and post the bill without changing it (accounting date 2026-11-10).
    Create the 606 for 202611 of "Receptora Ficticia SRL" and Generate → the file
    `DGII_F_606_199009012_202611.TXT` starts with `606|199009012|202611|1` and holds the
    row
    `199009029|1|02|E310000000101||20261110||1000.00|2500.00|3500.00|450.00||||450.00||||||||04`
    (services 1000.00 from item 2, goods 2500.00 from item 1, expense type `02`
    proposed), with no error finding on it. (b) With the supplier partner's default
    expense type set to `09` before the bill is built → the bill proposes `09` and the
    row carries `09`. (c) After (a), the type-34 note of test 20 (`E340000000005`,
    `FechaEmision` 10-11-2026, 1 × 100.00 of item 1, indicator 1, goods, total 118.00),
    posted → its modified fiscal number is E310000000101 and the 606 has the row
    `199009029|1|02|E340000000005|E310000000101|20261110|||100.00|100.00|18.00||||18.00||||||||06`
    once the note is reconciled with the bill (606 spec R42: credit note → `06`). (d) A
    34 whose referenced bill does not exist (test 20, `E310000000999`) still gets
    modified fiscal number E310000000999.
31. **(R31, R48, R49) Clearing a DGII data mismatch.** Fake DGII answers accepted with
    `montoTotal` 3960.00 for F31 → reason `dgii_data_mismatch` showing 3950.00 and
    3960.00. An invoicing user presses "Mark as reviewed" → every other reason closes,
    this one stays open, and posting is still refused naming it. The invoicing user does
    not see "Clear DGII mismatch", and calling the action through the ORM as that user
    raises an access error. An accounting manager calls it with an empty reason →
    refused; with 501 characters → refused; with "Supplier confirmed the amount by
    phone" → the reason is closed with the manager and the time, and the bill's chatter
    has one message with that text, the manager's name, 3950.00 and 3960.00. Saving the
    bill afterwards does not reopen it. Posting then succeeds.

Each of these is a `TransactionCase` or `HttpCase` calling the routes. One browser tour
covers the user journey of tests 13, 24 and 25: open "Received e-CF" → open the bill →
see the review banner → mark as reviewed → approve commercially → see the approval
states.

## Integrations

All shapes come from DGII's _Descripción Técnica Emisores Electrónicos_ (DTE),
_Descripción Técnica Servicios DGII_ (DTS), _Formato Acuse de Recibo_ and _Formato
Aprobación Comercial_ (sources in `specs/_sources/l10n_do_ecf_receiver.md`).

**Services this module publishes** (under the company's base URL; DTE pp. 6–12):

| Service             | Method and path                                    | Request                                                                   | Answer                                          | Defined by               |
| ------------------- | -------------------------------------------------- | ------------------------------------------------------------------------- | ----------------------------------------------- | ------------------------ |
| Seed                | GET `/fe/autenticacion/api/semilla`                | none                                                                      | `SemillaModel` XML                              | issuer R68, R70; R19–R21 |
| Seed validation     | POST `/fe/autenticacion/api/validacioncertificado` | multipart `xml` = signed seed                                             | `token`/`expira`/`expedido`, JSON or XML        | issuer R70; R20, R21     |
| Reception           | POST `/fe/recepcion/api/ecf`                       | multipart `xml` = signed e-CF; `Authorization: Bearer` if auth is enabled | HTTP 200 + signed ARECF                         | this spec R4–R18         |
| Commercial approval | POST `/fe/aprobacioncomercial/api/ecf`             | multipart `xml` = signed ACECF; Bearer if auth is enabled                 | HTTP 200 satisfactory / HTTP 400 unsatisfactory | issuer R68–R70; R19, R22 |

DGII's general rules for these services (DTE p.6–7): HTTPS, standard ports, paths not
case-sensitive, reachable from the internet, domain not on block lists or classified as
proxy avoidance; the same paths for every taxpayer, only the host (and prefix) differ.

**DGII services this module calls** (DTS):

| Service             | Method and path (after `https://ecf.dgii.gov.do/{env}/`)                                            | Envs       | Used by  |
| ------------------- | --------------------------------------------------------------------------------------------------- | ---------- | -------- |
| Authentication      | issuer R45                                                                                          | all        | R30, R55 |
| e-CF status         | GET `consultaestado/api/consultas/estado?rncemisor=&ncfelectronico=&rnccomprador=&codigoseguridad=` | test, prod | R30      |
| Commercial approval | POST `aprobacioncomercial/api/aprobacioncomercial`                                                  | all        | R55      |
| Directory by RNC    | issuer R63                                                                                          | test, prod | R55      |

In pre-certification DGII's directory returns URLs of its own simulator
(`https://ecf.dgii.gov.do/testecf/emisorreceptor`), which plays the other taxpayer for
authentication, reception and approvals (DTS p.44–45; _Informe Técnico_ §4.8, §4.11). In
certification, DGII itself sends e-CF to the company's reception service and expects
ARECF, then sends approvals (_Proceso de Certificación_ steps 9–11); this module's
behaviour is the same as in production except R47.

**Suppliers' services this module calls:**
`<urlAceptacion>/fe/aprobacioncomercial/api/ecf` and, when given,
`<urlOpcional>/fe/autenticacion/api/semilla` and `…/validacioncertificado` (R55, through
issuer R64).

## Out of scope

- Importing a received e-CF by hand (file upload, e-mail alias): DGII's channel is the
  reception service; a manual import would send no ARECF. Possible follow-up issue.
- Receiving RFCE summaries (they go only to DGII) and printed representations of
  non-electronic suppliers (paper or PDF invoices are entered as ordinary bills).
- Automatic commercial approval rules; approval deadlines (no allowed source gives one,
  Q9).
- Choosing withholding taxes from the declared amounts (R41).
- The 606 report itself, which the `l10n_do_dgii_formats` module builds; this module
  only fills the data it reads (R65, R66).
- Selective consumption tax (ISC) on alcohol and tobacco, codes 006–039 (issuer Q7).
- Checking the signer certificate chain or revocation (Q4).
- Linking received bills to purchase orders beyond what Community does by itself.
- DGII's certification test-set spreadsheet for approvals (issuer Q2).

## Open questions

Each states the default this spec takes until the maintainer decides.

- **Q1. Where do the shared inbound protections live?** The issuer module defines the
  seed, seed-validation and approval services (issuer R68–R70) without rate or size
  limits; this spec adds them for all four services (R19, R23–R29). Default: the
  receiver module wraps the issuer's routes. Alternative: move section D into
  `l10n_do_ecf` (issuer Q1 already asks about a shared base module).
- **Q2. Bearer tokens per company.** Issuer R70 issues tokens without saying for which
  company. With several receiving companies in one database, a token obtained for one is
  accepted for all (R7). Default: accepted database-wide, since the token only proves
  the caller holds a certificate. Tokens are tied to the certificate that obtained them
  (R20, maintainer decision 2026-11-29), which limits what a token can deliver to
  documents its holder signed. Still open: should tokens also be tied to the company
  whose RNC the caller targets?
- **Q3. Which types to accept.** DGII does not restrict reception by type; the
  `dgii-ecf` library accepts only 31, 33, 34 and 44 and refuses 32, 41, 43, 45, 46
  and 47. Default: accept 31, 32, 33, 34, 44, 45, 46 (R10), refuse 41, 43, 47.
- **Q4. Trusted roots for supplier certificates.** DGII requires certificates from
  INDOTEL-authorised providers, and its certification portal offers a root certificate
  after login, but no public page lists trusted roots. Default: no chain check; DGII's
  status (R30) confirms the document. A maintainer with access may supply the roots for
  a later chain check.
- **Q5. Indented documents.** DGII forbids changing a signed XML, yet many issuers
  indent after signing. Default: accept when the signature verifies after removing
  indentation, and flag it (R13). Alternative: refuse with code 2, which would bounce
  authentic invoices.
- **Q6. `RNCComprador` in the ARECF when the buyer RNC does not match.** The receipt
  format defines it as the RNC of the taxpayer that issues the receipt; the `dgii-ecf`
  library copies the e-CF's value instead. Default: the receiving company's RNC (R15).
- **Q7. Document types on received bills.** Community's LATAM document framework could
  carry the supplier's e-NCF as a document number on vendor bills, which would help the
  606 report, but issuer R6 keeps e-CF types on vendor bills for self-issued types only.
  Default: no document type; the e-NCF goes in `ref`, on the record, and in the 606
  module's fiscal number field (R65), which is what the 606 reads.
- **Q8. Changing a commercial decision.** DGII's documents do not say whether a receiver
  may send a second ACECF for the same e-CF. Default: the decision is final once sent
  (R56).
- **Q9. Deadline for the commercial approval.** No allowed source gives one. Default:
  none; pending approvals are only listed (R59).
- **Q10. Plain-HTTP requests.** DGII requires HTTPS; TLS is normally terminated by a
  reverse proxy. Default: the module does not refuse requests by scheme and relies on
  the issuer module's warning (issuer R92). Refuse non-HTTPS requests in production?
- **Q11. Module-name register.** `standards/naming.md` asks to record
  `l10n_do_ecf_receiver` in `docs/module-names.md`; the spec role may write only spec
  files, so the implementation PR should add it.
- **Q12. Licence of `dgii-ecf`.** Same as issuer Q12: MIT is declared only in
  `package.json`. Only facts were taken, no code.
- **Q13. One discount line per tax, or per tax and kind?** The maintainer's rule for R43
  says one line per tax. Where a mapping row "any" gives goods and services lines the
  same tax (indicators 2 and 4 by default), one line could not be both goods and
  services for the 606 (R66). Default: one line per tax and kind, which is one line per
  tax whenever a tax covers only one kind (indicator 1 with the default mapping).
- **Q14. Goods versus services in the 606 without a product.** The 606 spec (R27) reads
  goods or services only from the line's product, so R66 puts a shared goods product on
  goods lines that match no product. Alternative: a goods/services value on the bill
  line itself, which the 606 would read first; that needs a change to the 606 spec and
  module. Default: the goods product (no change to the 606 module).
- **Q15. Unverifiable signature with authentication on.** When reception requires a
  token, the signer must be known at step 6 (R8, R20), so a document whose signature
  verifies with no certificate gets HTTP 401 instead of an ARECF with code 2. Default:
  401, since such a document cannot be tied to the token's holder.
