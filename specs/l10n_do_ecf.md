---
module: l10n_do_ecf
status: draft
spec_session: 88ed2b2c-cb9d-4748-947c-51374164f92b
date: 2026-11-23
---

# Dominican electronic fiscal documents (e-CF): issuing to DGII

## Purpose

Dominican taxpayers that DGII (Dirección General de Impuestos Internos) has authorised
as _electronic issuers_ must document every sale, and some purchases, as an electronic
fiscal document (e-CF): an XML file in DGII's format, signed with the issuer's own
digital certificate and reported to DGII through its web services (Ley 32-23, Decreto
587-24, Norma General 01-2020). This module lets a company on Odoo Community 19.0 do
that from its ordinary invoices, credit notes, debit notes and vendor bills: it numbers
them with DGII-authorised e-NCF ranges, builds and signs the XML, submits it, follows
DGII's verdict, hands the document to electronic buyers, records their commercial
approval, and prints the legally required representation with its QR code. Users are the
company's accountants and invoicing clerks; the company's administrator configures the
certificate, the environment and the number ranges.

Requirements below are numbered R1…R99. "(our design)" marks behaviour that no allowed
source prescribes and that we chose. Spanish terms are DGII's own names for protocol
elements and are kept as-is because the implementation must emit them literally.

### Terms used in this spec

| Term                   | Meaning                                                                                                                                                        |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| e-CF                   | _Comprobante Fiscal Electrónico_: one signed XML fiscal document.                                                                                              |
| e-NCF                  | The 13-character number of an e-CF: the letter `E`, two digits for the type, ten digits of sequence, e.g. `E310000000001`.                                     |
| Type                   | The two-digit e-CF type code (31, 32, 33, 34, 41, 43, 44, 45, 46, 47).                                                                                         |
| RFCE                   | _Resumen Factura de Consumo Electrónica_: the short summary that replaces a full type-32 e-CF in the submission to DGII when its total is under RD$250,000.00. |
| ARECF                  | _Acuse de Recibo_: the signed receipt that an electronic buyer returns when it receives an e-CF.                                                               |
| ACECF                  | _Aprobación Comercial_: the signed approval or rejection that an electronic buyer sends after reviewing an e-CF.                                               |
| ANECF                  | _Anulación de e-NCF_: the signed request that voids unused e-NCF numbers.                                                                                      |
| TrackId                | The identifier DGII returns when it receives a full e-CF; used to ask for its verdict.                                                                         |
| Security code          | The first six characters of the `SignatureValue` of the signed e-CF.                                                                                           |
| Environment            | One of DGII's three service environments: pre-certification (`testecf`), certification (`certecf`), production (`ecf`).                                        |
| Printed representation | The PDF/paper version of an e-CF (DGII: _Representación Impresa_, RI).                                                                                         |
| Electronic buyer       | A buyer that DGII lists in its directory of electronic taxpayers, with its own reception URL.                                                                  |

## Behaviour

### A. Activation and company configuration

- **R1.** The module applies only to companies whose country is the Dominican Republic
  and that have e-CF issuing switched on in the company settings (our design). For any
  other company, posting and sending invoices behaves exactly as without the module.
- **R2.** Switching e-CF issuing on requires, and the settings form validates: the
  company's RNC (9 digits) or cédula (11 digits) in the company tax ID; a selected
  environment (R85); a valid signing certificate (R4); and at least the legal name.
  Missing items are listed in one error message.
- **R3.** The company settings hold, per company: environment; signing certificate; the
  date from which the company is an electronic issuer; the issuer data DGII asks for
  that Community does not already store — trade name (_nombre comercial_), branch name
  (_sucursal_), municipality code and province code (DGII's territorial codes), economic
  activity, and an optional internal seller code. Where Community already stores a value
  (legal name, street, phone, e-mail, website) it is reused, not duplicated.
- **R4.** The signing certificate is stored with Community's `certificate` module
  (`certificate.certificate`, PKCS#12 content plus password). A certificate is usable
  for e-CF only if it holds a private key, is inside its validity period, and its
  subject `serialNumber` attribute is present (DGII requires the SN of the certificate
  to carry the owner's RNC, cédula or passport). When the PKCS#12 file also carries CA
  certificates, the signing certificate is the one whose public key matches the private
  key, never simply the first one in the file. The settings form shows the subject,
  serial number and expiry date. (DGII also requires the certificate holder to be
  delegated for the company's RNC in DGII's Oficina Virtual; the module cannot check
  that locally, but R40 reports DGII's refusal clearly.)
- **R5.** When the selected certificate expires within 30 days, the settings form and
  every e-CF document in "to send" state show a warning; when it is expired or not yet
  valid, signing is refused with an error naming the certificate and its validity dates
  (our design for the 30-day threshold; DGII asks issuers to watch certificate validity
  proactively).

### B. Choosing the e-CF type

- **R6.** Every customer invoice, customer credit note, customer debit note, and each
  vendor bill that the company must document itself (types 41, 43, 47) carries an e-CF
  type before it can be posted. Moves of other kinds (journal entries, receipts, vendor
  bills from formal suppliers) carry none and are never sent. The e-CF types are records
  of Community's LATAM document-type model (`l10n_latam.document.type`, country
  Dominican Republic, `code` = the two-digit type, `doc_code_prefix` = `E31`…`E47`), and
  a move's e-CF type is its `l10n_latam_document_type_id`; journals that issue e-CF have
  Community's "use documents" option on. (Our design, chosen because Community `l10n_do`
  itself moves to this model in later series.)
- **R7.** Default type for a customer invoice, from the customer's fiscal category (a
  new partner field, R72) (our design):

  | Customer fiscal category                      | Default type                                         |
  | --------------------------------------------- | ---------------------------------------------------- |
  | Taxpayer with RNC/cédula (business)           | 31 Factura de Crédito Fiscal Electrónica             |
  | Final consumer (no tax ID or consumer chosen) | 32 Factura de Consumo Electrónica                    |
  | Government body                               | 45 Comprobante Electrónico Gubernamental             |
  | Special tax regime                            | 44 Comprobante Electrónico para Regímenes Especiales |
  | Foreign customer, export of goods             | 46 Comprobante Electrónico para Exportaciones        |

  The user may change the type on a draft invoice to any type allowed for that move kind
  (R8).

- **R8.** Allowed types per move kind:

  | Move                                                                                                 | Allowed types                                                                                                                                                                  |
  | ---------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | Customer invoice                                                                                     | 31, 32, 44, 45, 46                                                                                                                                                             |
  | Customer debit note (a move created with Community's debit-note action, i.e. with an origin invoice) | 33                                                                                                                                                                             |
  | Customer credit note                                                                                 | 34                                                                                                                                                                             |
  | Vendor bill documented by the buyer                                                                  | 41 Comprobante Electrónico de Compras (supplier not registered as taxpayer), 43 Comprobante Electrónico para Gastos Menores, 47 Comprobante Electrónico para Pagos al Exterior |

  Posting a move with a type outside its row is refused.

- **R9.** Type 31 requires a buyer with a valid RNC (9 digits) or cédula (11 digits) as
  validated by Community `base_vat` for country DO; posting without one is refused. Type
  32 accepts a buyer without a tax ID. A buyer whose country is not the Dominican
  Republic is written with `IdentificadorExtranjero` (its tax ID) instead of
  `RNCComprador`. (Field-level conditions for each type are in Appendix A.)
- **R10.** Types 33 and 34 require a reference to the document they modify: the original
  e-NCF (or a pre-electronic NCF of series B, 11 characters), the original's issue date,
  and a modification code (R11). When the note is created from an invoice in Odoo, these
  are filled from the origin; otherwise the user enters them. Posting without them is
  refused.
- **R11.** The modification codes are DGII's: 1 voids the referenced document; 2
  corrects text; 3 corrects amounts; 4 replaces an NCF issued during contingency (R95).
  A full credit note created with Community's "full refund" option defaults to code 1; a
  partial credit note defaults to code 3; a debit note defaults to code 3 (our design
  for the defaults).

### C. e-NCF number ranges and expiry

- **R12.** The company records the e-NCF ranges DGII authorised to it: type,
  environment, first number, last number, expiry date (empty allowed only for types 32
  and 34, which DGII issues without an expiry), and the authorisation date (our design:
  entered by the user from DGII's Oficina Virtual; DGII publishes no web service for
  it).
- **R13.** A range is rejected on save if: first > last; either bound is outside
  1…9,999,999,999; it overlaps another range of the same company, type and environment;
  or it has no expiry date and its type is neither 32 nor 34. For types 32 and 34 the
  expiry date is optional; when set, R16 applies to it, but it is never written to the
  XML or the PDF (R19) (our design; see Q4).
- **R14.** At the moment an e-CF number is needed (R20), the module takes the lowest
  unused number of the oldest non-expired range of the move's type, for the company's
  current environment. Numbers are taken strictly in order without gaps, under a
  database lock, so that two users posting at once never receive the same number and no
  number is skipped.
- **R15.** The e-NCF is written as `E` + two-digit type + ten-digit zero-padded sequence
  (13 characters). It is stored in its own field on the move and the move's displayed
  number (`name`) is the e-NCF itself, without the space that Community's LATAM document
  numbering would otherwise insert (our design). Numbers come from the ranges (R14), not
  from Community's sequence mixin; the implementer adapts the LATAM naming hooks
  accordingly. The format check is the module's own (one regular expression:
  `^E(31|32|33|34|41|43|44|45|46|47)\d{10}$`), so that no new library is needed.
- **R16.** A range is "expired" from the day after its expiry date. DGII's rule: a range
  is valid from its authorisation until 31 December of the following year, and may not
  be used after expiry. A number is never taken from an expired range; the issue date of
  the move must be on or before the range's expiry date.
- **R17.** If no usable range exists for the type and environment, the posting is
  refused with a message naming the type and environment.
- **R18.** A warning is shown on the range list, and once per day to users of the
  invoicing group through an activity on the range (our design), when a range has fewer
  than a configurable number of unused numbers left (default 100) or expires within 30
  days.
- **R19.** The printed representation and the XML show the range's expiry date
  (`FechaVencimientoSecuencia`, format dd-MM-yyyy) for every type except 32 and 34,
  where it is omitted.

### D. Building the e-CF XML

- **R20.** When a move with an e-CF type is posted, the module, in this order: takes the
  e-NCF (R14); builds the XML (R21–R33); signs it (R34–R39); stores the signed XML as an
  attachment of the move named `<RNC issuer><e-NCF>.xml`, e.g.
  `101672919E310000000001.xml`; and sets the e-CF state to "to send" (R46). If any step
  fails, the posting is rolled back and the user sees the reason (our design: signing is
  part of posting so that the security code exists before any PDF is printed).
- **R21.** The XML follows DGII's format and XSD for the move's type, version 1.0, root
  element `ECF`, with the sections in the XSD order: `Encabezado` (with `Version`,
  `IdDoc`, `Emisor`, `Comprador`, `InformacionesAdicionales`, `Transporte`, `Totales`,
  `OtraMoneda`), `DetallesItems`, `Subtotales`, `DescuentosORecargos`, `Paginacion`,
  `InformacionReferencia`, `FechaHoraFirma`, then the signature. Which fields appear for
  each type, and their formats, are in Appendix A. The generated XML (before signing,
  with the `Signature` element removed after signing) validates against DGII's XSD for
  that type; a validation failure stops posting and lists the XSD errors.
- **R22.** An element that has no value is left out entirely; the XML never contains
  empty elements (DGII rejects them).
- **R23.** Text values are UTF-8 and escaped so that `"`, `'`, `<`, `>`, `&` appear only
  as character references or predefined entities. Text longer than the field's maximum
  length is truncated to that length (our design; the length list is in Appendix A).
- **R24.** Amounts are in Dominican pesos (DOP) with a dot as decimal separator, no
  thousands separator, and at most two decimals, except unit prices and the exchange
  rate (up to four decimals) and `Subcantidad` (up to three). Rounding is half-up at the
  third decimal (750.5212 → 750.52; 750.5276 → 750.53).
- **R25.** Dates are written `dd-MM-yyyy`. `FechaHoraFirma` is written
  `dd-MM-yyyy HH:mm:ss` in Dominican local time (UTC−4) and is the time of signing
  (R34).
- **R26.** Each invoice line becomes one `Item` with: line number (1…1,000, or 1…10,000
  for type 32 under the RFCE threshold); billing indicator (R27); item name (product
  name or line label); goods/service indicator (1 goods, 2 service, from the product
  type: `service` → 2, otherwise 1); quantity; unit of measure code when the line has
  one mapped (R74); unit price; discount amount when the line has a discount; and the
  line amount. Lines with `display_type` section, note or similar are not items.
- **R27.** Each item's billing indicator (_IndicadorFacturacion_) comes from its ITBIS
  tax: 1 = ITBIS rate 1 (18 %), 2 = ITBIS rate 2 (16 %), 3 = ITBIS rate 3 (0 %), 4 =
  exempt, 0 = not billable. The mapping is a field on `account.tax` (R73), preset for
  the Community `l10n_do` taxes (`tax_18_sale` → 1; `tax_0_sale` "ITBIS Exempt" → 4) and
  editable. A line with no ITBIS tax and no other mapping is treated as exempt (4) (our
  design). A line with two ITBIS taxes is refused.
- **R28.** Header totals are computed from the items: `MontoGravadoI1/I2/I3` = sum of
  line amounts per indicator 1/2/3; `MontoGravadoTotal` = their sum; `MontoExento` = sum
  for indicator 4; `ITBIS1` = 18, `ITBIS2` = 16, `ITBIS3` = 0 when the corresponding
  taxable amount is present; `TotalITBIS1/2/3` = rounded tax per rate; `TotalITBIS` =
  their sum; `MontoTotal` = `MontoGravadoTotal` + `MontoExento` + `TotalITBIS` +
  `MontoImpuestoAdicional`; `MontoNoFacturable` = sum for indicator 0. The XML totals
  equal the move's amounts in DOP within DGII's tolerance (R29).
- **R29.** DGII accepts, per item, a difference of up to ±1.00 between the line amount
  and quantity × unit price (after discounts/surcharges), and on `MontoTotal` a
  difference up to the number of items (e.g. 3 items → ±3.00). Beyond these the document
  is only conditionally accepted. The module computes every amount from Odoo's rounded
  line and tax amounts so that its own differences are 0.00 in the normal case, and
  refuses to post if its computed difference exceeds DGII's tolerance (our design: never
  knowingly send a document that will be conditionally accepted).
- **R30.** Prices that include tax (`price_include`) are converted to tax-excluded
  amounts for the XML; `IndicadorMontoGravado` is then omitted or 0 (amounts exclude
  ITBIS) (our design: always send ITBIS-excluded amounts; see Q6).
- **R31.** Invoices in a currency other than DOP: all amount fields are in DOP using the
  move's own rate (Community's `invoice_currency_rate`), and the `OtraMoneda` section
  carries the currency code (DGII's currency table, Appendix A), the exchange rate to
  four decimals, and the foreign-currency totals; each item carries its foreign-currency
  unit price and amount.
- **R32.** Payment data: `TipoPago` is 1 (cash) when the invoice due date equals the
  issue date, 2 (credit) otherwise, 3 (free) when the total is 0 (our design for the
  derivation); `FechaLimitePago` is the due date for credit; `TerminoPago` is the
  payment-term name when present.
- **R33.** Types 33 and 34 (and any type replacing a contingency NCF, R95) carry the
  `InformacionReferencia` section: `NCFModificado`, `FechaNCFModificado`,
  `CodigoModificacion`, and optionally `RazonModificacion` (the reason entered by the
  user). A credit note issued more than 30 days after the original sets
  `IndicadorNotaCredito` to 1, else 0 (DGII: after 30 days only the price, not the
  ITBIS, is refunded — see Appendix A).

### E. Signing

- **R34.** Signing uses W3C XML Signature (xmldsig-core) with: canonicalisation
  `http://www.w3.org/TR/2001/REC-xml-c14n-20010315` (inclusive C14N 1.0, no comments);
  signature method `http://www.w3.org/2001/04/xmldsig-more#rsa-sha256`; one `Reference`
  with `URI=""`, one transform `http://www.w3.org/2000/09/xmldsig#enveloped-signature`,
  digest `http://www.w3.org/2001/04/xmlenc#sha256`; `KeyInfo/X509Data/X509Certificate`
  holding the signing certificate in base64 DER (no `KeyValue`, no chain).
  `DigestValue`, `SignatureValue` and `X509Certificate` are single-line base64 without
  line breaks (our design; avoids ambiguity in the security code). The `Signature`
  element is in the namespace `http://www.w3.org/2000/09/xmldsig#` without prefix and is
  appended as the last child of the root element.
- **R35.** Before the digest is computed, every whitespace-only text node and every
  comment is removed from the document, which is then serialised compactly with the
  declaration `<?xml version="1.0" encoding="utf-8"?>`; the e-CF root carries no
  namespace declarations. The signed bytes are stored and sent exactly as signed; no
  step after signing may re-serialise, re-indent or reformat the XML (DGII: sign without
  whitespace preservation; a signed XML may not be altered).
- **R36.** `FechaHoraFirma` is set to the signing time immediately before the digest is
  computed, and the same value is stored on the e-CF document for the printed
  representation (R78).
- **R37.** The security code is the first 6 characters of the base64 text of
  `SignatureValue`, kept exactly (case-sensitive) and stored on the e-CF document.
- **R38.** A signature produced by the module verifies with an independent XML-DSig
  verifier (for tests: `xmlsec1 --verify` or an equivalent library) against the
  certificate in `KeyInfo`.
- **R39.** The same signing routine signs the seed (R40), the RFCE (R54), the ANECF
  (R67) and any ACECF the module generates in tests; only the root element differs.

### F. Authentication with DGII

- **R40.** To obtain a token, the module: GETs
  `https://ecf.dgii.gov.do/{env}/autenticacion/api/autenticacion/semilla` (returns
  `SemillaModel` with `valor` and `fecha`); signs that XML (R34, R35 — the seed keeps
  its own `xmlns:xsi`/`xmlns:xsd` declarations); POSTs it as multipart form field `xml`
  (filename ending `.xml`, content type `text/xml`) to
  `https://ecf.dgii.gov.do/{env}/autenticacion/api/autenticacion/validarsemilla`; and
  reads `token`, `expira`, `expedido` (UTC, `yyyy-MM-ddTHH:mm:ssZ`) from the JSON
  response. `{env}` is `testecf`, `certecf` or `ecf` (R85). An HTTP 400 answer (DGII
  uses it, with a plain-text body, when the certificate holder is not delegated for the
  RNC) stops the operation and shows DGII's text with a hint to check the delegation in
  the Oficina Virtual.
- **R41.** The token is cached per company and environment, and reused for every call
  until 5 minutes before `expira` (our design for the margin; DGII: tokens last one
  hour, reuse them, renew before expiry, never one token per operation).
- **R42.** All DGII calls send `Authorization: Bearer <token>` and use HTTPS only. A
  response 401 causes one token renewal and one retry of that call; a second 401 stops
  the operation with an authentication error (no loops).
- **R43.** The token and the certificate password are never written to logs, chatter
  messages or error texts.

### G. Submitting a full e-CF and following its status

- **R44.** Full e-CF (every type except 32 under the RFCE threshold, R53) are sent by
  POST `https://ecf.dgii.gov.do/{env}/recepcion/api/facturaselectronicas`, multipart
  field `xml`, file name `<RNC issuer><e-NCF>.xml`, content type `text/xml`, with an
  explicit `Content-Length` (DGII refuses chunked multipart bodies). The response's
  `trackId` is stored on the e-CF document with the send time. A response with
  `error`/`mensaje(s)` and no `trackId` is stored and the document goes to "send failed"
  (R46). DGII error bodies come in several shapes (plain text, JSON with
  `mensaje`/`mensajes`/`error`, HTML); the raw body is always stored and the best
  readable message extracted for the user.
- **R45.** Status is asked with GET
  `https://ecf.dgii.gov.do/{env}/consultaresultado/api/consultas/estado?trackid=<trackId>`.
  Its `codigo` (number or numeric string) maps to states: 0 not found, 1 accepted, 2
  rejected, 3 in process, 4 conditionally accepted. The response's `mensajes` (code +
  text pairs), `fechaRecepcion` and `secuenciaUtilizada` are stored. An unknown `codigo`
  or an empty body is an error, never "not found".
- **R46.** The e-CF state of a move is one of (our names):

  | State                  | Meaning                                                             | Final? |
  | ---------------------- | ------------------------------------------------------------------- | ------ |
  | `to_send`              | Signed, waiting to be sent                                          | no     |
  | `sent`                 | DGII returned a TrackId (or, for RFCE, is still processing)         | no     |
  | `accepted`             | DGII code 1                                                         | yes    |
  | `accepted_conditional` | DGII code 4: valid, with observations                               | yes    |
  | `rejected`             | DGII code 2                                                         | yes    |
  | `send_failed`          | A transport or configuration error stopped the send; needs a person | no     |
  | `annulled`             | The e-NCF was voided through ANECF (R67)                            | yes    |

  A move without e-CF type has no e-CF state.

- **R47.** Right after an interactive send, the module waits 2 seconds and asks for the
  status once (DGII: validation takes about 200 ms on average). Documents still `sent`
  are then checked by a scheduled action with a progressive back-off per document: 1, 2,
  4, 8, 16, 32, then every 60 minutes, stopping after 72 hours without a final state;
  such a document gets the flag "needs review" and an activity for the invoicing manager
  (our design for the intervals; DGII requires back-off and an explicit stop condition).
- **R48.** If a send times out or the connection drops before a response, the document
  is not re-sent blindly (DGII records a second submission of the same e-NCF as a new,
  rejected TrackId): the module first asks GET
  `https://ecf.dgii.gov.do/{env}/consultatrackids/api/trackids/consulta?rncemisor=<RNC>&encf=<e-NCF>`.
  If DGII lists one or more TrackIds, the module adopts the most favourable one
  (accepted > conditionally accepted > in process > rejected) and continues with R45.
  Only an explicit "not found" answer (DGII returns it as HTTP 400 with `codigo` 0 /
  "TrackId no encontrado") allows a re-send, with back-off; any other error leaves the
  document in `send_failed` with "needs review". In the certification environment, where
  DGII does not publish this query, the document goes to `send_failed` with "needs
  review" instead of being re-sent (our design).
- **R49.** When DGII rejects (code 2), the move shows DGII's messages. If
  `secuenciaUtilizada` is false, the user may reset the move to draft, correct it, and
  post it again with the **same** e-NCF. If it is true, posting again assigns the next
  free e-NCF; the rejected number stays recorded on the old e-CF document, with its XML
  (DGII: a consumed number must not be reused).
- **R50.** A move in `to_send`, `sent`, `accepted` or `accepted_conditional` cannot be
  reset to draft or deleted. To undo an accepted or conditionally accepted document the
  user issues a credit note (type 34) with modification code 1 (DGII: corrections only
  through credit/debit notes). A move in `to_send` may be voided only through ANECF
  (R67).
- **R51.** Each submission attempt is kept as an e-CF document record (R70) holding the
  signed XML, the DGII response bodies, TrackId, timestamps and the final state, so that
  a move may have several documents (one per attempt or per e-NCF) and the full history
  is auditable.
- **R52.** Every send and status call is logged in the move's chatter in one line per
  state change (our design), and errors with their DGII code and message are visible on
  the move form.

### H. Type 32 under the threshold: the consumer summary (RFCE)

- **R53.** A type-32 document whose `MontoTotal` in DOP is **under 250,000.00** is not
  sent in full. The full e-CF is still built and signed (R20) and kept by the issuer;
  DGII receives only its RFCE. At 250,000.00 or more, type 32 is sent in full like any
  other type (R44).
- **R54.** The RFCE has root `RFCE`, version 1.0, and carries (Appendix A.6): type 32,
  the e-NCF, income type, payment type and payment forms, issuer RNC, legal name and
  issue date, the buyer's RNC or foreign ID and name when known, the totals (taxable
  total, exempt, total ITBIS, additional taxes, `MontoTotal`, non-billable, period
  amount) and `CodigoSeguridadeCF`, which is the security code of the **full** signed
  e-CF (R37). The RFCE is then itself signed (R34).
- **R55.** The RFCE is sent by POST
  `https://fc.dgii.gov.do/{env}/recepcionfc/api/recepcion/ecf`, multipart field `xml`,
  file name `<RNC issuer><e-NCF>.xml`. DGII answers in the same call (no TrackId) with
  `codigo`, `estado`, `mensajes`, `encf`, `secuenciaUtilizada`; the module maps the
  answer to accepted / accepted_conditional / rejected the same way as R45, and handles
  `secuenciaUtilizada` as in R49.
- **R56.** When the RFCE answer is not final or the call failed, the module asks GET
  `https://fc.dgii.gov.do/{env}/consultarfce/api/Consultas/Consulta?RNC_Emisor=<RNC>&ENCF=<e-NCF>&Cod_Seguridad_eCF=<security code>`
  with the back-off of R47.
- **R57.** No document is sent to a buyer for type 32 under the threshold; the buyer
  gets the printed representation (R76–R82).

### I. Delivery to electronic buyers and their responses

- **R58.** After a full e-CF of type 31, 33, 34, 44, 45 or 46 becomes `accepted` or
  `accepted_conditional`, the module checks whether the buyer is an electronic buyer by
  asking DGII's directory GET
  `https://ecf.dgii.gov.do/{env}/consultadirectorio/api/consultas/obtenerdirectorioporrnc?RNC=<buyer RNC>`.
  Directory answers are cached per RNC and environment for 24 hours (our design for the
  duration; DGII requires a cache and forbids a directory call per document). The answer
  may be a single object or a list; both are accepted, and an empty list or HTTP 404
  means "not listed". (DGII retired the full-list directory query in 2026; only the
  per-RNC query is used.)
- **R59.** If the buyer is listed, the module sends the signed e-CF (the same bytes as
  sent to DGII) by POST to the buyer's reception service:
  `<urlRecepcion>/fe/recepcion/api/ecf`, multipart field `xml`, file name
  `<RNC issuer><e-NCF>.xml`. When the directory gives an authentication URL
  (`urlOpcional`), the module first obtains a token from the buyer's
  `<urlOpcional>/fe/autenticacion/api/semilla` and
  `/fe/autenticacion/api/validacioncertificado`, as in R40, and sends it as Bearer
  header.
- **R60.** The buyer's answer is a signed ARECF. The module stores it on the e-CF
  document, verifies its signature (R34 algorithms) and that `RNCEmisor`, `RNCComprador`
  and `eNCF` match, and sets the delivery state: `received` (`Estado` 0) or
  `not_received` (`Estado` 1, with `CodigoMotivoNoRecibido`: 1 specification error, 2
  signature error, 3 duplicate, 4 buyer RNC does not match). An answer that fails
  verification sets `delivery_error`.
- **R61.** If the buyer is not listed, delivery state is `not_electronic` and nothing is
  sent; the buyer gets the printed representation. If the send fails for transport
  reasons, it is retried with the back-off of R47 and then flagged "needs review".
- **R62.** The module does not deliver to buyers in the pre-certification environment
  unless the directory returns a URL (DGII's pre-certification directory returns DGII's
  own simulator). Documents of types 41, 43 and 47 are never delivered (the issuer is
  the buyer).
- **R63.** The module exposes the issuer's commercial-approval service at
  `/fe/aprobacioncomercial/api/ecf` (POST, multipart field `xml`), and the optional
  authentication service at `/fe/autenticacion/api/semilla` (GET) and
  `/fe/autenticacion/api/validacioncertificado` (POST), under a base URL the company
  publishes in DGII's directory (R88). Paths are matched case-insensitively (DGII
  requirement).
- **R64.** On an incoming ACECF the module: checks the XML against DGII's ACECF XSD;
  verifies its signature; finds the e-CF by `RNCEmisor` (must be the company's RNC) and
  `eNCF`; checks that `RNCComprador`, `FechaEmision` and `MontoTotal` match the stored
  e-CF. If all checks pass it answers HTTP 200, stores the ACECF on the e-CF document
  and sets the commercial-approval state to `approved` (`Estado` 1) or `refused`
  (`Estado` 2, with `DetalleMotivoRechazo` shown on the move). Otherwise it answers HTTP
  400 and stores nothing.
- **R65.** When the authentication service is enabled, the approval service requires a
  valid Bearer token issued by R63's validation endpoint (tokens last 1 hour, our
  design); when it is disabled, the approval service accepts unauthenticated posts (DGII
  makes authentication optional).
- **R66.** A `refused` approval puts an activity on the move for its salesperson
  suggesting a credit note with code 1 (DGII: an invoice refused commercially is voided
  by a credit note sent to DGII and the buyer) (our design for the activity). The module
  does not create the credit note itself.

### J. Voiding unused numbers (ANECF)

- **R67.** A user with the accounting-manager role can void numbers that were never sent
  to DGII or a buyer: a range of unused numbers of one type, or the e-NCF of a move in
  `to_send` that was never transmitted. The module builds an ANECF (root `ANECF`,
  Appendix A.7: header with version 1.0, issuer RNC, total count and generation time
  `dd-MM-yyyy HH:mm:ss`; up to 10 detail lines, one per type, each with up to 10,000
  from–to pairs and a count), signs it, and POSTs it to
  `https://ecf.dgii.gov.do/{env}/anulacionrangos/api/operaciones/anularrango`, multipart
  field `xml`.
- **R68.** On a successful answer the voided numbers are marked voided on their range
  and can never be assigned; a move whose number was voided goes to `annulled` and is
  cancelled (Community `button_cancel`). On a partial answer ("annulled except the
  listed numbers") only the numbers not listed are marked. On failure nothing changes
  and DGII's messages are shown.
- **R69.** The wizard refuses numbers that are already sent, accepted, conditionally
  accepted or rejected-with-consumed-sequence, and numbers higher than the next number
  to be assigned unless the user ticks "void to end of range" (our design).

### K. Data kept (see also the Data section)

- **R70.** Each e-CF document record keeps: move, company, environment, type, e-NCF,
  state, signed XML attachment, file name, signature time, security code, TrackId, DGII
  response (raw body and parsed messages), `secuenciaUtilizada`, send and last-check
  times, next-check time, retry count, "needs review" flag, delivery state and ARECF
  attachment, commercial-approval state and ACECF attachment, and (for type 32) whether
  it went as RFCE plus the RFCE attachment.
- **R71.** The signed XML and every DGII or buyer response are kept for at least 10
  years: the module never deletes them, and deleting a move that has e-CF documents is
  refused (DGII: issuers keep e-CF for ten years).
- **R72.** Partners get a fiscal category (taxpayer, final consumer, government, special
  regime, foreign) used by R7, defaulted from the tax ID: 9 or 11 digits → taxpayer;
  empty → final consumer; non-DO country → foreign (our design).
- **R73.** Taxes get a DGII billing indicator (R27) and, for additional taxes, DGII's
  additional-tax code (Appendix A.5), so that ISC, CDT, legal tip and other additional
  taxes go to `ImpuestosAdicionales` and not to ITBIS.
- **R74.** Units of measure get an optional DGII unit code (Appendix A.5); when empty
  the `UnidadMedida` element is left out.
- **R75.** Vendor bills of types 41 and 47 carry the ITBIS and ISR withheld
  (`ITBISRetenido`, `ISRRetencion`) from the withholding taxes of Community `l10n_do`
  (`retention` taxes); see Appendix A.

### L. Printed representation

- **R76.** The invoice PDF of a move with an e-CF state other than
  `to_send`-before-signing shows, in the top right: the type name in words (e.g.
  "Factura de Crédito Fiscal Electrónica"), the e-NCF, and, except for types 32 and 34,
  "Fecha Vencimiento" with the range's expiry date; for types 33/34 also the modified
  NCF and the modification code in words (1 "Anula el NCF modificado", 2 "Corrige Texto
  del Comprobante Fiscal modificado", 3 "Corrige montos del NCF modificado", 4
  "Reemplazo NCF emitido en contingencia" — DGII's own descriptions).
- **R77.** Top left: trade name (if any), legal name, branch (if any), RNC, address,
  municipality, province, issue date. Below it: buyer's legal name and RNC (RNC optional
  for type 32 under the threshold).
- **R78.** Body columns: quantity; `E` left of the description for exempt items;
  description; unit of measure in words when present; unit price; ITBIS of the line;
  value. Totals: taxable subtotal (sum of `MontoGravadoTotal`), exempt subtotal, total
  ITBIS, total ISC, CDT and legal tip when present, total (`MontoTotal`); global
  discounts/surcharges with description, percentage and amount when present. For
  foreign-currency invoices the currency code is appended to amount labels.
- **R79.** Bottom left, at least 2 cm from the page edge: a QR code of at least 22 × 22
  mm with 3 mm quiet zone, QR version 8, encoding the verification URL of R80; below it
  the text "Código de Seguridad: " + the security code, and "Fecha de Firma Digital: " +
  the signature time `dd-MM-yyyy HH:mm:ss`.
- **R80.** Verification URL for a full e-CF:
  `https://ecf.dgii.gov.do/{env}/ConsultaTimbre?RncEmisor=<RNC>&RncComprador=<buyer RNC>&ENCF=<e-NCF>&FechaEmision=<dd-MM-yyyy>&MontoTotal=<amount>&FechaFirma=<dd-MM-yyyy HH:mm:ss>&CodigoSeguridad=<code>`;
  for type 32 under the threshold:
  `https://fc.dgii.gov.do/{env}/ConsultaTimbreFC?RncEmisor=<RNC>&ENCF=<e-NCF>&MontoTotal=<amount>&CodigoSeguridad=<code>`.
  `MontoTotal` is the exact string of the XML's `MontoTotal`; the space in `FechaFirma`
  is written `%20` (colons may stay literal or be `%3A`; both decode the same); every
  character of the security code other than A–Z, a–z, 0–9 is percent-encoded with
  upper-case hex (so `+` → `%2B`, `/` → `%2F`, `=` → `%3D`) per DGII's list of reserved
  characters — a literal `+` would be read as a space. Parameters appear in the order
  shown. `RncComprador` is omitted when the e-CF has no `RNCComprador` and always for
  types 43 and 47 (see Q8).
- **R81.** Documents issued while offline (R93) carry the legend "e-CF emitido en
  modalidad de Contingencia, el cual podrá ser consultado para su validez fiscal, a
  partir de las setenta y dos (72) horas." Documents with `IndicadorEnvioDiferido` = 1
  carry "e-CF emitido en modalidad Envío Diferido, podrá ser consultado para su validez
  fiscal, a partir de las veinticuatro (24) horas." (Legends are DGII's prescribed
  texts.)
- **R82.** In the pre-certification and certification environments the PDF shows a
  diagonal "NO VALID FOR TAX PURPOSES – TEST ENVIRONMENT" mark (our wording and design)
  so that a test document can never be mistaken for a fiscal one.
- **R83.** When the printed lines do not fit one page, every page repeats the header
  (R76–R77) and the QR block (R79), and every page but the last shows the page number
  and the page subtotals that DGII lists (taxable, exempt, ITBIS, additional taxes, page
  total) (Appendix A, `Paginacion`). The PDF may span several pages; the XML
  `Paginacion` section is optional and omitted (our design).
- **R84.** Emailing the invoice through Community's send wizard attaches both the PDF
  and the signed XML (our design).

### M. Environments

- **R85.** Each company has one active environment: **pre-certification** (path
  `testecf`), **certification** (`certecf`) or **production** (`ecf`). New companies
  start in pre-certification. The path segment is inserted into every DGII URL above.
- **R86.** Ranges (R12), tokens (R41), directory cache (R58) and e-CF documents are all
  tied to an environment. A number range of one environment is never used in another,
  and a token of one environment is never sent to another. (DGII forbids crossing
  credentials or data between environments.)
- **R87.** Changing the environment is allowed only to the accounting manager, only when
  the company has no e-CF document in `to_send`, `sent` or `send_failed`, and requires
  confirming a dialog that names the old and new environment. The change is logged on
  the company with user and time (our design).
- **R88.** The settings show, for the selected environment, the three URLs the company
  must register with DGII for its own services (authentication, reception, commercial
  approval), built from the database's public base URL and the paths of R63, ready to
  copy into DGII's certification portal or Oficina Virtual. The reception URL belongs to
  the receiver module and is shown only when that module is installed.
- **R89.** In pre-certification, DGII's own ranges are 1–10,000,000 for every type
  (1–50,000,000 for type 32), expiring 31-12-2028 except 32 and 34 which do not expire.
  The settings offer a button that creates exactly these ranges for the company's
  pre-certification environment (our design).
- **R90.** Moves posted while the company was in pre-certification or certification keep
  that environment on their e-CF documents; switching to production does not resend or
  renumber them. They are excluded from any fiscal report the module provides (our
  design).

### N. Contingency and DGII unavailability

- **R91.** If DGII cannot be reached when a move is posted (connection error, timeout,
  HTTP 5xx), posting still succeeds: the e-CF is signed and stays `to_send`, and the
  scheduled action sends it later with back-off, oldest first, at a steady rate of at
  most a configurable number of documents per minute per company (default 30) (our
  design for the rate; DGII: no bursts after an outage, send in chronological order).
- **R92.** A document left in `to_send` for more than 72 hours after its signature time
  is flagged "needs review" and an activity is created for the accounting manager (DGII:
  offline e-CF must reach DGII within 72 hours of reconnection).
- **R93.** A move signed while DGII was unreachable is marked "issued in contingency";
  its printed representation carries the contingency legend (R81) until the document
  reaches a final state, after which reprints omit it (our design for reprints).
- **R94.** The user can set a company-level "contingency" switch (our design) that skips
  all DGII calls at posting, for planned outages; the scheduled action resumes sending
  when the switch is turned off.
- **R95.** When the company had to issue pre-electronic NCF (series B) during a declared
  contingency, it can create the replacing e-CF from such a move: the new e-CF has the
  type matching the B document, carries `InformacionReferencia` with the B number as
  `NCFModificado`, its date as `FechaNCFModificado` and code 4, is sent only to DGII
  (never delivered to the buyer, R58 does not apply), and is printed with neither QR
  legend nor delivery. (DGII: replacement e-CF identify the B number with code 4 and go
  only to DGII.) Recording the B number on the original move is a free-text field (our
  design).

### O. Access and safety

- **R96.** Only users of Community's accounting-manager group can: edit e-CF settings,
  upload or choose the certificate, create or edit ranges, change environment, void
  numbers, and toggle contingency. Invoicing users can post, send, and retry.
- **R97.** The e-CF document model and its attachments are readable by invoicing users
  of the same company and not editable by anyone through the UI (record rules per
  company).
- **R98.** Outbound HTTP calls use a timeout of 30 seconds and a persistent session per
  company and environment (our design for the value; DGII asks for keep-alive and
  timeouts).
- **R99.** The module makes no call to any DGII service from tests; tests use a fake
  server implementing the request/response shapes above (`standards/testing.md`).

## Data

All names below are ours. Implementations should prefix new fields on existing models
with `l10n_do_ecf_`.

**New models**

- _e-CF number range_ (`l10n_do_ecf.range`): company, environment, e-CF type, first
  number, last number, next number, expiry date (optional for 32/34), authorisation
  date, voided numbers (a list of voided sub-ranges), computed: remaining count, state
  (active / exhausted / expired). (R12–R19, R67–R69, R89)
- _e-CF document_ (`l10n_do_ecf.document`): one per signed e-CF; fields as R70. Linked
  to `account.move` (many documents per move). Holds attachments through `ir.attachment`
  (`res_model` = this model).
- _e-CF voiding request_ (`l10n_do_ecf.annulment`): company, environment, lines (type,
  from, to, count), signed ANECF attachment, DGII response, state (draft / sent / done /
  partly done / failed). (R67–R69)
- _DGII token cache_: per company and environment, token and expiry, stored server-side
  only (not exposed in views). May be a field on `res.company` with restricted groups or
  a small model with `ir.model.access` granting no read to normal users. (R41)
- _Directory cache_: per environment and RNC: listed flag, reception URL, approval URL,
  authentication URL, fetched at. (R58)

**Extended Community models**

- `res.company`: e-CF enabled flag, environment, certificate
  (`certificate.certificate`), issuer start date, trade name, branch, municipality code,
  province code, economic activity, seller code, contingency switch, send rate,
  low-range threshold, public base URL override for R88.
- `res.partner`: fiscal category (R72). (Foreign buyers' identifier is their `vat`, R9.)
- `l10n_latam.document.type`: data records for the ten e-CF types (R6); no new fields.
- `account.move`: e-CF type (= `l10n_latam_document_type_id`); e-NCF (stored, indexed,
  unique per company and environment among non-voided values); state (R46, computed from
  the latest document); security code and signature time (related to latest document);
  reference fields for notes (modified NCF, its date, modification code, reason); income
  type (`TipoIngresos`, default 01); contingency flags; "B number replaced" field (R95);
  needs-review flag.
- `account.tax`: DGII billing indicator (R27); additional-tax code (R73).
- `uom.uom`: DGII unit code (R74).
- `product.template`: none required (goods/service from `type`, R26).

**Dependencies (Odoo Community 19.0, all LGPL-3):** `l10n_do` (chart, ITBIS and
withholding taxes), `l10n_latam_invoice_document` (document types, "use documents"
journals; brings `account_debit_note` for type 33), `base_vat` (RNC/cédula validation),
`certificate` (PKCS#12 storage, private key, RSA-SHA256 `_sign`). Not `account_edi`
(legacy framework): sending hooks into `account.move.send` (`_get_all_extra_edis`,
`_call_web_service_before_invoice_pdf_render`) as Community's `l10n_es_edi_verifactu`
does. Not `l10n_latam_base` (our design: RNC vs cédula follows from the digit count;
foreign IDs from the partner's country).

No OCA module covers the Dominican Republic, and no open module with a clear licence
implements direct e-CF submission for 19.0 (survey in `specs/_sources/l10n_do_ecf.md`),
so nothing else is depended on.

**Python libraries:** none new. `lxml` (XML, C14N, XSD validation), `cryptography` (via
`certificate`), `requests` (HTTP) and `qrcode`/Odoo's `/report/barcode` (QR) are already
Odoo 19.0 requirements. XML-DSig is built with `lxml` C14N + `certificate._sign()`,
following the pattern of Community `l10n_es_edi_facturae/xml_utils.py` (LGPL-3, may be
reused with its header). `signxml` (needs a newer `cryptography` than Odoo pins),
`xmlsec` (native library) and `xmlsig` (ambiguous licence) are not used. `python-stdnum`
is not imported directly (its LGPL-2.1-or-later licence is not yet on
`standards/licences.md`); R15 needs only a regular expression.

## Acceptance tests

All tests run against a fake DGII server (R99) and a self-signed test certificate
generated at test time whose subject `serialNumber` is `00100000001`. Company: "Prueba
Ficticia SRL", RNC `131000001`, environment pre-certification, e-CF enabled. Unless
stated, ITBIS 18 % = Community tax `tax_18_sale`, exempt = `tax_0_sale`. Dates are 2026
dates in America/Santo_Domingo.

1. **(R12–R17) Range assignment and expiry.** Ranges: type 31, 1–5, expiry 31-12-2026;
   type 31, 6–10, expiry 31-12-2027. Post three type-31 invoices dated 15-06-2026 →
   names `E310000000001`, `E310000000002`, `E310000000003`. Post invoices four, five →
   `…004`, `…005`. Sixth → `E310000000006` from the second range. Delete the second
   range's remaining numbers by setting its last number to 6; post a seventh → error
   naming type 31 and pre-certification. With a fresh range 1–5 expiring 31-12-2026,
   post an invoice dated 01-01-2027 → refused because the range is expired.
2. **(R14) No duplicates under concurrency.** Two transactions post a type-31 invoice
   simultaneously against range 1–100 → they get `E310000000001` and `E310000000002`
   (one waits on the lock); no gap, no duplicate.
3. **(R7, R9) Type defaulting.** Partner A with VAT `131000002` (taxpayer) → new invoice
   defaults to 31. Partner B with no VAT → 32. Setting type 31 on partner B's invoice
   and posting → refused: buyer tax ID required.
4. **(R21, R24, R27, R28) XML content of a simple 31.** Invoice to partner A, 2 lines:
   10 × 100.00 with 18 % ITBIS; 2 × 50.00 exempt. Expected XML: `TipoeCF` 31, `eNCF`
   E310000000001, `FechaVencimientoSecuencia` 31-12-2026, two `Item`s with
   `IndicadorFacturacion` 1 and 4, `MontoGravadoTotal` 1000.00, `MontoGravadoI1`
   1000.00, `MontoExento` 100.00, `ITBIS1` 18, `TotalITBIS1` 180.00, `TotalITBIS`
   180.00, `MontoTotal` 1280.00; no empty element anywhere; validates against
   `e-CF 31 v.1.0.xsd`.
5. **(R24) Rounding.** A line 3 × 33.3333 (unit price with 4 decimals) at 18 % →
   `PrecioUnitarioItem` 33.3333, `MontoItem` 100.00, ITBIS 18.00, `MontoTotal` 118.00.
6. **(R23) Escaping.** Partner name `Ferretería "El Martillo" & Hijos` appears in
   `RazonSocialComprador` as `Ferretería &quot;El Martillo&quot; &amp; Hijos` (or
   equivalent character references) and the XML parses.
7. **(R34–R38) Signature.** After posting test 4: the stored XML has exactly one
   `Signature` as last child of `ECF`, with the algorithms of R34, verifies with
   `xmlsec1 --verify --enabled-reference-uris empty` (or `signxml`/equivalent verifier
   in tests), and the move's security code equals the first 6 characters of
   `SignatureValue`. Altering one byte of `MontoTotal` in the stored file makes
   verification fail.
8. **(R40–R42) Token reuse.** Fake server issues a token with `expira` = now + 60 min.
   Send three invoices in a row → exactly one seed GET and one `validarsemilla` POST.
   Advance the clock 56 minutes → next send triggers a new seed. Fake server answers 401
   to one send → one renewal then one retry; a second 401 → document `send_failed` with
   an authentication error, no third attempt.
9. **(R44–R47) Accepted path.** Fake reception returns `{"trackId": "abc-123"}`; first
   status call returns `codigo` 3, second returns `codigo` 1 → move state goes `to_send`
   → `sent` → `accepted`; document stores TrackId `abc-123`; chatter shows two state
   lines.
10. **(R45, R46) Conditional acceptance.** Status returns `codigo` 4 with `mensajes`
    `[{"codigo": 1, "valor": "Monto fuera de tolerancia"}]` → state
    `accepted_conditional`, message visible on the move.
11. **(R49) Rejection with reusable number.** Status returns `codigo` 2,
    `secuenciaUtilizada` false → state `rejected`; reset to draft allowed; after editing
    a line and re-posting, the move keeps `E310000000001` and a second document record
    exists with the new XML. Same scenario with `secuenciaUtilizada` true → re-posting
    assigns `E310000000002`; the first document still shows `E310000000001` rejected.
12. **(R48) Timeout.** Fake reception sleeps past the timeout; `consultatrackids`
    returns `[{"trackId": "t-9", "estado": "En Proceso"}]` → no second POST to
    reception; document adopts TrackId `t-9`.
13. **(R53–R56) RFCE threshold.** Type-32 invoice with `MontoTotal` 249,999.99 → RFCE
    posted to `fc…/recepcionfc/api/recepcion/ecf`, no call to
    `recepcion/api/facturaselectronicas`; the RFCE's `CodigoSeguridadeCF` equals the
    full e-CF's security code; answer
    `{"codigo": 1, "estado": "Aceptado", "encf": "E320000000001", "secuenciaUtilizada": true}`
    → `accepted`. Same with total 250,000.00 → full e-CF posted to
    `recepcion/api/facturaselectronicas`, not to `fc…`.
14. **(R80) QR URL.** Signed e-CF with RNC 131000001, buyer 131000002, e-NCF
    E310000000001, issue date 10-10-2026, total 1280.00, signature time 10-10-2026
    09:00:00, security code `a+B/c=` → URL
    `https://ecf.dgii.gov.do/testecf/ConsultaTimbre?RncEmisor=131000001&RncComprador=131000002&ENCF=E310000000001&FechaEmision=10-10-2026&MontoTotal=1280.00&FechaFirma=10-10-2026%2009:00:00&CodigoSeguridad=a%2BB%2Fc%3D`.
    For type-32 E320000000064, total 6225.09, code `uabnyh`, production →
    `https://fc.dgii.gov.do/ecf/ConsultaTimbreFC?RncEmisor=131000001&ENCF=E320000000064&MontoTotal=6225.09&CodigoSeguridad=uabnyh`.
15. **(R76–R79, R82) Printed representation.** PDF of test 4 contains the strings
    "Factura de Crédito Fiscal Electrónica", "E310000000001", "31-12-2026", "Código de
    Seguridad:", the 6-character code, and a QR image that decodes to the URL of R80;
    the test-environment mark is present. The PDF of a type-32 invoice does not contain
    "Fecha Vencimiento".
16. **(R10, R11, R33) Credit note.** Full refund of test 4's invoice → type 34 note,
    `E340000000001`, `InformacionReferencia/NCFModificado` E310000000001,
    `FechaNCFModificado` = original date, `CodigoModificacion` 1, no
    `FechaVencimientoSecuencia`. A credit note created by hand without a referenced NCF
    → posting refused.
17. **(R58–R61) Delivery.** Directory returns
    `{"rnc":"131000002","urlRecepcion":"https://buyer.example/test","urlAceptacion":"https://buyer.example/test","urlOpcional":""}`;
    after acceptance, the module posts to
    `https://buyer.example/test/fe/recepcion/api/ecf` the exact bytes sent to DGII; the
    fake buyer returns a signed ARECF with `Estado` 0 → delivery state `received`. A
    second invoice to the same buyer within 24 h makes no new directory call. Directory
    returns `[]` → `not_electronic`, no POST.
18. **(R63–R65) Incoming approval.** POST to `/fe/aprobacioncomercial/api/ecf` a signed
    ACECF for E310000000001 with matching RNCs, date and total, `Estado` 2,
    `DetalleMotivoRechazo` "Precio incorrecto" → HTTP 200; move shows approval state
    `refused` and the reason; an activity suggests a credit note. Same ACECF with
    `MontoTotal` 1.00 different → HTTP 400; nothing stored. Same with a broken signature
    → HTTP 400. Path `/FE/AprobacionComercial/api/ECF` behaves the same.
19. **(R67–R69) Voiding.** Range type 31 1–100 with 1–3 used; void 10–20 → ANECF with
    one `Anulacion` line (type 31, from E310000000010 to E310000000020, count 11),
    header count 11; fake DGII answers success → those numbers marked voided; posting
    continues from 4 and, after 9, jumps to 21. Trying to void 2 (accepted) → refused.
20. **(R87, R86) Environment switch.** With one document in `sent`, switching to
    production → refused. After it is accepted, switching succeeds; the next posting
    uses production ranges and `https://ecf.dgii.gov.do/ecf/...` URLs and requests a new
    token (the pre-certification token is not reused).
21. **(R89) Pre-certification ranges.** The button creates 10 ranges: 32 with
    1–50,000,000 and no expiry; 34 with 1–10,000,000 and no expiry; the others
    1–10,000,000 expiring 31-12-2028.
22. **(R91–R93) Offline posting.** Fake server refuses connections; posting an invoice
    succeeds, state `to_send`, PDF carries the contingency legend. Server comes back;
    the scheduled action sends the oldest first, at most the configured rate per minute.
    A document left 73 hours in `to_send` gets "needs review".
23. **(R95) Replacing a contingency NCF.** Move with B number `B0100000123` dated
    01-10-2026 → replacing type-31 e-CF has `NCFModificado` B0100000123,
    `FechaNCFModificado` 01-10-2026, `CodigoModificacion` 4, is sent to DGII and not
    delivered to the buyer even if the buyer is electronic.
24. **(R31) Foreign currency.** USD invoice, 1 line 100.00 USD at 18 %, rate 60.5000
    DOP/USD → `MontoGravadoTotal` 6050.00, `TotalITBIS` 1089.00, `MontoTotal` 7139.00;
    `OtraMoneda/TipoMoneda` USD, `TipoCambio` 60.5000, `MontoTotalOtraMoneda` 118.00.
25. **(R5) Certificate expiry.** Certificate valid until yesterday → posting a type-31
    invoice is refused with the certificate's name and end date.
26. **(R96) Access.** An invoicing user (not manager) cannot open the range form in edit
    mode, cannot change the environment, and can post and retry.

Each of these is a `TransactionCase` except 15 (report rendering; `TransactionCase` with
PDF text extraction) and a browser tour covering tests 4, 9 and 15 as one user journey:
create invoice → post → see accepted state and the security code on the form → print.

## Integrations

DGII publishes all services as REST with Swagger at each base URL (Descripción Técnica
Servicios DGII). The module uses:

| Service               | Method and path (after `https://<host>/{env}/`)                                | Host            | Envs       | Used by |
| --------------------- | ------------------------------------------------------------------------------ | --------------- | ---------- | ------- |
| Seed                  | GET `autenticacion/api/autenticacion/semilla`                                  | ecf.dgii.gov.do | all        | R40     |
| Validate seed         | POST `autenticacion/api/autenticacion/validarsemilla`                          | ecf.dgii.gov.do | all        | R40     |
| e-CF reception        | POST `recepcion/api/facturaselectronicas`                                      | ecf.dgii.gov.do | all        | R44     |
| Result by TrackId     | GET `consultaresultado/api/consultas/estado?trackid=`                          | ecf.dgii.gov.do | all        | R45     |
| TrackIds by e-NCF     | GET `consultatrackids/api/trackids/consulta?rncemisor=&encf=`                  | ecf.dgii.gov.do | test, prod | R48     |
| RFCE reception        | POST `recepcionfc/api/recepcion/ecf`                                           | fc.dgii.gov.do  | all        | R55     |
| RFCE query            | GET `consultarfce/api/Consultas/Consulta?RNC_Emisor=&ENCF=&Cod_Seguridad_eCF=` | fc.dgii.gov.do  | all        | R56     |
| Directory by RNC      | GET `consultadirectorio/api/consultas/obtenerdirectorioporrnc?RNC=`            | ecf.dgii.gov.do | test, prod | R58     |
| Void ranges           | POST `anulacionrangos/api/operaciones/anularrango`                             | ecf.dgii.gov.do | test, prod | R67     |
| QR check (printed)    | `ConsultaTimbre?…`                                                             | ecf.dgii.gov.do | all        | R80     |
| QR check FC (printed) | `ConsultaTimbreFC?…`                                                           | fc.dgii.gov.do  | all        | R80     |

DGII's status query for any e-CF (`consultaestado`), the commercial-approval reception
at DGII (`aprobacioncomercial`, used by buyers) and the service-status portal
(`statusecf.dgii.gov.do`, access by authorisation) are not used by the issuer side.

Services the company itself must expose (Descripción Técnica Emisores Electrónicos):
authentication (optional) and commercial approval — this module (R63); reception — the
receiver module.

## Out of scope

- The receiver side: receiving e-CF from suppliers at `/fe/recepcion/api/ecf`, returning
  ARECF, issuing ACECF to suppliers, and sending ACECF to DGII (separate issue).
- 606/607 reports (separate issue).
- Point of Sale (`point_of_sale`) receipts as type 32; a POS bridge is a separate issue.
- Generating e-CF from DGII's certification test-set spreadsheet (see Q2).
- The `consultaestado` query and the DGII status portal.
- Additional-tax calculations for ISC on alcohol and cigarettes (specific and ad-valorem
  with `GradosAlcohol`, `CantidadReferencia`, `Subcantidad`,
  `PrecioUnitarioReferencia`): the XML fields are emitted only from values the user
  enters; the module does not compute them (Q7).
- The `Paginacion` XML section (optional for every type).
- Signing with a hardware token or remote signing service.

## Open questions

See the list at the end of Appendix A's notes; numbered Q1… so tests and PRs can cite
them.
