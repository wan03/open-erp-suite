---
module: l10n_do_ecf
status: ready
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
them from DGII-authorised e-NCF ranges, builds and signs the XML, submits it, follows
DGII's verdict, hands the document to electronic buyers, records their commercial
approval, and prints the representation DGII requires, with its QR code. Users are the
company's accountants and invoicing clerks; the company's accounting manager configures
the certificate, the environment and the number ranges.

Requirements are numbered R1…R145 (R104–R114, section D1, cover global discounts and
surcharges; R115–R130, section D2, cover notes, references and modification codes,
including notes on types 41, 43 and 47 and `CodigoModificacion` 5; R131–R138, section
D3, cover down payments and the invoice of the balance; R139–R145, section D4, cover the
company settings for down payments). "(our design)" marks behaviour that no allowed
source prescribes and that we chose. Spanish terms are DGII's own names for protocol
elements and are kept because the implementation must emit them literally. Appendix A
holds the field-level format (which XML element each type needs, code lists, formulas
and limits); the implementation session cannot read DGII's PDFs, so Appendix A is the
reference for everything the XSDs do not say.

### Terms used in this spec

| Term                   | Meaning                                                                                                                                                        |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| e-CF                   | _Comprobante Fiscal Electrónico_: one signed XML fiscal document.                                                                                              |
| e-NCF                  | The 13-character number of an e-CF: the letter `E`, two digits for the type, ten digits of sequence, e.g. `E310000000001`.                                     |
| Type                   | The two-digit e-CF type code (31, 32, 33, 34, 41, 43, 44, 45, 46, 47). These ten are all the types DGII defines today (format v1.0 and its XSDs).              |
| RFCE                   | _Resumen Factura de Consumo Electrónica_: the short summary that replaces a full type-32 e-CF in the submission to DGII when its total is under RD$250,000.00. |
| ARECF                  | _Acuse de Recibo_: the signed receipt that an electronic buyer returns when it receives an e-CF.                                                               |
| ACECF                  | _Aprobación Comercial_: the signed approval or rejection that an electronic buyer sends after reviewing an e-CF.                                               |
| ANECF                  | _Anulación de e-NCF_: the signed request that voids unused e-NCF numbers.                                                                                      |
| TrackId                | The identifier DGII returns when it receives a full e-CF; used to ask for its verdict.                                                                         |
| Security code          | The first six characters of the `SignatureValue` of the signed e-CF.                                                                                           |
| Environment            | One of DGII's three service environments: pre-certification (`testecf`), certification (`certecf`), production (`ecf`).                                        |
| Printed representation | The PDF or paper version of an e-CF (DGII: _Representación Impresa_, RI).                                                                                      |
| Electronic buyer       | A buyer that DGII lists in its directory of electronic taxpayers, with its own reception URL.                                                                  |
| Billing indicator      | DGII's `IndicadorFacturacion` of a line: 0 not billable, 1 ITBIS 18 %, 2 ITBIS 16 %, 3 ITBIS 0 %, 4 exempt.                                                    |

## Behaviour

### A. Activation and company configuration

- **R1.** The module applies only to companies whose country is the Dominican Republic
  and that have e-CF issuing switched on in the company settings (our design). For any
  other company, posting and sending invoices behaves exactly as without the module.
- **R2.** Switching e-CF issuing on requires, and the settings form validates: the
  company's RNC (9 digits) or cédula (11 digits) in the company tax ID; a selected
  environment (R89); a valid signing certificate (R4); the legal name; and the street
  address. Missing items are listed in one error message.
- **R3.** The company settings hold, per company: environment; signing certificate; the
  date from which the company is an electronic issuer (no e-CF may carry an earlier
  issue date); and the issuer data DGII asks for that Community does not already store —
  trade name (_nombre comercial_), branch name (_sucursal_), municipality code (DGII's
  territorial table, Appendix A.4) and economic activity. Where Community already stores
  a value (legal name, street, province through `state_id`, phone, e-mail, website) it
  is reused, not duplicated.
- **R4.** The signing certificate is stored with Community's `certificate` module
  (`certificate.certificate`, PKCS#12 content plus password). A certificate is usable
  for e-CF only if it holds a private key, is inside its validity period, and its
  subject `serialNumber` attribute is present (DGII requires the SN of the certificate
  to carry the holder's RNC, cédula or passport). When the PKCS#12 file also carries CA
  certificates, the signing certificate is the one whose public key matches the private
  key, never simply the first one in the file. The settings form shows the subject,
  serial number and expiry date. (DGII also requires the certificate holder to be
  delegated for the company's RNC in DGII's Oficina Virtual; the module cannot check
  that locally, but R45 reports DGII's refusal clearly.)
- **R5.** When the selected certificate expires within 30 days, the settings form and
  every e-CF document in `to_send` state show a warning; when it is expired or not yet
  valid, signing is refused with an error naming the certificate and its validity dates
  (our design for the 30-day threshold; DGII asks issuers to watch certificate validity
  proactively).

### B. Choosing the e-CF type and the counterparty data

- **R6.** Every customer invoice, customer credit note, customer debit note, and each
  vendor bill that the company must document itself (types 41, 43, 47) carries an e-CF
  type before it can be posted. Moves of other kinds (journal entries, receipts, vendor
  bills from formal suppliers) carry none and are never sent. The e-CF types are records
  of Community's LATAM document-type model (`l10n_latam.document.type`, country
  Dominican Republic, `code` = the two-digit type, `doc_code_prefix` = `E31`…`E47`,
  `internal_type` invoice / debit_note / credit_note), and a move's e-CF type is its
  `l10n_latam_document_type_id`; journals that issue e-CF have Community's "use
  documents" option on. (Our design, chosen because Community `l10n_do` itself moves to
  this model in later series.)
- **R7.** Default type for a customer invoice (our design): if the move's fiscal
  position is `l10n_do`'s government position → 45; special-regime position → 44;
  otherwise from the customer's fiscal category (R78):

  | Customer fiscal category                      | Default type                                                                         |
  | --------------------------------------------- | ------------------------------------------------------------------------------------ |
  | Taxpayer with RNC/cédula (business)           | 31 Factura de Crédito Fiscal Electrónica                                             |
  | Final consumer (no tax ID or consumer chosen) | 32 Factura de Consumo Electrónica                                                    |
  | Government body                               | 45 Comprobante Electrónico Gubernamental                                             |
  | Special tax regime                            | 44 Comprobante Electrónico para Regímenes Especiales                                 |
  | Foreign customer                              | 46 Comprobante Electrónico para Exportaciones when the lines are goods; otherwise 32 |

  For a vendor bill: `l10n_do`'s informal-supplier position → 41; foreign-payments
  position → 47; otherwise no type (the bill is a received document). The user may
  change the type on a draft move to any type allowed for that move kind (R8).

- **R8.** Allowed types per move kind:

  | Move                                                                                                                                    | Allowed types                                                                                                                                                                  |
  | --------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | Customer invoice                                                                                                                        | 31, 32, 44, 45, 46                                                                                                                                                             |
  | Customer debit note (created with Community's debit-note action, i.e. with `debit_origin_id`, or entered by hand with a reference, R11) | 33                                                                                                                                                                             |
  | Customer credit note                                                                                                                    | 34                                                                                                                                                                             |
  | Vendor bill documented by the buyer                                                                                                     | 41 Comprobante Electrónico de Compras (supplier not registered as taxpayer), 43 Comprobante Electrónico para Gastos Menores, 47 Comprobante Electrónico para Pagos al Exterior |
  | Vendor credit note (`in_refund`) that modifies one of the company's own documents of type 41, 43 or 47 (R116)                           | 34                                                                                                                                                                             |
  | Vendor debit note (`in_invoice` with `debit_origin_id`, or entered by hand with a reference) that modifies such a document (R116)       | 33                                                                                                                                                                             |
  | Any other vendor credit or debit note (a note received from a supplier)                                                                 | none: a received document, never sent (R116)                                                                                                                                   |

  Posting a move with a type outside its row is refused. Section D2 says which documents
  a note may modify (R115).

- **R9.** Buyer identification, per type (DGII format, Appendix A.3.1): 31 and 45
  require a buyer RNC (9 digits) or cédula (11 digits), as validated by Community
  `base_vat` for country DO, and the buyer's name; 44 requires the buyer's name and
  either an RNC/cédula or, for a foreign buyer, its foreign identifier; 46 requires the
  buyer's name and either a foreign identifier or (resident buyer) an RNC; 32 needs no
  buyer below RD$250,000.00 and requires the buyer's name plus RNC/cédula or foreign
  identifier at 250,000.00 or more. A buyer whose country is not the Dominican Republic
  is written with `IdentificadorExtranjero` (its tax ID, max 20 characters) instead of
  `RNCComprador`. Types 33 and 34 follow the rule of the document they modify (its _base
  type_, R115), including R10 for notes on 41, 43 and 47 (R118). Posting a move that
  misses required buyer data is refused with the missing items listed.
- **R10.** For types 41 and 47, where the company is the buyer, the `Comprador` block
  carries the **counterparty** (the informal supplier for 41, with its cédula as
  `RNCComprador`, required; the foreign beneficiary for 47, with
  `IdentificadorExtranjero` and name, optional) (our design: DGII's format does not say
  whose data it is; see Q17). Type 43 has no `Comprador` block at all.
- **R11.** Types 33 and 34 require a reference to the document they modify: the original
  e-NCF (13 characters), or a pre-electronic NCF (11 characters, series B; or 19
  characters, series A/P), the original's issue date, and a modification code (R12).
  When the note is created from an invoice or bill in Odoo (`reversed_entry_id` or
  `debit_origin_id`), these are filled from the origin; otherwise the user enters them.
  Posting without them is refused. Which documents a note may reference is R115.
- **R12.** The modification codes are DGII's: 1 voids the referenced document; 2
  corrects text; 3 corrects amounts; 4 replaces an NCF issued during contingency (R99);
  5 references a consumer invoice from a tax-credit invoice (R126). Which code each type
  accepts, and what each code requires of the amounts, is R120. Defaults (our design): a
  credit note whose `MontoTotal` equals the referenced document's open balance (R125) →
  1; any other credit note → 3; a debit note → 3. A credit note with code 2 has every
  `MontoItem` equal to 0.00. The sum of `MontoTotal` of all credit notes referencing one
  document that are not rejected or annulled, including the new one, may not exceed that
  document's `MontoTotal`; posting a note that would exceed it is refused (R125 says how
  the sums are taken).

### C. e-NCF number ranges and expiry

- **R13.** The company records the e-NCF ranges DGII authorised to it: type,
  environment, first number, last number, expiry date, and the authorisation date (our
  design: entered by the user from DGII's Oficina Virtual; DGII publishes no web service
  for it).
- **R14.** A range is rejected on save if: first > last; either bound is outside
  1…9,999,999,999; it overlaps another range of the same company, type and environment;
  or it has no expiry date and its type is neither 32 nor 34. For types 32 and 34 the
  expiry date is optional; when set, R17 applies to it, but it is never written to the
  XML or the PDF (R20) (our design; see Q4).
- **R15.** At the moment an e-CF number is needed (R21), the module takes the lowest
  unused number of the oldest non-expired range of the move's type, for the company's
  current environment. Numbers are taken strictly in order without gaps, under a
  database lock, so that two users posting at once never receive the same number and no
  number is skipped.
- **R16.** The e-NCF is written as `E` + two-digit type + ten-digit zero-padded sequence
  (13 characters). It is stored in its own field on the move and the move's displayed
  number (`name`) is the e-NCF itself, without the space that Community's LATAM document
  numbering would otherwise insert (our design). Numbers come from the ranges (R15), not
  from Community's sequence mixin; the implementer adapts the LATAM naming hooks
  accordingly. The format check is the module's own regular expression
  `^E(31|32|33|34|41|43|44|45|46|47)\d{10}$`, and the two digits after `E` must equal
  the move's type.
- **R17.** A range is "expired" from the day after its expiry date. DGII's rule: a range
  is valid from its authorisation until 31 December of the following year, and may not
  be used after expiry. A number is never taken from an expired range, and the issue
  date of the move must be on or before the range's expiry date.
- **R18.** If no usable range exists for the type and environment, the posting is
  refused with a message naming the type and environment.
- **R19.** A warning is shown on the range list, and an activity is created on the range
  for the accounting manager once (our design), when a range has fewer than a
  configurable number of unused numbers left (default 100) or expires within 30 days.
- **R20.** The XML (`FechaVencimientoSecuencia`, `dd-MM-yyyy`) and the printed
  representation show the range's expiry date for every type except 32 and 34, where it
  is never written (absent from those XSDs).

### D. Building the e-CF XML

- **R21.** When a move with an e-CF type is posted, the module, in this order: checks
  the move against R8–R12, R25–R38 and R104–R114; takes the e-NCF (R15); builds the XML
  (R22–R38); validates it against the type's XSD; signs it (R39–R44); stores the signed
  XML as an attachment of the e-CF document named `<RNC issuer><e-NCF>.xml`, e.g.
  `199009002E310000000001.xml`; and sets the e-CF state to `to_send` (R54). If any step
  fails, the posting is rolled back, no number is consumed, and the user sees the reason
  (our design: signing is part of posting so that the security code exists before any
  PDF is printed; validating before signing matters because DGII still counts the number
  as used when it rejects a malformed document).
- **R22.** The XML follows DGII's format and XSD for the move's type, version 1.0, root
  element `ECF` without namespace, with the sections in XSD order: `Encabezado`
  (`Version`, `IdDoc`, `Emisor`, `Comprador`, `InformacionesAdicionales`, `Transporte`,
  `Totales`, `OtraMoneda`), `DetallesItems`, `Subtotales`, `DescuentosORecargos`,
  `Paginacion`, `InformacionReferencia`, `FechaHoraFirma`, then the signature (Appendix
  A.2). Validation uses copies of DGII's XSDs shipped with the module. Two published
  XSDs do not compile as served (Appendix A.3.9 D2, D3); the module ships them with the
  smallest patch that makes them compile, keeps the unpatched originals next to them,
  and documents each patch (see Q3). An XSD validation failure stops posting and lists
  the XSD errors.
- **R23.** For each type the module writes every element Appendix A.3 marks 1
  (mandatory), writes elements marked 2 (conditional) exactly when their condition
  holds, writes elements marked 3 (optional) only where R28–R38 give them a source, and
  never writes an element marked 0 for that type. Where the format PDF is stricter than
  the XSD, the PDF wins: `TipoIngresos` is always written on 31, 32, 33, 34, 44, 45 and
  46; `TipoPago` always on 41 (Appendix A.3.9 D4, D5). `IndicadorServicioTodoIncluido`
  is never written (undocumented, Q14).
- **R24.** An element that has no value is left out entirely; the XML never contains
  empty elements (DGII rejects them).
- **R25.** Text values are UTF-8 and escaped so that `"`, `'`, `<`, `>`, `&` appear only
  as predefined entities or character references. Text longer than the element's maximum
  length (Appendix A.6) is cut to that length at a character boundary, with trailing
  spaces removed (our design for the cutting). Values that must match a pattern (phones
  `999-999-9999`, e-mails, letters-only fields, `TerminoPago` `[\s\d\w]{1,15}`) are left
  out when the source value does not fit after removing characters the pattern forbids
  (our design).
- **R26.** Amounts are in Dominican pesos (DOP), with a dot as decimal separator, no
  thousands separator, and always exactly two decimals (`1280.00`). Exceptions:
  `PrecioUnitarioItem` and `PrecioOtraMoneda` up to four decimals; `TipoCambio` exactly
  four decimals; `CantidadItem` up to two decimals (an Odoo quantity with more decimals
  is rounded half-up to two; the per-line tolerance absorbs the difference). Rounding is
  half-up at the third decimal (750.5212 → 750.52; 750.5276 → 750.53).
- **R27.** Dates are written `dd-MM-yyyy` with leading zeros. `FechaHoraFirma` is
  written `dd-MM-yyyy HH:mm:ss` (24-hour clock, leading zeros) in Dominican local time
  (UTC−4, no daylight saving) and is the time of signing (R41).
- **R28.** Issuer data (`Emisor`): `RNCEmisor` = company tax ID with non-digits removed;
  `RazonSocialEmisor` = company name; `NombreComercial`, `Sucursal`,
  `ActividadEconomica` from R3 when set; `DireccionEmisor` = street and street2 joined;
  `Provincia` = the DGII code of the company's `state_id` (Community's Dominican states
  `base.state_DO_NN` map to DGII code `NN0000`; the module ships this mapping as data);
  `Municipio` from R3 when set; `TelefonoEmisor` from the company phone (R25);
  `CorreoEmisor`, `WebSite`; `CodigoVendedor` = the invoice salesperson's login (types
  where allowed); `FechaEmision` = the move's invoice date, which may not precede the
  issuer start date (R3).
- **R29.** Each product line becomes one `Item` with: `NumeroLinea` (1…n);
  `IndicadorFacturacion` (R30); `NombreItem` (product name, or the first line of the
  label when there is no product); `IndicadorBienoServicio` (2 for products of type
  `service`, 1 otherwise; always 2 on type 47; a down-payment line without a product
  follows R144); `DescripcionItem` (the line label when it differs from the name);
  `CantidadItem`; `UnidadMedida` when the line's unit has a DGII code (R79);
  `PrecioUnitarioItem` (R33); for a line discount, `DescuentoMonto` plus one
  `SubDescuento` with `TipoSubDescuento` `%`, the percentage and its amount (a negative
  line discount is a line surcharge, R114); `OtraMonedaDetalle` for foreign-currency
  moves (R34); and `MontoItem` = quantity × unit price − discount + surcharge. Section
  and note lines are not items, and neither are global adjustment lines (R104), which go
  to `DescuentosORecargos`. Items are numbered without gaps, skipping adjustment lines
  and down-payment deductions (R131). A move with more than 1,000 items, or with a
  product line whose amount is negative and that is neither a discount line under R104
  nor a down-payment deduction under R131, is refused (our design for both; DGII's XSDs
  cap lines at 1,000 and forbid negative amounts — see Q20, Q21). The refusal names the
  line and says that a discount must use a product marked as an e-CF discount (R104), a
  line discount, or a credit note.
- **R30.** Each line's billing indicator comes from its ITBIS tax through a field on
  `account.tax` (R77): 1 = ITBIS 18 %, 2 = ITBIS 16 %, 3 = ITBIS 0 %, 4 = exempt, 0 =
  not billable. The field is preset for the `l10n_do` taxes (`tax_18_sale` → 1,
  `tax_0_sale` "ITBIS Exempt" → 4) and editable, because a 0 % tax cannot be told apart
  from an exemption by its rate. A line with no ITBIS tax is exempt (4) (our design). A
  line with two ITBIS taxes is refused. DGII forces some types: every line of 43, 44 and
  47 must be 4 and every line of 46 must be 3; a line with another indicator on those
  types is refused.
- **R31.** Header totals (Appendix A.5): `MontoGravadoI1/I2/I3` = sum of `MontoItem` per
  indicator 1/2/3, minus the global discounts and plus the global surcharges of that
  indicator (R109); `MontoGravadoTotal` = their sum; `MontoExento` = the same for
  indicator 4; `ITBIS1` = 18, `ITBIS2` = 16, `ITBIS3` = 0 when the corresponding taxable
  amount is present; `TotalITBIS1/2/3` = the move's own ITBIS amounts in DOP for taxes
  with that indicator; `TotalITBIS` = their sum; `MontoImpuestoAdicional` = sum of
  additional taxes (R37); `MontoTotal` = `MontoGravadoTotal` + `MontoExento` +
  `TotalITBIS` + `MontoImpuestoAdicional`; `MontoNoFacturable` = sum for indicator 0.
  Withholdings (R38) are informative and are not subtracted. For a DOP move without
  withholdings, `MontoTotal` equals the move's `amount_total` (our design: the XML
  carries Odoo's rounded amounts so that it matches the accounting). A move whose
  down-payment deductions are written as an advance payment (R140) is the exception:
  there `ValorPagar` equals `amount_total`, and `MontoTotal` is the whole order's.
- **R32.** DGII accepts, per item, a difference of up to ±1.00 between `MontoItem` and
  quantity × unit price − discount, and on the header totals a difference of up to the
  number of items in pesos (3 items → ±3.00); beyond these it only conditionally accepts
  the document. Before signing, the module recomputes DGII's checks (line amounts;
  `TotalITBISn` = `MontoGravadoIn` × rate) and refuses to post if any difference exceeds
  DGII's tolerance (our design: never knowingly send a document that will be
  conditionally accepted).
- **R33.** Prices that include tax (`price_include`) are converted to tax-excluded unit
  prices and amounts for the XML; `IndicadorMontoGravado` is written as 0 on every type
  that allows it and has ITBIS-taxed lines (our design: always send ITBIS-excluded
  amounts; see Q6).
- **R34.** Moves in a currency other than DOP: all amount fields are in DOP, converted
  with the move's own rate (Community's `invoice_currency_rate`); the `OtraMoneda`
  section carries `TipoMoneda` (DGII's currency code: the ISO code of the currency,
  except CNY → `CHY` and VES → `VEF`; Appendix A.4), `TipoCambio` = DOP per one unit of
  the currency with four decimals, and the foreign-currency totals; each item carries
  `PrecioOtraMoneda` and `MontoItemOtraMoneda`. A move in a currency outside DGII's
  list, or with a rate of 1,000 DOP or more per unit (the XSD allows three integer
  digits), is refused.
- **R35.** Payment data: `TipoPago` is 1 (cash) when the due date equals the invoice
  date, 2 (credit) otherwise, and 3 (free) when the total is 0.00 (our design for the
  derivation); `FechaLimitePago` = the due date when `TipoPago` is 2; `TerminoPago` =
  the payment-term name (R25), on types that allow it. The payment-form table
  (`TablaFormasPago`) and bank-account fields are not written (optional everywhere; our
  design).
- **R36.** Types 33 and 34, any e-CF replacing a contingency NCF (R99), and a type-31
  invoice with code 5 (R126) carry `InformacionReferencia`: `NCFModificado`,
  `RNCOtroContribuyente` when set (R119), `FechaNCFModificado`, `CodigoModificacion`,
  and on 33/34 `RazonModificacion` when the user gave a reason (max 90 characters; from
  the reversal or debit-note wizard's reason). No other e-CF carries the block (R119).
  Type 34 always carries `IndicadorNotaCredito`: 1 when the note's date is more than 30
  calendar days after the credited document's date, else 0; after 30 days the note
  returns only the price, not the ITBIS (R123).
- **R37.** Additional taxes with DGII codes 001–005 (legal tip 10 %, telecommunications
  development contribution CDT 2 %, ISC on insurance 16 %, ISC on telecommunications 10
  %, first vehicle registration 17 %; Appendix A.4 Tabla I) are written per line in
  `TablaImpuestoAdicional` (at most two codes per line) and in the header
  `ImpuestosAdicionales` grouped by code, with `TipoImpuesto`, `TasaImpuestoAdicional`
  and `OtrosImpuestosAdicionales` = the move's own tax amount in DOP for that code. A
  tax gets its DGII code through a field on `account.tax` (R77), preset for `l10n_do`'s
  `tax_tip_sale` → 001. Additional taxes are refused on types 41, 43, 46 and 47 (not
  allowed by DGII), and type 44 accepts only 001–005. ISC on alcohol and tobacco (codes
  006–039) is out of scope: a move carrying a tax mapped to those codes is refused (Q7).
- **R38.** On types 41 and 47 every item carries a `Retencion` block with
  `IndicadorAgenteRetencionoPercepcion` = 1 and, from the line's withholding taxes
  (`l10n_do` withholding taxes, classified through a field on `account.tax` as ITBIS
  withholding or ISR withholding, R77), `MontoITBISRetenido` (41 only) and
  `MontoISRRetenido` (required on 47; on 41 for service lines with ISR withheld), as
  positive amounts. On 31, 33 and 34 the block is written only for lines that carry a
  withholding tax, and holds `MontoITBISRetenido` or `MontoISRRetenido` only for the
  kinds of withholding the line carries (issue #184), except on a 33 or 34 whose base
  type is 41 or 47, which follows the rule of its base type (R118). Header
  `TotalITBISRetenido` and `TotalISRRetencion` are the sums. Perception fields are never
  written (that regime is not in force).

### D1. Global discounts and surcharges (`DescuentosORecargos`)

A _global adjustment_ is a discount or surcharge on the document as a whole rather than
on one item. DGII carries it in the section `DescuentosORecargos` (Appendix A.3.4), one
entry per billing indicator it affects. Each entry lowers or raises that indicator's
taxable or exempt total (Appendix A.5). Community 19.0 has no separate global-adjustment
object on an invoice. A global discount is an ordinary product line with a negative
amount: the sales-order _Discount_ button (`sale` module, wizard `sale.order.discount`),
in its "global discount" and "fixed amount" modes, adds one such line per tax
combination. Each line is tagged in `extra_tax_data` with a `computation_key` starting
`global_discount`. The tag travels to the invoice line when the order is invoiced
(`sale.order.line._prepare_invoice_line`) and survives credit-note reversal. The
wizard's third mode, "on all order lines", only sets each line's `discount` and is
handled by R29. Users without `sale` type such lines by hand. Surcharges have no
Community marker.

- **R104. Which lines are global adjustments.** A product line (`display_type`
  `product`) of a move with an e-CF type is a global adjustment line when:
  - (a) its `extra_tax_data` has a `computation_key` that starts with `global_discount`
    (Community's marker). It is a **discount**. Or:
  - (b) its product has the e-CF adjustment kind "discount" or "surcharge" (a new field
    on the product, R77a). It is a discount or a surcharge accordingly.

  (Our design: (a) follows Community's own marker, so orders discounted with the wizard
  need no setup. (b) lets a user mark a "Descuento" or "Cargo por entrega" product once.
  A loyalty or coupon reward product can be marked the same way.) Any other product line
  is an item (R29). A line that matches (a) and whose product has the kind "surcharge"
  is refused as contradictory. Down-payment lines (`computation_key` starting
  `down_payment`, or `is_downpayment` set) are never adjustment lines under (a) or (b),
  whatever their product's kind. Section D3 decides what they are (R131).

- **R105. Sign and amount.** An adjustment line's DOP amount is the absolute value of
  its balance in company currency (for a DOP move, of its `price_subtotal`). It never
  includes ITBIS (R33, R109). A discount line must have a negative subtotal, and a
  surcharge line a positive one. Otherwise posting is refused, naming the line. It does
  not matter whether the sign comes from the price or from the quantity. A line whose
  subtotal is 0.00 is ignored and produces no entry (our design, as receiver R43.5). On
  a credit note with modification code 2 (R12) every adjustment line must be 0.00.

- **R106. Billing indicator of an adjustment.** Each adjustment line gets its billing
  indicator from its taxes exactly as an item does (R30: no ITBIS tax → 4; two ITBIS
  taxes → refused). Posting is refused, naming the line, when:
  1. the indicator is 0 (not billable): DGII's indicator for adjustments only takes 1–4
     (XSD `IndicadorFacturacionDRType`);
  2. the type forces an indicator and the line has another: 4 on 44, 3 on 46 (R30);
  3. the move has no item with the same indicator (our design: a global adjustment
     adjusts items; a charge that stands alone is an item);
  4. the line carries a withholding tax, that is a tax whose withholding kind (R77) is
     not "none" (our design, see Q29).

  Additional taxes (R37) on an adjustment line are allowed. They change the move's own
  amount for that code, which R37 writes in the header.

- **R107. Types.** Global adjustments are allowed on 31, 32, 33, 34, 41, 44, 45 and 46.
  They are refused on 43 and 47, whose XSDs have no `DescuentosORecargos` (Appendix
  A.2); the refusal names the type.

- **R108. Entries.** Adjustment lines are grouped into _adjustments_. All lines that
  share one `global_discount…` `computation_key` form one adjustment (one use of the
  wizard). Every other adjustment line is an adjustment of its own. Each adjustment
  gives one `DescuentoORecargo` per billing indicator among its lines. Lines of one
  adjustment with the same indicator are summed into one entry. Entries are ordered by
  the adjustment's first line (lowest `sequence`, then lowest id), then by indicator
  ascending. More than 20 entries are refused (XSD maximum, Appendix A.6). Each entry
  has, in XSD order:
  - `NumeroLinea`: 1…n in that order.
  - `TipoAjuste`: `D` for a discount, `R` for a surcharge.
  - `IndicadorNorma1007`: never written (Q26).
  - `DescripcionDescuentooRecargo`: the first line of the label of the entry's first
    Odoo line, cut to 45 characters under R25; left out when empty.
  - `TipoValor` and `ValorDescuentooRecargo`: when the items with the entry's indicator
    carry different sets of additional-tax codes (`TipoImpuesto` in
    `TablaImpuestoAdicional`, Tabla I's "Código de Impuesto"), `TipoValor` is `%` and
    `ValorDescuentooRecargo` = 100 × the entry's amount ÷ the sum of `MontoItem` of the
    items with the entry's indicator, rounded half-up to two decimals. Otherwise
    `TipoValor` is `$` and `ValorDescuentooRecargo` is left out. Mixed ITBIS rates and
    exempt items never need `%`: they are handled by one entry per indicator. (DGII,
    Formato e-CF v1.0 p.48 §D: "códigos de impuesto" there means the additional-tax
    code, and the Informe Técnico pp.24–25 spreads a global discount across items with
    and without code 002; its tolerance, pp.18–19, is ±1 per item line and the number of
    item lines overall, and exceeding it gives _aceptado condicional_, not a rejection.
    Q28, settled 2026-11-30.) A percentage that rounds to 0.00 or exceeds 999.99 (XSD
    `Decimal5D1or2ValidationTypeMayorCero`) is refused, naming the line.
  - `MontoDescuentooRecargo`: the entry's DOP amount (R105), two decimals. It is always
    written, also with `%` (Appendix A.3.4).
  - `MontoDescuentooRecargoOtraMoneda`: on a move in another currency (R34), the sum of
    the absolute `price_subtotal` of the entry's lines in the move's currency. Left out
    on DOP moves (our design: DGII marks it optional, and receiver R43 uses it).
  - `IndicadorFacturacionDescuentooRecargo`: the entry's indicator, always written.

- **R109. Totals and `IndicadorMontoGravado`.** For each billing indicator k, the header
  total (`MontoGravadoI1`, `MontoGravadoI2`, `MontoGravadoI3`, `MontoExento`) = Σ
  `MontoItem` of the items of indicator k − Σ `MontoDescuentooRecargo` of the `D`
  entries of k + Σ `MontoDescuentooRecargo` of the `R` entries of k. A result below 0.00
  is refused (the XSD forbids it). The `OtraMoneda` totals follow the same formula with
  the foreign-currency amounts. `TotalITBIS1/2/3`, the additional-tax totals and
  `MontoTotal` stay as R31 and R37 define them. They are the move's own amounts, which
  already include the taxes of the adjustment lines (negative or positive), so
  `MontoTotal` still equals the move's total in DOP. R33 always writes
  `IndicadorMontoGravado` 0, so every item amount and every `MontoDescuentooRecargo`
  excludes ITBIS. DGII's format also defines the other case (FMT p.20, Appendix A.5).
  With `IndicadorMontoGravado` 1, adjustment amounts include ITBIS like the items, and
  `MontoGravadoIk` = (Σ `MontoItem` − D + R) ÷ (1 + rate). The receiver reads both cases
  that way (receiver R39, maintainer decision). If Q6 is ever decided for 1, adjustment
  amounts must then be written tax-included too.

- **R110. Checks before signing.** R32's recomputation includes the adjustments. Each
  `TotalITBISk` is compared with the adjusted `MontoGravadoIk` × rate. Each
  additional-tax code's header amount is compared with its rate × (Σ `MontoItem` of the
  items carrying that code − their share of the `D` entries + their share of the `R`
  entries of the same indicator). An item's share is in proportion to its `MontoItem`
  among the items of that indicator (Appendix A.5). The header tolerance stays the
  number of items; adjustment entries do not add to it (our design). Additional taxes
  charged as a fixed amount per unit (rather than a rate) are not adjusted by global
  entries; such a tax would need its own rule before this module supports it
  (verification of PR #103).

- **R111. Without adjustments.** A move without adjustment lines, or whose adjustment
  lines are all 0.00, has no `DescuentosORecargos` element (R24).

- **R112. Consistency with the receiver.** Whatever this module sends, the receiver
  module (`specs/l10n_do_ecf_receiver.md`) must turn into a bill without
  `totals_mismatch` (receiver R43, R45). That holds by construction. Each entry carries
  exactly one indicator, which receiver R43 spreads over the items of that indicator.
  `MontoGravadoIk` and `MontoExento` equal Σ `MontoItem` − D + R exactly. Amounts are
  tax-excluded, so receiver R39 divides nothing. No entry points to an indicator without
  items, so receiver R43.4 never applies. Acceptance test 40 checks the round trip.

- **R113. Printed representation.** Between the item lines and the totals (R82), the PDF
  lists each entry with: its description, or "Descuento" / "Recargo" when it has none;
  the billing indicator in words ("ITBIS 18 %", "ITBIS 16 %", "ITBIS 0 %", "Exento");
  the percentage when `TipoValor` is `%`; and the amount, shown negative for discounts
  (our design and wording). The taxable and exempt subtotals of R82 are the adjusted
  totals of R109.

- **R114. Line surcharges.** Community accepts a negative line discount, which raises
  the line's price. Such a line is written with `RecargoMonto` and one `SubRecargo`:
  `TipoSubRecargo` `%`, `SubRecargoPorcentaje` = the absolute value of the discount, and
  `MontoSubRecargo` = price × quantity × that percentage ÷ 100. The line has no
  `DescuentoMonto`, and `MontoItem` = price × quantity + surcharge (Appendix A.5). Types
  43 and 47 do not allow line surcharges (Appendix A.3.2), so on them a negative line
  discount is refused (our design). The receiver already reads a line surcharge as a
  negative discount (receiver R38).

### D2. Notes, references and modification codes

DGII corrects an e-CF that has reached DGII only through a credit note (34) or a debit
note (33), and this holds for the e-CF the company issues as buyer too: purchases (41),
minor expenses (43) and payments abroad (47). A note may be issued only to the same
acquirer, to modify a document issued earlier (DGII help answers CA4275, CA5299 and the
answers of 2025 listed in the sources, §5c). The ANECF voiding service (R72) covers only
documents never sent. A _note_ below is a move of type 33 or 34; the _modified document_
is the one its `NCFModificado` names.

- **R115. Which documents a note may modify.** The _type of an NCF_ is: for an e-NCF,
  its characters 2–3; for a series-B NCF (11 characters), the e-CF type matching its
  characters 2–3 (01→31, 02→32, 03→33, 04→34, 11→41, 13→43, 14→44, 15→45, 16→46, 17→47);
  for a legacy 19-character NCF, the e-CF type matching its characters 10–11 in the same
  way. A note may modify exactly these types:

  | Note | Odoo move                                                 | Types it may modify                                                                   |
  | ---- | --------------------------------------------------------- | ------------------------------------------------------------------------------------- |
  | 34   | customer credit note (`out_refund`)                       | 31, 32, 44, 45, 46; 33 only when the debit note is in Odoo (its origin)               |
  | 33   | customer debit note (`out_invoice` + origin or reference) | 31, 32, 44, 45, 46                                                                    |
  | 34   | the company's own vendor credit note (`in_refund`, R116)  | 41, 43, 47; 33 only when that debit note is in Odoo and its base type is one of these |
  | 33   | the company's own vendor debit note (`in_invoice`, R116)  | 41, 43, 47                                                                            |

  The **base type** of a note is the type of the document it modifies, or, when it
  modifies a 33, that debit note's base type. A customer credit note that references a
  33 by hand (no origin in Odoo) has base type 31 (our design, as before this revision).
  Posting a note whose modified type is not in its row is refused (R130). In particular
  (our design, Q35): no note modifies a 34, so Community's debit note on a credit note
  is refused for e-CF credit notes; a customer note never modifies a 41, 43 or 47, and a
  vendor-side note never modifies a sales type.

- **R116. Own notes and received notes on the vendor side.** A vendor credit note
  (`in_refund`) or vendor debit note (`in_invoice` with `debit_origin_id`) is the
  company's **own** note when:
  1. its origin (`reversed_entry_id` or `debit_origin_id`) is a move of the company with
     e-CF type 41, 43 or 47 (or, for a credit note, a 33 whose base type is one of
     these). Its e-CF type is then 34 (credit) or 33 (debit) and cannot be removed; or
  2. it has no origin in Odoo and the user sets type 34 or 33 on it. R11 then requires
     the reference, and R115 limits it to types 41, 43 and 47.

  Every other vendor credit or debit note is a **received** document: it has no e-CF
  type (when its origin is a received bill, the type field offers none; without an
  origin the type stays empty unless the user sets it as in 2), nothing is signed or
  sent, and this module never refuses its posting (R6; its NCF is the supplier's,
  recorded under `l10n_do_dgii_formats` R14 and R18). A vendor debit note never gets
  type 41, 43 or 47, whatever its fiscal position (our design: it is not a new purchase
  document). A bill created by reversing an own 34 (Community reverses an `in_refund`
  into an `in_invoice` with `reversed_entry_id`) is an ordinary bill: R7 gives its type
  and it carries no reference (R119).

- **R117. Community's flows.** Community 19.0 offers these on posted invoices and bills
  (`account.move.reversal`, `account.debit.note`, with `l10n_latam_invoice_document`'s
  document-type field on both). The module maps them as follows; none needs a new button
  except R127:
  1. **Reverse** (`refund_moves`) creates a draft credit note with the origin's lines
     and taxes (withholdings included), the wizard date as invoice date and the wizard's
     reason. The note gets type 34 when the origin is an e-CF of a type R115 allows (own
     vendor documents included), its reference from the origin (R11), its code from R12,
     `RazonModificacion` from the reason, and R124 applies.
  2. **Reverse and Create Invoice** (`modify_moves`) posts the credit note at once and
     reconciles it with the origin, then opens a draft copy of the origin. The note is
     numbered, checked, signed and queued like any posting (R21). If any check fails,
     the whole action is rolled back. The copy is a new document of the origin's kind,
     typed by R7, with no reference (R119). This is the "void and issue again" flow DGII
     describes (help answer of 2025 on E41 and E43, §5c).
  3. **Debit note** (`account.debit.note`) creates an `out_invoice` or `in_invoice` with
     `debit_origin_id`, the wizard date and reason, and the origin's lines when "Copy
     Lines" is ticked (none otherwise). It gets type 33 when the origin is an e-CF of a
     type R115 allows for a 33, its reference from the origin and code 3.
  4. **Reversing a 34** (Community allows it) gives an ordinary invoice or bill without
     reference. A debit note on a 34 is refused (R115).
  5. On a received bill (no e-CF type), all of these give received notes (R116).

- **R118. Content of a note whose base type is 41, 43 or 47.** (Our design throughout:
  DGII's format describes 33 and 34 for sales; these rules carry each base type's own
  restrictions over to its notes, so that the note never states what the modified
  document could not.)
  1. _Counterparty:_ the `Comprador` block the base document carries (R10): on base 41,
     `RNCComprador` (the supplier's cédula or RNC, required) and `RazonSocialComprador`;
     on base 47, only `IdentificadorExtranjero` when the beneficiary has a tax ID and
     `RazonSocialComprador`; on base 43, no `Comprador`. The note's partner must be the
     modified document's (R121).
  2. _Lines:_ the base type's line rules apply: billing indicator 4 on every line for
     bases 43 and 47 (R30); `IndicadorBienoServicio` 2 on base 47; no additional taxes
     (R37); no global adjustments on bases 43 and 47 (R107); and no line discount or
     line surcharge on bases 43 and 47 (their XSDs have neither, Appendix A.3.2). A line
     that breaks one is refused, naming the line and the base type.
  3. _Withholdings:_ on bases 41 and 47 every item carries a `Retencion` block with
     `IndicadorAgenteRetencionoPercepcion` 1 and the amounts of R38. On base 47 every
     line needs an ISR withholding tax and `MontoISRRetenido` is always written, except
     under code 2, where it is 0.00. `MontoITBISRetenido` is never written on base 47.
  4. _Header:_ `TipoIngresos` is written (FMT stricter than XSD-33/34, R23) with the
     move's income type, default `01` (Q33); `TipoPago` follows R35;
     `FechaVencimientoSecuencia` on 33 only; `IndicadorNotaCredito` on 34 (R123);
     `CodigoVendedor` is not written (types 41, 43 and 47 have none);
     `IndicadorMontoGravado` follows R33.
  5. _Numbers:_ from the company's 33 and 34 ranges, the same ones as customer notes
     (R15).
  6. _Delivery and QR:_ never delivered (R67). The QR leaves out `RncComprador` when the
     XML has no `RNCComprador` (R84), so always for bases 43 and 47.

- **R119. `InformacionReferencia`, field by field.**
  - `NCFModificado`: the origin's e-NCF, or, for a document Odoo does not number, the
    NCF the user enters (R11), upper case without spaces.
  - `RNCOtroContribuyente`: a new optional field on notes, "RNC of the original issuer",
    for a modified document issued under another RNC (merger, split or dissolution,
    Appendix A.3.6). Written only when set. Posting is refused when it is not 9 or 11
    digits, when it equals the company's own RNC, or when the note has an origin in Odoo
    (that document is the company's own) (our design).
  - `FechaNCFModificado`: the origin's invoice date, or the date the user enters. A date
    after the note's own issue date is refused (our design).
  - `CodigoModificacion`: R120.
  - `RazonModificacion`: on 33 and 34 only, max 90 characters (R25). Never on other
    types (absent from their XSDs).

  Only 33, 34, replacements of contingency NCF (R99) and 31 with code 5 (R126) carry the
  block. A move that Community links to another (for example an invoice made by
  reversing a credit note) but that is none of these carries no `InformacionReferencia`
  and keeps its reference fields empty (our design; Appendix A.3.9 D22).

- **R120. Codes per type.** (DGII: CA4275 and Appendix A.3.6; the amount rules for codes
  1 and 2 are DGII's, as stated in CA4275.)

  | Code | Allowed on                                          | Amounts                                                                      |
  | ---- | --------------------------------------------------- | ---------------------------------------------------------------------------- |
  | 1    | 34                                                  | `MontoTotal` equals the modified document's open balance (R125), to the cent |
  | 2    | 34                                                  | every `MontoItem` and `MontoTotal` are 0.00                                  |
  | 3    | 33, 34                                              | `MontoTotal` greater than 0.00; on 34 at most the open balance (R125)        |
  | 4    | the e-CF that replaces a contingency NCF (R99) only | as R99                                                                       |
  | 5    | 31 only (R126)                                      | as R126                                                                      |

  A 33 accepts only code 3: DGII describes debit notes only as raising the amount
  (CA4275). Any other combination is refused (R130), naming the type and the code.

- **R121. Same acquirer.** When the modified document is in Odoo, the note's commercial
  partner must be the modified document's commercial partner; otherwise posting is
  refused, naming both (DGII: notes only to the same acquirer, CA4275). A reference
  entered by hand cannot be checked and is taken as given.

- **R122. State of the modified document.** When the modified document is in Odoo and
  its latest e-CF document is `rejected` or `annulled`, posting a note on it is refused:
  for DGII that number holds no valid document (our design, after Appendix A.3.6: the
  modified NCF must have been reported to DGII). Documents still `to_send`, `sent` or
  `send_failed` may be modified. R95 sends the oldest first, so the note follows its
  origin.

- **R123. The 30-day rule.** `IndicadorNotaCredito` is 1 when the note's issue date is
  more than 30 calendar days after `FechaNCFModificado`, and 0 otherwise: a credit note
  dated 01-07-2026 on a document of 01-06-2026 (30 days) has 0; dated 02-07-2026 it has
  1 (Appendix A.4; DGII's free invoicing tool shows the two values as "1" and "2",
  CA4275, but the XSD values are 0 and 1). With 1, DGII lets the note return only the
  price: the ITBIS is lost (Reglamento 293-11 Arts. 8 and 28, as cited by DGII in CA4275
  and the help answers of §5c). Therefore, on a 34 with indicator 1:
  1. no line may carry an ITBIS tax with a non-zero rate (billing indicator 1 or 2), nor
     an ITBIS withholding tax; posting such a note is refused, naming the lines and the
     two dates;
  2. the lines, now without ITBIS tax, are written as exempt (indicator 4, R30), so
     `MontoExento` carries the credited price and no ITBIS totals are written (our
     design, Q32);
  3. ISR withholdings, additional taxes and lines at ITBIS 0 % (indicator 3) are not
     affected.

  The rule applies to every 34, on either side. On bases 43 and 47 there is never any
  ITBIS, so only the indicator changes. A 33 has no indicator.

- **R124. Reversals after 30 days.** When Community's reversal (R117.1 or R117.2) makes
  a credit note whose invoice date is more than 30 days after its origin's, the module
  prepares the draft for R123 (our design): from each product line it removes the ITBIS
  taxes with a non-zero rate and the ITBIS withholding taxes. When a removed tax was
  included in the price, it sets the unit price to the tax-excluded price, so the line's
  subtotal stays as on the origin. It writes one chatter line listing the lines changed.
  The default code then follows R12 (3, since the note no longer equals the open
  balance). A later change of the draft's date is caught by R123 at posting.

- **R125. Open balance and the credited total.** The **open balance** of a modified
  document D in Odoo is the `MontoTotal` of D's latest e-CF document that is not
  rejected or annulled, minus the `MontoTotal` of every other type-34 note of the
  company that references D and is not rejected or annulled. These are the amounts
  written in the XML (R31: ITBIS and additional taxes included, withholdings not
  subtracted), never Odoo's `amount_total`, which subtracts withholdings on 41 and 47.
  Debit notes do not change it (our design). A credit note's `MontoTotal` may not exceed
  the open balance (R12), and under code 1 must equal it (R120). Otherwise posting is
  refused, giving both amounts. For a document not in Odoo the amounts cannot be checked
  and are taken as given (our design).

- **R126. Code 5: a tax-credit invoice for a consumer invoice.** DGII's code list gives
  code 5 as a reference to a consumer invoice, to be used only when issuing a tax-credit
  invoice (Appendix A.3.6, A.3.9 D22). It serves the customer who was invoiced as a
  final consumer (32) and later asks for an invoice with fiscal value (31) for the same
  sale. DGII's procedure for that case is to void the consumer invoice with a credit
  note and then issue the tax-credit invoice (DGII help answer of March 2023, §5c, for
  series B; CA4275 for e-CF corrections). So (our design, Q34):
  1. the 31 carries `InformacionReferencia` with `NCFModificado` = the consumer
     invoice's e-NCF (or its `B02` / legacy type-02 NCF), `FechaNCFModificado` = its
     date and `CodigoModificacion` 5, and no `RazonModificacion` (absent from XSD-31).
     Everything else is an ordinary 31: R9 requires the buyer's RNC or cédula, and it is
     delivered like any 31 (R63);
  2. posting is refused when code 5 is set on any type other than 31; when the
     referenced NCF's type is not 32; when its date is after the 31's issue date; and,
     if the consumer invoice is in Odoo, when it belongs to another company, when its
     latest e-CF document is `rejected` or `annulled`, when the 31's
     `FechaNCFModificado` differs from its invoice date, when no type-34 note of the
     company that is not rejected or annulled references it, or when another 31 with
     code 5 that is not rejected or annulled already references it;
  3. the 31's buyer need not be the consumer invoice's (the same-acquirer rule, R121, is
     for notes), and its amounts are not compared with the consumer invoice's.

- **R127. Code 5 in Odoo (our design).** On a posted type-32 invoice whose e-CF is
  `accepted` or `accepted_conditional`, the reversal wizard offers "Issue a tax-credit
  invoice for this sale" with a buyer field, only together with "Reverse and Create
  Invoice". On confirmation: the credit note is posted as in R117.2, with code 1 (or 3
  after 30 days, R124). Its reason defaults to "Sustituida por factura de crédito
  fiscal" (our wording). The draft copy gets the chosen buyer, type 31 and the reference
  of R126.1. The user may also set code 5 on a draft 31 by hand and type the reference.

- **R128. Printed representation of notes and references.** R80 applies to every note.
  On a note of base 43 the buyer block of R81 is left out. On base 47 it shows the
  beneficiary's name and foreign tax ID. A 31 with code 5 shows the consumer invoice's
  number and the code-5 text of R80.

- **R129. DGII's 606, 607 and 609.** This module issues e-NCF only, and DGII's 607 never
  holds e-NCF (`l10n_do_dgii_formats` R5), so no note or code-5 invoice of this module
  is a 607 row. The company's own notes on its 41, 43 and 47 reach DGII only through the
  e-CF service. They are never 606 rows: DGII's 606 refuses them, and the modified
  document's row is reported net of them instead (`l10n_do_dgii_formats` R102–R103, from
  DGII's CA5299). Received vendor notes stay ordinary 606 rows (formats R4, R18, R19).
  For that module this one provides, per note: e-CF type, e-NCF, modified NCF,
  modification code, base type and `MontoTotal` (R75).

- **R130. Refusals.** Every refusal of this section stops the posting before a number is
  taken (R21) and names: the move; its e-CF type and move kind; the modified NCF and its
  type, when relevant; the rule broken; and the way forward (our design). For example:
  "A customer credit note cannot modify E410000000001 (type 41, a purchase document the
  company issued). Create the credit note from that vendor bill instead." The exact
  texts are the implementer's. Acceptance tests check the facts each message names.

### D3. Down payments and the invoice of the balance

A _down payment_ (deposit) is part of an order's price that the customer pays before the
order is delivered or invoiced in full. Community 19.0 handles it in the `sale` module.
The invoicing wizard of a sales order (`sale.advance.payment.inv`) can bill a percentage
or a fixed amount as a down payment. It adds to the order one hidden line per tax
combination (`is_downpayment` set, quantity 0) and creates a _deposit invoice_ with one
positive line for each of them. Each such line carries in `extra_tax_data` a
`computation_key` of the form `down_payment,<n>`, where `<n>` is the same for all lines
of one down payment. When an online payment covers only part of an order, Community
creates the same deposit invoice by itself (`payment.transaction._invoice_sale_orders`).
The order's later invoice, with "deduct down payments" (the default), lists the order's
lines in full. It then lists each down-payment line of the order again, after a section
line, with quantity −1, the same taxes and the same `computation_key`. Each of those
_deduction lines_ has a negative subtotal, so the invoice's total is what the customer
still owes. Call it the _balance invoice_.

DGII's most recent answer (help answer of May 2026, citing Reglamento 293-11 Art. 7)
says that the ITBIS on a sale falls due at the first of invoicing, partial or full
collection, or delivery of the service, so a partial collection must be backed by a
fiscal document. Earlier answers differ on whether a deposit must be invoiced (§5d of
the sources). That choice is the company's, and Community's flow invoices it. The
deposit invoice is then an ordinary e-CF that declares the ITBIS of the deposit. The
balance invoice must declare only the rest, or the ITBIS of the deposit is declared
twice. DGII's format has no negative amounts (Appendix A.5, help answer CA4267). CA4267
also says that an amount affecting the whole document goes in `DescuentosORecargos`, not
in the items.

**Default (our design, Q38).** Each deduction is written as a global discount entry
(`TipoAjuste` D) of the balance invoice, one per billing indicator, as in section D1.
Since issue #177 this is the default of a company setting (R139). The maintainer left
the choice to each company: the setting's other value writes deductions as an advance
payment (R140–R142), and the credit-note route needs no setting (R139.2). The reasons
that made the discount entry the default are these:

- A negative item: DGII's XSDs refuse negative quantities and amounts (Appendix A.5).
- A credit note (34) on the deposit's e-CF, plus a balance invoice at the full price:
  this needs two DGII documents for one Odoo move, and Odoo's accounting would no longer
  match either of them. After 30 days a credit note returns the price but not the ITBIS
  (R123), so the ITBIS of any deposit older than 30 days would be paid twice. Deposits
  on imported goods and long works often are older than that.
- `MontoAvancePago` with `ValorPagar` (Appendix A.5): these fields lower only the amount
  to pay. They leave the taxable totals and `MontoTotal` unchanged, so the balance e-CF
  would declare the ITBIS of the whole order, and the ITBIS of the deposit would be
  declared twice. A company may still choose this (R140), and the settings form warns it
  of exactly this (R139).

With discount entries, the deposit's e-CF and the balance's e-CF together declare the
order's ITBIS exactly once. The balance's `MontoTotal` equals Odoo's total (R31), and
the receiver rebuilds the buyer's bill without a difference (R112).

- **R131. Down-payment lines.** A product line (`display_type` `product`) of a move with
  an e-CF type is a _down-payment line_ when its `extra_tax_data` has a
  `computation_key` that starts with `down_payment`, or its `is_downpayment` is set.
  That field belongs to `sale`, so it is read only when it exists. The sign of the
  line's `price_subtotal`, in the move's own terms, decides what the line is:
  1. positive: an ordinary item (R29–R38). This is a deposit being invoiced, or a
     deposit being credited by a credit note. No other rule of this section applies to
     it;
  2. negative: a _down-payment deduction_ (R132–R137);
  3. zero: ignored. It is neither an item nor an entry (our design, as R105).

  The product's e-CF adjustment kind (R77a) is ignored on down-payment lines. A product
  line that is not a down-payment line follows R29 and R104 as before.

- **R132. How a deduction is written.** Under the default deduction setting, _discount
  entry_ (R139), deductions are written in `DescuentosORecargos` as discounts. Under
  _advance payment_ R140–R142 apply instead of this requirement. R105 (amount: absolute
  balance in DOP, without ITBIS), R106 (billing indicator and its refusals), R107
  (types), R108 (entries, order, numbering, `TipoValor`,
  `MontoDescuentooRecargoOtraMoneda`, at most 20 entries in all), R109 (totals), R110
  (checks before signing), R111 and R112 apply to deductions as they do to discount
  lines, with these differences:
  1. **Grouping.** All deductions that share one `computation_key` form one adjustment
     (one down payment). A deduction without a `computation_key` is an adjustment of its
     own. A down payment is never grouped with a global discount, even on the same
     indicator.
  2. **`TipoAjuste`** is always `D`.
  3. **`DescripcionDescuentooRecargo`** is `Anticipo` followed by a space and the NCF of
     the deposit invoice, when R134 finds exactly one deposit invoice for the entry's
     lines and that invoice has an NCF. Otherwise it is the first line of the label of
     the entry's first line, as in R108, or `Anticipo` when that label is empty. The
     text is cut to 45 characters under R25 (our design and wording, after DGII's own
     word for an advance in the help answers of §5d of the sources).
  4. `MontoAvancePago` and `ValorPagar` are not written under this setting. Only R140
     writes them (Q39).

- **R133. Refusals.** Posting a move with deductions is refused, naming the line, in the
  cases of R106 and R107: indicator 0; an indicator the type does not allow (44 requires
  4, 46 requires 3); no item with the deduction's indicator; a withholding tax on the
  deduction, unless the company setting spreads it (R145; Q41); type 43 or 47. Under the
  discount-entry setting it is also refused when a header total of R109 would fall below
  0.00. The message then says that the down payment is larger than the remaining items
  with that indicator, and that the way forward is a credit note on the deposit invoice
  (our design). R141.3 says which refusals apply under the advance-payment setting.

- **R134. Deposit invoices (needs `sale`).** When the move's lines have the field
  `sale_line_ids`, the _deposit invoices_ of a deduction are the customer invoices
  (`out_invoice`) other than the move itself that have a down-payment line with a
  positive quantity linked to one of the deduction's sales-order lines. A deposit
  invoice whose `payment_state` is `reversed` is left out. Before a customer invoice
  with deductions is signed, posting is refused, naming the deduction and the deposit
  invoice, when a deposit invoice:
  1. is not posted (draft or cancelled);
  2. has a commercial partner other than the move's (our design, after R121: one sale,
     one acquirer);
  3. has a latest e-CF document that is `rejected` or `annulled`. For DGII that number
     holds no valid document, so the deposit's ITBIS was never declared (our design, as
     R122).

  A deposit invoice without an e-CF passes check 3. This covers a deposit posted before
  the company issued e-CF, or one with a series-B NCF. A deposit whose e-CF is still
  `to_send`, `sent` or `send_failed` passes too, because R95 sends the oldest document
  first. When no deposit invoice can be found (`sale` not installed, or deduction lines
  typed by hand), nothing is checked and the description falls back to the label (as
  R121 does for references typed by hand). Credit and debit notes are not checked under
  this requirement, but R132.3 still uses the deposit invoice's NCF when R134 finds one.
  R143 adds a check on the deposit invoice's e-CF type when the company asks for it.

- **R135. Notes on a balance invoice.** Community's reversal (R117) and its debit-note
  wizard with copied lines keep the deduction lines, their `extra_tax_data` and their
  `is_downpayment`. A deduction stays negative in the note's own terms, so the note
  writes it as in R132. R105's rule for code 2 (every adjustment line 0.00) covers
  deductions. So do R123 and R124: after 30 days, deductions lose their ITBIS taxes as
  items do, and become exempt (indicator 4). R125's open balance is counted with
  `MontoTotal`, which is already net of the down payments. A note writes its deductions
  the way the modified document's e-CF did, whatever the setting is when the note is
  posted (R142).

- **R136. Down payments larger than the rest.** When a final invoice's total would be
  negative, Community turns it into a credit note (`sale.order._create_invoices`,
  `action_switch_move_type`). This happens when the down payments exceed what is left to
  invoice. In that credit note the order's lines have negative subtotals and the
  down-payment lines positive ones. The negative product lines are refused under R29,
  and the refusal says that the deposit invoice should be credited instead (R117) (our
  design; see Out of scope).

- **R137. Printed representation.** R113 applies: each deduction entry is listed between
  the items and the totals with its description, the billing indicator in words and its
  amount, shown negative. The taxable and exempt subtotals are those of R109. Nothing
  else is added (our design). R141.6 covers the advance-payment setting.

- **R138. Receiver and storefront.** Nothing changes in the receiver
  (`specs/l10n_do_ecf_receiver.md` R43). It spreads each deduction entry over the items
  of its indicator, like any discount. The buyer's bill for the balance invoice is thus
  net of the deposit, and its bill for the deposit invoice carries the deposit's ITBIS.
  `website_storefront` R23 gives the deposit invoice and the balance invoice of one
  order the same type (31 or 32). This module compares the two types only when the
  company setting of R143 asks for it (Q40). Under the advance-payment setting the buyer
  gets a different result (R141.7).

### D4. Company settings for down payments

The maintainer left four choices of section D3 to each company (issue #177, Q38–Q41).
Each one is a company setting. Its default is the behaviour section D3 describes, so a
company that changes nothing gets exactly section D3. The terms _deduction_, _deposit
invoice_ and _balance invoice_ are those of section D3.

- **R139. The settings.** The company's e-CF settings (R3) have a group "Down payments"
  (our wording) with four settings. Each one is kept per company, and a move uses the
  settings of its own company. Only users of Community's accounting-manager group can
  change them (R100). Community's settings form is open to administrators only, so a
  user changes them there when they are both, as for the other e-CF settings (issue
  #184). Invoicing users can read them.

  | Setting                      | Values (key: meaning)                                  | Default    | Applied by |
  | ---------------------------- | ------------------------------------------------------ | ---------- | ---------- |
  | Deduction mode               | `discount`: discount entry; `advance`: advance payment | `discount` | R132, R140 |
  | Deposit and balance types    | `none`: no check; `warn`: warn; `refuse`: refuse       | `none`     | R143       |
  | Deposit line without product | `goods`: goods; `order`: follow the order              | `goods`    | R144       |
  | Withholding on a deduction   | `refuse`: refuse; `spread`: spread over the items      | `refuse`   | R133, R145 |
  1. A setting is applied when the move is checked and signed (R21). The form alert of
     R143 also reads it while the move is a draft. Changing a setting never changes an
     e-CF that is already signed. Notes on a balance invoice follow R142, not the
     setting.
  2. Next to the deduction mode, the settings form shows a help text that is always
     visible, not only in a tooltip. In our own words (translated like the module's
     other texts), it says:
     - with _advance payment_, the balance invoice's e-CF declares the ITBIS of the
       whole order. The deposit's ITBIS is then declared twice: on the deposit invoice's
       e-CF and again on the balance invoice's e-CF;
     - a company that wants neither a discount entry nor that double declaration can
       credit the deposit invoice (a credit note, type 34) and then invoice the whole
       order without deducting the down payments. This needs no setting. After 30 days
       such a credit note returns the price but not the ITBIS (R123).

     Suggested English text (our wording): "Advance payment: the e-CF of the balance
     invoice declares the ITBIS of the whole order, so the ITBIS of the down payment is
     declared twice, once on the down-payment invoice and once on the balance invoice.
     To avoid both a discount entry and a double declaration, issue a credit note for
     the down-payment invoice and invoice the full order without deducting down
     payments. No setting is needed for that. A credit note issued more than 30 days
     after the invoice gives back the price but not the ITBIS."

- **R140. Advance payment: how deductions are written.** Under the deduction mode
  `advance`, the deductions of a move (R131.2) are not discount entries. The e-CF is
  built as follows (our design for the amounts: `ValorPagar` must equal what the
  customer still owes in Odoo, and `MontoTotal` must keep DGII's formula, Appendix A.5):
  1. **Items.** The items are the move's items under R29, that is, the order's lines.
     Deductions are neither items nor numbered (R29).
  2. **`DescuentosORecargos`** holds only the global adjustments of R104–R108. A move
     whose only adjustments are deductions has no such element (R111).
  3. **Totals.** `MontoGravadoI1/I2/I3`, `MontoGravadoTotal` and `MontoExento` follow
     R109 over the items and the global adjustments only. `TotalITBIS1/2/3`,
     `TotalITBIS` and the additional-tax totals of R37 are the sums, over the move's
     lines other than its deductions, of each line's tax amounts. A line's tax amounts
     are those of Community's rounded per-line tax details
     (`account.move._get_rounded_base_and_tax_lines`), in DOP. They equal the move's own
     amounts plus the deductions' tax amounts taken as positive. `MontoTotal` follows
     R31's formula. The result is the whole order's: for a DOP move without
     withholdings, `MontoTotal` = `amount_total` + `MontoAvancePago`.
  4. **`MontoAvancePago`** = the sum, over the deductions, of the absolute DOP amount of
     the line's untaxed balance plus its ITBIS and additional taxes, taken from the same
     per-line tax details. Withholding taxes (R77) are not included. It has two
     decimals. It is written when it is above 0.00, and left out when the move has no
     deduction or all its deductions are 0.00 (R131.3).
  5. **`ValorPagar`** = `MontoTotal` − `MontoAvancePago`, written exactly when
     `MontoAvancePago` is. For a DOP move without withholdings it equals the move's
     `amount_total`. `SaldoAnterior` and `MontoPeriodo` are not written.
  6. **Other currencies.** `MontoAvancePago` and `ValorPagar` are in DOP like every
     amount (R34). The `OtraMoneda` section mirrors the totals of point 3. It has no
     element for the advance or the amount to pay (Appendix A.3.1).
  7. **RFCE.** The RFCE carries the totals of point 3. It has no element for the advance
     (Appendix A.7). R58 compares `MontoTotal` as written with the threshold, so a
     consumer balance invoice can reach 250,000.00 under `advance` and stay under it
     under `discount`. When it reaches the threshold it is sent in full and needs the
     buyer data of R9.
  8. **The deposit invoice** is an ordinary e-CF under both values (R131.1).

- **R141. The other rules under advance payment.** Under the deduction mode `advance`:
  1. **R109.** Deductions add no entry and change no taxable or exempt total. Global
     adjustments keep R109, including its refusal of a total below 0.00.
  2. **R110.** The check compares each `TotalITBISk` of R140.3 with `MontoGravadoIk`
     adjusted by the global adjustments only, with R32's tolerance. Deductions take part
     in neither side.
  3. **R133.** These refusals stay: indicator 0; an indicator the type does not allow;
     no item with the deduction's indicator; a withholding tax on the deduction unless
     R145 spreads it; type 43 or 47 (our design: one rule under both values; a deduction
     whose indicator has no item would also put ITBIS in `TotalITBISk` with no taxable
     amount under it, which R110 refuses). The refusal of a header total below 0.00 does
     not apply to deductions, because they lower no total. Posting is refused instead
     when `ValorPagar` would be below 0.00, with R133's message (the down payments are
     larger than what is left to invoice; credit the deposit invoice). Community already
     refuses to post an invoice with a negative total, so this refusal is a safeguard.
  4. **R112.** The receiver builds the bill from the items, the global adjustments and
     the totals as written. Its checks (receiver R45) compare the taxable totals, the
     ITBIS and `MontoTotal`, which all describe the whole order, so the round trip gives
     no `totals_mismatch`. The buyer's bill then totals `MontoTotal`, not the issuer's
     `amount_total` (point 7).
  5. **R135.** Notes on a balance invoice follow R142.
  6. **R137.** No deduction is listed between the items and the totals. After the total
     (`MontoTotal`, R82), the PDF shows two more rows: "Anticipo" with `MontoAvancePago`
     shown negative, and "Valor a pagar" with `ValorPagar` (our design and wording; DGII
     allows a minus sign in the printed representation, CA4267). The QR code (R84)
     carries `MontoTotal` as written.
  7. **R138 and the receiver.** Nothing changes in `l10n_do_ecf_receiver`. Its R43
     spreads only `DescuentosORecargos` entries, and it reads neither `MontoAvancePago`
     nor `ValorPagar`. With no deduction entry, the buyer's bill for the balance invoice
     carries the whole order and its full ITBIS, while the buyer also holds a bill for
     the deposit invoice. The buyer's accounting therefore carries the deposit twice,
     and so does its ITBIS credit, until someone corrects it by hand. This is the double
     declaration that the settings form warns of (R139.2). Whether the receiver should
     read `MontoAvancePago` belongs to the receiver's spec (Q38).

- **R142. Notes on a balance invoice, and the recorded mode.** Each e-CF document of a
  move that has at least one deduction other than 0.00 records how its deductions were
  written: `discount` or `advance` (R75). A credit or debit note whose modified document
  (R115) is a move in Odoo writes its own deductions the way the modified document's
  latest e-CF document that is neither rejected nor annulled recorded, whatever the
  company setting is when the note is posted. When the modified document has no such
  document, or recorded nothing because it had no deduction, the company setting
  applies. (Our design: R120 and R125 compare the note's `MontoTotal` with the modified
  document's, and the two match only when both are written the same way.) Under
  `advance` a note follows R140 with its own lines:
  1. a full reversal within 30 days repeats the modified document's items, totals,
     `MontoAvancePago` and `ValorPagar`;
  2. after 30 days, R123 and R124 remove the ITBIS from the items and the deductions
     alike. `MontoAvancePago` is then the deductions' untaxed amount;
  3. under code 2 every amount is 0.00 (R105), and `MontoAvancePago` is not written.

- **R143. Deposit and balance of different types.** The setting "Deposit and balance
  types" applies when R134 runs (a customer invoice with deductions whose lines have
  `sale_line_ids`), the move's type is 31 or 32, and a deposit invoice that R134 finds
  has an e-CF type of 31 or 32 that differs from the move's. Deposit invoices that R134
  leaves out (reversed ones) are not compared. Neither are deposit invoices without an
  e-CF type, for example one with a series-B NCF, nor other types (our design).
  1. `none`: nothing happens (R138 as before).
  2. `warn`: posting goes on, and the difference is shown in two places (our design):
     - on the draft move's form, as one of Community's form alerts
       (`account.move._get_alerts`, level warning), computed each time the form is read.
       Posting does not wait for it: a user who never opens the form, or posts from the
       list, does not see it;
     - when the move is posted, as a message in the move's chatter, written as the
       posting user. It stays on the posted move whatever way it was posted.

     Both texts name each deposit invoice that differs (its e-NCF, or its name when it
     has none), the deposit's type and the move's type. They say that the buyer gets an
     ITBIS credit only for the part invoiced as 31 (our wording).

  3. `refuse`: posting is refused before a number is taken (R21). The message names the
     deposit invoice, its type and the move's type. It says that the balance invoice
     should use the deposit's type, or that the deposit invoice should be credited and
     invoiced again with the right type (our wording).

- **R144. Kind of a deposit line without a product.** The setting "Deposit line without
  product" decides the `IndicadorBienoServicio` of a down-payment line that is an item
  (R131.1: a deposit invoice's line, or a line of a note that credits one) and has no
  product. A line with a product follows R29, and on type 47 every item is 2 (R29).
  1. `goods`: 1, as R29 says.
  2. `order`: the line's _order lines_ are the lines of every sales order that one of
     the line's `sale_line_ids` belongs to, except section and note lines
     (`display_type` set), down-payment lines (`is_downpayment`), global-discount lines
     (`computation_key` starting `global_discount`), lines whose product has an e-CF
     adjustment kind (R77a) and combo lines (product type `combo`, whose price Community
     carries on the combo's item lines). Each order line has R29's kind: 2 when its
     product is of type `service`, 1 otherwise. When there is at least one order line
     and all of them are 2, the deposit line is 2. Otherwise it is 1: the lines are
     mixed, there are none, `sale` is not installed, or the line has no `sale_line_ids`
     (our design for the list of lines left out). The buyer's receiver classifies the
     deposit by this value (receiver R66).

- **R145. Withholding taxes on a deduction.** The setting "Withholding on a deduction"
  applies to a deduction that carries a tax whose withholding kind (R77) is "ITBIS
  withheld" or "ISR withheld". It applies under both deduction modes. Global adjustment
  lines with a withholding tax stay refused (R106.4, Q29): the setting covers deductions
  only.
  1. `refuse`: posting is refused (R133).
  2. `spread`: for each deduction and each withholding kind it carries, W is the
     absolute DOP amount of the deduction's withholding taxes of that kind, from the
     per-line tax details of R140.3. The _receiving items_ are the items with the
     deduction's billing indicator that carry a withholding tax of the same kind (our
     design: an item without one has no withheld amount to lower). W is shared among
     them in proportion to `MontoItem`. Each item's share is W × its `MontoItem` ÷ the
     sum of the receiving items' `MontoItem`, rounded half-up to two decimals. The
     receiving item with the largest `MontoItem` (on a tie, the lowest `NumeroLinea`)
     gets instead W minus the other items' shares, so that the shares add up to W
     exactly (our design, as receiver R43.2). Each receiving item's `MontoITBISRetenido`
     (ITBIS kind) or `MontoISRRetenido` (ISR kind) is its own withheld amount under R38
     minus the sum of its shares from every deduction. `TotalITBISRetenido` and
     `TotalISRRetencion` remain the sums of the item amounts (R38), so they equal the
     move's net withholdings. An item lowered to exactly 0.00 keeps its `Retencion`
     block with 0.00 (the XSD allows zero). Posting is refused, naming the deduction,
     when it has no receiving item. The message says that no item with that billing
     indicator carries an ITBIS (or ISR) withholding. Posting is also refused when an
     item's amount would fall below 0.00. The message names each such item.

  Under the discount-entry mode the deduction's entry is written as R132 says. Its
  amount never includes taxes (R105). Under the advance-payment mode `MontoAvancePago`
  leaves the withholding taxes out (R140.4).

### E. Signing

- **R39.** Signing uses W3C XML Signature with: canonicalisation
  `http://www.w3.org/TR/2001/REC-xml-c14n-20010315` (inclusive C14N 1.0, no comments);
  signature method `http://www.w3.org/2001/04/xmldsig-more#rsa-sha256`; one `Reference`
  with `URI=""`, one transform `http://www.w3.org/2000/09/xmldsig#enveloped-signature`,
  digest `http://www.w3.org/2001/04/xmlenc#sha256`; `KeyInfo/X509Data/X509Certificate`
  holding the signing certificate in base64 DER (no `KeyValue`, no chain).
  `DigestValue`, `SignatureValue` and `X509Certificate` are single-line base64 without
  line breaks (our design). The `Signature` element is in the namespace
  `http://www.w3.org/2000/09/xmldsig#` without prefix and is appended as the last child
  of the root element.
- **R40.** Before the digest is computed, every whitespace-only text node and every
  comment is removed from the document, which is then serialised compactly with the
  declaration `<?xml version="1.0" encoding="utf-8"?>`; the e-CF root carries no
  namespace declarations. The signed bytes are stored and sent exactly as signed; no
  step after signing may re-serialise, re-indent or reformat the XML (DGII: sign without
  whitespace preservation; a signed XML may not be altered).
- **R41.** `FechaHoraFirma` is set to the signing time immediately before the digest is
  computed, and the same value is stored on the e-CF document for the printed
  representation (R83).
- **R42.** The security code is the first 6 characters of the base64 text of
  `SignatureValue`, kept exactly (case-sensitive) and stored on the e-CF document.
- **R43.** A signature produced by the module verifies with an independent XML-DSig
  verifier (in tests: `xmlsec1 --verify` when available, otherwise a verifier written in
  the test from `lxml` C14N and `cryptography`) against the certificate in `KeyInfo`.
- **R44.** The same signing routine signs the seed (R45), the RFCE (R59), the ANECF
  (R72) and, in tests, the ACECF and ARECF fixtures; only the root element differs.

### F. Authentication with DGII

- **R45.** To obtain a token, the module: GETs
  `https://ecf.dgii.gov.do/{env}/autenticacion/api/autenticacion/semilla` (returns
  `SemillaModel` with `valor` and `fecha`); signs that XML (R39, R40 — the seed keeps
  its own `xmlns:xsi`/`xmlns:xsd` declarations); POSTs it as multipart form field `xml`
  (file name ending `.xml`, content type `text/xml`) to
  `https://ecf.dgii.gov.do/{env}/autenticacion/api/autenticacion/validarsemilla`; and
  reads `token`, `expira`, `expedido` (UTC, `yyyy-MM-ddTHH:mm:ssZ`) from the JSON
  response. `{env}` is `testecf`, `certecf` or `ecf` (R89). An HTTP 400 answer (DGII
  uses it, with a plain-text body, when the certificate holder is not delegated for the
  RNC) stops the operation and shows DGII's text with a hint to check the delegation in
  the Oficina Virtual.
- **R46.** The token is cached per company and environment and reused for every call
  until 5 minutes before `expira` (our design for the margin; DGII: tokens last one
  hour, reuse them, renew before expiry, never one token per operation).
- **R47.** All DGII calls send `Authorization: Bearer <token>` and use HTTPS only. A
  response 401 causes one token renewal and one retry of that call; a second 401 stops
  the operation with an authentication error (no loops).
- **R48.** The token and the certificate password are never written to logs, chatter
  messages or error texts.

### G. Submitting a full e-CF and following its status

- **R49.** Full e-CF (every type except 32 under the RFCE threshold, R58) are sent by
  POST `https://ecf.dgii.gov.do/{env}/recepcion/api/facturaselectronicas`, multipart
  field `xml`, file name `<RNC issuer><e-NCF>.xml`, content type `text/xml`, with an
  explicit `Content-Length` (DGII refuses chunked multipart bodies). The response's
  `trackId` is stored on the e-CF document with the send time. A response with
  `error`/`mensaje(s)` and no `trackId` is stored and the document goes to `send_failed`
  (R54). DGII error bodies come in several shapes (plain text, JSON with
  `mensaje`/`mensajes`/`error`, HTML); the raw body is always stored and the most
  readable message extracted for the user.
- **R50.** Status is asked with GET
  `https://ecf.dgii.gov.do/{env}/consultaresultado/api/consultas/estado?trackid=<trackId>`.
  Its `codigo` (number or numeric string) maps to: 0 not found, 1 accepted, 2 rejected,
  3 in process, 4 conditionally accepted. The response's `mensajes` (code + text pairs),
  `fechaRecepcion` and `secuenciaUtilizada` are stored. An unknown `codigo` or an empty
  body is an error, never "not found".
- **R51.** Right after an interactive send, the module waits 2 seconds and asks for the
  status once (DGII: validation takes about 200 ms on average). Documents still `sent`
  are then checked by a scheduled action with a progressive back-off per document: after
  1, 2, 4, 8, 16 and 32 minutes, then every 60 minutes, stopping after 72 hours without
  a final state; such a document gets the flag "needs review" and an activity for the
  accounting manager (our design for the intervals; DGII requires back-off and an
  explicit stop condition). A code-0 ("not found") answer within the first hour is
  treated like "in process".
- **R52.** If a send times out or the connection drops before a response, the document
  is not re-sent blindly (DGII records a second submission of the same e-NCF as a new,
  rejected TrackId): the module first asks GET
  `https://ecf.dgii.gov.do/{env}/consultatrackids/api/trackids/consulta?rncemisor=<RNC>&encf=<e-NCF>`.
  If DGII lists one or more TrackIds, the module adopts the most favourable one
  (accepted > conditionally accepted > in process > rejected) and continues with R50.
  Only an explicit "not found" answer (DGII returns it as HTTP 400 with `codigo` 0 /
  "TrackId no encontrado") allows a re-send, with back-off; any other error leaves the
  document in `send_failed` with "needs review". In the certification environment, where
  DGII does not publish this query, the document goes to `send_failed` with "needs
  review" instead of being re-sent (our design).
- **R53.** When DGII rejects (code 2), the move shows DGII's messages. If
  `secuenciaUtilizada` is false, the user may reset the move to draft, correct it, and
  post it again with the **same** e-NCF. If it is true, posting again assigns the next
  free e-NCF; the rejected number stays recorded on the old e-CF document, with its XML
  (DGII: a consumed number must not be reused).
- **R54.** The e-CF state of a move is one of (our names):

  | State                  | Meaning                                                                       | Final? |
  | ---------------------- | ----------------------------------------------------------------------------- | ------ |
  | `to_send`              | Signed, waiting to be sent                                                    | no     |
  | `sent`                 | DGII returned a TrackId and has no verdict yet                                | no     |
  | `accepted`             | DGII code 1                                                                   | yes    |
  | `accepted_conditional` | DGII code 4: valid, with observations                                         | yes    |
  | `rejected`             | DGII code 2                                                                   | yes    |
  | `send_failed`          | A transport, configuration or unclear answer stopped the send; needs a person | no     |
  | `annulled`             | The e-NCF was voided through ANECF (R72)                                      | yes    |

  A move without e-CF type has no e-CF state. "Retry" on a `send_failed` document
  applies R52 first when the failure was a timeout.

- **R55.** A move in `to_send`, `sent`, `send_failed`, `accepted` or
  `accepted_conditional` cannot be reset to draft or deleted. To undo an accepted or
  conditionally accepted document the user issues a credit note (type 34) with
  modification code 1 (DGII: corrections only through credit or debit notes). A move in
  `to_send` that was never transmitted may be voided only through ANECF (R72).
- **R56.** Each signed e-CF is kept as an e-CF document record (R75) holding the signed
  XML, the DGII response bodies, TrackId, timestamps and the final state, so that a move
  may have several documents (one per e-NCF or per correction) and the full history is
  auditable.
- **R57.** Every state change is written to the move's chatter as one line (our design),
  and errors with their DGII code and message are visible on the move form.

### H. Type 32 under the threshold: the consumer summary (RFCE)

- **R58.** A type-32 document whose `MontoTotal` in DOP is **under 250,000.00** is not
  sent in full. The full e-CF is still built and signed (R21) and kept by the issuer;
  DGII receives only its RFCE. At 250,000.00 or more, type 32 is sent in full like any
  other type (R49).
- **R59.** The RFCE has root `RFCE`, version 1.0, and carries the fields of Appendix
  A.7, copied from the full e-CF: type 32, the e-NCF, `TipoIngresos`, `TipoPago`, issuer
  RNC, legal name and issue date, the buyer's RNC or foreign ID and name when known, the
  totals (taxable per rate and total, exempt, ITBIS per rate and total, additional taxes
  by code without rate, `MontoTotal`, non-billable, period amount) and
  `CodigoSeguridadeCF`, which is the security code of the **full** signed e-CF (R42).
  The RFCE is itself signed (R39). Amounts carry exactly two decimals.
- **R60.** When the type-32 document has no buyer data at all, the RFCE omits the
  `Comprador` element (our design: DGII's format marks it optional and forbids empty
  elements, although its XSD requires it; the shipped RFCE XSD is patched accordingly
  and the patch documented, see Q15).
- **R61.** The RFCE is sent by POST
  `https://fc.dgii.gov.do/{env}/recepcionfc/api/recepcion/ecf`, multipart field `xml`,
  file name `<RNC issuer><e-NCF>.xml`, with the same token as R46. DGII answers in the
  same call (no TrackId) with `codigo`, `estado`, `mensajes`, `encf`,
  `secuenciaUtilizada`; the module maps `estado` "Aceptado" / "Aceptado Condicional" /
  "Rechazado" to `accepted` / `accepted_conditional` / `rejected` and handles
  `secuenciaUtilizada` as in R53. When the call fails or times out, the module asks GET
  `https://fc.dgii.gov.do/{env}/consultarfce/api/Consultas/Consulta?RNC_Emisor=<RNC>&ENCF=<e-NCF>&Cod_Seguridad_eCF=<security code>`
  before any re-send, with the back-off of R51.
- **R62.** No document is sent to a buyer for type 32 under the threshold; the buyer
  gets the printed representation (R80–R86).

### I. Delivery to electronic buyers and their responses

- **R63.** After a full e-CF of type 31, 33, 34, 44, 45 or 46 becomes `accepted` or
  `accepted_conditional` (DGII: a satisfactory verdict enables delivery), the module
  checks whether the buyer is an electronic buyer by asking GET
  `https://ecf.dgii.gov.do/{env}/consultadirectorio/api/consultas/obtenerdirectorioporrnc?RNC=<buyer RNC>`.
  Directory answers are cached per RNC and environment for 24 hours (our design for the
  duration; DGII requires a cache and forbids a directory call per document). The answer
  may be a single object or a list; both are accepted, and an empty list or HTTP 404
  means "not listed". Buyers without an RNC are never looked up. (See Q9 on the list of
  types.)
- **R64.** If the buyer is listed, the module sends the signed e-CF (the same bytes as
  sent to DGII) by POST to `<urlRecepcion>/fe/recepcion/api/ecf`, multipart field `xml`,
  file name `<RNC issuer><e-NCF>.xml`. When the directory gives an authentication URL
  (`urlOpcional`), the module first obtains a token from
  `<urlOpcional>/fe/autenticacion/api/semilla` and
  `<urlOpcional>/fe/autenticacion/api/validacioncertificado`, as in R45, caches it like
  R46 per buyer, and sends it as Bearer header. URLs are joined with exactly one slash.
- **R65.** The buyer's answer is a signed ARECF. The module stores it on the e-CF
  document, verifies its signature (R39 algorithms, against the certificate in its
  `KeyInfo`) and that `RNCEmisor`, `RNCComprador` and `eNCF` match, and sets the
  delivery state: `received` (`Estado` 0) or `not_received` (`Estado` 1, showing
  `CodigoMotivoNoRecibido`: 1 specification error, 2 signature error, 3 duplicate, 4
  buyer RNC does not match). An answer that fails verification sets `delivery_error`.
- **R66.** If the buyer is not listed, the delivery state is `not_electronic` and
  nothing is sent; the buyer gets the printed representation. If the send fails for
  transport reasons, it is retried with the back-off of R51 and then flagged "needs
  review".
- **R67.** Documents of types 32 (under the threshold), 41, 43 and 47 are never
  delivered (no buyer, or the issuer is the buyer). Neither are notes (33, 34) whose
  base type is 41, 43 or 47 (R118). E-CF replacing a contingency NCF are never delivered
  (R99).
- **R68.** The module exposes the issuer's commercial-approval service at
  `/fe/aprobacioncomercial/api/ecf` (POST, multipart field `xml`), and the optional
  authentication service at `/fe/autenticacion/api/semilla` (GET) and
  `/fe/autenticacion/api/validacioncertificado` (POST), under the base URL the company
  registers with DGII (R92). Paths are matched case-insensitively (DGII requirement).
  See Q1 on where these services live.
- **R69.** On an incoming ACECF the module: validates it against DGII's ACECF XSD;
  verifies its signature; finds the e-CF by `RNCEmisor` (must be the company's RNC) and
  `eNCF`; checks that `RNCComprador`, `FechaEmision` and `MontoTotal` match the stored
  e-CF and that the e-CF is `accepted` or `accepted_conditional`. If all checks pass it
  answers HTTP 200, stores the ACECF on the e-CF document and sets the
  commercial-approval state to `approved` (`Estado` 1) or `refused` (`Estado` 2, with
  `DetalleMotivoRechazo` shown on the move). Otherwise it answers HTTP 400 with a short
  reason and stores nothing.
- **R70.** When the authentication service is enabled in the settings, the approval
  service requires a Bearer token issued by R68's validation endpoint; the validation
  endpoint issues a token (valid 1 hour, our design) only if the posted seed is one it
  issued in the last 5 minutes (our design), is unaltered, and carries a valid signature
  (full XML-DSig verification, not only the digest). When the authentication service is
  disabled, the approval service accepts unauthenticated posts (DGII makes
  authentication optional).
- **R70a. Who signed (maintainer decisions, 2026-11-25, 2026-11-26, 2026-11-28/29).** A
  valid signature only proves that _some_ key signed. The certificate in `KeyInfo` may
  be self-signed, and the fields R69 compares are printed on the invoice's QR code. So a
  signed ACECF changes the commercial-approval state only when its signing certificate
  is **trusted for the buyer** under R70a.1–R70a.7. Any other validly signed ACECF is
  stored with the state `pending_review` and its signer's subject and fingerprint. The
  module answers HTTP 200, so the buyer is not told about the review, and puts an
  activity on the move. A user then accepts it, which applies `Estado` and may trust the
  certificate (adds its fingerprint to the buyer's pins, R70a.1; our design), or rejects
  it. Until then the move's approval state does not change. The same rule applies to
  ARECF (R65): an untrusted signer gives `received_unverified` instead of `received` or
  `not_received`. Inbound tokens (R70) are tied to the certificate that obtained them,
  and a token can only post documents signed by that same certificate.
  - **R70a.1. Two ways to be trusted.** The signing certificate (the _leaf_) is trusted
    when **(a)** its SHA-256 fingerprint is on the buyer partner's list of trusted e-CF
    certificates (a _pin_), or **(b)** it names the response's `RNCComprador` as its
    holder (R70a.9) **and** it chains to a trusted root that applies to the e-CF's
    company (R70a.2, R70a.3). In both cases the time rules (R70a.4) and the key-usage
    rule (R70a.5) must also hold. A self-signed certificate can carry any
    `serialNumber`, so the subject alone proves nothing (decision of 2026-11-26).
  - **R70a.2. Trusted roots, per company.** The database keeps a list of trusted
    certification authorities (roots). Each root has an optional company: empty means
    the root applies to every company in the database; set means it applies to that
    company only. A response is checked against the roots of the e-CF document's company
    plus the roots without a company, and never against roots of another company. The
    list is empty by default. Only system administrators (`base.group_system`) create,
    edit or delete roots; accounting managers (`account.group_account_manager`) can read
    them. Readers see the roots of the companies they are allowed in plus the roots
    without a company (our design: the usual multi-company record rule).
  - **R70a.3. Anchors and intermediates.** Only self-issued CA certificates are anchors:
    issuer name equals subject name, and `basicConstraints` has `cA` true. A root's own
    validity period still applies (R70a.4). Intermediate certificates are never kept on
    the root list; a path from the leaf to a root is built only from the certificates
    the response carries in its `KeyInfo`. Every certificate in the path above the leaf
    must be a CA (`basicConstraints` `cA` true and, when it has a keyUsage extension,
    `keyCertSign` set), and each certificate's signature must verify with the key of the
    next one up (RFC 5280 §6.1). A certificate already on the root list that is not a
    self-issued CA (stored before this rule) is ignored as an anchor (our design). When
    a buyer's response does not carry its intermediates, the only way to trust it is a
    pin on the buyer (R70a.1 (a); see Q24).
  - **R70a.4. Time.** Let _signing time_ be the time stated in the response
    (`FechaHoraAprobacionComercial` for ACECF, `FechaHoraAcuseRecibo` for ARECF), read
    as `dd-MM-yyyy HH:mm:ss` in GMT-4 (UTC−04:00, no daylight saving), and _receipt
    time_ be the server clock when the module received the response (for ACECF, the
    arrival of the POST; for ARECF, the arrival of the buyer's HTTP answer). Every
    certificate used for trust, the leaf, each intermediate and the root under (b), or
    the pinned leaf under (a), must be valid (notBefore ≤ t ≤ notAfter) **both** at the
    signing time **and** at the receipt time. A signing time more than 5 minutes after
    the receipt time is not trusted (exactly 5 minutes is still accepted). An ARECF
    whose signing time is missing or cannot be read is not trusted (our design; an ACECF
    without it already fails the XSD check of R69). A response that fails any of these
    checks is handled as an untrusted signer: `pending_review` (ACECF) or
    `received_unverified` (ARECF), never an HTTP 400.
  - **R70a.5. Key usage.** If the leaf has a keyUsage extension, it must assert
    `digitalSignature` or `nonRepudiation` (also called `contentCommitment`); otherwise
    the leaf is not trusted. A leaf without a keyUsage extension passes this check. If
    the leaf has an extendedKeyUsage extension, it must include `emailProtection`
    (1.3.6.1.5.5.7.3.4), document signing (1.3.6.1.4.1.311.10.3.12) or
    `anyExtendedKeyUsage` (2.5.29.37.0); a leaf whose EKU lists only other purposes (for
    example `serverAuth` alone) is not trusted (our design, 2026-11-30, issue #30 item
    5). A leaf without an extendedKeyUsage extension passes. The rules apply to pinned
    leaves too.
  - **R70a.6. Adding a root.** A root is added by uploading a certificate file (PEM or
    DER, our design). The upload is refused with a message that names the certificate's
    subject and the reason when the certificate is expired at upload time (the message
    also gives its end date), when it is not self-issued, or when it is not a CA
    (R70a.3). A certificate that is not yet valid may be added (our design; it takes
    effect at its start date). The same fingerprint cannot be added twice for the same
    company, or twice without a company (our design). Each root shows its subject,
    fingerprint, validity period and company.
  - **R70a.7. Revocation** of the certificates used under R70a.1 is checked with the
    certification authorities' CRLs, as specified in `specs/l10n_do_ecf_revocation.md`
    (RV1–RV27).
  - **R70a.9. The buyer's RNC in the certificate (maintainer decision, 2026-11-30).**
    The certificate policies of Viafirma and OGTIC put a natural person's cédula in the
    subject `serialNumber` (`IDCDO-<number>`, or an `IDC`/`PAS` prefix), and a company's
    RNC in `organizationIdentifier` (OID 2.5.4.97, `VATDO-<RNC>`; the policies' own
    examples also show `VAT-` and other prefixes). Sources:
    https://cps.viafirma.do/CP-VIAFIRMA-DO-PI-TAX-SW.pdf,
    CP-VIAFIRMA-ELECTRONIC-SEAL.pdf,
    https://ca.ogtic.gob.do/politicas/CP-OGTIC-C-SW.pdf, CP-OGTIC-ELECTRONIC-SEAL.pdf,
    §3.1.2 and §7.1.2 of each. For R70a.1 (b) the certificate names `RNCComprador` when:
    - its subject `organizationIdentifier` is `VATDO-<RNC>`, `VAT-<RNC>`, or a bare RNC,
      and the digits of `<RNC>` (single hyphens between digits are ignored) equal
      `RNCComprador`; or
    - its subject `serialNumber` is a bare RNC (9 or 11 digits, no letters) equal to
      `RNCComprador`.

    Any other `serialNumber` (a person's `IDC…`/`PAS…`, or any value with letters) never
    names a buyer. A response signed by such a certificate is trusted only through a pin
    (R70a.1 (a)); otherwise it goes to review. When a user accepts a reviewed response,
    the form offers to pin its certificate on the buyer, so the next response from that
    signer is trusted (our design; this is the existing "may trust the certificate").
    Mapping a person's cédula to a buyer is out of scope.

  - **R70a.8. Setup instructions.** The module's `readme/CONFIGURE.md` gains a step 9,
    in our own words: an administrator adds the root certificates of the Dominican
    accredited certification authorities in _Invoicing > Configuration > Dominican
    e-CF > Trusted certification authorities_; a root can be limited to one company, and
    roots without a company apply to every company; the list is empty by default. That
    menu item is visible to system administrators and accounting managers (R70a.2).

- **R70b. Answers reveal nothing (our design).** To callers, every refusal under R69 is
  the same HTTP 400 with the fixed text "documento no aceptado". The specific reason is
  only logged. Parser and XSD error texts are never sent back.
- **R71.** A `refused` approval puts an activity on the move for its salesperson
  suggesting a credit note with code 1 (DGII: an invoice refused commercially is voided
  by a credit note sent to DGII and the buyer) (our design for the activity). The module
  does not create the credit note itself.

### J. Voiding unused numbers (ANECF)

- **R72.** A user with the accounting-manager role can void numbers that were never sent
  to DGII or a buyer: a range of unused numbers of one type, or the e-NCF of a move in
  `to_send` that was never transmitted. The module builds an ANECF (root `ANECF`,
  Appendix A.9: header with version 1.0, issuer RNC, total count and generation time
  `dd-MM-yyyy HH:mm:ss`; up to 10 detail lines, one per type, each with up to 10,000
  from–to pairs and a count), signs it, and POSTs it to
  `https://ecf.dgii.gov.do/{env}/anulacionrangos/api/operaciones/anularrango`, multipart
  field `xml`.
- **R73.** On a successful answer the voided numbers are marked voided on their range
  and can never be assigned; a move whose number was voided goes to `annulled` and is
  cancelled (Community `button_cancel`). On a partial answer ("annulled except the
  listed numbers") only the numbers not listed are marked. On failure nothing changes
  and DGII's messages are shown.
- **R74.** The wizard refuses numbers that are already sent, accepted, conditionally
  accepted, or rejected with a consumed sequence, and numbers beyond the next number to
  be assigned unless the user ticks "void to the end of the range" (our design).

### K. Data kept

- **R75.** Each e-CF document record keeps: move, company, environment, type, e-NCF,
  state, signed XML attachment, file name, signature time, security code, TrackId, DGII
  responses (raw bodies and parsed messages), `secuenciaUtilizada`, send and last-check
  times, next-check time, retry count, "needs review" flag, "issued in contingency"
  flag, delivery state and ARECF attachment, commercial-approval state and ACECF
  attachment, for type 32, whether it went as RFCE plus the RFCE attachment, and, for a
  move with down-payment deductions, how they were written (`discount` or `advance`,
  R142).
- **R76.** The signed XML and every DGII or buyer response are kept for at least 10
  years: the module never deletes them, and deleting a move that has e-CF documents is
  refused (DGII: issuers keep e-CF for ten years).
- **R77.** Taxes get: a DGII billing indicator (R30); an additional-tax code (R37); a
  withholding kind (none / ITBIS withheld / ISR withheld) (R38). The module presets them
  for the `l10n_do` tax templates where the template makes the meaning clear and leaves
  the others empty.
- **R77a.** Products get an optional e-CF adjustment kind: none (default), discount or
  surcharge (R104). Whoever may edit the product may set it (our design).
- **R78.** Partners get a fiscal category (taxpayer, final consumer, government, special
  regime, foreign) used by R7, defaulted from the tax ID and country: non-DO country →
  foreign; 9 or 11 digits → taxpayer; empty → final consumer (our design).
- **R79.** Units of measure get an optional DGII unit code (Appendix A.4 Tabla IV); when
  empty the `UnidadMedida` element is left out. The module presets the code for
  Community's units whose meaning is unambiguous (unit → 43, kg → 21, g → 17, L → 24, m
  → 26, hour → 19) (our design for the preset list).

### L. Printed representation

- **R80.** The invoice PDF of a signed move shows, in the top right: the type name in
  words (e.g. "Factura de Crédito Fiscal Electrónica"), the e-NCF, and, except for types
  32 and 34, "Fecha Vencimiento" with the range's expiry date; for types 33/34 also the
  modified NCF and the modification code in words (1 "Anula el NCF modificado", 2
  "Corrige Texto del Comprobante Fiscal modificado", 3 "Corrige montos del NCF
  modificado", 4 "Reemplazo NCF emitido en contingencia" — DGII's descriptions). Every
  other e-CF that carries `InformacionReferencia` (R99, R126) shows the same two items;
  code 5 is shown as "Referencia a factura de consumo electrónica" (our wording, after
  DGII's code list), and a 34 with `IndicadorNotaCredito` 1 also says "Nota de crédito
  emitida después de 30 días: no reduce el ITBIS" (our wording) (R128).
- **R81.** Top left: trade name (if any), legal name, branch (if any), RNC, address,
  municipality, province, issue date. Below it: buyer's legal name and RNC (RNC optional
  for type 32 under the threshold).
- **R82.** Body columns: quantity; `E` left of the description for exempt items;
  description; unit of measure in words when present; unit price; ITBIS of the line;
  value. Totals: taxable subtotal (`MontoGravadoTotal`), exempt subtotal, total ITBIS,
  legal tip and CDT when present, other additional taxes when present, total
  (`MontoTotal`). For foreign-currency moves the currency code is appended to the amount
  labels.
- **R83.** Bottom left, at least 2 cm from the page edge: a QR code of at least 22 × 22
  mm with a 3 mm quiet zone, QR version 8, encoding the verification URL of R84; below
  it the text "Código de Seguridad: " followed by the security code, and "Fecha de Firma
  Digital: " followed by the signature time `dd-MM-yyyy HH:mm:ss`.
- **R84.** Verification URL for a full e-CF:
  `https://ecf.dgii.gov.do/{env}/ConsultaTimbre?RncEmisor=<RNC>&RncComprador=<buyer RNC>&ENCF=<e-NCF>&FechaEmision=<dd-MM-yyyy>&MontoTotal=<amount>&FechaFirma=<dd-MM-yyyy HH:mm:ss>&CodigoSeguridad=<code>`;
  for type 32 under the threshold:
  `https://fc.dgii.gov.do/{env}/ConsultaTimbreFC?RncEmisor=<RNC>&ENCF=<e-NCF>&MontoTotal=<amount>&CodigoSeguridad=<code>`.
  Parameters appear in this order. `MontoTotal` is the exact string of the XML's
  `MontoTotal`; the space in `FechaFirma` is written `%20` (colons stay literal; `%3A`
  would decode the same); every character of the security code other than A–Z, a–z, 0–9
  is percent-encoded with upper-case hex (`+` → `%2B`, `/` → `%2F`, `=` → `%3D`), per
  DGII's list of reserved characters — a literal `+` would be read as a space.
  `RncComprador` is omitted when the e-CF has no `RNCComprador`, and always for types 43
  and 47 (see Q8).
- **R85.** Documents signed while DGII was unreachable (R97) carry the legend "e-CF
  emitido en modalidad de Contingencia, el cual podrá ser consultado para su validez
  fiscal, a partir de las setenta y dos (72) horas." until the document reaches a final
  state (DGII's prescribed text; our design for dropping it on reprints after
  acceptance).
- **R86.** In the pre-certification and certification environments the PDF shows a
  diagonal "NOT VALID FOR TAX PURPOSES – TEST ENVIRONMENT" mark (our wording and design)
  so that a test document can never be mistaken for a fiscal one.
- **R87.** When the printed lines do not fit one page, every page repeats the header
  (R80–R81) and the QR block (R83), and every page except the last shows its page number
  and the page subtotals DGII lists (taxable, exempt, ITBIS, additional taxes, page
  total; Appendix A.3.5). The XML `Paginacion` section is not written (our design; it is
  optional when the issuer does not declare pages — see Q20).
- **R88.** Sending the invoice by e-mail through Community's send wizard attaches both
  the PDF and the signed XML (our design). For a type-32 document under the threshold
  the signed full e-CF is attached, not the RFCE.

### M. Environments

- **R89.** Each company has one active environment: **pre-certification** (path
  `testecf`), **certification** (`certecf`) or **production** (`ecf`). New companies
  start in pre-certification. The path segment is inserted into every DGII URL above.
- **R90.** Ranges (R13), tokens (R46), the directory cache (R63) and e-CF documents are
  all tied to an environment. A number range of one environment is never used in
  another, and a token of one environment is never sent to another. (DGII forbids
  crossing credentials or data between environments.)
- **R91.** Changing the environment is allowed only to the accounting manager, only when
  the company has no e-CF document in `to_send`, `sent` or `send_failed`, and requires
  confirming a dialog that names the old and new environment. The change is logged on
  the company with user and time (our design).
- **R92.** The settings show, for the selected environment, the URLs the company must
  register with DGII for its own services (authentication and commercial approval from
  this module; reception from the receiver module when installed), built from the
  database's public base URL (`web.base.url`, overridable per company) and the paths of
  R68, ready to copy into DGII's certification portal or Oficina Virtual. DGII requires
  these services to use HTTPS on standard ports; the settings warn when the base URL is
  not `https://` on port 443.
- **R93.** In pre-certification, DGII gives every taxpayer the ranges 1–10,000,000 for
  every type (1–50,000,000 for type 32), expiring 31-12-2028 except 32 and 34, which do
  not expire. The settings offer a button that creates exactly these ranges for the
  company's pre-certification environment, taking the values from a data file so they
  can be updated when DGII changes them (our design).
- **R94.** Moves posted while the company was in pre-certification or certification keep
  that environment on their e-CF documents; switching to production does not resend or
  renumber them, and they keep the R86 mark.

### N. Contingency and DGII unavailability

- **R95.** If DGII cannot be reached when a move is posted (connection error, timeout,
  HTTP 5xx), posting still succeeds: the e-CF is signed and stays `to_send`, and the
  scheduled action sends it later with back-off, oldest first, at a steady rate of at
  most a configurable number of documents per minute per company (default 30) (our
  design for the rate; DGII: no bursts after an outage, send in chronological order,
  check the first results before continuing).
- **R96.** A document left in `to_send` for more than 72 hours after its signature time
  is flagged "needs review" and an activity is created for the accounting manager (DGII:
  offline e-CF must reach DGII within 72 hours of reconnection).
- **R97.** A move signed while DGII was unreachable, or while the switch of R98 was on,
  is marked "issued in contingency" and printed with the legend of R85.
- **R98.** The accounting manager can set a company-level "offline" switch (our design)
  that skips all DGII calls at posting, for planned DGII maintenance windows; the
  scheduled action resumes sending when the switch is turned off.
- **R99.** When the company had to issue pre-electronic NCF (series B) during a
  contingency declared to DGII, it can create the replacing e-CF from such a move: the
  new e-CF has the type matching the B document, carries `InformacionReferencia` with
  the B number as `NCFModificado`, its date as `FechaNCFModificado` and
  `CodigoModificacion` 4, and is sent only to DGII (never delivered to the buyer). The B
  number and date on the original move are entered by the user (our design). (DGII:
  replacement e-CF identify the B number with code 4 and go only to DGII; the B document
  keeps its value for the buyer.)

### O. Access and safety

- **R100.** Only users of Community's accounting-manager group can: edit e-CF settings
  (including the down-payment settings of R139), upload or choose the certificate,
  create or edit ranges, change environment, void numbers, and toggle the offline
  switch. Invoicing users can post, send, retry and print. Trusted roots are the
  exception: only system administrators manage them, and accounting managers read them
  (R70a.2).
- **R101.** The e-CF document model and its attachments are readable by invoicing users
  of the same company and editable by no one through the UI (record rules per company).
- **R102.** Outbound HTTP calls use a timeout of 30 seconds, TLS 1.2 or later with
  certificate verification, and a persistent session per company and environment (our
  design for the values; DGII asks for keep-alive and timeouts).
- **R103.** No test calls a real DGII service; tests use a fake server implementing the
  request and response shapes above (`standards/testing.md`).

## Data

All names below are ours. New fields on existing models are prefixed `l10n_do_ecf_`.

**New models**

- _e-CF number range_ (`l10n_do_ecf.range`): company, environment, document type, first
  number, last number, next number, expiry date (optional for 32/34), authorisation
  date, voided sub-ranges (one2many), computed remaining count and state (active /
  exhausted / expired). (R13–R20, R72–R74, R93)
- _e-CF document_ (`l10n_do_ecf.document`): one per signed e-CF; fields as R75 (with the
  deduction mode recorded under R142: empty, `discount` or `advance`); many per move.
  Attachments through `ir.attachment` with `res_model` = this model.
- _e-NCF voiding request_ (`l10n_do_ecf.annulment`) with lines (type, from, to, count),
  signed ANECF attachment, DGII response, state (draft / sent / done / partly done /
  failed). (R72–R74)
- _DGII session cache_: per company, environment (and buyer, for R64) the token and its
  expiry; server-side only, no read access for normal users. (R46)
- _Directory cache_: per environment and RNC: listed flag, reception URL, approval URL,
  authentication URL, fetched at. (R63)
- _Issued seeds_ for the inbound authentication service: value, issued at, used flag.
  (R70)
- _Trusted certification authority_ (root): certificate (DER), subject, SHA-256
  fingerprint, validity start and end (read from the certificate), optional company
  (empty = every company). Unique per fingerprint and company. (R70a.2, R70a.6)

**Extended Community models**

- `res.company`: e-CF enabled, environment, certificate (`certificate.certificate`),
  issuer start date, trade name, branch, municipality code, economic activity, offline
  switch, send rate, low-range threshold, public base URL override,
  inbound-authentication enabled flag, environment change log; and the four down-payment
  settings of R139, each a selection with its default: deduction mode (`discount` /
  `advance`, default `discount`), deposit and balance types (`none` / `warn` / `refuse`,
  default `none`), deposit line without product (`goods` / `order`, default `goods`),
  withholding on a deduction (`refuse` / `spread`, default `refuse`). They are shown in
  the settings form through `res.config.settings` and are writable only by the
  accounting-manager group (R100).
- `res.country.state`: DGII province code (data for the 32 Dominican states).
- `res.partner`: fiscal category (R78); list of trusted e-CF certificate fingerprints
  (pins, R70a.1). (A foreign buyer's identifier is its `vat`, R9.)
- `l10n_latam.document.type`: data records for the ten e-CF types (R6); no new fields.
- `account.move`: e-NCF (stored, indexed, unique per company and environment among
  non-voided values); e-CF state (computed from the latest document, stored,
  searchable); security code and signature time (related to the latest document);
  reference fields for notes, replacements and code-5 invoices (modified NCF, its date,
  modification code 1–5, reason, RNC of the original issuer, R119); income type
  (`TipoIngresos`, default `01`, Appendix A.4); "issued in contingency" and "needs
  review" flags; delivery and commercial-approval states (related to the latest
  document).
- `account.tax`: billing indicator, additional-tax code, withholding kind (R77).
- `uom.uom`: DGII unit code (R79).
- `product.template`: e-CF adjustment kind (none / discount / surcharge; R77a, R104).
  The global adjustments themselves are not stored: they are computed from the move's
  lines when the XML is built (R104–R108). Down-payment deductions are not stored either
  (R131).

**Dependencies (Odoo Community 19.0, all LGPL-3):** `l10n_do` (chart, ITBIS and
withholding taxes, fiscal positions), `l10n_latam_invoice_document` (document types,
"use documents" journals; brings `account_debit_note` for type 33), `base_vat`
(RNC/cédula validation), `certificate` (PKCS#12 storage, private key, RSA-SHA256
`_sign`). Not `account_edi` (legacy framework): sending hooks into `account.move.send`
(`_get_all_extra_edis`, `_call_web_service_before_invoice_pdf_render`) as Community's
`l10n_es_edi_verifactu` does. Not `l10n_latam_base` (our design: RNC vs. cédula follows
from the digit count; foreign IDs from the partner's country).

No OCA repository covers the Dominican Republic, and no open module with a clear licence
implements direct e-CF submission for 19.0 (survey in `specs/_sources/l10n_do_ecf.md`
§4), so nothing else is depended on.

**Python libraries:** none new. `lxml` (XML, C14N, XSD validation), `cryptography`
(through `certificate`), `requests` (HTTP) and `qrcode` / Odoo's `/report/barcode` (QR)
are already Odoo 19.0 requirements. XML-DSig is built with `lxml` C14N and
`certificate._sign()`, following the pattern of Community
`l10n_es_edi_facturae/xml_utils.py` (LGPL-3; may be reused with its header). Not used:
`signxml` (needs a newer `cryptography` than Odoo 19.0 pins), `xmlsec` (native library),
`xmlsig` (ambiguous licence). `python-stdnum` is not imported directly (its
LGPL-2.1-or-later licence is not on `standards/licences.md`; Q10); R16 needs only a
regular expression.

**Shipped data:** the 15 DGII XSDs (10 e-CF types, RFCE, ACECF, ARECF, ANECF, seed) with
the patches of R22/R60 (Q3); the DGII province mapping; the pre-certification range
values (R93); the ten document types; DGII unit codes for common units (R79).

## Acceptance tests

All tests run against a fake DGII server (R103) and a self-signed test certificate
generated at test time whose subject `serialNumber` is `99920000001`. Company: "Prueba
Ficticia SRL", RNC `199009001`, environment pre-certification, e-CF enabled, issuer
start date 01-01-2026. Unless stated, ITBIS 18 % = `l10n_do` tax `tax_18_sale`, exempt =
`tax_0_sale`. Dates are in America/Santo_Domingo. Every generated e-CF, RFCE and ANECF
in these tests is also validated against the shipped XSD.

1. **(R13–R18) Range assignment and expiry.** Ranges: type 31, 1–5, expiry 31-12-2026;
   type 31, 6–10, expiry 31-12-2027. Post three type-31 invoices dated 15-06-2026 →
   names `E310000000001`, `E310000000002`, `E310000000003`. Post two more → `…004`,
   `…005`. The sixth → `E310000000006` from the second range. Set the second range's
   last number to 6 and post again → refused, naming type 31 and pre-certification. With
   a fresh type-31 range 1–5 expiring 31-12-2026, post an invoice dated 01-01-2027 →
   refused because the range is expired.
2. **(R15) No duplicates under concurrency.** Two transactions post a type-31 invoice at
   the same time against range 1–100 → they get `E310000000001` and `E310000000002` (one
   waits on the lock); no gap, no duplicate.
3. **(R7, R9) Type defaulting and buyer checks.** Partner A with VAT `199009002` → new
   invoice defaults to 31. Partner B with no VAT → 32. Setting type 31 on partner B's
   invoice and posting → refused: buyer tax ID required. Partner A with fiscal position
   `position_gov` → 45.
4. **(R22–R31) XML content of a simple 31.** Invoice to partner A, two lines: 10 ×
   100.00 with 18 % ITBIS; 2 × 50.00 exempt. Expected XML: `TipoeCF` 31, `eNCF`
   E310000000001, `FechaVencimientoSecuencia` 31-12-2026, `IndicadorMontoGravado` 0,
   `TipoIngresos` 01, `TipoPago` 1, two `Item`s with `IndicadorFacturacion` 1 and 4,
   `MontoGravadoTotal` 1000.00, `MontoGravadoI1` 1000.00, `MontoExento` 100.00, `ITBIS1`
   18, `TotalITBIS1` 180.00, `TotalITBIS` 180.00, `MontoTotal` 1280.00; no empty element
   anywhere; validates against the type-31 XSD.
5. **(R26, R32) Rounding.** One line 3 × 33.3333 at 18 % → `PrecioUnitarioItem` 33.3333,
   `MontoItem` 100.00, `TotalITBIS1` 18.00, `MontoTotal` 118.00.
6. **(R25) Escaping and length.** Partner name `Ferretería "El Martillo" & Hijos`
   appears in `RazonSocialComprador` escaped (`&quot;`, `&amp;` or character references)
   and the XML parses. A product name of 100 characters is written as its first 80
   characters.
7. **(R39–R43) Signature.** After posting test 4: the stored XML has exactly one
   `Signature`, as last child of `ECF`, with the algorithms of R39; it verifies with an
   independent verifier; the move's security code equals the first 6 characters of
   `SignatureValue`. Changing one byte of `MontoTotal` in the stored file makes
   verification fail.
8. **(R45–R47) Token reuse.** Fake server issues a token with `expira` = now + 60 min.
   Send three invoices in a row → exactly one seed GET and one `validarsemilla` POST.
   Advance the clock 56 minutes → the next send obtains a new token first. Fake server
   answers 401 to one send → one renewal, then one retry; a second 401 → document
   `send_failed` with an authentication error, no third attempt.
9. **(R49–R51, R57) Accepted path.** Fake reception returns `{"trackId": "abc-123"}`;
   first status call returns `codigo` 3, second `codigo` 1 → the move goes `to_send` →
   `sent` → `accepted`; the document stores TrackId `abc-123`; the chatter shows one
   line per state change.
10. **(R50) Conditional acceptance.** Status returns `codigo` 4 with `mensajes`
    `[{"codigo": 1, "valor": "Observación de prueba"}]` → state `accepted_conditional`;
    the message is visible on the move.
11. **(R53) Rejection.** Status returns `codigo` 2, `secuenciaUtilizada` false →
    `rejected`; reset to draft allowed; after editing a line and posting again, the move
    keeps `E310000000001` and a second document record exists with the new XML. Same
    scenario with `secuenciaUtilizada` true → posting again assigns `E310000000002`; the
    first document still shows `E310000000001` rejected.
12. **(R52) Timeout.** Fake reception sleeps past the timeout; `consultatrackids`
    returns
    `[{"trackId": "t-9", "estado": "En Proceso", "fechaRecepcion": "15/06/2026"}]` → no
    second POST to reception; the document adopts TrackId `t-9`. Variant:
    `consultatrackids` answers HTTP 400
    `{"codigo": 0, "estado": "TrackId no encontrado."}` → exactly one re-send after the
    back-off. Variant: it answers HTTP 500 → `send_failed`, "needs review", no re-send.
13. **(R58–R61) RFCE threshold.** Type-32 invoice with `MontoTotal` 249,999.99 → one
    POST to `fc…/recepcionfc/api/recepcion/ecf`, none to
    `recepcion/api/facturaselectronicas`; the RFCE's `CodigoSeguridadeCF` equals the
    full e-CF's security code; answer
    `{"codigo": 1, "estado": "Aceptado", "encf": "E320000000001", "secuenciaUtilizada": true}`
    → `accepted`. Same with total 250,000.00 and a buyer with RNC → full e-CF posted to
    `recepcion/api/facturaselectronicas`, nothing to `fc…`. A type-32 RFCE without buyer
    data has no `Comprador` element.
14. **(R84) QR URL.** Signed e-CF with RNC 199009001, buyer 199009002, e-NCF
    E310000000001, issue date 10-10-2026, `MontoTotal` 1280.00, signature time
    10-10-2026 09:00:00, security code `a+B/c=` (forced in the test) →
    `https://ecf.dgii.gov.do/testecf/ConsultaTimbre?RncEmisor=199009001&RncComprador=199009002&ENCF=E310000000001&FechaEmision=10-10-2026&MontoTotal=1280.00&FechaFirma=10-10-2026%2009:00:00&CodigoSeguridad=a%2BB%2Fc%3D`.
    For type-32 E320000000064, total 6225.09, code `uabnyh`, production →
    `https://fc.dgii.gov.do/ecf/ConsultaTimbreFC?RncEmisor=199009001&ENCF=E320000000064&MontoTotal=6225.09&CodigoSeguridad=uabnyh`.
    A type-43 document has no `RncComprador` parameter.
15. **(R80–R83, R86) Printed representation.** The PDF of test 4 contains "Factura de
    Crédito Fiscal Electrónica", "E310000000001", "31-12-2026", "Código de Seguridad:",
    the 6-character code, and a QR image that decodes to the URL of R84; the
    test-environment mark is present. The PDF of a type-32 invoice does not contain
    "Fecha Vencimiento".
16. **(R11, R12, R36) Credit note.** Full reversal of test 4's invoice dated 20-06-2026
    → type 34 `E340000000001`, `IndicadorNotaCredito` 0,
    `InformacionReferencia/NCFModificado` E310000000001, `FechaNCFModificado` = the
    original's date, `CodigoModificacion` 1, no `FechaVencimientoSecuencia`. A credit
    note dated 45 days after the original → `IndicadorNotaCredito` 1. A credit note
    entered by hand without a referenced NCF → posting refused. A second credit note
    that would bring the credited total above 1280.00 → refused.
17. **(R63–R66) Delivery.** Directory returns
    `{"nombre":"Comprador Ficticio","rnc":"199009002","urlRecepcion":"https://buyer.example/test","urlAceptacion":"https://buyer.example/test","urlOpcional":""}`;
    after acceptance, the module posts to
    `https://buyer.example/test/fe/recepcion/api/ecf` the exact bytes sent to DGII; the
    fake buyer returns a signed ARECF with `Estado` 0 → delivery state `received`. A
    second invoice to the same buyer within 24 h makes no new directory call. Directory
    returns `[]` → `not_electronic`, no POST. ARECF with a broken signature →
    `delivery_error`.
18. **(R68–R70) Incoming approval.** POST to `/fe/aprobacioncomercial/api/ecf` a signed
    ACECF for E310000000001 (accepted) with matching RNCs, date and total, `Estado` 2,
    `DetalleMotivoRechazo` "Precio incorrecto" → HTTP 200; the move shows approval state
    `refused` and the reason; an activity suggests a credit note. Same ACECF with
    `MontoTotal` 1.00 different → HTTP 400; nothing stored. Same with a broken signature
    → HTTP 400. Path `/FE/AprobacionComercial/api/ECF` behaves the same. With inbound
    authentication enabled: a POST without token → HTTP 401; a token obtained by signing
    a seed from `/fe/autenticacion/api/semilla` → accepted; a seed whose signature does
    not verify → no token.
19. **(R72–R74) Voiding.** Range type 31, 1–100 with 1–3 used; void 10–20 → ANECF with
    one `Anulacion` line (type 31, from E310000000010 to E310000000020, count 11),
    header count 11; fake DGII answers success → those numbers are marked voided;
    posting continues from 4 and, after 9, jumps to 21. Trying to void 2 (accepted) →
    refused.
20. **(R90, R91) Environment switch.** With one document in `sent`, switching to
    production → refused. After it is accepted, switching succeeds; the next posting
    uses production ranges and `https://ecf.dgii.gov.do/ecf/...` URLs and obtains a new
    token (the pre-certification token is not reused).
21. **(R93) Pre-certification ranges.** The button creates 10 ranges: 32 with
    1–50,000,000 and no expiry; 34 with 1–10,000,000 and no expiry; the eight others
    1–10,000,000 expiring 31-12-2028.
22. **(R95–R97) Offline posting.** Fake server refuses connections; posting an invoice
    succeeds, state `to_send`, and the PDF carries the contingency legend. The server
    comes back; the scheduled action sends the oldest first, at most the configured
    number per minute. A document left 73 hours in `to_send` gets "needs review".
23. **(R99) Replacing a contingency NCF.** Move with B number `B0100000123` dated
    01-10-2026 → the replacing type-31 e-CF has `NCFModificado` B0100000123,
    `FechaNCFModificado` 01-10-2026, `CodigoModificacion` 4, is sent to DGII and is not
    delivered to the buyer even if the buyer is electronic.
24. **(R34) Foreign currency.** USD invoice dated 15-06-2026, one line 100.00 USD at 18
    %, rate 60.5000 DOP per USD → `MontoGravadoTotal` 6050.00, `TotalITBIS` 1089.00,
    `MontoTotal` 7139.00; `OtraMoneda/TipoMoneda` USD, `TipoCambio` 60.5000,
    `MontoTotalOtraMoneda` 118.00; item `PrecioOtraMoneda` 100.00. An invoice in a
    currency outside DGII's list → refused.
25. **(R5) Certificate expiry.** Certificate valid until yesterday → posting a type-31
    invoice is refused with the certificate's name and end date.
26. **(R100) Access.** An invoicing user (not manager) cannot edit a range, cannot
    change the environment, and can post and retry.
27. **(R30, R37) Indicators and additional taxes.** Type-46 invoice with an 18 % line →
    refused (46 needs ITBIS 0 %). Type-32 invoice, one line 1000.00 with 18 % ITBIS and
    10 % legal tip (`tax_tip_sale`) → item with
    `TablaImpuestoAdicional/ImpuestoAdicional/TipoImpuesto` 001; header
    `ImpuestoAdicional` with `TipoImpuesto` 001, `TasaImpuestoAdicional` 10,
    `OtrosImpuestosAdicionales` 100.00; `MontoImpuestoAdicional` 100.00; `MontoTotal`
    1280.00.
28. **(R10, R38) Purchase from an informal supplier.** Vendor bill, type 41, supplier
    "Juan Pérez Ficticio" with cédula `99920000002`, one service line 10,000.00 exempt,
    ISR withholding 10 % and ITBIS withholding mapped through R77 →
    `Comprador/RNCComprador` 99920000002, every `Item` has
    `Retencion/IndicadorAgenteRetencionoPercepcion` 1 with `MontoISRRetenido` 1000.00;
    header `TotalISRRetencion` 1000.00; `TipoPago` present; no additional taxes.
29. **(R22) XSD copies.** The shipped type-31 and RFCE XSDs compile with `lxml`; the
    unpatched originals are present and their sha256 equal the values in
    `specs/_sources/l10n_do_ecf.md`.
30. **(R70a) Trusted signer of ACECF and ARECF.** Common setup. Company A is the usual
    test company (RNC `199009001`); company B is "Segunda Ficticia SRL", RNC
    `199009003`, configured the same way. Each has an accepted type-31 e-CF
    E310000000001 to partner "Comprador Ficticio", RNC `199009002`, `MontoTotal`
    1280.00, issue date 01-10-2026. All certificates are generated at test time:
    - root `RA`: self-signed, subject CN "Raiz Ficticia A", `basicConstraints` `cA`
      true, keyUsage `keyCertSign`, valid 01-01-2020 to 31-12-2035;
    - leaf `L1`: issued by `RA`, subject `serialNumber` `199009002`, keyUsage
      `digitalSignature` and `nonRepudiation`, valid 01-01-2026 to 31-12-2027.

    Unless a case says otherwise: the clock (receipt time) is 15-11-2026 14:00:00 UTC,
    that is 10:00:00 GMT-4; the response is signed by `L1` with only `L1` in `KeyInfo`;
    the ACECF has `Estado` 1 and `FechaHoraAprobacionComercial` `15-11-2026 09:59:00`;
    the buyer has no pins; and every other R69 check passes. Each ACECF case answers
    HTTP 200. "Approved" means the move's approval state becomes `approved`. "Review"
    means the response is stored with state `pending_review`, the signer's subject and
    fingerprint, an activity is put on the move, and the move's approval state is
    unchanged.
    1. _Per-company root._ `RA` is added with company A. ACECF for company A's e-CF →
       approved. The same ACECF for company B's e-CF (`RNCEmisor` `199009003`) → review.
    2. _Shared root._ `RA` is added with no company. ACECF for A → approved; ACECF for B
       → approved. With no root at all, ACECF for A → review.
    3. _Access._ An accounting manager who is not a system administrator sees `RA` (a
       shared root) and a root of company A when allowed in A. They cannot create, edit
       or delete a root (access error). A root of company B is not visible to them when
       they are allowed only in A. A system administrator creates a root.
    4. _Expired leaf, backdated signing time._ `RA` is shared. Leaf `L2` is like `L1`
       but valid 01-01-2025 to 31-10-2026. ACECF signed by `L2` with
       `FechaHoraAprobacionComercial` `30-10-2026 12:00:00` → review (the leaf is valid
       at the signing time, expired at receipt). Control: the same ACECF received with
       the clock at 30-10-2026 16:01:00 UTC → approved.
    5. _Future signing time._ `RA` is shared. `FechaHoraAprobacionComercial`
       `15-11-2026 10:05:00` (exactly 5 minutes after receipt) → approved.
       `15-11-2026 10:05:01` → review. `15-11-2026 13:00:00` (3 hours ahead in GMT-4; it
       would be in the past if read as UTC) → review. ARECF from the buyer in answer to
       delivery (R64), `Estado` 0, `FechaHoraAcuseRecibo` `15-11-2026 11:00:00` →
       delivery state `received_unverified`, not `received`. The same ARECF with
       `15-11-2026 09:58:00` → `received`.
    6. _Expired pinned certificate._ No roots. Leaf `P1`: self-signed, subject
       `serialNumber` `199009002`, valid 01-01-2025 to 31-10-2026; its fingerprint is
       pinned on the buyer. ACECF signed by `P1` with `FechaHoraAprobacionComercial`
       `30-10-2026 12:00:00` → review. Leaf `P2`, like `P1` but valid to 31-12-2027 and
       pinned → approved. `P2` with the buyer's pin removed → review.
    7. _Key usage._ `RA` is shared. Leaf `L3` like `L1` with keyUsage `keyEncipherment`
       only → review. Leaf `L4` with keyUsage `nonRepudiation` only → approved. Leaf
       `L5` with `digitalSignature` only → approved. Leaf `L6` without a keyUsage
       extension → approved. `L3`'s fingerprint pinned on the buyer → still review.
       Extended key usage: leaf `L12` like `L1` with EKU `serverAuth` only → review;
       `L13` with EKU `emailProtection` → approved; `L14` with EKU document signing
       (1.3.6.1.4.1.311.10.3.12) → approved; `L15` with `anyExtendedKeyUsage` →
       approved.
    8. _Intermediates._ `RA` is shared. Intermediate `IA`: issued by `RA`, `cA` true,
       keyUsage `keyCertSign`, valid 01-01-2024 to 31-12-2030. Leaf `L7` issued by `IA`,
       otherwise like `L1`. `KeyInfo` with `L7` and `IA` → approved. `KeyInfo` with `L7`
       only → review. `IA` valid only to 31-10-2026, `KeyInfo` with both → review. Leaf
       `L8` issued by intermediate `IB` (like `IA` but `cA` false), `KeyInfo` with `L8`
       and `IB` → review.
    9. _Uploading roots._ Clock 15-11-2026. Uploading a self-signed CA valid 01-01-2015
       to 31-12-2025 → refused; the message names its subject and the end date
       31-12-2025; nothing is stored. Uploading `IA` (not self-issued) → refused.
       Uploading `P2` (self-signed, not a CA) → refused. Uploading `RA` twice without a
       company → the second is refused; `RA` once with company A and once with no
       company → both stored.
    10. _Buyer identity (R70a.9)._ `RA` is shared. Leaf `L9` like `L1` but without
        `serialNumber` and with `organizationIdentifier` `VATDO-199009002` → approved;
        with `VAT-199009002` → approved; with `199009002` → approved; with
        `VATDO-199009009` → review. Leaf `L10` like `L1` but with `serialNumber`
        `IDCDO-99920000004` → review; then a user accepts the review and pins `L10`, and
        a second ACECF signed by `L10` for the same buyer → approved. Leaf `L11` with
        `serialNumber` `RNC199009002` (letters) → review.

31. **(R29, R104–R109, R111, R112) Global adjustments on every customer type, with XSD
    validation.** Common setup for tests 31–40: `T18` = `tax_18_sale` (indicator 1),
    `EX` = `tax_0_sale` (indicator 4), and `T16` = a sale tax the test creates, "ITBIS
    16 % prueba", 16 %, percent, billing indicator 2. Partners: A = "Comprador Ficticio
    SRL", RNC `199009002`; C = "Consumidor Ficticio", no tax ID; G = "Ministerio
    Ficticio", RNC `199009005`, fiscal position `position_gov`; E = "Embajada Ficticia",
    RNC `199009006`, the special-regime fiscal position. Products: `DESC` "Descuento",
    service, adjustment kind discount; `CARGO` "Cargo por empaque", service, adjustment
    kind surcharge. A line "with the wizard marker" is created directly with
    `extra_tax_data` = `{"computation_key": "global_discount,1"}`, exactly as
    Community's sales-order wizard leaves it on the invoice (the test does not install
    `sale`). Issue date 15-06-2026, DOP, unless stated. Line set **M**, in sequence
    order:

    | #   | Label                  | Qty | Unit price | Tax | Marker / product |
    | --- | ---------------------- | --- | ---------- | --- | ---------------- |
    | 1   | Resma de papel         | 10  | 100.00     | T18 | (goods)          |
    | 2   | Calculadora            | 2   | 250.00     | T16 | (goods)          |
    | 3   | Libro escolar          | 4   | 50.00      | EX  | (goods)          |
    | 4   | Descuento de temporada | 1   | −100.00    | T18 | wizard marker    |
    | 5   | Descuento de temporada | 1   | −50.00     | T16 | wizard marker    |
    | 6   | Descuento de temporada | 1   | −20.00     | EX  | wizard marker    |
    | 7   | Cargo por empaque      | 1   | 60.00      | T18 | `CARGO`          |

    Post M as: a type-31 invoice to A; a type-32 invoice to C; a type-33 debit note to A
    with `debit_origin_id` = that type-31 invoice; a type-34 full reversal of that
    type-31 invoice (Community's reversal wizard, which copies lines 4–6 with their
    marker); and a type-45 invoice to G. Each of the five XMLs has: three `Item`s
    (`NumeroLinea` 1–3, lines 1–3 only); `IndicadorMontoGravado` 0; and this
    `DescuentosORecargos`:

    | `NumeroLinea` | `TipoAjuste` | `DescripcionDescuentooRecargo` | `TipoValor` | `ValorDescuentooRecargo` | `MontoDescuentooRecargo` | `IndicadorFacturacionDescuentooRecargo` |
    | ------------- | ------------ | ------------------------------ | ----------- | ------------------------ | ------------------------ | --------------------------------------- |
    | 1             | D            | Descuento de temporada         | $           | (none)                   | 100.00                   | 1                                       |
    | 2             | D            | Descuento de temporada         | $           | (none)                   | 50.00                    | 2                                       |
    | 3             | D            | Descuento de temporada         | $           | (none)                   | 20.00                    | 4                                       |
    | 4             | R            | Cargo por empaque              | $           | (none)                   | 60.00                    | 1                                       |

    No entry has `IndicadorNorma1007` or `MontoDescuentooRecargoOtraMoneda`. Totals:
    `MontoGravadoTotal` 1410.00, `MontoGravadoI1` 960.00, `MontoGravadoI2` 450.00,
    `MontoExento` 180.00, `ITBIS1` 18, `ITBIS2` 16, `TotalITBIS` 244.80, `TotalITBIS1`
    172.80, `TotalITBIS2` 72.00, `MontoTotal` 1834.80, which equals the move's
    `amount_total`. The 33 and 34 also carry `InformacionReferencia` with
    `NCFModificado` = the 31's e-NCF and `CodigoModificacion` 3 (33) or 1 (34); the 34
    has `IndicadorNotaCredito` 0. The 32 is under the threshold, so its RFCE is built.
    The RFCE has `MontoGravadoTotal` 1410.00, `MontoGravadoI1` 960.00, `MontoGravadoI2`
    450.00, `MontoExento` 180.00, `TotalITBIS` 244.80 and `MontoTotal` 1834.80, and no
    adjustment section (its XSD has none).

    Type 44 (E) uses line set **M44**: lines 1–3 of M with tax `EX`, a line "Descuento
    de temporada" 1 × −170.00 `EX` with the wizard marker, and line 7 with tax `EX`.
    Expected: entries (1, D, `$`, 170.00, indicator 4) and (2, R, `$`, 60.00, indicator
    4), neither with `ValorDescuentooRecargo`; `MontoExento` 1590.00, `MontoTotal`
    1590.00; no `IndicadorMontoGravado` and no ITBIS totals.

    All six e-CF validate against their shipped XSDs, and the RFCE against the RFCE XSD.
    The spec writer built these six documents by hand, with the values above, and
    validated them against `specs/l10n_do_ecf/xsd` with `lxml` (dummy signature).

32. **(R108, R113) One indicator: amount, not percentage.** Type 31 to A: "Silla" 4 ×
    250.00 `T18`; "Mesa" 1 × 500.00 `T18`; "Descuento 10%" 1 × −150.00 `T18` with the
    wizard marker. Expected: one entry with `TipoAjuste` D,
    `DescripcionDescuentooRecargo` "Descuento 10%", `TipoValor` `$`, no
    `ValorDescuentooRecargo`, `MontoDescuentooRecargo` 150.00 and indicator 1;
    `MontoGravadoTotal` and `MontoGravadoI1` 1350.00, `TotalITBIS1` 243.00, `MontoTotal`
    1593.00. The PDF text contains "Descuento 10%", "ITBIS 18 %" and "-150.00". The XML
    validates.
33. **(R104, R105, R109) Surcharge on a consumer invoice.** Type 32 to C: "Almuerzo
    ejecutivo" 2 × 400.00 `T18`; product "Cargo por entrega" (kind surcharge), label
    "Cargo por entrega a domicilio", 1 × 50.00 `T18`. Expected: one entry R, `$`, 50.00,
    indicator 1, description "Cargo por entrega a domicilio"; `MontoGravadoI1` 850.00,
    `TotalITBIS1` 153.00, `MontoTotal` 1003.00. The RFCE carries `MontoGravadoTotal`
    850.00, `MontoGravadoI1` 850.00, `TotalITBIS1` 153.00, `MontoTotal` 1003.00. Both
    validate.
34. **(R108, R109, R113) Government invoice: two adjustments, amounts only.** Type 45 to
    G: "Computadora portátil" 2 × 30,000.00 `T18` (goods); "Capacitación" 1 × 5,000.00
    `EX` (service); "Descuento institucional" −3,000.00 `T18` and −250.00 `EX`, both
    with marker `global_discount,9`, sequence 20; `CARGO` labelled "Cargo por
    instalación", 1 × 1,000.00 `T18`, sequence 30. Expected entries: (1, D, `$`,
    3000.00, indicator 1), (2, D, `$`, 250.00, indicator 4), (3, R, `$`, 1000.00,
    indicator 1), none with `ValorDescuentooRecargo` (no item carries an additional-tax
    code). Totals: `MontoGravadoTotal` and `MontoGravadoI1` 58000.00, `MontoExento`
    4750.00, `TotalITBIS1` 10440.00, `MontoTotal` 73190.00. The PDF lists the three
    entries with their amounts, discounts shown negative (R113). The XML validates.
35. **(R108, R109, R34) Foreign currency.** USD invoice to A, rate 60.5000 DOP per USD:
    "Licencia anual" 1 × 100.00 USD `T18` (service); "Descuento 10%" 1 × −10.00 USD
    `T18` with the wizard marker. Expected: `MontoItem` 6050.00; entry D, `$`,
    `MontoDescuentooRecargo` 605.00, `MontoDescuentooRecargoOtraMoneda` 10.00, indicator
    1; `MontoGravadoI1` 5445.00, `TotalITBIS1` 980.10, `MontoTotal` 6425.10;
    `OtraMoneda`: `MontoGravadoTotalOtraMoneda` and `MontoGravado1OtraMoneda` 90.00,
    `TotalITBISOtraMoneda` and `TotalITBIS1OtraMoneda` 16.20, `MontoTotalOtraMoneda`
    106.20. The XML validates.
36. **(R33, R109) Tax-included prices.** A copy of `tax_18_sale` with "included in
    price", billing indicator 1. Type 31 to A: "Abanico" 1 × 1,180.00 with that tax;
    `DESC` 1 × −118.00 with that tax. Expected: `IndicadorMontoGravado` 0,
    `PrecioUnitarioItem` 1000.00, `MontoItem` 1000.00; entry D, `$`, 100.00, indicator
    1; `MontoGravadoI1` 900.00, `TotalITBIS1` 162.00, `MontoTotal` 1062.00. These are
    the same figures as receiver test 17(e), here sent tax-excluded. The XML validates.
37. **(R114) Line surcharge.** Type 31 to A: "Servicio urgente" 5 × 200.00 `T18`, line
    discount −10 %. Expected: no `DescuentoMonto`; `RecargoMonto` 100.00; one
    `SubRecargo` with `TipoSubRecargo` `%`, `SubRecargoPorcentaje` 10.00,
    `MontoSubRecargo` 100.00; `MontoItem` 1100.00; `TotalITBIS1` 198.00; `MontoTotal`
    1298.00. The XML validates. A type-43 bill with a line 1 × 500.00 `EX` and line
    discount −10 % → posting refused.
38. **(R29, R104–R109) Refusals.** Base: type 31 to A with "Resma de papel" 10 × 100.00
    `T18`. Each variant is posted on its own. "Refused" means posting fails with a
    message naming the offending line (or type), no e-NCF is consumed, and no XML is
    stored.
    1. Plain line "Devolución" 1 × −50.00 `T18`, product without adjustment kind, no
       marker → refused; the message mentions a discount product, a line discount and a
       credit note.
    2. `DESC` 1 × +50.00 `T18` → refused (a discount must be negative). `CARGO` 1 ×
       −50.00 `T18` → refused.
    3. `DESC` 1 × −50.00 `EX` → refused: no exempt item.
    4. `DESC` 1 × −1,200.00 `T18` → refused: `MontoGravadoI1` would be −200.00.
    5. `DESC` 1 × −50.00 with taxes `T18` and an ITBIS withholding tax (withholding kind
       "ITBIS withheld") → refused.
    6. 21 `DESC` lines of 1 × −1.00 `T18` each → refused (21 entries). With 20 such
       lines → posted; 20 entries numbered 1–20, each D, `$`, 1.00, indicator 1;
       `MontoGravadoI1` 980.00; the XML validates.
    7. Type-43 bill with a line 1 × 500.00 `EX` and `DESC` 1 × −50.00 `EX` → refused,
       naming type 43. The same on a type-47 bill → refused, naming type 47.
    8. Type-44 invoice to E with a line 1 × 1,000.00 `EX` and `DESC` 1 × −50.00 `T18` →
       refused (44 requires indicator 4).
    9. A line with the wizard marker whose product is `CARGO` → refused as
       contradictory.
    10. (R108 as settled in Q28: a percentage exists only when the indicator's items
        carry different additional-tax codes.) Items "Item con propina" 1 × 1.00 `T18`
        with the legal tip (code 001) and "Item sin propina" 1 × 1.00 `T18`, plus
        `CARGO` "Cargo enorme" 1 × 20.00 `T18` → refused (1000.00 % exceeds 999.99). The
        same two items at 1,000.00 and 100.00, plus `DESC` "Descuento minimo" 1 × −0.04
        `T18` → refused (0.0036 % rounds to 0.00). Control: items 1 × 1,000.00 `T18` and
        1 × 1.00 `EX` plus `CARGO` 1 × 20.00 `EX` carry no additional-tax code, so the
        entry is an amount (R, `$`, 20.00, indicator 4) and nothing is refused.
    11. A type-34 credit note with modification code 2 that has a `DESC` line −10.00
        `T18` → refused.
    12. `DESC` 1 × 0.00 `T18` → posted; the XML has no `DescuentosORecargos` element.
39. **(R108, R25) Order and description.** Type 31 to A: "Resma de papel" 10 × 100.00
    `T18`, sequence 1; `DESC` labelled "Descuento por pronto pago acordado con el
    cliente en junio" (58 characters), 1 × −10.00 `T18`, sequence 10; `CARGO` labelled
    "Flete", 1 × 30.00 `T18`, sequence 5. Expected: entry 1 is R "Flete" 30.00; entry 2
    is D with description "Descuento por pronto pago acordado con el cli" (45
    characters) and 10.00; `MontoGravadoI1` 1020.00, `TotalITBIS1` 183.60, `MontoTotal`
    1203.60.
40. **(R112) Round trip through the receiver.** In a database where
    `l10n_do_ecf_receiver` is also installed, the signed XML of the type-31 document of
    test 31 and of tests 34, 35 and 36 is given to the receiver's bill builder (receiver
    R33–R45) as a document received by a company whose RNC is the document's
    `RNCComprador`, with the default purchase-tax mapping (receiver R36). Expected: no
    review reason `totals_mismatch`. For test 31's 31, the bill has discount lines
    −100.00 "18% ITBIS", −50.00 "16% ITBIS", −20.00 "ITBIS Exempt" and +60.00 "18%
    ITBIS"; untaxed 1590.00, tax 244.80, total 1834.80. For test 34, discount and
    surcharge lines −3,000.00 and +1,000.00 "18% ITBIS" and −250.00 "ITBIS Exempt";
    untaxed 62750.00, tax 10440.00, total 73190.00. When the receiver is not installed,
    the test is skipped with a message saying so. The PR then reports it as not run (see
    Q31).

**Notes and references (tests 41–50).** Common setup: the pre-certification ranges of
R93 (so 33, 41, 43 and 47 expire 31-12-2028). The fake DGII server accepts every
document (code 1) unless a case says otherwise. Taxes: `P18` = `tax_18_purch_serv`
(indicator 1); `PEX` = `tax_0_purch` (indicator 4); `RIT` = `ret_100_tax_nonformal`
(withholding kind ITBIS, −18 %); `RISR` = `ret_15_income_person` (withholding kind ISR,
−15 %); `R27` = `ret_27_income_remittance` (withholding kind ISR, −27 %); `T18` and `EX`
as in test 31. Partners: S = "Juan Pérez Ficticio", cédula `99920000002`, fiscal
position `position_nonformal`; F = "Foreign Consulting LLC", country United States,
`vat` `US123456789`, fiscal position `position_exterior`; P = "Peaje Ficticio", no tax
ID; U = "Suplidor Uno SRL", RNC `199009002`, no fiscal position; A and C as in test 31.
Documents:

- **B41**: vendor bill to S, type 41, dated 03-08-2026, one service line "Servicio de
  jardinería" 1 × 10,000.00 with `P18`, `RIT` and `RISR` → `E410000000001`, `MontoTotal`
  11800.00, `TotalITBISRetenido` 1800.00, `TotalISRRetencion` 1500.00 (Odoo
  `amount_total` 8,500.00).
- **B43**: vendor bill to P, type 43 chosen by hand, dated 05-08-2026: "Peaje autopista"
  4 × 100.00 `PEX`; "Parqueo" 1 × 150.00 `PEX` (both services) → `E430000000001`,
  `MontoExento` and `MontoTotal` 550.00.
- **B47**: vendor bill to F, type 47, dated 03-08-2026: "Consultoría remota" (service) 1
  × 50,000.00 `PEX` with `R27` → `E470000000001`, `MontoTotal` 50000.00,
  `MontoISRRetenido` 13500.00.

Every expected e-CF below was written by the spec writer with these values and validated
with `lxml` against `specs/l10n_do_ecf/xsd` (types 33 and 34 against DGII's files, type
31 against the patched copy, with a placeholder `Signature`): all valid.

41. **(R8, R115–R118, R117.1, R120, R123, R125) Credit note on a purchase (41).**
    Reverse B41 with Community's wizard, date 20-08-2026, reason "Servicio no prestado",
    button _Reverse_. The draft `in_refund` has type 34, partner S, the line with `P18`,
    `RIT` and `RISR`, and modification code 1. Post → `E340000000001`. The XML has:
    `IndicadorNotaCredito` 0 (17 days); `IndicadorMontoGravado` 0; `TipoIngresos` 01;
    `TipoPago` 1; no `FechaVencimientoSecuencia`; `Comprador` with exactly
    `RNCComprador` 99920000002 and `RazonSocialComprador` "Juan Pérez Ficticio"; no
    `CodigoVendedor`; one `Item` with `IndicadorFacturacion` 1, `Retencion` (1, 1800.00,
    1500.00), `IndicadorBienoServicio` 2, `MontoItem` 10000.00; `MontoGravadoI1`
    10000.00, `TotalITBIS1` 1800.00, `MontoTotal` 11800.00, `TotalITBISRetenido`
    1800.00, `TotalISRRetencion` 1500.00; `InformacionReferencia` = (`E410000000001`,
    `03-08-2026`, 1, "Servicio no prestado"). It validates against XSD-34. Nothing is
    posted to any buyer URL and no directory call is made.
42. **(R115, R117.3, R118, R120) Debit note on a purchase (41).** Debit-note wizard on
    B41, date 25-08-2026, reason "Trabajo adicional", "Copy Lines" not ticked; the user
    adds "Materiales adicionales" (service) 1 × 2,000.00 with `P18`, `RIT`, `RISR`. Post
    → `E330000000001` with `FechaVencimientoSecuencia` 31-12-2028, no
    `IndicadorNotaCredito`, the same `Comprador` as test 41, `Retencion` (1, 360.00,
    300.00), `MontoGravadoI1` 2000.00, `TotalITBIS1` 360.00, `MontoTotal` 2360.00,
    `TotalITBISRetenido` 360.00, `TotalISRRetencion` 300.00, reference (`E410000000001`,
    `03-08-2026`, 3, "Trabajo adicional"). Validates against XSD-33. The same debit note
    with code 1 or 2 set by the user → refused, naming type 33 and the code.
43. **(R115, R118, R120, R125) Notes on minor expenses (43).**
    1. Reverse B43 dated 10-08-2026 and delete the "Peaje autopista" line from the
       draft. Default code 3. Post → `E340000000001`: no `Comprador` element,
       `IndicadorNotaCredito` 0, no `IndicadorMontoGravado`, one `Item` "Parqueo" with
       `IndicadorFacturacion` 4, `MontoExento` and `MontoTotal` 150.00, reference
       (`E430000000001`, `05-08-2026`, 3). Validates.
    2. A second reversal of B43 dated 11-08-2026, both lines kept, code 1 → refused: the
       open balance is 400.00 and the note is 550.00 (both amounts in the message).
       Delete "Parqueo" from it → default code 1, post → `E340000000002` with
       `MontoTotal` 400.00 and code 1. Validates. A third credit note on B43 of 1 ×
       10.00 → refused (open balance 0.00).
    3. Debit-note wizard on B43, 12-08-2026, line "Peaje autopista" 1 × 100.00 `PEX` →
       `E330000000001`, no `Comprador`, `MontoExento` 100.00, code 3, validates against
       XSD-33.
    4. Refused, each naming the line and base type 43: a credit note on B43 whose line
       has `P18`; one with a `DESC` line (test 31's discount product) of −10.00 `PEX`;
       one with a line discount of 10 %.
44. **(R115, R118, R123) Notes on a payment abroad (47).**
    1. Reverse B47 dated 15-09-2026 (43 days), keep the line and set its quantity to 1
       and price to 10,000.00 → code 3, post → `E340000000001` with
       `IndicadorNotaCredito` 1, `Comprador` with exactly `IdentificadorExtranjero`
       US123456789 and `RazonSocialComprador` "Foreign Consulting LLC", one `Item` with
       `IndicadorFacturacion` 4, `IndicadorBienoServicio` 2 and `Retencion` (1, no
       `MontoITBISRetenido`, `MontoISRRetenido` 2700.00), `MontoExento` and `MontoTotal`
       10000.00, `TotalISRRetencion` 2700.00. Validates. Its QR URL has no
       `RncComprador`.
    2. Debit note on B47, 20-08-2026, "Consultoría remota" 1 × 5,000.00 `PEX` with `R27`
       → `E330000000001`, same `Comprador`, `MontoISRRetenido` 1350.00, `MontoTotal`
       5000.00. Validates.
    3. A credit note on B47 whose line has no ISR withholding tax → refused (base 47
       needs ISR on every line).
45. **(R123, R124, R120) The 30-day rule.** Type-31 invoice to A dated 01-06-2026,
    "Resma de papel" 10 × 100.00 `T18` → `E310000000001`, `MontoTotal` 1180.00.
    1. Reverse dated 01-07-2026 (30 days) → the line keeps `T18`; code 1;
       `IndicadorNotaCredito` 0; `MontoGravadoI1` 1000.00, `TotalITBIS1` 180.00,
       `MontoTotal` 1180.00. Validates.
    2. Instead, reverse dated 02-07-2026 (31 days) → the draft line has no ITBIS tax and
       price 100.00; the chatter lists the change; code 3. Post → `IndicadorNotaCredito`
       1, no `IndicadorMontoGravado`, `Item` with `IndicadorFacturacion` 4 and
       `MontoItem` 1000.00, `MontoExento` and `MontoTotal` 1000.00, no ITBIS totals.
       Validates.
    3. On the draft of case 2, put `T18` back on the line and post → refused; the
       message names the line, 01-06-2026 and 02-07-2026. Setting code 1 on the draft of
       case 2 → refused (open balance 1180.00, note 1000.00).
    4. Price-included variant: invoice to A dated 01-06-2026 with "Abanico" 1 × 1,180.00
       and test 36's tax-included 18 % tax. Reverse dated 15-07-2026 → the draft line
       has no tax and unit price 1000.00; the XML has `MontoExento` 1000.00.
46. **(R116, R115, R130) Received notes stay received.** Bill from U, no e-CF type,
    dated 03-08-2026, one goods line "Papel" 1 × 1,000.00 `P18`. Reverse it → the
    `in_refund` has no e-CF type and the type field offers none. Post it → posted, no
    e-NCF, no e-CF document, nothing sent. Debit note on the same bill → no e-CF type,
    posts. A vendor credit note to U entered by hand without type → posts. A vendor
    credit note to U entered by hand with type 34 and modified NCF `E310000000077`, date
    01-08-2026, code 3 → refused (an own vendor-side note may modify only 41, 43 and
    47). A customer credit note to S with modified NCF `E410000000001`, date 03-08-2026,
    code 3 → refused (a customer note cannot modify a purchase document).
47. **(R115, R119, R121, R122, R117.4) References.**
    1. B41 variant whose e-CF the fake server rejects (code 2): a credit note created
       from it → posting refused (modified document rejected).
    2. A draft reversal of B41 whose partner is changed to P → refused, naming S and P.
    3. Type-31 invoice to A, accepted, then a full credit note on it → `E34…`. Reverse
       that credit note with Community's wizard → an `out_invoice` with type 31 and no
       `InformacionReferencia` in its XML. The debit-note wizard on that credit note →
       posting refused (a 33 cannot modify a 34).
    4. Debit note to A on a type-31 invoice → `E33…`; a credit note created from that
       debit note → type 34 with `NCFModificado` = the debit note's e-NCF and buyer data
       as for a 31. Validates.
    5. Customer credit note to A entered by hand: modified NCF `B0100000456`, date
       10-01-2026, code 3, RNC of the original issuer `199009099`, dated 15-08-2026, one
       line "Ajuste de precio" (service) 1 × 500.00 `EX` → `InformacionReferencia` =
       (`B0100000456`, `199009099`, `10-01-2026`, 3) and `IndicadorNotaCredito` 1.
       Validates. With RNC `13100009` (8 digits) → refused; with `199009001` (the
       company's) → refused; on a credit note created from an invoice in Odoo → refused.
       Modified date 16-08-2026 (after the note) → refused.
    6. Code 4 or code 5 on any credit note → refused.
48. **(R125) Credited total uses `MontoTotal`, not Odoo's net total.** Credit note 1 on
    B41: "Servicio de jardinería" 1 × 6,000.00 with `P18`, `RIT`, `RISR` → `MontoTotal`
    7080.00 (Odoo `amount_total` 5,100.00), code 3, posted. Credit note 2: 1 × 5,000.00
    with the same taxes → `MontoTotal` 5900.00 (net 4,250.00) → refused: 7,080.00 +
    5,900.00 = 12,980.00 exceeds 11,800.00, although the net totals add up to only
    9,350.00. Credit note 2 with 1 × 4,000.00 instead → `MontoTotal` 4720.00, equal to
    the open balance → default code 1, posted.
49. **(R126, R127, R80) Code 5.** Type-32 invoice to C dated 10-08-2026, "Almuerzo
    ejecutivo" (service) 2 × 400.00 `T18` → `E320000000001`, `MontoTotal` 944.00, RFCE
    accepted. On 12-08-2026, reversal wizard, "Issue a tax-credit invoice for this sale"
    with buyer A, _Reverse and Create Invoice_. Expected:
    1. the credit note is posted → `E340000000001` with reference (`E320000000001`,
       `10-08-2026`, 1, "Sustituida por factura de crédito fiscal"),
       `IndicadorNotaCredito` 0, `MontoTotal` 944.00, no `RNCComprador`. Validates;
    2. a draft invoice to A, type 31, the same line, reference (`E320000000001`,
       `10-08-2026`, 5). Post → `E310000000001`: `InformacionReferencia` with
       `NCFModificado`, `FechaNCFModificado`, `CodigoModificacion` 5 and no
       `RazonModificacion`; `MontoTotal` 944.00. Validates against the patched XSD-31.
       Its PDF shows "E320000000001" and "Referencia a factura de consumo electrónica";
    3. refused: a second type-31 invoice with code 5 on `E320000000001`; code 5 on a
       type-32 invoice; a type-31 invoice with code 5 referencing `E310000000001`; a
       type-31 invoice with code 5 on a second accepted 32 that has no credit note; one
       with `FechaNCFModificado` 11-08-2026 for `E320000000001`;
    4. a type-31 invoice to A, entered by hand with code 5, modified NCF `B0200000123`
       (not in Odoo), date 05-08-2026 → posted; its XML carries that reference.
50. **(R117.2, R80, R128) Void and issue again, and the PDF.** On B41, the reversal
    wizard dated 20-08-2026 with _Reverse and Create Invoice_ → the credit note is
    posted at once as `E340000000001` with code 1 and reconciled with B41. The draft
    copy is a vendor bill to S of type 41; posting it gives `E410000000002`, with no
    `InformacionReferencia`. The PDF of `E340000000001` contains "E410000000001" and
    "Anula el NCF modificado". The PDF of test 44.1's note contains "Foreign Consulting
    LLC", "US123456789" and the 30-day text of R80. The PDF of test 43.1's note has no
    buyer block.

**Down payments (tests 51–55).** Common setup: taxes `T18` and `EX`, partners A, C and
E, and products `DESC` and `CARGO`, all as in test 31. The pre-certification ranges of
R93 apply, unused, so the first number of each type ends in 1. The fake DGII server
accepts every document unless a case says otherwise. Every invoice is due on its own
date (`TipoPago` 1). A line "with down-payment marker _n_" is created with
`extra_tax_data` = `{"computation_key": "down_payment,n"}`, as Community's invoicing
wizard leaves it. Tests 51, 53, 54 and 55 do not use `sale`, and their deduction lines
are typed directly (without `sale_line_ids`, so R134 finds no deposit invoice): quantity
−1 and a positive unit price, as Community writes them. Tests 51–55 use the default
down-payment settings (R139). Tests 56–60 change them as each step says. Documents:

- **D**: type-31 invoice to A dated 01-06-2026: "Anticipo 30%" 1 × 3,000.00 `T18` and
  "Anticipo 30%" 1 × 300.00 `EX`, both with down-payment marker 7.
- **B**: type-31 invoice to A dated 20-07-2026, 49 days after D. In sequence order:
  "Escritorio" (goods) 2 × 5,000.00 `T18`; "Instalación" (service) 1 × 1,000.00 `EX`; a
  section line "Anticipos"; "Anticipo 30%" −1 × 3,000.00 `T18` with down-payment marker
  7; "Anticipo 30%" −1 × 300.00 `EX` with down-payment marker 7.

The spec writer wrote by hand the e-CF expected in 51.1–51.5, 53.1, 53.2 and 54.4, and
the RFCE of 51.5. All were validated with `lxml` against `specs/l10n_do_ecf/xsd`
(patched copies for type 31 and the RFCE, DGII's files otherwise), with a placeholder
`Signature`, and all are valid. A control with the deduction written as a negative
`Item` was rejected by the type-31 XSD.

51. **(R31, R109, R111, R131, R132) Deposit and balance.**
    1. Post D → `E310000000001`. Its XML has two `Item`s: (1, indicator 1, `MontoItem`
       3000.00) and (2, indicator 4, 300.00). It has no `DescuentosORecargos`.
       `MontoGravadoI1` 3000.00, `MontoExento` 300.00, `TotalITBIS1` 540.00,
       `MontoTotal` 3840.00.
    2. Post B → `E310000000002`. Its XML has two `Item`s: (1, indicator 1,
       `IndicadorBienoServicio` 1, `CantidadItem` 2, `PrecioUnitarioItem` 5000.00,
       `MontoItem` 10000.00) and (2, indicator 4, `IndicadorBienoServicio` 2, 1000.00).
       Its `DescuentosORecargos` is:

       | `NumeroLinea` | `TipoAjuste` | `DescripcionDescuentooRecargo` | `TipoValor` | `ValorDescuentooRecargo` | `MontoDescuentooRecargo` | `IndicadorFacturacionDescuentooRecargo` |
       | ------------- | ------------ | ------------------------------ | ----------- | ------------------------ | ------------------------ | --------------------------------------- |
       | 1             | D            | Anticipo 30%                   | $           | (none)                   | 3000.00                  | 1                                       |
       | 2             | D            | Anticipo 30%                   | $           | (none)                   | 300.00                   | 4                                       |

       Totals: `IndicadorMontoGravado` 0, `MontoGravadoTotal` and `MontoGravadoI1`
       7000.00, `MontoExento` 700.00, `ITBIS1` 18, `TotalITBIS` and `TotalITBIS1`
       1260.00, `MontoTotal` 8960.00, which equals B's `amount_total`. There is no
       `MontoAvancePago` and no `ValorPagar`. Together, D and B declare 12,800.00 and an
       ITBIS of 1,800.00, which is 18 % of 10,000.00.

    3. _Two down payments._ B, but its deductions are "Anticipo 10%" −1 × 1,000.00 `T18`
       and −1 × 100.00 `EX` with marker 7, then "Anticipo 20%" −1 × 2,000.00 `T18` and
       −1 × 200.00 `EX` with marker 8. Entries: (1, D, "Anticipo 10%", 1000.00, 1), (2,
       D, "Anticipo 10%", 100.00, 4), (3, D, "Anticipo 20%", 2000.00, 1), (4, D,
       "Anticipo 20%", 200.00, 4). The totals are as in 51.2.
    4. _With a global discount._ B plus "Descuento de temporada" 1 × −500.00 `T18` with
       the wizard marker, placed before the section line. Entries: (1, D, "Descuento de
       temporada", 500.00, 1), (2, D, "Anticipo 30%", 3000.00, 1), (3, D, "Anticipo
       30%", 300.00, 4). `MontoGravadoI1` 6500.00, `TotalITBIS1` 1170.00, `MontoExento`
       700.00, `MontoTotal` 8370.00.
    5. _Consumer invoices._ D and B posted as type 32 to C → `E320000000001` and
       `E320000000002`. Both are under the threshold, so RFCE are built. B's full XML
       has the entries of 51.2, and its RFCE has `MontoGravadoTotal` and
       `MontoGravadoI1` 7000.00, `MontoExento` 700.00, `TotalITBIS` and `TotalITBIS1`
       1260.00, and `MontoTotal` 8960.00.
    6. _Product kind ignored._ B with `CARGO` as the product of both deduction lines →
       posted. The XML is as in 51.2; the lines are not refused as contradictory.
    7. _Zero deduction._ B plus "Anticipo" −1 × 0.00 `T18` with marker 9 → posted. The
       XML is as in 51.2.
    8. _Round trip._ When `l10n_do_ecf_receiver` is installed, B's signed XML given to
       the receiver's bill builder as in test 40 gives no `totals_mismatch`. The bill
       has untaxed 7700.00, tax 1260.00 and total 8960.00. When the receiver is absent,
       this step is skipped with a message (Q31).

52. **(R131–R134, R138) Through the sales order.** This test runs only when `sale` is
    installed. Otherwise it is skipped with a message, and the PR reports it as not run
    (Q42). A sales order to A for "Escritorio" 2 × 5,000.00 `T18` and "Instalación" 1 ×
    1,000.00 `EX` is confirmed.
    1. Community's invoicing wizard, down payment of 30 % → a deposit invoice with two
       lines, `is_downpayment` set, subtotals 3,000.00 (`T18`) and 300.00 (`EX`). Dated
       01-06-2026, type 31, posted → `E310000000001`. The XML is as in 51.1, and each
       `NombreItem` is the first line of the line's label.
    2. The wizard again, regular invoice with down payments deducted → a draft with the
       two order lines and two deduction lines. Dated 20-07-2026, type 31, posted →
       `E310000000002`, `amount_total` 8,960.00. The XML is as in 51.2, except that both
       entries have the description "Anticipo E310000000001".
    3. On a second, identical order: a 30 % deposit invoice left in draft, then the
       balance invoice posted → refused, naming the draft deposit invoice (R134.1).
    4. The same, with the deposit invoice posted but answered with code 2 (rejected) by
       the fake server → posting the balance invoice is refused, naming the deposit's
       e-NCF and its state (R134.3). With the deposit still `to_send` because the fake
       server is unreachable, the balance invoice is posted.
    5. The same, with the deposit invoice's partner changed to "Otro Comprador SRL", RNC
       `199009037`, before posting it → posting the balance invoice to A is refused,
       naming both partners (R134.2).
53. **(R123–R125, R135) Credit notes on a balance invoice.** B of 51.2, posted as
    `E310000000002`.
    1. Community's reversal wizard, dated 10-08-2026 (21 days), _Reverse_ → a type-34
       note with code 1, posted as `E340000000001`. Its XML has `IndicadorNotaCredito`
       0, `InformacionReferencia` (`E310000000002`, 20-07-2026, code 1), and the items,
       entries and totals of 51.2: `MontoTotal` 8960.00, which equals the open balance.
    2. Instead, the reversal dated 25-08-2026 (36 days) → the draft loses `T18` on
       "Escritorio" and on the `T18` deduction (R124), and one chatter line lists both
       lines. The code is 3. Posting gives a 34 with `IndicadorNotaCredito` 1. Both
       items are indicator 4 (10000.00 and 1000.00). There is one entry, (1, D,
       "Anticipo 30%", `$`, 3300.00, 4), because both deductions now share an indicator.
       `MontoExento` and `MontoTotal` are 7700.00. There are no ITBIS totals and no
       `IndicadorMontoGravado`.
54. **(R107, R133, R136) Refusals.** "Refused" means what it means in test 38. Each
    variant changes B of 51.2 and is posted on its own.
    1. The `T18` deduction is −1 × 12,000.00 → refused, because `MontoGravadoI1` would
       be −2000.00. The message names the line, says that the down payment is larger
       than the remaining items with ITBIS 18 %, and points to a credit note on the
       deposit invoice.
    2. Without "Instalación" → refused: the `EX` deduction has no exempt item.
    3. The `T18` deduction also carries an ITBIS withholding tax (withholding kind
       "ITBIS withheld") → refused (Q41).
    4. A type-44 invoice to E with "Servicio de mantenimiento" (service) 1 × 5,000.00
       `EX` and "Anticipo 20%" −1 × 1,000.00 `T18` with marker 7 → refused, because 44
       requires indicator 4. With `EX` on the deduction instead, it is posted with the
       entry (1, D, "Anticipo 20%", `$`, 1000.00, 4), and `MontoExento` and `MontoTotal`
       are 4000.00.
    5. A type-43 bill with "Peaje autopista" 1 × 500.00 `EX` and a deduction −1 × 50.00
       `EX` with marker 7 → refused, naming type 43.
    6. A type-34 credit note to A dated 20-06-2026, referencing D (`E310000000001`, code
       3), with "Escritorio" −1 × 1,000.00 `T18` and "Anticipo 30%" 1 × 3,000.00 `T18`
       with marker 7. This is the shape Community gives a final invoice it has switched
       to a credit note. It is refused, naming "Escritorio", and the message points to
       crediting the deposit invoice (R136).
55. **(R137) Printed representation.** B's PDF lists, between the items and the totals,
    "Anticipo 30%" twice: once with "ITBIS 18 %" and the amount −3,000.00, and once with
    "Exento" and −300.00. The taxable subtotal shown is 7,000.00, and the exempt
    subtotal 700.00.
56. **(R139–R142) Advance payment.** The company's deduction mode is `advance`; the
    other settings keep their defaults. D and B are those of the common setup.
    1. Post D → `E310000000001`. Its XML is as in 51.1. Its e-CF document records no
       deduction mode (R142).
    2. Post B → `E310000000002`. Its XML has the two `Item`s of 51.2: (1, indicator 1,
       `IndicadorBienoServicio` 1, `CantidadItem` 2, `PrecioUnitarioItem` 5000.00,
       `MontoItem` 10000.00) and (2, indicator 4, `IndicadorBienoServicio` 2, 1000.00).
       It has no `DescuentosORecargos`. Totals: `IndicadorMontoGravado` 0,
       `MontoGravadoTotal` and `MontoGravadoI1` 10000.00, `MontoExento` 1000.00,
       `ITBIS1` 18, `TotalITBIS` and `TotalITBIS1` 1800.00, `MontoTotal` 12800.00,
       `MontoAvancePago` 3840.00 (3,000.00 + 540.00 + 300.00), `ValorPagar` 8960.00,
       which equals B's `amount_total`. There is no `MontoPeriodo` and no
       `SaldoAnterior`. B's e-CF document records `advance`.
    3. _With a global discount._ B plus "Descuento de temporada" 1 × −500.00 `T18` with
       the wizard marker, placed before the section line. One entry: (1, D, "Descuento
       de temporada", `$`, 500.00, 1). `MontoGravadoTotal` and `MontoGravadoI1` 9500.00,
       `MontoExento` 1000.00, `TotalITBIS1` 1710.00, `MontoTotal` 12210.00,
       `MontoAvancePago` 3840.00, `ValorPagar` 8370.00, which equals `amount_total`.
    4. _No refusal below zero._ B with the `EX` deduction −1 × 1,500.00 instead of
       −300.00 → posted. `MontoExento` 1000.00, `MontoTotal` 12800.00, `MontoAvancePago`
       5040.00, `ValorPagar` 7760.00, which equals `amount_total`. The same move under
       the default `discount` is refused, because `MontoExento` would be −500.00 (R133).
    5. _Refusals that stay._ Variants 54.2 (no exempt item for the `EX` deduction) and
       54.3 (withholding tax on the deduction) are refused as in test 54. B with the
       `T18` deduction −1 × 12,000.00 (total −1,660.00) is refused: the move stays in
       draft and no number is taken (R141.3, or Community's own refusal of a negative
       total, whichever comes first).
    6. _Consumer invoices._ D and B posted as type 32 to C → `E320000000001` and
       `E320000000002`. B's full XML has the items and totals of 56.2. Its RFCE has
       `MontoGravadoTotal` and `MontoGravadoI1` 10000.00, `MontoExento` 1000.00,
       `TotalITBIS` and `TotalITBIS1` 1800.00, `MontoTotal` 12800.00, and no element for
       the advance.
    7. _The RFCE threshold._ A type-32 invoice to C dated 20-07-2026: "Escritorio" 2 ×
       110,000.00 `T18`; a section line; "Anticipo 30%" −1 × 66,000.00 `T18` with
       marker 7. Its `amount_total` is 181,720.00. Under `discount` it is posted with
       `MontoTotal` 181720.00 and goes as RFCE. Under `advance` its `MontoTotal` is
       259600.00, so posting is refused, listing the missing buyer RNC (R9, R58). The
       same invoice to A is posted and sent in full: `MontoTotal` 259600.00,
       `MontoAvancePago` 77880.00, `ValorPagar` 181720.00, no RFCE.
    8. _Credit note within 30 days._ The reversal wizard on 56.2's B, dated 10-08-2026,
       _Reverse_ → a type-34 note with code 1, posted as `E340000000001`.
       `IndicadorNotaCredito` 0, `InformacionReferencia` (`E310000000002`, 20-07-2026,
       code 1), the items of 56.2, no `DescuentosORecargos`, `MontoTotal` 12800.00 (the
       open balance), `MontoAvancePago` 3840.00, `ValorPagar` 8960.00, which equals the
       note's `amount_total`. Repeating this with the company switched to `discount`
       before the note is posted gives the same XML (R142). Conversely, 51.2's B, posted
       under `discount`, reversed after the company is switched to `advance`, gives the
       note of 53.1.
    9. _Credit note after 30 days._ The same reversal dated 25-08-2026 (36 days) → the
       draft loses `T18` on "Escritorio" and on the `T18` deduction (R124). Posted with
       code 3 and `IndicadorNotaCredito` 1. Both items are indicator 4 (10000.00 and
       1000.00). There is no `DescuentosORecargos`, no ITBIS total and no
       `IndicadorMontoGravado`. `MontoExento` and `MontoTotal` 11000.00,
       `MontoAvancePago` 3300.00, `ValorPagar` 7700.00, which equals the note's
       `amount_total`.
    10. _Round trip._ When `l10n_do_ecf_receiver` is installed, 56.2's signed XML given
        to the receiver's bill builder as in test 40 gives no `totals_mismatch`. The
        bill has untaxed 11000.00, tax 1800.00 and total 12800.00 (R141.7). When the
        receiver is absent, this step is skipped with a message (Q31).
    11. _Printed representation._ The PDF of 56.2's B lists no "Anticipo 30%" row
        between the items and the totals. It shows the taxable subtotal 10,000.00, the
        exempt subtotal 1,000.00, total ITBIS 1,800.00 and total 12,800.00, then
        "Anticipo" −3,840.00 and "Valor a pagar" 8,960.00.
57. **(R143) Deposit and balance of different types.** This test runs only when `sale`
    is installed, like test 52 (Q42). A sales order to A for "Escritorio" 2 × 5,000.00
    `T18` and "Instalación" 1 × 1,000.00 `EX` is confirmed. A 30 % deposit invoice,
    dated 01-06-2026, is posted as type 32 → `E320000000001`. The balance invoice
    (wizard, down payments deducted) is dated 20-07-2026 and has type 31.
    1. `none`: the balance invoice is posted → `E310000000001`. Its form has no alert
       about the types, and its chatter has no such message.
    2. `warn`: the draft balance invoice's form alerts include one warning that names
       `E320000000001`, type 32 and type 31. Posting succeeds → `E310000000001`. The
       chatter of the posted invoice has a message with the same names and types. In a
       second run, posting the draft from the list (`action_post` on a recordset of this
       invoice and an unrelated type-31 invoice) gives the same message on the balance
       invoice only.
    3. `refuse`: posting the balance invoice is refused. The message names
       `E320000000001`, type 32 and type 31. The invoice stays in draft and the next
       type-31 number is still `E310000000001`.
    4. `refuse`, with the deposit invoice posted as type 31 → the balance invoice is
       posted, with no alert and no message about the types.
58. **(R144) Kind of a deposit line without a product.** Steps 1–3 run only when `sale`
    is installed (Q42). Order S2 to A: "Mantenimiento anual" (service) 2 × 1,500.00
    `T18` and "Instalación" (service) 1 × 1,000.00 `EX`. Its 30 % deposit invoice has
    two lines without a product: 900.00 `T18` and 300.00 `EX`.
    1. `goods`: the deposit invoice, posted as type 31, has two items with
       `IndicadorBienoServicio` 1.
    2. `order`: the same gives two items with `IndicadorBienoServicio` 2.
    3. `order`, with the order of test 52 (goods and a service) → both items of its
       deposit invoice are 1.
    4. `order`, with D typed by hand (no `sale_line_ids`; runs without `sale`) → both
       items are 1, as in 51.1.
59. **(R145) Withholding taxes on a deduction.** The test creates `R10`, "ISR retenido
    10 % prueba", a sale tax of −10.00 %, withholding kind "ISR withheld", and `R2`,
    "ISR retenido 2 % prueba", −2.00 %, the same kind. Neither has a billing indicator.
    Document W: a type-31 invoice to A dated 20-07-2026 with "Consultoría", "Auditoría"
    and "Capacitación" (all services), each 1 × 1,000.00 with `T18` and `R10`; a section
    line "Anticipos"; "Anticipo" −1 × 1,000.00 with `T18` and `R10` and marker 7. W's
    `amount_total` is 2,160.00 (2,000.00 + 360.00 ITBIS − 200.00 ISR).
    1. `refuse`: posting W is refused, naming the deduction (as 54.3).
    2. `spread`, deduction mode `discount` → posted. W = 100.00 is shared over the three
       items: 33.33 each for items 2 and 3, and 100.00 − 66.66 = 33.34 for item 1 (equal
       `MontoItem`, lowest `NumeroLinea`). Items 1–3: indicator 1,
       `IndicadorBienoServicio` 2, `MontoItem` 1000.00, `Retencion` with
       `IndicadorAgenteRetencionoPercepcion` 1 and `MontoISRRetenido` 66.66, 66.67 and
       66.67, and no `MontoITBISRetenido`. Entry (1, D, "Anticipo", `$`, 1000.00, 1).
       `MontoGravadoTotal` and `MontoGravadoI1` 2000.00, `TotalITBIS` and `TotalITBIS1`
       360.00, `MontoTotal` 2360.00, `TotalISRRetencion` 200.00, no
       `TotalITBISRetenido`.
    3. `spread`, deduction mode `advance` → posted. The items and their `Retencion`
       blocks are as in 59.2. There is no `DescuentosORecargos`. `MontoGravadoTotal` and
       `MontoGravadoI1` 3000.00, `TotalITBIS` and `TotalITBIS1` 540.00, `MontoTotal`
       3540.00, `MontoAvancePago` 1180.00, `ValorPagar` 2360.00, `TotalISRRetencion`
       200.00. `amount_total` (2,160.00) equals `ValorPagar` − `TotalISRRetencion`.
    4. `spread`, W without `R10` on the three items → refused, naming the deduction and
       saying that no item with ITBIS 18 % carries an ISR withholding.
    5. `spread`: "Consultoría" and "Auditoría", each 1 × 1,000.00 with `T18` and `R2`
       (20.00 withheld each), a section line, and "Anticipo" −1 × 500.00 with `T18` and
       `R10` and marker 7 (W = 50.00, 25.00 per item) → refused, naming both items,
       because each would be −5.00.
60. **(R139, R100) The settings.**
    1. A new company has deduction mode `discount`, deposit and balance types `none`,
       deposit line without product `goods` and withholding on a deduction `refuse`.
    2. An accounting manager sets the four to `advance`, `warn`, `order` and `spread` in
       the settings form and saves; the company holds those values. An invoicing user
       (invoicing group, not manager) who writes any of them, on the company or through
       the settings, gets an access error, and the values do not change.
    3. The settings form shows, next to the deduction mode and without hovering, the
       help text of R139.2. The test checks that the rendered settings view contains the
       module's own text for it.
    4. Two companies: company 1 with `advance`, company 2 with the defaults. B posted in
       company 2 gives the XML of 51.2, and B posted in company 1 the XML of 56.2.

Each of these is a `TransactionCase`, except 15, 32, 34, 50, 55 and 56.11 and the PDF
check of 49 (report rendering, checked by text extraction from the PDF), 18 (`HttpCase`,
calling the controller) and the ACECF cases of 30 (`HttpCase`, posting to the controller
with the clock frozen). One browser tour covers tests 4, 9 and 15 as a user journey:
create an invoice → post → see the accepted state and the security code on the form →
print.

## Integrations

DGII publishes all services as REST with Swagger at each base URL (_Descripción Técnica
Servicios DGII_). The module uses:

| Service               | Method and path (after `https://<host>/{env}/`)                                | Host            | Envs       | Used by |
| --------------------- | ------------------------------------------------------------------------------ | --------------- | ---------- | ------- |
| Seed                  | GET `autenticacion/api/autenticacion/semilla`                                  | ecf.dgii.gov.do | all        | R45     |
| Validate seed         | POST `autenticacion/api/autenticacion/validarsemilla`                          | ecf.dgii.gov.do | all        | R45     |
| e-CF reception        | POST `recepcion/api/facturaselectronicas`                                      | ecf.dgii.gov.do | all        | R49     |
| Result by TrackId     | GET `consultaresultado/api/consultas/estado?trackid=`                          | ecf.dgii.gov.do | all        | R50     |
| TrackIds by e-NCF     | GET `consultatrackids/api/trackids/consulta?rncemisor=&encf=`                  | ecf.dgii.gov.do | test, prod | R52     |
| RFCE reception        | POST `recepcionfc/api/recepcion/ecf`                                           | fc.dgii.gov.do  | all        | R61     |
| RFCE query            | GET `consultarfce/api/Consultas/Consulta?RNC_Emisor=&ENCF=&Cod_Seguridad_eCF=` | fc.dgii.gov.do  | all        | R61     |
| Directory by RNC      | GET `consultadirectorio/api/consultas/obtenerdirectorioporrnc?RNC=`            | ecf.dgii.gov.do | test, prod | R63     |
| Void ranges           | POST `anulacionrangos/api/operaciones/anularrango`                             | ecf.dgii.gov.do | test, prod | R72     |
| QR check (printed)    | `ConsultaTimbre?…`                                                             | ecf.dgii.gov.do | all        | R84     |
| QR check FC (printed) | `ConsultaTimbreFC?…`                                                           | fc.dgii.gov.do  | all        | R84     |

Not used by the issuer: DGII's status query for any e-CF (`consultaestado`), DGII's
commercial-approval reception (`aprobacioncomercial`, used by buyers), and the
service-status portal (`statusecf.dgii.gov.do`, access by authorisation).

Services the company itself exposes (_Descripción Técnica Emisores Electrónicos_):
authentication (optional) and commercial approval — this module (R68); e-CF reception —
the receiver module.

Buyer services, from DGII's directory: `<urlRecepcion>/fe/recepcion/api/ecf` and, when
given, `<urlOpcional>/fe/autenticacion/api/semilla` and `…/validacioncertificado` (R64).

## Out of scope

- The receiver side: receiving e-CF from suppliers at `/fe/recepcion/api/ecf`, returning
  ARECF, issuing ACECF to suppliers and sending them to DGII (separate issue).
- 606/607 reports (separate issue).
- Point of Sale receipts as type 32 (a POS bridge is a separate issue).
- Generating e-CF from DGII's certification test-set spreadsheet (Q2).
- ISC on alcohol and tobacco (codes 006–039, with `GradosAlcohol`, `CantidadReferencia`,
  `Subcantidad`, `PrecioUnitarioReferencia`) (Q7).
- Deferred sending (`IndicadorEnvioDiferido`) (Q16).
- Gift vouchers under Norma General 03-08 (non-billable sale and `FormaPago` 5 at
  redemption) (Q22).
- The special treatments of Norma General 10-07 (`IndicadorNorma1007`, Q26) and Norma
  General 07-07 (Q27); informative `Subtotales`; the XML `Paginacion` section; export
  and transport details of type 46 beyond the mandatory fields; mining fields.
- Advances received without an invoice of their own, such as customer payments
  reconciled with the invoice before it is posted, written as `MontoAvancePago` (Q39).
  Under the advance-payment setting `MontoAvancePago` carries only down-payment
  deductions (R140). A final invoice that Community turns into a credit note because its
  down payments exceed the rest (R136); early-payment discounts and cash-rounding lines
  as e-CF fields.
- Notes that modify a credit note (34), and debit notes on credit notes (R115, Q35).
- Rectifying a 606 already sent to DGII: the module flags it (`l10n_do_dgii_formats`
  R103) but the new version is sent by the user.
- The `consultaestado` query and DGII's service-status portal.
- Signing with a hardware token or a remote signing service.
- Revocation checks (CRL, OCSP) for the certificates of ACECF and ARECF signers (R70a.7;
  separate follow-up).

## Open questions

Numbered so that tests, PRs and the implementation can cite them. Each states the
default this spec takes until the maintainer decides.

- **Q1. Where do the inbound services live?** DGII requires every electronic issuer to
  expose an authentication service (optional) and a commercial-approval service, and
  every electronic receiver to expose a reception service; all share the same base URL
  and authentication. Default: authentication and approval live here (R68); the receiver
  module depends on this one and adds reception. Alternative: a small shared base
  module.
- **Q2. Certification test set.** DGII's certification requires generating e-CF and
  approvals from a spreadsheet downloaded from its certification portal (after login),
  "with the same fields and in the same order". The spreadsheet format is not public, so
  it cannot be specified here. Default: not supported; certification simulation steps
  use ordinary invoices. Proposal: a separate issue, with a sample spreadsheet supplied
  by someone with portal access.
- **Q3. Shipping DGII's XSDs.** The implementation session has no web access. Someone
  with access must add the 15 XSDs to the module byte-identical to the hashes in
  `specs/_sources/l10n_do_ecf.md`, plus patched copies (type-31 XSD: leading space in a
  type name; RFCE and ACECF XSDs: `(?:` groups; RFCE: `Comprador` optional, R60). Also:
  may DGII's XSDs be redistributed in an LGPL repository? DGII's site states no licence
  for them.
- **Q4. Expiry of ranges for types 32 and 34 in production.** DGII states that 32 and 34
  have no expiry in pre-certification and the format omits `FechaVencimientoSecuencia`
  for them, while the technical report states the general rule (valid until 31 December
  of the next year) for all ranges. Default: expiry optional for 32/34 (R14).
- **Q5. API version header.** DGII's integration-behaviour guide requires "the API
  version header" on all requests, but no published document names it. Default: none
  sent.
- **Q6. Tax-included prices.** Default: always ITBIS-excluded amounts with
  `IndicadorMontoGravado` 0 (R33). Retail businesses with tax-included prices may prefer
  `IndicadorMontoGravado` 1. Acceptable? If 1 is chosen, global adjustments must then be
  written tax-included too (R109; receiver R39 already reads them so).
- **Q7. ISC on alcohol and tobacco.** Out of scope (R37). Producers and importers of
  those goods would need product data and quarterly-indexed rates.
- **Q8. `RncComprador` in the QR when the buyer has no RNC** (type 32 at or above the
  threshold with a foreign buyer; 46): DGII's documents do not say. Default: omit the
  parameter (R84).
- **Q9. Which types are delivered to electronic buyers?** DGII does not restrict
  delivery by type. The `dgii-ecf` library's receiver accepts only 31, 33, 34 and 44.
  Default: deliver 31, 33, 34, 44, 45 and 46 when the buyer is listed (R63).
- **Q10. python-stdnum.** Not used directly. If a later change wants `stdnum.do`,
  `standards/licences.md` first needs LGPL-2.1-or-later.
- **Q11. Laws not read directly.** The Ley 32-23 and Decreto 587-24 PDFs on DGII's site
  are scanned images; this spec relies on DGII's technical documents that cite them
  (contingency Arts. 40–43; issuer's own certificate; 10-year retention). A reviewer
  with OCR or the official gazette text may want to confirm.
- **Q12. Licence of `dgii-ecf`.** `standards/clean-room.md` lists it as MIT, but the
  repository has no LICENSE file; MIT is declared only in `package.json`. Only facts
  were taken, no code. Is the declaration sufficient?
- **Q13. Idempotency identifier.** DGII's guide asks for a unique idempotency identifier
  per document across retries but publishes no header for it. Default: the e-NCF is the
  key, and R52's TrackId lookup prevents duplicates.
- **Q14. `IndicadorServicioTodoIncluido`.** Present in six XSDs, described nowhere.
  Default: never written.
- **Q15. RFCE `Comprador` without data.** The RFCE XSD requires the element; DGII's
  format marks it optional and forbids empty elements. Default: omit it and patch the
  shipped XSD (R60).
- **Q16. Deferred sending.** `IndicadorEnvioDiferido` applies to issuers DGII authorises
  for deferred sending (printed with a 24-hour legend). The conditions of that
  authorisation are not in the documents read. Default: not supported.
- **Q17. Whose data is in `Comprador` on 41 and 47?** Default: the counterparty
  (supplier or foreign beneficiary) (R10).
- **Q18. Credit/debit notes for 41, 43, 47. Settled (2026-11-30, from DGII's help
  answers CA4275, CA5299 and those of 2025, sources §5c).** DGII corrects the e-CF the
  company issues as buyer with ordinary credit and debit notes. Section D2 specifies
  them (R115–R118); some details are our design (Q33, Q35).
- **Q19. `CodigoModificacion` 5. Specified (R126, R127), with our design for the
  procedure (Q34).** DGII's format reserves it for a tax-credit invoice that references
  a consumer invoice. DGII did not answer the forum question on when to use it (it
  referred the asker to its e-mail address, sources §5c).
- **Q20. Line and page limits.** The XSDs cap lines at 1,000 (10,000 on 33/34); the
  technical report allows 10,000 for type 32 under the threshold, but the type-32 XSD
  allows 1,000; the format PDF says 100 in places. Default: refuse more than 1,000 lines
  (R29); never write `Paginacion` (R87).
- **Q21. Negative lines.** Odoo users sometimes enter discounts as negative lines; DGII
  forbids negative amounts. Since R104, a negative line is a global discount when it
  carries Community's global-discount marker or its product is marked as a discount.
  Default: any other negative line is refused (R29), because a negative line can also be
  a return or a correction, which DGII handles with credit notes. Alternative: treat
  every negative line as a global discount.
- **Q22. Gift vouchers (Norma General 03-08).** Out of scope; confirm.
- **Q23. Module-name register.** `standards/naming.md` asks to record new module names
  in `docs/module-names.md`; the spec role may write only the spec files, so the
  implementation PR should add `l10n_do_ecf` there.
- **Q24. Pinned intermediates.** The decision of 2026-11-28/29 says intermediates come
  "in `KeyInfo` or as a per-buyer pin". This spec reads that narrowly: a pin trusts the
  leaf whose fingerprint it is (R70a.1 (a)), and a path to a root is built only from
  `KeyInfo` (R70a.3). Alternative: a pin that matches a CA certificate in `KeyInfo`
  makes that CA an anchor for that buyer only, still subject to the `serialNumber` match
  and the time and key-usage rules. Default: the narrow reading.
- **Q25. Signing time before the e-CF.** R70a.4 limits signing times in the future, but
  not in the past: an ACECF or ARECF may state a time before the e-CF itself was signed
  (`FechaHoraFirma`). Default: no extra check; the certificate must still be valid at
  receipt. Should such a response go to review?
- **Q26. Norma General 10-07 (`IndicadorNorma1007`).** Appendix A.5 records DGII's
  formulas: with the indicator at 1, `IndicadorMontoGravado` must be 1, the discount is
  not subtracted from the taxable totals, and it only lowers `ValorPagar`. A search
  summary of DGII's text describes the norm as letting distributors show a commission as
  a discount on the same document, when the buyer is not a final consumer. DGII's site
  refused our download (HTTP 403), so the norm itself was not read. Default: the
  indicator is never written and no move can claim this treatment (R108). Should the
  module support it, and which users or products qualify?
- **Q27. Norma General 07-07.** The issue names it next to 10-07, but no DGII document
  in our sources ties it to `DescuentosORecargos`. A search summary describes it as the
  rules for the construction sector. The norm's text could not be downloaded (HTTP 403).
  Community `l10n_do` ships a sale tax "18% of 10%" (`tax_18_of_10`: ITBIS on a tenth of
  the amount), which may be this treatment. Default: nothing special. A line with that
  tax follows R30 like any tax, and the tax has no preset billing indicator (R77). What
  should the e-CF carry for it?
- **Q28. Percentage entries. Settled (2026-11-30, from DGII's documents).** `%` is
  required only when the items of the entry's indicator carry different additional-tax
  codes; mixed ITBIS rates and exempt items use one `$` entry per indicator (R108, with
  sources). Rounding of a `%` value is half-up; DGII's tolerance makes a small drift
  _aceptado condicional_, not a rejection.
- **Q29. Withholding taxes on adjustment lines.** Withholdings are per item in DGII's
  format (`Retencion`); global adjustments have no withholding field. Default: an
  adjustment line with a withholding tax is refused (R106.4). Alternative: spread its
  withheld amount over the items of the same indicator, in proportion to `MontoItem`,
  and lower each item's `MontoITBISRetenido` / `MontoISRRetenido`. For down-payment
  deductions only, this alternative is now a company setting (R145, Q41).
- **Q30. Down-payment deductions. Specified (issue #160, section D3).** A final invoice
  after a down payment deducts it with a negative line. Such a line is now written as a
  discount entry of the balance invoice (R131–R138), or, when the company chooses, as an
  advance payment (R139, R140). See Q38 for the choice and the alternatives.
- **Q31. Where the round trip runs.** Test 40 needs both modules. The issuer's tests
  cannot depend on the receiver (it depends on the issuer). Default: the test lives in
  the issuer and is skipped, with a message, when the receiver is absent. Repository CI
  installs every addon in one database, so it runs there; `run-tests l10n_do_ecf` alone
  skips it, and `run-tests l10n_do_ecf,l10n_do_ecf_receiver` runs it. Alternative: put
  the test in the receiver's suite in a separate issue.
- **Q32. Lines of a credit note after 30 days.** DGII says such a note considers only
  the price paid, without the ITBIS (help answers, sources §5c), but not how the lines
  are coded in the XML. Default (R123): the lines carry no ITBIS tax and are written as
  exempt (indicator 4), so `MontoExento` carries the price and DGII's arithmetic checks
  pass. Alternative: keep indicator 1 or 2 with `TotalITBISn` 0.00. That says more
  accurately that the goods were taxed, but it breaks the check `TotalITBISn` =
  `MontoGravadoIn` × rate. DGII would then probably give _aceptado condicional_, unless
  it waives that check under `IndicadorNotaCredito` 1, which no source says.
- **Q33. `TipoIngresos` on notes on 41, 43 and 47.** The format makes it mandatory on 33
  and 34 (A.3.9 D4), but an income type means little on a note about a purchase, and
  types 41, 43 and 47 have none. Default (R118.4): written, from the move's income type
  (default `01`). Alternative: leave it out on these notes (XSD-33/34 allow that).
- **Q34. Code 5 procedure.** Default (R126, R127): the consumer invoice is voided by a
  credit note (34), as DGII advises for series B, and the tax-credit invoice references
  it with code 5. Alternative: the code-5 invoice replaces the consumer invoice by
  itself, with no credit note. In that case the module would have to reverse the
  consumer invoice in the accounts without sending a 34. Also undecided: whether the
  31's amounts must equal the consumer invoice's (default: not checked). The question
  could go to `facturacionelectronica@dgii.gov.do`, which DGII named for it.
- **Q35. Notes on notes.** No source says whether a note may modify another note.
  Default (R115): a 34 may modify a 33 recorded in Odoo; nothing may modify a 34, so a
  debit note on a credit note is refused, and the user issues a new invoice or bill
  instead. Alternative: allow a 33 on a 34 (Community's debit-note wizard offers it).
- **Q36. Notes and the 606.** DGII's CA5299 says notes on self-issued e-CF are not sent
  in 606, and the modified document is left out (full voiding) or sent with the adjusted
  amount (partial). Default (`l10n_do_dgii_formats` R102): the modified row is computed
  net of every own note posted, and not rejected or annulled, when the report is
  generated, whatever the note's date. Debit notes add to it, and a row netted to zero
  is left out. Alternatives: count only notes dated in or before the report's period, or
  leave debit notes out of the netting (CA5299 speaks of credit notes only). The same
  netting is applied to 609 rows of payments abroad (our design).
- **Q37. Notes on documents DGII has not accepted yet.** R122 refuses notes only on
  rejected or annulled documents. Default: a note may be posted while its origin is
  still `to_send`, `sent` or `send_failed`. Alternative: require the origin to be
  accepted first, at the cost of blocking the "Reverse and Create Invoice" flow until
  DGII answers.

- **Q38. How a deducted down payment is shown to DGII. Decided (issue #177): a company
  setting, R139 "Deduction mode".** No DGII document read says how the invoice of the
  balance shows a deposit that already had its own e-CF. DGII's help answers even differ
  on whether a deposit needs a fiscal document of its own; the latest (May 2026) says a
  collected one does (§5d of the sources). The maintainer left the choice to each
  company. The default, _discount entry_, is R132: one discount entry (`D`) per billing
  indicator in `DescuentosORecargos`, described as `Anticipo` plus the deposit's NCF. It
  is exact for the ITBIS and for `MontoTotal`, but it calls a deposit a discount. The
  other value, _advance payment_, is R140–R142. It declares the deposit's ITBIS twice,
  and the settings form says so (R139.2). The credit-note route needs no setting
  (R139.2). **Still open towards DGII:** the maintainer intends to ask
  `facturacionelectronica@dgii.gov.do` later, and the default may change after the
  answer. No session contacts DGII. Also open, for the receiver's spec: whether
  `l10n_do_ecf_receiver` should read `MontoAvancePago` (R141.7).
- **Q39. `MontoAvancePago` and `ValorPagar`. Decided (issue #177): written under the
  advance-payment setting (R139, R140).** DGII's format has them for an advance that
  lowers the amount to pay without lowering the taxable totals (Appendix A.5). Under
  `advance` they carry the down-payment deductions. Writing `MontoAvancePago` from
  customer payments reconciled before the invoice is posted stays out of scope.
- **Q40. Deposit and balance of different types. Decided (issue #177): two company
  settings.** A deposit invoiced as a consumer invoice (32) and a balance invoiced as a
  tax-credit invoice (31), or the reverse, gives the buyer an ITBIS credit for only part
  of the sale. R143, setting "Deposit and balance types": no check (default), warn (a
  form alert on the draft and a chatter message on posting) or refuse.
  `website_storefront` R23 keeps both invoices of a web order on one type. The related
  case, the `IndicadorBienoServicio` of a deposit line without a product: R144, setting
  "Deposit line without product": goods (default, R29) or follow the order.
- **Q41. Withholding taxes on a deduction. Decided (issue #177): a company setting, R145
  "Withholding on a deduction".** A down payment copies the order's taxes, withholdings
  included, except those with a fixed or coded amount
  (`account.tax._can_be_discounted`). DGII says that withholdings apply when the invoice
  is issued or at each payment, not on an advance (help answers, §5d). Default: refused
  (R133). Other value: _spread_, Q29's alternative applied to deductions only: the
  withheld amount is shared over the items of the deduction's indicator that carry the
  same withholding kind, in proportion to `MontoItem`, and the rounding remainder goes
  to the item with the largest `MontoItem`. Q29 itself, for global adjustment lines,
  stays as it is.
- **Q42. Where the test through `sale` runs. Decided (issue #177): the default stands.**
  This module does not depend on `sale`. Test 52, and the steps of tests 57 and 58 that
  need an order, live here and are skipped, with a message, when `sale` is absent, as
  Q31 does for the receiver. Repository CI installs every addon, so they run there.

## Appendix A. DGII e-CF format reference (v1.0)

Compiled for the implementer from DGII's published documents and XSDs (sources in
`specs/_sources/l10n_do_ecf.md` §1). Field names, codes and patterns are DGII's;
descriptions are ours. Where a requirement above and this appendix differ, the
requirement wins.

Citation keys used below: **FMT p.N** = _Formato Comprobante Fiscal Electrónico (e-CF)
V1.0_ (October 2025), page N of the PDF (its printed footer reads N−1); **XSD-nn** =
DGII's XSD for type nn; **RFCE p.N** = _Formato Resumen Factura Consumo Electrónica
v1.0_; **IT p.N** = _Informe Técnico e-CF v1.0_, PDF page N (printed page N−4); **DTE**
= _Descripción Técnica Emisores Electrónicos_; **DTS** = _Descripción Técnica Servicios
DGII_; **FIRMA** = _Firmado de e-CF_. Obligation codes (FMT p.5, IT p.21): **0** must
not appear, **1** always required, **2** conditional, **3** optional.

### A.1 e-CF types and their special rules

Sources: FMT p.3 (list), FMT p.5 (section matrix), IT p.13–14 (definitions), XSD
`TipoeCFType` (enumeration `31,32,33,34,41,43,44,45,46,47`, identical in all ten XSDs).

| Code | DGII name (FMT p.3)                            | Purpose (own words, after IT p.13–14)                                                                                                            | Usual Odoo document               | Special rules                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| ---- | ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 31   | Factura de Crédito Fiscal Electrónica          | Sale to a taxpayer who needs the document to deduct costs or claim ITBIS credit.                                                                 | customer invoice (`out_invoice`)  | Buyer RNC and name are required.                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| 32   | Factura de Consumo Electrónica                 | Sale to a final consumer.                                                                                                                        | customer invoice / PoS            | No `FechaVencimientoSecuencia`. Buyer only required when the total is ≥ DOP 250,000.00. Below DOP 250,000 the full e-CF is not sent to DGII; a **RFCE** summary is sent instead (A.7). No `Retencion` block, no withholding totals. `FormaPago`=5 (gift voucher) is only valid on 32 (FMT p.9).                                                                                                                                                                  |
| 33   | Nota de Débito Electrónica                     | Charges the buyer for later costs after an invoice, for example late-payment interest or freight.                                                | debit note (`account_debit_note`) | `InformacionReferencia` required (code 1, FMT p.57–58). `RazonModificacion` allowed (only on 33/34). Otherwise the same field set as 31.                                                                                                                                                                                                                                                                                                                         |
| 34   | Nota de Crédito Electrónica                    | Changes the agreed conditions after the sale: cancellation, return, discount, error correction.                                                  | credit note (`out_refund`)        | `InformacionReferencia` required. `IndicadorNotaCredito` required (0/1, 30-day rule). No `FechaVencimientoSecuencia`. No payment-form table (`TerminoPago`, `TablaFormasPago`, `TipoCuentaPago`, `NumeroCuentaPago`, `BancoPago` are 0). `MontoTotal` (summed over all credit notes on the same document) ≤ total of the credited document (FMT p.26, footnote 30).                                                                                              |
| 41   | Compras Electrónico                            | Issued **by the buyer** when buying goods or services from a person who is not registered as a taxpayer (informal supplier).                     | vendor bill (`in_invoice`)        | `Retencion` block **required on every line** (XSD-41 minOccurs 1) with `IndicadorAgenteRetencionoPercepcion` required. No `IndicadorEnvioDiferido`, no `TipoIngresos`, no `CodigoVendedor`/`ZonaVenta`/`RutaVenta`, no `InformacionesAdicionales`/`Transporte`, no additional taxes. `MontoISRRetenido` is conditional on withholding and `IndicadorBienoServicio`=2 (FMT p.37).                                                                                 |
| 43   | Gastos Menores Electrónico                     | Issued by the company to support small expenses paid by its staff (consumables, fares, parking, tolls), in the country or abroad.                | vendor bill / expense             | **No `Comprador` block at all** (code 0; absent from XSD-43). Lines must use `IndicadorFacturacion`=4 (exempt) (FMT p.37 footnote 50). Totals: only `MontoExento`, `MontoTotal` (+ optional `MontoPeriodo`, `SaldoAnterior`, `MontoAvancePago`, `ValorPagar`, other currency). No discounts/surcharges (line or global). `TipoPago` optional. Amounts on a 43 cannot be used as ITBIS advance (FMT p.21 footnote 14).                                            |
| 44   | Regímenes Especiales Electrónico               | Sale of goods/services exempt from ITBIS and/or ISC to buyers covered by special tax regimes (laws, contracts or treaties).                      | customer invoice                  | Lines must be `IndicadorFacturacion`=4 (exempt) (FMT p.37 fn 50). ITBIS totals not allowed. Additional taxes only codes 001–005 (FMT p.22 fn 16): no ISC. `RNCComprador` conditional (diplomats without RNC use `IdentificadorExtranjero`, FMT p.13 fn 5, p.14 fn 8). `RazonSocialComprador` required.                                                                                                                                                           |
| 45   | Gubernamental Electrónico                      | Sale to central government, decentralised/autonomous bodies, social security bodies and other non-commercial public entities.                    | customer invoice                  | Same field set as 31 (buyer RNC and name required), except that line withholding (`Retencion`) and the withholding/perception totals are not allowed.                                                                                                                                                                                                                                                                                                            |
| 46   | Comprobante para Exportaciones Electrónico     | Reports sales of goods shipped abroad by exporters, free-zone companies and commercial free zones.                                               | customer invoice                  | Lines must use `IndicadorFacturacion`=3 (ITBIS 0 %) (FMT p.37 fn 51); `MontoExento` not allowed; only rate-3 totals. Export-only fields (`PaisComprador`, FOB/CIF/freight/insurance, ports, `ViaTransporte`, carrier…) exist only in XSD-46. Buyer: RNC for resident buyers of commercial free zones, `IdentificadorExtranjero` for non-residents (FMT p.13–14 fn 6, 9). No `IndicadorMontoGravado`. The line-level `Mineria` block is allowed (as on 32/33/34). |
| 47   | Comprobante para Pagos al Exterior Electrónico | Issued by a local payer for Dominican-source income paid to non-resident persons/companies on which the payer must withhold the full income tax. | vendor bill (`in_invoice`)        | `Comprador` optional (code 3); XSD-47 only has `IdentificadorExtranjero` and `RazonSocialComprador` in it (no `RNCComprador`). Lines must be `IndicadorFacturacion`=4 and `IndicadorBienoServicio`=2 (services) (FMT p.37 fn 50, p.38 fn 54). `Retencion` required per line with `MontoISRRetenido` required (XSD-47). `TotalISRRetencion` conditional. Only `PaisDestino` in `Transporte`.                                                                      |

Notes and adjustment documents: 33 and 34 are the only types where
`InformacionReferencia` is mandatory (FMT p.5 row "Información de Referencia":
`2 2 1 1 2 2 2 2 2 2`). On all other types the block is conditional: it is used when the
e-CF replaces a paper NCF issued during a contingency (`CodigoModificacion`=4) or, per
the code list, to reference a consumer invoice (`CodigoModificacion`=5; footnote 81 on
FMT p.58 says code 5 is only for issuing a Factura de Crédito Fiscal) (FMT p.57–58; IT
p.20).

Correction rules (IT p.18–19): an issued e-CF is corrected only through 33/34. A 34
issued more than 30 days after the tax point can only return the price, not the ITBIS
(hence `IndicadorNotaCredito`). DGII's help answers (sources §5c) add: the same applies
to the e-CF the company issues as buyer (41, 43, 47); notes go only to the same
acquirer; code 1 must equal the modified document's balance and code 2 is zero; debit
notes use code 3 (section D2). A signed e-CF that was not yet sent to DGII or the buyer,
and unused numbers, are voided with the separate ANECF format (out of scope of this
note).

---

### A.2 XML structure

Root element: `ECF` (all e-CF XSDs), `RFCE` for the summary (DTS p.6 table of root tags;
XSD root elements). **The XSDs declare no target namespace**: the elements are
unqualified. The signature is an XMLDSig `Signature` element in namespace
`http://www.w3.org/2000/09/xmldsig#`, matched in the XSD by
`<xs:any processContents="skip" minOccurs="1" maxOccurs="1"/>` as the last child of the
root.

Top-level order (XSD sequence, identical in all ten e-CF XSDs; FMT p.4 lists the parts
A–H):

```
ECF
├── Encabezado                     1..1   (FMT part A)
│   ├── Version                    1..1   fixed "1.0"
│   ├── IdDoc                      1..1
│   ├── Emisor                     1..1
│   ├── Comprador                  1..1 in 31,32,41,44,45,46 · 0..1 in 33,34,47 · absent in 43
│   ├── InformacionesAdicionales   0..1   (absent in 41,43,47)
│   ├── Transporte                 0..1   (absent in 41,43)
│   ├── Totales                    1..1
│   └── OtraMoneda                 0..1
├── DetallesItems                  1..1   (part B)  └── Item 1..1000 (1..10000 in 33,34)
├── Subtotales                     0..1   (part C)  └── Subtotal 1..20
├── DescuentosORecargos            0..1   (part D, absent in 43,47)  └── DescuentoORecargo 1..20
├── Paginacion                     0..1   (part E)  └── Pagina 1..1000 (1..10000 in 33,34)
├── InformacionReferencia          0..1   (1..1 in 33,34) (part F)
├── FechaHoraFirma                 1..1   (part G)
└── ds:Signature                   1..1   (part H, xs:any)
```

Section-level obligation (FMT p.5): Encabezado 1, Detalle 1, Subtotales 3, Descuentos o
Recargos 2 (only if a global discount/surcharge exists), Paginación 2 (only if the
printed form has more than one page, FMT p.51 fn 77), Información de Referencia
`2 2 1 1 2 2 2 2 2 2`, Fecha y Hora firma 1, Firma 1.

Rules for the whole document:

- Do **not** emit empty elements. Any tag without a value must be left out; empty tags
  lead to rejection (DTE p.6; DTS changelog p.4). The XSDs also enforce `minLength 1` on
  most strings.
- Escape `" ' < > &` as entities in text (DTE p.4–5, IT p.21). DTE p.5 also lists ©, €,
  ® as needing entity references.
- Number format: decimal point, no thousands separator (FMT p.6; IT p.21). All
  header/line amounts are in **DOP**, except the `…OtraMoneda` fields (IT p.21).
- Element order inside each group is the XSD `xs:sequence` order; it is given row by row
  in A.3.
- File name for storage/exchange: `<RNCEmisor><eNCF>.xml`, for example 9-digit RNC +
  13-char e-NCF (DTE p.4; DTS p.12, p.16).
- Signing (DTE p.6; FIRMA p.3): enveloped XMLDSig over the whole document
  (`Reference URI=""`), RSA-SHA256, SHA-256 digest, canonicalisation
  `http://www.w3.org/TR/2001/REC-xml-c14n-20010315`, signed without preserving
  insignificant whitespace; the XML must not be changed after signing. The certificate's
  SN must be the RNC/cédula/passport of the holder.

---

### A.3 Field tables (all sections, all ten types)

How to read the tables:

- Columns 31…47 hold the **FMT obligation code** (0/1/2/3) for that type.
  - `!` after a code marks a contradiction between FMT and the XSD for that type (listed
    again in 3.9).
  - `X` (only for `IndicadorServicioTodoIncluido`) = element exists in that XSD but is
    not in the FMT.
  - When FMT says 0 the element is **absent** from that type's XSD (verified for every
    row, except the `!` cases).
- "XSD occurs" is the union of minOccurs..maxOccurs over the ten XSDs. Where it shows
  two ranges (for example `0..1,1..1`), the stricter one belongs to the types whose FMT
  code is 1.
- "XSD type / facets" summarises the simple type: base type, enumeration,
  `len min..max`, `digits total/fraction`, bounds, regular-expression pattern. Where
  XSDs differ, all variants are listed, separated by `;`.
- Common types (identical in all XSDs unless noted):
  - `Decimal18D1or2…` = up to 16 integer digits and 1–2 decimals (`MayorIgualCero` ≥ 0,
    `MayorCero` > 0, `NegativoPositivo` may be signed);
  - `Decimal20D1or4…` = 16 integer digits and up to 4 decimals;
  - `Decimal19D1or3…` = 16 integer digits and up to 3 decimals;
  - `Decimal5D1or2` = 3 integer digits and up to 2 decimals (percentages, rates);
  - `Decimal7D1or4` = **at most 3 integer digits** and up to 4 decimals (`TipoCambio`).
- The condition column paraphrases the FMT "description/validation" cells (FMT pages
  given). Empty = no condition beyond the code.

#### A.3.1 Encabezado (header) — format doc pp. 7–35

| Tag                                                         | XSD type / facets                                                                                       | XSD occurs | 31  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47  | PDF p. | Condition / note (own words)                                                                                                                                                                                                                                                                                                                                                                  |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------- | ---------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Encabezado`                                                | (group)                                                                                                 | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 7      |                                                                                                                                                                                                                                                                                                                                                                                               |
| · `Version`                                                 | decimal enum 1.0                                                                                        | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 7      | Fixed value 1.0.                                                                                                                                                                                                                                                                                                                                                                              |
| · `IdDoc`                                                   | (group)                                                                                                 | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 7      |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `TipoeCF`                                               | integer enum 31, 32, 33, 34, 41, 43, 44, 45, 46, 47                                                     | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 7      | Code from the TipoeCF list.                                                                                                                                                                                                                                                                                                                                                                   |
| · · `eNCF`                                                  | string len 13..13 pat `([a-z0-9A-Z]{13})`                                                               | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 7      | Sequence authorised by DGII; 13 chars.                                                                                                                                                                                                                                                                                                                                                        |
| · · `IndicadorNotaCredito`                                  | integer >=0 <=1                                                                                         | 1..1       | 0   | 0   | 0   | 1   | 0   | 0   | 0   | 0   | 0   | 0   | 8      | 0 when the credited document was issued 30 calendar days ago or less, 1 when more than 30 days ago (then ITBIS cannot be reduced).                                                                                                                                                                                                                                                            |
| · · `FechaVencimientoSecuencia`                             | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                            | 1..1       | 1   | 0   | 1   | 0   | 1   | 1   | 1   | 1   | 1   | 1   | 7      | Expiry date of the authorised e-NCF range.                                                                                                                                                                                                                                                                                                                                                    |
| · · `IndicadorEnvioDiferido`                                | integer enum 1                                                                                          | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 2   | 0   | 8      | Only when the issuer is authorised by DGII for deferred (offline/handheld) sending; value 1.                                                                                                                                                                                                                                                                                                  |
| · · `IndicadorMontoGravado`                                 | integer enum 0, 1                                                                                       | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 8      | Present when there are ITBIS-taxed lines: 0 = line amounts exclude ITBIS, 1 = line amounts include ITBIS (other taxes are never included).                                                                                                                                                                                                                                                    |
| · · `IndicadorServicioTodoIncluido`                         | integer enum 1                                                                                          | 0..1       | X   | X   | X   | X   | -   | -   | X   | X   | -   | -   | —      | In XSDs 31,32,33,34,44,45 only; NOT described in the format PDF (see contradictions).                                                                                                                                                                                                                                                                                                         |
| · · `TipoIngresos`                                          | string enum 01, 02, 03, 04, 05, 06; integer enum 01, 02, 03, 04, 05, 06                                 | 0..1,1..1  | 1   | 1   | 1!  | 1!  | 0   | 0   | 1   | 1   | 1   | 0   | 8      | Income classification code 01..06.                                                                                                                                                                                                                                                                                                                                                            |
| · · `TipoPago`                                              | integer enum 1, 2, 3                                                                                    | 0..1,1..1  | 1   | 1   | 1   | 1   | 1!  | 3   | 1   | 1   | 1   | 3   | 9      | 1 cash, 2 credit, 3 free (free invoices give no fiscal credit).                                                                                                                                                                                                                                                                                                                               |
| · · `FechaLimitePago`                                       | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                            | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 3   | 9      | Required when TipoPago = 2 (credit); must be >= FechaEmision.                                                                                                                                                                                                                                                                                                                                 |
| · · `TerminoPago`                                           | string pat `[\s\d\w]{1,15}`                                                                             | 0..1       | 3   | 3   | 3   | 0   | 3   | 0   | 3   | 3   | 3   | 3   | 9      | Free text such as "30 dias".                                                                                                                                                                                                                                                                                                                                                                  |
| · · `TablaFormasPago`                                       | (group)                                                                                                 | 0..1       | 3   | 3   | 3   | 0   | 3   | 0   | 3   | 3   | 3   | 3   | 9      | Up to 7 FormaDePago groups.                                                                                                                                                                                                                                                                                                                                                                   |
| · · · `FormaDePago`                                         | (group)                                                                                                 | 1..7       | 3   | 3   | 3   | 0   | 3   | 0   | 3   | 3   | 3   | 3   | 9      | Wrapper for one FormaPago/MontoPago pair (footnote 2, p.9).                                                                                                                                                                                                                                                                                                                                   |
| · · · · `FormaPago`                                         | integer enum 1, 2, 3, 4, 5, 6, 7, 8                                                                     | 1..1       | 3   | 3   | 3   | 0   | 3   | 0   | 3   | 3   | 3   | 3   | 9      | Code 1..8; code 5 (gift voucher) only valid on type 32.                                                                                                                                                                                                                                                                                                                                       |
| · · · · `MontoPago`                                         | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 1..1       | 2   | 2   | 2   | 0   | 2   | 0   | 2   | 2   | 2   | 3   | 9      | Required for every FormaPago given; >= 0.                                                                                                                                                                                                                                                                                                                                                     |
| · · `TipoCuentaPago`                                        | string enum CT, AH, OT                                                                                  | 0..1       | 3   | 3   | 3   | 0   | 3   | 0   | 3   | 3   | 3   | 3   | 10     | CT/AH/OT; give only one even when several cheque/transfer payments exist.                                                                                                                                                                                                                                                                                                                     |
| · · `NumeroCuentaPago`                                      | string len 1..28                                                                                        | 0..1       | 3   | 3   | 3   | 0   | 3   | 0   | 3   | 3   | 3   | 3   | 10     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `BancoPago`                                             | string len 1..75                                                                                        | 0..1       | 3   | 3   | 3   | 0   | 3   | 0   | 3   | 3   | 3   | 3   | 10     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `FechaDesde`                                            | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                            | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 3   | 10     | Start of billed period for periodic services; <= FechaHasta.                                                                                                                                                                                                                                                                                                                                  |
| · · `FechaHasta`                                            | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                            | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 3   | 10     | End of billed period; >= FechaDesde.                                                                                                                                                                                                                                                                                                                                                          |
| · · `TotalPaginas`                                          | integer digits 4/0 >1 pat `[0-9]{1,4}`; integer digits 5/0 >1 pat `[0-9]{1,5}`                          | 0..1       | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 11     | Only when the printed representation has more than one page; equals the number of Pagina blocks.                                                                                                                                                                                                                                                                                              |
| · `Emisor`                                                  | (group)                                                                                                 | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 11     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `RNCEmisor`                                             | string pat `[0-9]{11}\|[0-9]{9}`                                                                        | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 11     | 9 or 11 digits; DGII checks it is an active authorised e-issuer without blocks.                                                                                                                                                                                                                                                                                                               |
| · · `RazonSocialEmisor`                                     | string len 1..150                                                                                       | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 11     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NombreComercial`                                       | string len 1..150                                                                                       | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 11     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `Sucursal`                                              | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 11     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `DireccionEmisor`                                       | string len 1..100                                                                                       | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 11     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `Municipio`                                             | string enum (582 values)                                                                                | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     | Code from Tabla III.                                                                                                                                                                                                                                                                                                                                                                          |
| · · `Provincia`                                             | string enum (582 values)                                                                                | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     | Code from Tabla III.                                                                                                                                                                                                                                                                                                                                                                          |
| · · `TablaTelefonoEmisor`                                   | (group)                                                                                                 | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     | Up to 3 TelefonoEmisor.                                                                                                                                                                                                                                                                                                                                                                       |
| · · · `TelefonoEmisor`                                      | string len 0..12 pat `\d{3}-\d{3}-\d{4}`                                                                | 1..3       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     | Format 999-999-9999.                                                                                                                                                                                                                                                                                                                                                                          |
| · · `CorreoEmisor`                                          | string len 0..80 pat `\w+([-+.]\w+)*@\w+([-.]\w+)*\.\w+([-.]\w+)*`                                      | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `WebSite`                                               | string len 1..50                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `ActividadEconomica`                                    | string len 1..100                                                                                       | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `CodigoVendedor`                                        | string len 1..60                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 12     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NumeroFacturaInterna`                                  | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NumeroPedidoInterno`                                   | integer digits 20/0 pat `[0-9]{1,20}`                                                                   | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 12     | Digits only in the XSD.                                                                                                                                                                                                                                                                                                                                                                       |
| · · `ZonaVenta`                                             | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 12     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `RutaVenta`                                             | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 13     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `InformacionAdicionalEmisor`                            | string len 1..250                                                                                       | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 13     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `FechaEmision`                                          | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                            | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 13     | Must not precede the date the issuer became an e-issuer.                                                                                                                                                                                                                                                                                                                                      |
| · `Comprador`                                               | (group)                                                                                                 | 0..1,1..1  | 1   | 1   | 2   | 2   | 1   | 0   | 1   | 1   | 1   | 3   | 13     | For 33/34 the block follows the rules of the modified document (changed from 1 to 2 on 19-11-2021, page 2).                                                                                                                                                                                                                                                                                   |
| · · `RNCComprador`                                          | string pat `[0-9]{11}\|[0-9]{9}`                                                                        | 0..1,1..1  | 1   | 2   | 2   | 2   | 1   | 0   | 2   | 1   | 2   | 0   | 13     | 32: required when MontoTotal >= DOP 250,000.00 (optional below; leave empty and use IdentificadorExtranjero for a foreign buyer). 33/34: required when modifying a 32 of >= 250,000. 44: required when the buyer has RNC/cedula (diplomats use IdentificadorExtranjero instead). 46: required when a commercial free zone transfers goods to a resident and IdentificadorExtranjero is empty. |
| · · `IdentificadorExtranjero`                               | string len 1..20                                                                                        | 0..1       | 0   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 2   | 3   | 14     | 32 (and 33/34 referring to such a 32): buyer is foreign without RNC/cedula and amount > 250,000; RNCComprador then omitted. 44: foreign diplomat. 46: free zone transfer to a non-resident.                                                                                                                                                                                                   |
| · · `RazonSocialComprador`                                  | string len 1..150                                                                                       | 0..1,1..1  | 1   | 2   | 2   | 2   | 1   | 0   | 1   | 1   | 1   | 3   | 14     | 32: required when MontoTotal >= 250,000 (also 33/34 on such a 32). 46: required when RNCComprador or IdentificadorExtranjero is present.                                                                                                                                                                                                                                                      |
| · · `ContactoComprador`                                     | string len 1..80                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `CorreoComprador`                                       | string len 0..80 pat `\w+([-+.]\w+)*@\w+([-.]\w+)*\.\w+([-.]\w+)*`                                      | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `DireccionComprador`                                    | string len 1..100                                                                                       | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `MunicipioComprador`                                    | string enum (582 values)                                                                                | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 15     | Tabla III.                                                                                                                                                                                                                                                                                                                                                                                    |
| · · `ProvinciaComprador`                                    | string enum (582 values)                                                                                | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 15     | Tabla III.                                                                                                                                                                                                                                                                                                                                                                                    |
| · · `PaisComprador`                                         | string len 0..60 pat `(\D[^0-9]+[a-zA-ZñÑáéíóúÁÉÍÓÚ])`                                                  | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 15     | Country name (letters only).                                                                                                                                                                                                                                                                                                                                                                  |
| · · `FechaEntrega`                                          | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                            | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `ContactoEntrega`                                       | string len 1..100                                                                                       | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `DireccionEntrega`                                      | string len 1..100                                                                                       | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `TelefonoAdicional`                                     | string len 0..12 pat `\d{3}-\d{3}-\d{4}`                                                                | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `FechaOrdenCompra`                                      | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                            | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NumeroOrdenCompra`                                     | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 15     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `CodigoInternoComprador`                                | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `ResponsablePago`                                       | string len 0..20 pat `[a-zA-ZñÑáéíóúÁÉÍÓÚ,\s]*`; string len 0..20 pat `^[a-zA-ZñÑáéíóúÁÉÍÓÚ,\s]*$`      | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 16     | Letters only in XSD.                                                                                                                                                                                                                                                                                                                                                                          |
| · · `InformacionAdicionalComprador`                         | string len 1..150                                                                                       | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 16     | PDF spells the tag <Informacionadicionalcomprador>; XSD uses InformacionAdicionalComprador.                                                                                                                                                                                                                                                                                                   |
| · `InformacionesAdicionales`                                | (group)                                                                                                 | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `FechaEmbarque`                                         | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                            | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NumeroEmbarque`                                        | string len 1..25                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NumeroContenedor`                                      | string len 1..100                                                                                       | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NumeroReferencia`                                      | integer digits 20/0 pat `[0-9]{1,20}`; string len 1..20                                                 | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NombrePuertoEmbarque`                                  | string len 1..40                                                                                        | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `CondicionesEntrega`                                    | string len 0..3 pat `\D[^0-9]+[a-zA-ZñÑáéíóúÁÉÍÓÚ]`                                                     | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 16     | Incoterm-like 3-letter code (CIF, FOB...).                                                                                                                                                                                                                                                                                                                                                    |
| · · `TotalFob`                                              | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `Seguro`                                                | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 16     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `Flete`                                                 | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 17     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `OtrosGastos`                                           | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 17     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `TotalCif`                                              | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 17     | FOB + freight + insurance + other costs.                                                                                                                                                                                                                                                                                                                                                      |
| · · `RegimenAduanero`                                       | string len 0..35 pat `(\D[^0-9]+[a-zA-ZñÑáéíóúÁÉÍÓÚ])`                                                  | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 17     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NombrePuertoSalida`                                    | string len 1..40                                                                                        | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 17     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NombrePuertoDesembarque`                               | string len 1..40                                                                                        | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 17     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `PesoBruto`                                             | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 17     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `PesoNeto`                                              | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 17     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `UnidadPesoBruto`                                       | integer enum (62 values); string enum (62 values)                                                       | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 17     | Tabla IV.                                                                                                                                                                                                                                                                                                                                                                                     |
| · · `UnidadPesoNeto`                                        | integer enum (62 values); string enum (62 values)                                                       | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 17     | Tabla IV.                                                                                                                                                                                                                                                                                                                                                                                     |
| · · `CantidadBulto`                                         | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 17     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `UnidadBulto`                                           | integer enum (62 values); string enum (62 values)                                                       | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 18     | Tabla IV.                                                                                                                                                                                                                                                                                                                                                                                     |
| · · `VolumenBulto`                                          | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 18     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `UnidadVolumen`                                         | integer enum (62 values); string enum (62 values)                                                       | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 18     | Tabla IV.                                                                                                                                                                                                                                                                                                                                                                                     |
| · `Transporte`                                              | (group)                                                                                                 | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0!  | 18     | XSD 47 also has a Transporte block (only PaisDestino).                                                                                                                                                                                                                                                                                                                                        |
| · · `ViaTransporte`                                         | string enum 01, 02, 03                                                                                  | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 18     | 01 land, 02 sea, 03 air.                                                                                                                                                                                                                                                                                                                                                                      |
| · · `PaisOrigen`                                            | string len 0..60 pat `(\D[^0-9]+[a-zA-ZñÑáéíóúÁÉÍÓÚ])`                                                  | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 18     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `DireccionDestino`                                      | string len 1..100                                                                                       | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 18     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `PaisDestino`                                           | string len 0..60 pat `(\D[^0-9]+[a-zA-ZñÑáéíóúÁÉÍÓÚ])`; string len 0..60 pat `[a-zA-ZñÑáéíóúÁÉÍÓÚ,\s]*` | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 3   | 18     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `RNCIdentificacionCompaniaTransportista`                | string len 1..20                                                                                        | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 18     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NombreCompaniaTransportista`                           | string len 1..150                                                                                       | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 18     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NumeroViaje`                                           | string len 1..20                                                                                        | 0..1       | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 0   | 3   | 0   | 18     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `Conductor`                                             | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 19     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `DocumentoTransporte`                                   | integer digits 20/0 pat `[0-9]{1,20}`                                                                   | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 19     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `Ficha`                                                 | string len 1..10                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 19     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `Placa`                                                 | string len 1..7                                                                                         | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 19     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `RutaTransporte`                                        | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 19     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `ZonaTransporte`                                        | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 19     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `NumeroAlbaran`                                         | string len 1..20                                                                                        | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 3   | 0   | 19     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · `Totales`                                                 | (group)                                                                                                 | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 19     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `MontoGravadoTotal`                                     | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 19     | Present when any MontoGravadoI1/I2/I3 is present; equals their sum.                                                                                                                                                                                                                                                                                                                           |
| · · `MontoGravadoI1`                                        | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 20     | Present when a line has IndicadorFacturacion=1. Sum of MontoItem of those lines minus global discounts plus global surcharges; divided by 1.18 when IndicadorMontoGravado=1 (see A.5 for Norma 10-07).                                                                                                                                                                                        |
| · · `MontoGravadoI2`                                        | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 20     | Same as I1 for IndicadorFacturacion=2 (16%).                                                                                                                                                                                                                                                                                                                                                  |
| · · `MontoGravadoI3`                                        | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 21     | Same for IndicadorFacturacion=3 (0%).                                                                                                                                                                                                                                                                                                                                                         |
| · · `MontoExento`                                           | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 21     | Present when a line has IndicadorFacturacion=4; sum of those lines -/+ global discounts/surcharges.                                                                                                                                                                                                                                                                                           |
| · · `ITBIS1`                                                | integer digits 2/0 pat `[0-9]{1,2}`                                                                     | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 21     | Rate as integer percent (18) when a rate-1 line exists.                                                                                                                                                                                                                                                                                                                                       |
| · · `ITBIS2`                                                | integer digits 2/0 pat `[0-9]{1,2}`                                                                     | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 21     | 16 when a rate-2 line exists.                                                                                                                                                                                                                                                                                                                                                                 |
| · · `ITBIS3`                                                | integer digits 2/0 pat `[0-9]{1,2}`                                                                     | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 22     | 0 when a rate-3 line exists.                                                                                                                                                                                                                                                                                                                                                                  |
| · · `TotalITBIS`                                            | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 22     | Sum TotalITBIS1+2+3; present when any of them is.                                                                                                                                                                                                                                                                                                                                             |
| · · `TotalITBIS1`                                           | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 22     | (MontoGravadoI1 + ISC codes 006-039 that form part of the ITBIS base) x 18%.                                                                                                                                                                                                                                                                                                                  |
| · · `TotalITBIS2`                                           | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 22     | MontoGravadoI2 x 16%.                                                                                                                                                                                                                                                                                                                                                                         |
| · · `TotalITBIS3`                                           | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 22     | MontoGravadoI3 x 0% (i.e. 0.00).                                                                                                                                                                                                                                                                                                                                                              |
| · · `MontoImpuestoAdicional`                                | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 22     | Sum of all ISC specific + ISC ad valorem + other additional taxes; >0. For 44 only codes 001-005 apply.                                                                                                                                                                                                                                                                                       |
| · · `ImpuestosAdicionales`                                  | (group)                                                                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 23     | When any line carries a non-ITBIS tax; up to 20 ImpuestoAdicional groups.                                                                                                                                                                                                                                                                                                                     |
| · · · `ImpuestoAdicional`                                   | (group)                                                                                                 | 1..20      | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | —      | Container per tax code.                                                                                                                                                                                                                                                                                                                                                                       |
| · · · · `TipoImpuesto`                                      | string enum (39 values)                                                                                 | 0..1,1..1  | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 23     | Code from Tabla I (44: only 001-005).                                                                                                                                                                                                                                                                                                                                                         |
| · · · · `TasaImpuestoAdicional`                             | decimal digits 5/2 >0 pat `[0-9]{1,3}(.[0-9]{1,2})?`                                                    | 0..1,1..1  | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 23     | Rate of that code; for ISC codes 006-022 it must equal the rate in force on FechaEmision (indexed quarterly).                                                                                                                                                                                                                                                                                 |
| · · · · `MontoImpuestoSelectivoConsumoEspecifico`           | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 23     | When code 006-022 present (and mandatory whenever 006-039 present except bulk unit 18); formula in A.5.                                                                                                                                                                                                                                                                                       |
| · · · · `MontoImpuestoSelectivoConsumoAdvalorem`            | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 24     | When code 023-039 present; formula in A.5.                                                                                                                                                                                                                                                                                                                                                    |
| · · · · `OtrosImpuestosAdicionales`                         | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1,1..1  | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 25     | When code 001-005 present; formula in A.5.                                                                                                                                                                                                                                                                                                                                                    |
| · · `MontoTotal`                                            | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 26     | MontoGravadoTotal + MontoExento + TotalITBIS + MontoImpuestoAdicional. Equals the sum of MontoSubtotalPagina when Paginacion is used. For 34, <= total of the credited document (cumulative over all credit notes).                                                                                                                                                                           |
| · · `MontoNoFacturable`                                     | decimal digits 18/2 pat `[+-]?[0-9]{1,16}(.[0-9]{1,2})?`                                                | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 2   | 0   | 27     | When a line has IndicadorFacturacion=0; sum of those MontoItem; may be negative.                                                                                                                                                                                                                                                                                                              |
| · · `MontoPeriodo`                                          | decimal digits 18/2 pat `[+-]?[0-9]{1,16}(.[0-9]{1,2})?`                                                | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 27     | MontoTotal + MontoNoFacturable.                                                                                                                                                                                                                                                                                                                                                               |
| · · `SaldoAnterior`                                         | decimal digits 18/2 pat `[+-]?[0-9]{1,16}(.[0-9]{1,2})?`                                                | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 27     | Informative, may be negative.                                                                                                                                                                                                                                                                                                                                                                 |
| · · `MontoAvancePago`                                       | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 27     | Advance already paid.                                                                                                                                                                                                                                                                                                                                                                         |
| · · `ValorPagar`                                            | decimal digits 18/2 pat `[+-]?[0-9]{1,16}(.[0-9]{1,2})?`                                                | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 27     | MontoTotal - MontoAvancePago +/- SaldoAnterior (minus Norma 10-07 discount when applicable).                                                                                                                                                                                                                                                                                                  |
| · · `TotalITBISRetenido`                                    | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 0   | 28     | When any line has MontoITBISRetenido; equals their sum; >= 0.                                                                                                                                                                                                                                                                                                                                 |
| · · `TotalISRRetencion`                                     | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 2   | 28     | When any line has MontoISRRetenido; equals their sum; >= 0.                                                                                                                                                                                                                                                                                                                                   |
| · · `TotalITBISPercepcion`                                  | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 0   | 28     | Perception regime is not in force (footnote 32) - do not emit.                                                                                                                                                                                                                                                                                                                                |
| · · `TotalISRPercepcion`                                    | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 0   | 28     | Perception regime not in force - do not emit.                                                                                                                                                                                                                                                                                                                                                 |
| · `OtraMoneda`                                              | (group)                                                                                                 | 0..1       | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 28     | Only when the document is invoiced in a foreign currency.                                                                                                                                                                                                                                                                                                                                     |
| · · `TipoMoneda`                                            | string enum (17 values)                                                                                 | 0..1       | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 29     | ISO code from Tabla II.                                                                                                                                                                                                                                                                                                                                                                       |
| · · `TipoCambio`                                            | decimal digits 7/4 >0 pat `[0-9]{1,3}(.[0-9]{1,4})?`; decimal digits 7/4 pat `[0-9]{1,3}(.[0-9]{1,4})?` | 0..1       | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 29     | Required with TipoMoneda; DOP per 1 unit of foreign currency, up to 4 decimals.                                                                                                                                                                                                                                                                                                               |
| · · `MontoGravadoTotalOtraMoneda`                           | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 29     | Foreign-currency mirror of MontoGravadoTotal.                                                                                                                                                                                                                                                                                                                                                 |
| · · `MontoGravado1OtraMoneda`                               | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 30     | Mirror of MontoGravadoI1.                                                                                                                                                                                                                                                                                                                                                                     |
| · · `MontoGravado2OtraMoneda`                               | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 30     | Mirror of MontoGravadoI2.                                                                                                                                                                                                                                                                                                                                                                     |
| · · `MontoGravado3OtraMoneda`                               | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 31     | Mirror of MontoGravadoI3.                                                                                                                                                                                                                                                                                                                                                                     |
| · · `MontoExentoOtraMoneda`                                 | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 31     | Mirror of MontoExento.                                                                                                                                                                                                                                                                                                                                                                        |
| · · `TotalITBISOtraMoneda`                                  | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 31     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `TotalITBIS1OtraMoneda`                                 | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 32     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `TotalITBIS2OtraMoneda`                                 | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 32     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `TotalITBIS3OtraMoneda`                                 | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 32     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · `MontoImpuestoAdicionalOtraMoneda`                      | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 32     | Compute in DOP first, then convert with TipoCambio.                                                                                                                                                                                                                                                                                                                                           |
| · · `ImpuestosAdicionalesOtraMoneda`                        | (group)                                                                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 33     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · · `ImpuestoAdicionalOtraMoneda`                         | (group)                                                                                                 | 1..20      | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | —      |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · · · `TipoImpuestoOtraMoneda`                            | string enum (39 values)                                                                                 | 0..1,1..1  | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 33     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · · · `TasaImpuestoAdicionalOtraMoneda`                   | decimal digits 5/2 >0 pat `[0-9]{1,3}(.[0-9]{1,2})?`                                                    | 0..1,1..1  | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 33     |                                                                                                                                                                                                                                                                                                                                                                                               |
| · · · · `MontoImpuestoSelectivoConsumoEspecificoOtraMoneda` | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 33     | DOP amount / TipoCambio.                                                                                                                                                                                                                                                                                                                                                                      |
| · · · · `MontoImpuestoSelectivoConsumoAdvaloremOtraMoneda`  | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 34     | DOP amount / TipoCambio.                                                                                                                                                                                                                                                                                                                                                                      |
| · · · · `OtrosImpuestosAdicionalesOtraMoneda`               | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                 | 0..1       | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 34     | DOP amount / TipoCambio.                                                                                                                                                                                                                                                                                                                                                                      |
| · · `MontoTotalOtraMoneda`                                  | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                                    | 0..1       | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 34     | Sum of the foreign-currency totals; when any foreign amount exists.                                                                                                                                                                                                                                                                                                                           |

#### A.3.2 DetallesItems (lines) — pp. 36–45

| Tag                                         | XSD type / facets                                                                               | XSD occurs       | 31  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47  | PDF p. | Condition / note (own words)                                                                                                               |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------- | ---------------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `DetallesItems`                             | (group)                                                                                         | 1..1             | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | —      |                                                                                                                                            |
| · `Item`                                    | (group)                                                                                         | 1..1000,1..10000 | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 36     | At least one line.                                                                                                                         |
| · · `NumeroLinea`                           | integer digits 4/0 >=1 <=1000 pat `[0-9]{0,4}`; integer digits 5/0 >=1 <=10000 pat `[0-9]{1,5}` | 1..1             | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 36     | Sequential from 1.                                                                                                                         |
| · · `TablaCodigosItem`                      | (group)                                                                                         | 0..1             | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 36     | Up to 5 CodigosItem pairs.                                                                                                                 |
| · · · `CodigosItem`                         | (group)                                                                                         | 1..5             | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | —      |                                                                                                                                            |
| · · · · `TipoCodigo`                        | string len 1..14                                                                                | 1..1             | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 36     | Free text, e.g. EAN, PLU, DUN, Interna.                                                                                                    |
| · · · · `CodigoItem`                        | string len 1..35                                                                                | 1..1             | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 36     |                                                                                                                                            |
| · · `IndicadorFacturacion`                  | integer enum 0, 1, 2, 3, 4                                                                      | 1..1             | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 37     | 0 non-billable, 1 ITBIS 18%, 2 ITBIS 16%, 3 ITBIS 0%, 4 exempt. Types 43, 44, 47 must use 4; type 46 must use 3.                           |
| · · `Retencion`                             | (group)                                                                                         | 0..1,1..1        | 2   | 0   | 2   | 2   | 1   | 0   | 0   | 0   | 0   | 1   | 37     | When the line has a withholding.                                                                                                           |
| · · · `IndicadorAgenteRetencionoPercepcion` | integer enum 1, 2                                                                               | 0..1,1..1        | 2   | 0   | 2   | 2   | 1   | 0   | 0   | 0   | 0   | 1   | 37     | 1 = withholding (R), 2 = perception (P, not in force).                                                                                     |
| · · · `MontoITBISRetenido`                  | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 0   | 37     | ITBIS withheld by the buyer for this line; when line is exempt (4) and indicator = 1, send 0.                                              |
| · · · `MontoISRRetenido`                    | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1,1..1        | 2   | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 1   | 37     | Income tax withheld; for 41 only when there is a withholding and IndicadorBienoServicio=2.                                                 |
| · · `NombreItem`                            | string len 1..80                                                                                | 1..1             | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 38     |                                                                                                                                            |
| · · `IndicadorBienoServicio`                | integer enum 1, 2                                                                               | 1..1             | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 38     | 1 good, 2 service; type 47 must be 2.                                                                                                      |
| · · `DescripcionItem`                       | string len 1..1000                                                                              | 0..1             | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 38     |                                                                                                                                            |
| · · `CantidadItem`                          | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                         | 1..1             | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 38     | > 0.                                                                                                                                       |
| · · `UnidadMedida`                          | integer enum (62 values); string enum (62 values)                                               | 0..1             | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 38     | Tabla IV.                                                                                                                                  |
| · · `CantidadReferencia`                    | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 38     | When line carries ISC code 006-022 (alcohol/tobacco presentation size).                                                                    |
| · · `UnidadReferencia`                      | integer enum (62 values); string enum (62 values)                                               | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 38     | When CantidadReferencia present.                                                                                                           |
| · · `TablaSubcantidad`                      | (group)                                                                                         | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 39     | When code 006-039 present; up to 5 pairs.                                                                                                  |
| · · · `SubcantidadItem`                     | (group)                                                                                         | 1..5             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | —      |                                                                                                                                            |
| · · · · `Subcantidad`                       | decimal digits 19/3 pat `[0-9]{1,16}(.[0-9]{1,3})?`                                             | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 39     | Absolute alcohol litres per unit / cigarettes per pack (codes 006-022).                                                                    |
| · · · · `CodigoSubcantidad`                 | integer enum (62 values); string enum (62 values)                                               | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 39     | Tabla IV.                                                                                                                                  |
| · · `GradosAlcohol`                         | decimal digits 5/2 >0 pat `[0-9]{1,3}(.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 40     | When code 006-018 (alcoholic drinks).                                                                                                      |
| · · `PrecioUnitarioReferencia`              | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                         | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 40     | When code 023-039; the retail price (PVP) used as ad valorem base.                                                                         |
| · · `FechaElaboracion`                      | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                    | 0..1             | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 40     |                                                                                                                                            |
| · · `FechaVencimientoItem`                  | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})`                    | 0..1             | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 41     |                                                                                                                                            |
| · · `Mineria`                               | (group)                                                                                         | 0..1             | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 2   | 0   | 41     | Only for mineral sales (gold, silver...).                                                                                                  |
| · · · `PesoNetoKilogramo`                   | decimal digits 19/3 pat `[0-9]{1,16}(.[0-9]{1,3})?`                                             | 0..1             | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 2   | 0   | 41     |                                                                                                                                            |
| · · · `PesoNetoMineria`                     | decimal digits 19/3 pat `[0-9]{1,16}(.[0-9]{1,3})?`                                             | 0..1             | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 2   | 0   | 41     |                                                                                                                                            |
| · · · `TipoAfiliacion`                      | integer enum 1, 2                                                                               | 0..1             | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 2   | 0   | 41     | 1 affiliated, 2 not affiliated.                                                                                                            |
| · · · `Liquidacion`                         | integer enum 1, 2                                                                               | 0..1             | 0   | 2   | 2   | 2   | 0   | 0   | 0   | 0   | 2   | 0   | 41     | 1 provisional, 2 final.                                                                                                                    |
| · · `PrecioUnitarioItem`                    | decimal digits 20/4 pat `(\d{1,16})(\.\d{1,4})?`                                                | 1..1             | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 41     | Up to 4 decimals; >= 0.                                                                                                                    |
| · · `DescuentoMonto`                        | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 42     | Sum of MontoSubDescuento; when the line has a discount.                                                                                    |
| · · `TablaSubDescuento`                     | (group)                                                                                         | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 42     | Up to 12 SubDescuento.                                                                                                                     |
| · · · `SubDescuento`                        | (group)                                                                                         | 1..12            | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | —      |                                                                                                                                            |
| · · · · `TipoSubDescuento`                  | string enum $, %                                                                                | 1..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 42     | "$" or "%".                                                                                                                                |
| · · · · `SubDescuentoPorcentaje`            | decimal digits 5/2 >0 pat `[0-9]{1,3}(.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 42     | When TipoSubDescuento = %.                                                                                                                 |
| · · · · `MontoSubDescuento`                 | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 42     | Always the amount; if % then PrecioUnitarioItem x % x CantidadItem.                                                                        |
| · · `RecargoMonto`                          | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 43     | Sum of MontoSubRecargo.                                                                                                                    |
| · · `TablaSubRecargo`                       | (group)                                                                                         | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 43     | Up to 12.                                                                                                                                  |
| · · · `SubRecargo`                          | (group)                                                                                         | 1..12            | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | —      |                                                                                                                                            |
| · · · · `TipoSubRecargo`                    | string enum $, %                                                                                | 1..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 43     |                                                                                                                                            |
| · · · · `SubRecargoPorcentaje`              | decimal digits 5/2 >0 pat `[0-9]{1,3}(.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 43     |                                                                                                                                            |
| · · · · `MontoSubRecargo`                   | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 43     |                                                                                                                                            |
| · · `TablaImpuestoAdicional`                | (group)                                                                                         | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 43     | When the line carries additional taxes; max 2 codes per line.                                                                              |
| · · · `ImpuestoAdicional`                   | (group)                                                                                         | 1..2             | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | —      |                                                                                                                                            |
| · · · · `TipoImpuesto`                      | string enum (39 values)                                                                         | 1..1             | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 44     | Tabla I; 44 only 001-005.                                                                                                                  |
| · · `OtraMonedaDetalle`                     | (group)                                                                                         | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 44     | When the line is priced in foreign currency.                                                                                               |
| · · · `PrecioOtraMoneda`                    | decimal digits 20/4 pat `(\d{1,16})(\.\d{1,4})?`                                                | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 44     |                                                                                                                                            |
| · · · `DescuentoOtraMoneda`                 | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 44     |                                                                                                                                            |
| · · · `RecargoOtraMoneda`                   | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 44     |                                                                                                                                            |
| · · · `MontoItemOtraMoneda`                 | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 44     | PrecioOtraMoneda x Cantidad - DescuentoOtraMoneda + RecargoOtraMoneda.                                                                     |
| · · `MontoItem`                             | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 1..1             | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 45     | PrecioUnitarioItem x CantidadItem - DescuentoMonto + RecargoMonto; must be 0 on a credit note with CodigoModificacion=2 (text correction). |

#### A.3.3 Subtotales (informative) — pp. 46–48

| Tag                             | XSD type / facets                                    | XSD occurs | 31  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47  | PDF p. | Condition / note (own words)              |
| ------------------------------- | ---------------------------------------------------- | ---------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ------ | ----------------------------------------- |
| `Subtotales`                    | (group)                                              | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 46     | Informative only; up to 20 Subtotal.      |
| · `Subtotal`                    | (group)                                              | 1..20      | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 46     |                                           |
| · · `NumeroSubTotal`            | integer digits 2/0 pat `[0-9]{1,2}`                  | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 46     |                                           |
| · · `DescripcionSubtotal`       | string len 1..40                                     | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 46     |                                           |
| · · `Orden`                     | integer digits 2/0 pat `[0-9]{1,2}`                  | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 46     |                                           |
| · · `SubTotalMontoGravadoTotal` | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 0   | 46     |                                           |
| · · `SubTotalMontoGravadoI1`    | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 0   | 0   | 46     |                                           |
| · · `SubTotalMontoGravadoI2`    | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 0   | 0   | 46     |                                           |
| · · `SubTotalMontoGravadoI3`    | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 0   | 47     |                                           |
| · · `SubTotaITBIS`              | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 0   | 47     | Tag really is "SubTotaITBIS" (missing l). |
| · · `SubTotaITBIS1`             | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 0   | 0   | 47     |                                           |
| · · `SubTotaITBIS2`             | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 0   | 0   | 47     |                                           |
| · · `SubTotaITBIS3`             | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 0   | 3   | 3   | 0   | 47     |                                           |
| · · `SubTotalImpuestoAdicional` | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 0   | 0   | 47     |                                           |
| · · `SubTotalExento`            | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 47     |                                           |
| · · `MontoSubTotal`             | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 47     |                                           |
| · · `Lineas`                    | integer digits 2/0 pat `[0-9]{1,2}`                  | 0..1       | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 3   | 48     |                                           |

#### A.3.4 DescuentosORecargos (global discounts/surcharges) — pp. 49–50

| Tag                                         | XSD type / facets                                    | XSD occurs | 31  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47  | PDF p. | Condition / note (own words)                                                                 |
| ------------------------------------------- | ---------------------------------------------------- | ---------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ------ | -------------------------------------------------------------------------------------------- |
| `DescuentosORecargos`                       | (group)                                              | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 49     | Only when a global discount/surcharge exists; up to 20 lines.                                |
| · `DescuentoORecargo`                       | (group)                                              | 1..20      | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 49     |                                                                                              |
| · · `NumeroLinea`                           | integer digits 2/0 pat `[0-9]{1,2}`                  | 1..1       | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 49     | 1..20 sequential.                                                                            |
| · · `TipoAjuste`                            | string enum D, R                                     | 1..1       | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 49     | D discount, R surcharge.                                                                     |
| · · `IndicadorNorma1007`                    | integer enum 0, 1                                    | 0..1       | 3   | 3   | 3   | 3   | 0   | 0   | 0   | 3   | 0   | 0   | 49     | 1 when the discount follows Norma 10-07 (then IndicadorMontoGravado must be 1).              |
| · · `DescripcionDescuentooRecargo`          | string len 1..45                                     | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 49     |                                                                                              |
| · · `TipoValor`                             | string enum $, %                                     | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 50     | "%" or "$". Must be % when items have different additional-tax codes (TipoImpuesto).         |
| · · `ValorDescuentooRecargo`                | decimal digits 5/2 >0 pat `[0-9]{1,3}(.[0-9]{1,2})?` | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 50     | When TipoValor = %.                                                                          |
| · · `MontoDescuentooRecargo`                | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 50     | Always the amount (also when %).                                                             |
| · · `MontoDescuentooRecargoOtraMoneda`      | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?` | 0..1       | 3   | 3   | 3   | 3   | 3   | 0   | 3   | 3   | 3   | 0   | 50     |                                                                                              |
| · · `IndicadorFacturacionDescuentooRecargo` | integer enum 1, 2, 3, 4                              | 0..1       | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 2   | 2   | 0   | 50     | Which tax bucket (1..4) the adjustment affects; one line per bucket when it affects several. |

#### A.3.5 Paginacion — pp. 51–56

| Tag                                                      | XSD type / facets                                                                               | XSD occurs       | 31  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47  | PDF p. | Condition / note (own words)                                 |
| -------------------------------------------------------- | ----------------------------------------------------------------------------------------------- | ---------------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ------ | ------------------------------------------------------------ |
| `Paginacion`                                             | (group)                                                                                         | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 51     | Only when the printed representation has more than one page. |
| · `Pagina`                                               | (group)                                                                                         | 1..1000,1..10000 | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 51     | One per page.                                                |
| · · `PaginaNo`                                           | integer digits 4/0 >=1 <=1000 pat `[0-9]{1,4}`; integer digits 5/0 >=1 <=10000 pat `[0-9]{1,5}` | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 51     | Sequential from 1.                                           |
| · · `NoLineaDesde`                                       | integer digits 4/0 >=1 <=1000 pat `[0-9]{1,4}`; integer digits 5/0 >=1 <=10000 pat `[0-9]{1,5}` | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 51     | First NumeroLinea on the page; <= NoLineaHasta.              |
| · · `NoLineaHasta`                                       | integer digits 4/0 >=1 <=1000 pat `[0-9]{1,4}`; integer digits 5/0 >=1 <=10000 pat `[0-9]{1,5}` | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 51     | Last NumeroLinea on the page.                                |
| · · `SubtotalMontoGravadoPagina`                         | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 52     | Sum of the three page gravado subtotals.                     |
| · · `SubtotalMontoGravado1Pagina`                        | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 52     |                                                              |
| · · `SubtotalMontoGravado2Pagina`                        | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 52     |                                                              |
| · · `SubtotalMontoGravado3Pagina`                        | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 53     |                                                              |
| · · `SubtotalExentoPagina`                               | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 0   | 2   | 53     |                                                              |
| · · `SubtotalItbisPagina`                                | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 53     |                                                              |
| · · `SubtotalItbis1Pagina`                               | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 54     |                                                              |
| · · `SubtotalItbis2Pagina`                               | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 0   | 0   | 54     |                                                              |
| · · `SubtotalItbis3Pagina`                               | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 54     |                                                              |
| · · `SubtotalImpuestoAdicionalPagina`                    | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                         | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 55     |                                                              |
| · · `SubtotalImpuestoAdicional`                          | (group)                                                                                         | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 55     |                                                              |
| · · · `SubtotalImpuestoSelectivoConsumoEspecificoPagina` | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                         | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 0   | 2   | 0   | 0   | 55     | Specific + ad valorem ISC of the page.                       |
| · · · `SubtotalOtrosImpuesto`                            | decimal digits 18/2 >0 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                         | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 0   | 0   | 55     |                                                              |
| · · `MontoSubtotalPagina`                                | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 56     | Gravado + exento + ITBIS + additional tax of the page.       |
| · · `SubtotalMontoNoFacturablePagina`                    | decimal digits 18/2 pat `[0-9]{1,16}(\.[0-9]{1,2})?`                                            | 0..1             | 2   | 2   | 2   | 2   | 0   | 0   | 2   | 2   | 2   | 0   | 56     |                                                              |

#### A.3.6 InformacionReferencia — pp. 57–58

| Tag                      | XSD type / facets                                                            | XSD occurs | 31  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47  | PDF p. | Condition / note (own words)                                                                                                           |
| ------------------------ | ---------------------------------------------------------------------------- | ---------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ------ | -------------------------------------------------------------------------------------------------------------------------------------- |
| `InformacionReferencia`  | (group)                                                                      | 0..1,1..1  | 2   | 2   | 1   | 1   | 2   | 2   | 2   | 2   | 2   | 2   | 57     | Mandatory on 33/34; on other types only when replacing a paper NCF issued during contingency (code 4) or code 5.                       |
| · `NCFModificado`        | string len 11..19                                                            | 0..1,1..1  | 2   | 2   | 1   | 1   | 2   | 2   | 2   | 2   | 2   | 2   | 57     | e-NCF (13) or paper NCF (11 "B..." or 19 "A..."/"P..."); must have been reported to DGII; same issuer RNC unless RNCOtroContribuyente. |
| · `RNCOtroContribuyente` | string pat `[0-9]{11}\|[0-9]{9}`                                             | 0..1       | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 2   | 57     | When the modified document was issued under another RNC (merger, split, dissolution).                                                  |
| · `FechaNCFModificado`   | string pat `(3[01]\|[12][0-9]\|0?[1-9])\-(1[012]\|0?[1-9])\-((19\|20)\d{2})` | 0..1,1..1  | 2   | 2   | 1   | 1   | 2   | 2   | 2   | 2   | 2   | 2   | 58     | Issue date of the modified document.                                                                                                   |
| · `CodigoModificacion`   | integer enum 1, 2, 3, 4, 5                                                   | 0..1,1..1  | 2   | 2   | 1   | 1   | 2   | 2   | 2   | 2   | 2   | 2   | 58     | 1 cancel, 2 text fix, 3 amount fix, 4 contingency replacement, 5 reference to a consumer invoice (codes 1-3 only on 33/34; R120).      |
| · `RazonModificacion`    | string len 1..90                                                             | 0..1       | 0   | 0   | 3   | 3   | 0   | 0   | 0   | 0   | 0   | 0   | 58     | Free text reason.                                                                                                                      |

#### A.3.7 FechaHoraFirma — p. 59

| Tag              | XSD type / facets                                                                                                                   | XSD occurs | 31  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47  | PDF p. | Condition / note (own words)                           |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------- | ---------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ------ | ------------------------------------------------------ |
| `FechaHoraFirma` | string len 0..19 pat `(3[01]\|[12][0-9]\|0[1-9])-(1[0-2]\|0[1-9])-((19\|20)\d{2}) (2[0-3]\|[01]?[0-9]):([0-5]?[0-9]):([0-5]?[0-9])` | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 59     | dd-MM-yyyy HH:mm:ss, GMT-4; not later than DGII clock. |

#### A.3.8 Signature — p. 59

| Tag         | XSD type / facets                                     | XSD occurs | 31  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47  | PDF p. | Condition / note (own words)                 |
| ----------- | ----------------------------------------------------- | ---------- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | ------ | -------------------------------------------- |
| `Signature` | `ds:Signature` (XSD: `xs:any processContents="skip"`) | 1..1       | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 1   | 59     | XMLDSig enveloped signature (xs:any in XSD). |

#### A.3.9 Differences between the format PDF and the XSDs, and defects in the published files

Implementers should **validate against the XSDs** and also apply the FMT business rules.
Where the two differ, the safe choice is noted.

| #   | Topic                           | FMT says                                                                                                                                                                                                                                                                             | XSD says                                                                                                                                                                                                                                                         | Safe choice                                                                                                                                     |
| --- | ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | --- | --- | --- | --- | --- | --- | --- | --- | -------------------------------------------- |
| D1  | `IndicadorServicioTodoIncluido` | Not described anywhere in FMT, IT, DTE or DTS.                                                                                                                                                                                                                                       | Optional element in IdDoc of XSD-31/32/33/34/44/45, enum `1`.                                                                                                                                                                                                    | Never emit it until DGII documents it (Q14).                                                                                                    |
| D2  | XSD-31 does not compile         | —                                                                                                                                                                                                                                                                                    | `<xs:simpleType name=" IndicadorServicioTodoIncluidoType">` has a **leading space**; libxml2/lxml 6.1.3 refuses the schema ("QName … does not resolve"). Verified by compiling all XSDs with lxml.                                                               | Ship a locally patched copy (trim the space), keep the original next to it, and record the patch.                                               |
| D3  | XSD-RFCE does not compile       | —                                                                                                                                                                                                                                                                                    | Patterns use `(?:…)` (non-capturing groups; this is not XSD regex syntax), lines 122, 178, 219, 227. `FechaType` also contains `[$0-9]` (typo that allows `$`). After replacing `(?:` with `(` it compiles. (ACECF XSD has the same `(?:` defect; out of scope.) | Patched local copy; also self-check dates because of the `$` typo.                                                                              |
| D4  | `TipoIngresos` on 33/34         | Code 1 (FMT p.8)                                                                                                                                                                                                                                                                     | minOccurs 0 in XSD-33/34                                                                                                                                                                                                                                         | Always emit it.                                                                                                                                 |
| D5  | `TipoPago` on 41                | Code 1 (FMT p.9)                                                                                                                                                                                                                                                                     | minOccurs 0 in XSD-41                                                                                                                                                                                                                                            | Always emit it.                                                                                                                                 |
| D6  | `Transporte` on 47              | Area row says 0, but `PaisDestino` row says 3 for 47 (FMT p.18)                                                                                                                                                                                                                      | XSD-47 has `Transporte` with only `PaisDestino`                                                                                                                                                                                                                  | Allowed, optional.                                                                                                                              |
| D7  | Max detail lines                | FMT p.36 says the Item group repeats "up to 100" and NumeroLinea 1..100. Footnote 48 (p.36) says 1,000 lines for a 32 ≥ DOP 250k and 10,000 for a 32 < 250k. IT p.32 says 1,000 for every e-CF except a 32 < 250k (10,000). IT p.5 changelog (17-08-2022) says the maximum is 1,000. | `Item` maxOccurs 1000 and `NumeroLineaType` 1..1000 in all XSDs **except XSD-33 and XSD-34**: 10000 and 1..10000. XSD-32 caps at 1,000.                                                                                                                          | Cap at 1,000 lines for every type; treat 32 < 250k with more than 1,000 lines as unsupported (it cannot pass XSD-32).                           |
| D8  | Pagination limits               | `PaginaNo` 1..100, 3 digits (FMT p.51). `TotalPaginas` 3 digits (FMT p.11).                                                                                                                                                                                                          | `PaginaNo`, `NoLineaDesde/Hasta`: 1..1000 (1..10000 in 33/34). `TotalPaginas`: integer > 1, up to 4 digits (5 in 33/34).                                                                                                                                         | Respect the FMT limit (≤ 100 pages).                                                                                                            |
| D9  | DOP 250,000 boundary            | `RNCComprador` / `RazonSocialComprador`: required when the 32 total is **≥** 250,000.00 (FMT p.13–14). `IdentificadorExtranjero`: when total **>** 250,000.00 (FMT p.14). RFCE: used for totals **<** 250,000 (RFCE p.1–2).                                                          | —                                                                                                                                                                                                                                                                | Exactly 250,000.00 = full e-CF sent to DGII with buyer identified.                                                                              |
| D10 | Date format                     | `dd-MM-AAAA` (two-digit day and month) everywhere (e.g. FMT p.7).                                                                                                                                                                                                                    | `FechaValidationType` also accepts one-digit day/month (`0?[1-9]`). `FechaHoraFirma` (`DateTimeValidationType`) requires two digits for day and month, 1–2 for h/m/s.                                                                                            | Always zero-pad: `dd-MM-yyyy`, `dd-MM-yyyy HH:mm:ss`.                                                                                           |
| D11 | Decimal places                  | Amounts have 2 decimals (FMT; IT p.23).                                                                                                                                                                                                                                              | e-CF patterns allow 1 or 2 decimals; **XSD-RFCE patterns require exactly 2** when a fraction is present.                                                                                                                                                         | Always print amounts with exactly 2 decimals; prices with ≤ 4; quantities with ≤ 2.                                                             |
| D12 | Tag spelling                    | FMT writes `<Informacionadicionalcomprador>` (p.16), `< DescripcionSubtotal>`, `<NumeroContenedor >`.                                                                                                                                                                                | `InformacionAdicionalComprador`, `DescripcionSubtotal`, `NumeroContenedor`.                                                                                                                                                                                      | Use the XSD spelling. The subtotal tags really are `SubTotaITBIS`, `SubTotaITBIS1..3` (missing "l") in both FMT and XSD; keep them as they are. |
| D13 | `NumeroReferencia` type         | NUM, 20 (FMT p.16)                                                                                                                                                                                                                                                                   | `Integer20` in all XSDs except XSD-45 (`AlfNum20`).                                                                                                                                                                                                              | Digits only.                                                                                                                                    |
| D14 | `TipoCambio`                    | 3 integers + 4 decimals, > 0 (FMT p.29)                                                                                                                                                                                                                                              | `Decimal7D1or4`: max 3 integer digits; in XSD-41 the `> 0` bound is missing.                                                                                                                                                                                     | Rates must be < 1000 DOP per unit; reject currencies that would exceed it (not an issue for USD/EUR, but it is a hard limit).                   |
| D15 | Additional tax group in header  | `TipoImpuesto`, `TasaImpuestoAdicional` conditional                                                                                                                                                                                                                                  | Inside `ImpuestoAdicional` they are minOccurs 1, except XSD-34 (0) for `TipoImpuesto`/`TasaImpuestoAdicional`, and XSD-44/45 (0) for `TipoImpuestoOtraMoneda`/`TasaImpuestoAdicionalOtraMoneda`. `OtrosImpuestosAdicionales` is minOccurs 1 in XSD-44.           | Always emit code and rate in every group.                                                                                                       |
| D16 | Tabla I rates vs IT examples    | ISC specific rates in Tabla I (FMT p.61): 632.58 per code 006–018, 53.51 / 26.75 for cigarettes.                                                                                                                                                                                     | IT examples (p.24, p.26) use 617.93 and 25.86.                                                                                                                                                                                                                   | Rates are indexed quarterly (FMT p.61 fn 82, p.23 fn 20). They must be configurable data with validity dates, not constants.                    |
| D17 | Currency codes                  | Tabla II (FMT p.63) uses DGII codes: `CHY` for Chinese yuan (ISO is CNY), `VEF` (ISO now VES), `SCP` (Scottish pound, not ISO), `XDR`.                                                                                                                                               | `TipoMonedaType` enum: `BRL CAD CHF CHY XDR DKK EUR GBP JPY NOK SCP SEK USD VEF HTG MXN COP`.                                                                                                                                                                    | Map Odoo `res.currency.name` to the DGII code; CNY→CHY, VES→VEF; refuse others.                                                                 |
| D18 | Municipality code               | Tabla III row "030001 MUNICIPIO NEIBA" breaks the NN NN 00 pattern (expected 030100).                                                                                                                                                                                                | The XSD enumeration has the same 030001 (582 codes, identical in all XSDs and in FMT; verified).                                                                                                                                                                 | Use the published code.                                                                                                                         |
| D19 | `UnidadMedidaType` base         | Codes 1–62 (FMT p.86–88)                                                                                                                                                                                                                                                             | Base `xs:integer` in most XSDs, `xs:string` in XSD-33/34/44; same values.                                                                                                                                                                                        | Emit plain integers without leading zeros.                                                                                                      |
| D20 | File name example               | DTE p.4: `<RNC><e-NCF>.xml` with a 13-char e-NCF (shown here with a fictional RNC: `199009002E310000000001.xml`).                                                                                                                                                                    | DTS p.12/16 examples have an 11-char e-NCF (`E3100000001`).                                                                                                                                                                                                      | Follow DTE (13 characters).                                                                                                                     |
| D21 | `Comprador` in RFCE             | Area code 3, optional (RFCE p.6).                                                                                                                                                                                                                                                    | XSD-RFCE: `Comprador` minOccurs **1**, all children optional. "No empty tags" rule (DTE p.6).                                                                                                                                                                    | See Q15. Schema-valid choice: always emit `Comprador`; when no buyer data exists the element would be empty, which conflicts with DTE p.6.      |
| D22 | `CodigoModificacion`            | Codes 1–3 only on 33/34 (FMT p.58 fn 80). Code 5 "only for issuing a Factura de Crédito Fiscal" (fn 81). Also says "conditional on code = 4", which reads like an editing slip.                                                                                                      | Enum 1–5 in all XSDs.                                                                                                                                                                                                                                            | Validate in code (R120): 34 → 1, 2 or 3; 33 → 3; other types → 4 (contingency replacement) or 5 (on 31 only).                                   |
| D23 | e-NCF letter and type           | IT p.15: `E` + 2-digit type + 10-digit sequence.                                                                                                                                                                                                                                     | Pattern only checks 13 alphanumerics.                                                                                                                                                                                                                            | Enforce `^E(31                                                                                                                                  | 32  | 33  | 34  | 41  | 43  | 44  | 45  | 46  | 47)\d{10}$`and the prefix equal to`TipoeCF`. |

---

### A.4 Code lists (exact XSD values)

All enumerations are identical across the ten e-CF XSDs unless noted. FMT page in
brackets.

| List (XSD type)                                    | Values                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| -------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `TipoeCFType` (p.7)                                | 31 Crédito Fiscal · 32 Consumo · 33 Nota de Débito · 34 Nota de Crédito · 41 Compras · 43 Gastos Menores · 44 Regímenes Especiales · 45 Gubernamental · 46 Exportaciones · 47 Pagos al Exterior. XSD-RFCE: only `32`.                                                                                                                                                                                                                       |
| `versionType`                                      | `1.0` (RFCE: `1.0`, also pattern `[1]{1}.[0]{1}`)                                                                                                                                                                                                                                                                                                                                                                                           |
| `IndicadorNotaCreditoType` (XSD-34 only, p.8)      | integer 0..1: 0 = credited document ≤ 30 calendar days old; 1 = > 30 days                                                                                                                                                                                                                                                                                                                                                                   |
| `IndicadorEnvioDiferidoType` (p.8)                 | `1` = deferred sending authorised                                                                                                                                                                                                                                                                                                                                                                                                           |
| `IndicadorMontoGravadoType` (p.8)                  | `0` = line amounts exclude ITBIS; `1` = line amounts include ITBIS                                                                                                                                                                                                                                                                                                                                                                          |
| `IndicadorServicioTodoIncluidoType`                | `1` (undocumented, see D1)                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `TipoIngresosValidationType` (p.8)                 | `01` operating (non-financial) income · `02` financial income · `03` extraordinary income · `04` leases · `05` sale of depreciable assets · `06` other income. Always 2 characters; some XSDs add pattern `[0]{1}[1-6]{1}`, and XSD-45/RFCE use an integer base (lexical form must still be `01`…).                                                                                                                                         |
| `TipoPagoType` (p.9)                               | `1` cash (contado) · `2` credit · `3` free of charge (gratuito; gives no fiscal credit)                                                                                                                                                                                                                                                                                                                                                     |
| `FormaPagoType` (p.9)                              | `1` cash · `2` cheque/transfer/deposit · `3` debit/credit card · `4` sale on credit · `5` gift bonds/certificates (only with type 32) · `6` barter (permuta) · `7` credit note · `8` other                                                                                                                                                                                                                                                  |
| `TipoCuentaPagoType` (p.10)                        | `CT` current account · `AH` savings · `OT` other                                                                                                                                                                                                                                                                                                                                                                                            |
| `IndicadorFacturacionType` (p.37)                  | `0` non-billable · `1` ITBIS rate 1 = **18 %** · `2` ITBIS rate 2 = **16 %** · `3` ITBIS rate 3 = **0 %** · `4` exempt. **Verified** against the request: 1=18 %, 2=16 %, 3=0 %, 4=exempt, plus 0=non-billable.                                                                                                                                                                                                                             |
| `IndicadorFacturacionDRType` (p.50)                | `1`, `2`, `3`, `4` (same meaning; no 0)                                                                                                                                                                                                                                                                                                                                                                                                     |
| `IndicadorAgenteRetencionoPercepcionType` (p.37)   | `1` withholding agent ("R") · `2` perception agent ("P"; perception regime not in force, p.37 fn 52)                                                                                                                                                                                                                                                                                                                                        |
| `IndicadorBienoServicioType` (p.38)                | `1` good · `2` service                                                                                                                                                                                                                                                                                                                                                                                                                      |
| `TipoDescuentoRecargoType` (p.42–43, 50)           | `$` amount · `%` percentage (used by `TipoSubDescuento`, `TipoSubRecargo`, `TipoValor`)                                                                                                                                                                                                                                                                                                                                                     |
| `TipoAjusteType` (p.49)                            | `D` discount · `R` surcharge                                                                                                                                                                                                                                                                                                                                                                                                                |
| `IndicadorNorma1007Type` (p.49)                    | `0`, `1` (1 = discount under Norma General 10-07)                                                                                                                                                                                                                                                                                                                                                                                           |
| `CodigoModificacionType` (p.58)                    | `1` cancels the modified NCF · `2` corrects text · `3` corrects amounts · `4` replaces an NCF issued during contingency · `5` references a consumer invoice                                                                                                                                                                                                                                                                                 |
| `TipoAfiliacionType` (XSD-32/33/34/46, p.41)       | `1` affiliated · `2` not affiliated                                                                                                                                                                                                                                                                                                                                                                                                         |
| `LiquidacionType` (XSD-32/33/34/46, p.41)          | `1` provisional · `2` final                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `ViaTransporteType` (XSD-46, p.18)                 | `01` land · `02` sea · `03` air                                                                                                                                                                                                                                                                                                                                                                                                             |
| `TipoMonedaType` (Tabla II, p.63)                  | `BRL CAD CHF CHY XDR DKK EUR GBP JPY NOK SCP SEK USD VEF HTG MXN COP` (17 codes; see D17)                                                                                                                                                                                                                                                                                                                                                   |
| `UnidadMedidaType` (Tabla IV, p.86–88)             | integers `1`..`62`. Examples: 1 barrel, 6 box, 15 gallons, 17 gram, 18 bulk (granel; matters for ISC), 19 hour, 21 kilogram, 23 pound, 24 litre, 26 metre, 43 unit (UND), 44 element (EA), 58–62 hectare, millilitre, milligram, ounce, troy ounce. The full list is on FMT p.86–88 and in every XSD. Used by `UnidadMedida`, `UnidadReferencia`, `CodigoSubcantidad`, `UnidadPesoBruto`, `UnidadPesoNeto`, `UnidadBulto`, `UnidadVolumen`. |
| `ProvinciaMunicipioType` (Tabla III, p.64–85)      | 582 six-digit codes: province = `PP0000` (32 provinces, `010000` Distrito Nacional … `320000` Santo Domingo), municipality = `PPMM00`, municipal district = `PPMMDD`. The same list serves both `Provincia` and `Municipio`.                                                                                                                                                                                                                |
| `CodificacionTipoImpuestosType` (Tabla I, p.61–62) | `001`..`039`, see the table below                                                                                                                                                                                                                                                                                                                                                                                                           |

**Tabla I — additional taxes** (FMT p.61–62; values as published October 2025; specific
ISC rates are indexed every quarter):

| Code(s) | Tax                                                        | Scope                                                                                                                                                                                                                      | Published rate                                           |
| ------- | ---------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| 001     | Legal tip (Propina Legal)                                  | —                                                                                                                                                                                                                          | 10 %                                                     |
| 002     | CDT (telecom development contribution, Ley 153-98 art. 45) | —                                                                                                                                                                                                                          | 2 %                                                      |
| 003     | ISC on services                                            | insurance in general                                                                                                                                                                                                       | 16 %                                                     |
| 004     | ISC on services                                            | telecommunications                                                                                                                                                                                                         | 10 %                                                     |
| 005     | First vehicle registration tax (primera placa)             | —                                                                                                                                                                                                                          | 17 %                                                     |
| 006–018 | ISC specific (alcohol)                                     | 006 beer, 007 grape wine, 008 vermouth, 009 other fermented, 010 undenatured ethyl alcohol ≥ 80 %, 011 the same < 80 %, 012 grape brandy, 013 whisky, 014 rum, 015 gin, 016 vodka, 017 liqueurs, 018 other drinks/alcohols | 632.58 (a fixed amount; Tabla I does not state the unit) |
| 019–022 | ISC specific (tobacco)                                     | 019 / 020 packs of 20, 021 / 022 packs of 10                                                                                                                                                                               | 019–020: 53.51; 021–022: 26.75                           |
| 023–035 | ISC ad valorem (alcohol, same products as 006–018)         |                                                                                                                                                                                                                            | 10 %                                                     |
| 036–039 | ISC ad valorem (cigarettes, same as 019–022)               |                                                                                                                                                                                                                            | 20 %                                                     |

Groups that drive the conditional fields: 001–005 = "other additional taxes"
(`OtrosImpuestosAdicionales`); 006–022 = ISC specific; 023–039 = ISC ad valorem; 006–039
form part of the ITBIS base (FMT p.22).

---

### A.5 Number, date and identifier rules

**Rounding** (IT p.23): amounts are kept to 2 decimals; round the third decimal half-up
(third decimal < 5 → keep, ≥ 5 → add one to the second). Odoo's `float_round` default
`HALF-UP` (`odoo/tools/float_utils.py` line 76) matches. Exceptions (IT p.23 fn 19):
`PrecioUnitarioItem` and `PrecioOtraMoneda` up to 4 decimals; `TipoCambio` up to 4
decimals; `Subcantidad` up to 3 decimals (also `PesoNetoKilogramo`/`PesoNetoMineria`,
XSD `Decimal19D1or3`). `CantidadItem` allows only **2** decimals (XSD
`Decimal18D1or2ValidationTypeMayorCero`).

**Tolerance** (IT p.22): each line may differ by ±1 currency unit between `MontoItem`
and price × quantity (± discounts/surcharges). Header totals may differ from the
recomputed sum by at most _n_ currency units, where _n_ = number of detail lines. Beyond
the tolerance the e-CF is not rejected; it is "Aceptado Condicional" (accepted with
observations).

**Line formulas** (FMT p.42–45):

- `MontoItem` = `PrecioUnitarioItem` × `CantidadItem` − `DescuentoMonto` +
  `RecargoMonto` (≥ 0). It must be 0 on a 34 with `CodigoModificacion`=2 (FMT p.45 fn
  74). Negative lines are impossible: discounts go in `DescuentoMonto` (line) or
  `DescuentosORecargos` (global).
- `DescuentoMonto` = Σ `MontoSubDescuento`. For a `%` sub-discount: `MontoSubDescuento`
  = `PrecioUnitarioItem` × % × `CantidadItem` (FMT p.42). Surcharges work the same way
  (p.43).
- `MontoItemOtraMoneda` = `PrecioOtraMoneda` × quantity − `DescuentoOtraMoneda` +
  `RecargoOtraMoneda` (p.44).
- With `IndicadorMontoGravado`=1, `PrecioUnitarioItem`/`MontoItem` include ITBIS, but
  never the additional taxes (p.8).

**Header totals** (FMT p.19–28):

- `MontoGravadoI1` = Σ `MontoItem`(indicator 1) − global discounts(indicator 1) + global
  surcharges(indicator 1). If `IndicadorMontoGravado`=1, divide by 1.18. Under Norma
  10-07 (`IndicadorNorma1007`=1): divide by (1 + 0.18 + rates of codes 002 and 004 on
  the item) and do **not** subtract the 10-07 discount (p.20). The same rule applies to
  `MontoGravadoI2` (÷1.16) and `MontoGravadoI3` (rate 0), and to `MontoExento`
  (indicator 4).
- `MontoGravadoTotal` = I1 + I2 + I3.
- `ITBIS1`=18, `ITBIS2`=16, `ITBIS3`=0 (integer percentages, `Integer2ValidationType`).
- `TotalITBIS1` = (`MontoGravadoI1` + ISC amounts of codes 006–039 on rate-1 items) × 18
  % (p.22). `TotalITBIS2` = I2 × 16 %. `TotalITBIS3` = I3 × 0 % = 0.00.
- `TotalITBIS` = `TotalITBIS1` + `TotalITBIS2` + `TotalITBIS3`.
- `MontoImpuestoAdicional` = Σ ISC specific + Σ ISC ad valorem + Σ other additional
  taxes (> 0).
- **`MontoTotal` = `MontoGravadoTotal` + `MontoExento` + `TotalITBIS` +
  `MontoImpuestoAdicional`** (p.26). With pagination, `MontoTotal` = Σ
  `MontoSubtotalPagina`. Non-billable lines (indicator 0) are **not** in `MontoTotal`;
  they go in `MontoNoFacturable` (may be negative).
- `MontoPeriodo` = `MontoTotal` + `MontoNoFacturable`. `ValorPagar` = `MontoTotal` −
  `MontoAvancePago` ± `SaldoAnterior` (minus the total 10-07 discount when that
  indicator is used) (p.27).
- `TotalITBISRetenido` = Σ line `MontoITBISRetenido`; `TotalISRRetencion` = Σ line
  `MontoISRRetenido` (p.28). These are informative: they are not subtracted from
  `MontoTotal`.
- 34: `MontoTotal` ≤ total of the credited document, cumulative over all credit notes on
  it (p.26 fn 30).
- Other-currency totals mirror the DOP ones. Additional taxes are computed in DOP first,
  then divided by `TipoCambio` (p.32 fn 38; IT p.27).

**Additional-tax formulas** (FMT p.23–26; IT p.23–31). Implement only if alcohol/tobacco
is in scope:

- 001–005: line amount × rate. If `IndicadorMontoGravado`=1 (codes 001–004):
  `MontoItem`/1.18 × rate. Under Norma 10-07 (codes 002, 004): divide by (1 + 0.18 +
  rate002 + rate004). Global discounts/surcharges are spread over lines in proportion to
  `MontoItem`/Σ`MontoItem` and subtracted from/added to the base of each code.
- ISC specific, alcohol (006–018): rate × `GradosAlcohol`% × `CantidadReferencia` ×
  `Subcantidad` × `CantidadItem`; not computed when `UnidadMedida`=18 (bulk).
- ISC specific, tobacco (019–022): `CantidadItem` × `CantidadReferencia` × rate.
- ISC ad valorem, alcohol (023–035), non-bulk: [(`PrecioUnitarioReferencia`/1.18 − ISC
  specific per unit) / (1 + ad valorem rate)] × `CantidadItem` × `CantidadReferencia` ×
  ad valorem rate. ISC specific per unit = specific amount / (quantity × reference
  quantity). For bulk (unit 18): `PrecioUnitarioItem` × 1.30 × rate × quantity.
- ISC ad valorem, tobacco (036–039): [(`PrecioUnitarioReferencia`/1.18 − specific rate)
  / (1 + ad valorem rate)] × quantity × reference quantity × ad valorem rate.

**Global discount/surcharge rules** (FMT p.49): when lines carry different tax codes the
global adjustment must be a percentage. Use one `DescuentoORecargo` line per affected
`IndicadorFacturacionDescuentooRecargo` bucket. `MontoDescuentooRecargo` is always
filled, even for `%`. With `IndicadorNorma1007`=1, `IndicadorMontoGravado` must be 1 (IT
p.30 fn 38).

**Dates and time**:

- All dates `dd-MM-yyyy` (FMT p.7 and every date field).
- `FechaHoraFirma` = `dd-MM-yyyy HH:mm:ss`, time zone GMT-4 (Dominican Republic, no
  DST), must not be later than DGII's current time (FMT p.59). It is the moment the
  document is signed and it is printed on the RI/QR (IT p.37).
- `FechaLimitePago` ≥ `FechaEmision` (p.9). `FechaDesde` ≤ `FechaHasta` (p.10).
  `FechaEmision` must not precede the date the issuer was authorised as e-issuer (p.13).

**e-NCF** (IT p.15; FMT p.7; XSD `eNCFValidationType`): 13 characters = `E` (electronic
series) + 2-digit e-CF type + 10-digit sequential, for example `E310000000001`.
**Verified**: 13 characters. The XSD only checks `[a-zA-Z0-9]{13}`.

**`FechaVencimientoSecuencia`** (FMT p.7; IT p.15, IT p.33 fn 43): the expiry date of
the authorised e-NCF range. It is mandatory on 31, 33, 41, 43, 44, 45, 46 and 47, and
**not allowed on 32 and 34** (absent in XSD-32/34). An authorised range is valid from
authorisation until 31 December of the following year and cannot be used after that.

**`NCFModificado`** (FMT p.57 fn 79; IT p.34 fn 44): 11 characters (paper series `B…`),
13 characters (`E…`) or 19 characters (old series `A…`/`P…`); XSD `AlfNum11a19`.

**RNC/cédula** (`RNCValidationType`): exactly 9 digits (RNC) or 11 digits (cédula),
digits only, no dashes.

**Phone** (`TelefonoValidationType`): `999-999-9999`. **E-mail**
(`CorreoValidationType`): `\w+([-+.]\w+)*@\w+([-.]\w+)*\.\w+([-.]\w+)*`, max 80.
**Letters-only types** `Alfa20/35/60/3Type` (e.g. `ResponsablePago`, `PaisComprador`,
`PaisOrigen`, `PaisDestino`, `RegimenAduanero`, `CondicionesEntrega`): no digits. In
XSD-46 they need at least 3 characters ending in a letter. `TerminoPago` allows only
letters, digits, `_` and whitespace (`[\s\d\w]{1,15}`), so no punctuation.

**Security code** (IT p.36–37; RFCE p.12; XSD-RFCE `CodigoSeguridadeCFType` = `.{6}`):
the first 6 characters of the signature value hash of the signed e-CF. It is printed
under the QR, used in the QR URL, and carried in the RFCE.

---

### A.6 Limits

| Item                                                                       | Limit                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | Source                    |
| -------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------- |
| Detail lines (`Item`)                                                      | 1,000 (XSD); 10,000 in XSD-33/34; FMT text inconsistent                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | D7                        |
| Pages (`Pagina`)                                                           | FMT: 1..100; XSD: 1..1000 (10000 in 33/34)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | D8                        |
| `FormaDePago`                                                              | 7                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | FMT p.9; XSD              |
| `TelefonoEmisor`                                                           | 3                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | FMT p.12; XSD             |
| `CodigosItem` per line                                                     | 5                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | FMT p.36; XSD             |
| `SubcantidadItem` per line                                                 | 5                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | FMT p.39; XSD             |
| `SubDescuento` / `SubRecargo` per line                                     | 12 each                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 | FMT p.42–43; XSD          |
| Additional-tax codes per line (`TablaImpuestoAdicional/ImpuestoAdicional`) | 2                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | FMT p.43; XSD             |
| Header `ImpuestoAdicional` (and `…OtraMoneda`)                             | 20                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | FMT p.23, p.33; XSD       |
| `Subtotal`                                                                 | 20                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | FMT p.46; XSD             |
| `DescuentoORecargo`                                                        | 20                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | FMT p.49; XSD             |
| `InformacionReferencia`                                                    | 1 occurrence (one modified document per e-CF)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | FMT p.57; XSD maxOccurs 1 |
| Text lengths                                                               | `RazonSocialEmisor`/`RazonSocialComprador`/`NombreComercial`/`NombreCompaniaTransportista` 150 · `DireccionEmisor`/`DireccionComprador`/`DireccionEntrega`/`ActividadEconomica`/`ContactoEntrega`/`NumeroContenedor`/`DireccionDestino` 100 · `NombreItem` 80 · `DescripcionItem` 1000 · `InformacionAdicionalEmisor` 250 · `InformacionAdicionalComprador` 150 · `ContactoComprador`/`CorreoEmisor`/`CorreoComprador` 80 · `BancoPago` 75 · `CodigoVendedor` 60 · `WebSite` 50 · `DescripcionDescuentooRecargo` 45 · `DescripcionSubtotal`/port names 40 · `CodigoItem` 35 · `NumeroCuentaPago` 28 · `NumeroEmbarque` 25 · `Sucursal`/`NumeroFacturaInterna`/`NumeroPedidoInterno`(digits)/`ZonaVenta`/`RutaVenta`/`NumeroOrdenCompra`/`CodigoInternoComprador`/`ResponsablePago`/`IdentificadorExtranjero`/transport fields 20 · `TerminoPago` 15 · `TipoCodigo` 14 · `Ficha` 10 · `Placa` 7 · `RazonModificacion` 90 | tables in A.3             |
| Max amount                                                                 | 16 integer digits                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | all `Decimal18…` types    |
| RI printing                                                                | QR at bottom left, at least 22×22 mm, 2 cm from the edge (IT p.36)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | not XML                   |

---

### A.7 RFCE: summary of a consumer invoice under DOP 250,000

**Threshold, exact references.** RFCE p.1 (title page): "Formato de Resumen Factura de
Consumo Electrónica <DOP250,000 (RFCE)". RFCE p.2 §1: issuers of type-32 invoices below
DOP 250 thousand must send DGII these sales in the XML format of that document. IT p.9
(§4.3): the RFCE reception service takes a summary of a type-32 e-CF "con un monto
inferior a los RD$250,000.00"; the full invoice is not sent but must be kept. DTS p.12:
the e-CF reception service does not accept type-32 e-CF below RD$250,000.00; their
summary goes to the RFCE service. FMT p.13 (RNCComprador validation b) and fn 4: buyer
identification is needed from DOP 250,000.00 and optional below. **Threshold:
`MontoTotal` < 250,000.00 DOP → RFCE; ≥ 250,000.00 → full e-CF to DGII.**

**Process** (IT p.17–18): the full type-32 e-CF is still built to the e-CF format and
**signed**, because its signature gives the security code. It is stored by the issuer
for 10 years and must be available to the customer for lookup. Only the RFCE (separately
signed) is sent to DGII. Possible answers: Aceptado / Rechazado (fix and resend) /
Aceptado Condicional. The printed representation carries a QR with `RncEmisor`, `ENCF`,
`MontoTotal`, `CodigoSeguridad` on the `fc.dgii.gov.do` domain (IT p.37). The type-32
XSD is the same whether the invoice is above or below the threshold.

**Structure** (XSD-RFCE; RFCE p.4–12). Root `RFCE`; everything sits under `Encabezado`
(there is no detail section and no `FechaHoraFirma`), then the signature (`xs:any`):

| Path                                              | XSD type                   | XSD occurs | RFCE code | RFCE p. | Note                                                                  |
| ------------------------------------------------- | -------------------------- | ---------- | --------- | ------- | --------------------------------------------------------------------- |
| `Encabezado`                                      | group                      | 1..1       | 1         | 4       |                                                                       |
| · `Version`                                       | decimal `1.0`              | 1..1       | 1         | 4       |                                                                       |
| · `IdDoc`                                         | group                      | 1..1       | 1         | 4       |                                                                       |
| · · `TipoeCF`                                     | integer enum `32`          | 1..1       | 1         | 4       |                                                                       |
| · · `eNCF`                                        | string 13                  | 1..1       | 1         | 4       | same e-NCF as the full invoice                                        |
| · · `TipoIngresos`                                | `01`..`06`                 | 1..1       | 1         | 4       |                                                                       |
| · · `TipoPago`                                    | 1/2/3                      | 1..1       | 1         | 5       |                                                                       |
| · · `TablaFormasPago`                             | group                      | 0..1       | 3         | 5       |                                                                       |
| · · · `FormaDePago`                               | group                      | 0..7       | —         | 5       |                                                                       |
| · · · · `FormaPago`                               | 1..8                       | 0..1       | 3         | 5       |                                                                       |
| · · · · `MontoPago`                               | Decimal18D2 ≥ 0            | 0..1       | 2         | 5       | when `FormaPago` given                                                |
| · `Emisor`                                        | group                      | 1..1       | 1         | 5       |                                                                       |
| · · `RNCEmisor`                                   | 9/11 digits (integer base) | 1..1       | 1         | 5       |                                                                       |
| · · `RazonSocialEmisor`                           | 1..150                     | 1..1       | 1         | 6       |                                                                       |
| · · `FechaEmision`                                | dd-MM-yyyy                 | 1..1       | 1         | 6       |                                                                       |
| · `Comprador`                                     | group                      | **1..1**   | 3         | 6       | see D21                                                               |
| · · `RNCComprador`                                | 9/11 digits                | 0..1       | 3         | 6       | leave out when `IdentificadorExtranjero` is used (p.6 fn 3)           |
| · · `IdentificadorExtranjero`                     | ≤ 20                       | 0..1       | 2         | 6       | foreign buyer without RNC/cédula                                      |
| · · `RazonSocialComprador`                        | ≤ 150                      | 0..1       | 3         | 6       |                                                                       |
| · `Totales`                                       | group                      | 1..1       | 1         | 6       |                                                                       |
| · · `MontoGravadoTotal`                           | Decimal18D2 ≥ 0            | 0..1       | 2         | 7       | = I1+I2+I3                                                            |
| · · `MontoGravadoI1` / `I2` / `I3`                | Decimal18D2 ≥ 0            | 0..1       | 2         | 7–8     | when lines at that rate exist                                         |
| · · `MontoExento`                                 | Decimal18D2 ≥ 0            | 0..1       | 2         | 8       |                                                                       |
| · · `TotalITBIS`                                  | Decimal18D2 ≥ 0            | 0..1       | 2         | 8       | = sum of the three                                                    |
| · · `TotalITBIS1` / `2` / `3`                     | Decimal18D2 ≥ 0            | 0..1       | 2         | 8–9     |                                                                       |
| · · `MontoImpuestoAdicional`                      | Decimal18D2 ≥ 0.01         | 0..1       | 2         | 9       |                                                                       |
| · · `ImpuestosAdicionales`                        | group                      | 0..1       | 2         | 9–10    |                                                                       |
| · · · `ImpuestoAdicional`                         | group                      | 0..20      | —         | 10      | **no** `TasaImpuestoAdicional` in the RFCE                            |
| · · · · `TipoImpuesto`                            | `001`..`039`               | 0..1       | 2         | 10      |                                                                       |
| · · · · `MontoImpuestoSelectivoConsumoEspecifico` | ≥ 0.01                     | 0..1       | 2         | 10      |                                                                       |
| · · · · `MontoImpuestoSelectivoConsumoAdvalorem`  | ≥ 0.01                     | 0..1       | 2         | 10–11   |                                                                       |
| · · · · `OtrosImpuestosAdicionales`               | ≥ 0.01                     | 0..1       | 2         | 11      |                                                                       |
| · · `MontoTotal`                                  | Decimal18D2 ≥ 0            | 1..1       | 1         | 11      | gravado + exento + ITBIS + additional                                 |
| · · `MontoNoFacturable`                           | signed Decimal18D2         | 0..1       | 2         | 11      |                                                                       |
| · · `MontoPeriodo`                                | signed Decimal18D2         | 0..1       | 3         | 12      | `MontoTotal` + `MontoNoFacturable`                                    |
| · `CodigoSeguridadeCF`                            | string `.{6}`              | 1..1       | 1         | 12      | first 6 characters of the hash of the **e-CF 32's** digital signature |
| `ds:Signature`                                    | xs:any                     | 1..1       | 1         | 12      | signature of the RFCE itself                                          |

Not in the RFCE: `FechaVencimientoSecuencia` (consistent with 32), `ITBIS1..3` rate
fields, `OtraMoneda`, discounts, retention, references, `FechaHoraFirma`. RFCE amounts
must have exactly 2 decimals when a fraction is printed (D11). Defects in the published
XSD: D3.

---

### A.8 Mapping from Odoo Community 19.0 data to e-CF fields

All field names below were checked in the Odoo Community 19.0 source (paths given once).
"NEW" means Community has no reliable source and the module adds a field (see the Data
section for our names). Where this table and the numbered requirements differ, the
requirements win.

Verified Community sources:

- `account.move` — `addons/account/models/account_move.py`: `name`, `ref`, `move_type`,
  `company_id`, `partner_id`, `commercial_partner_id`, `partner_shipping_id`,
  `partner_bank_id`, `fiscal_position_id`, `invoice_date`, `invoice_date_due`,
  `delivery_date`, `invoice_payment_term_id`, `currency_id`, `company_currency_id`,
  `invoice_currency_rate` (rate _company → document currency_), `amount_untaxed`,
  `amount_tax`, `amount_total`, `reversed_entry_id`, `invoice_user_id`,
  `invoice_origin`, `invoice_incoterm_id`, `narration`, `invoice_line_ids`,
  `tax_calculation_rounding_method`.
- `account.move.debit_origin_id` — `addons/account_debit_note/models/account_move.py`
  (module `account_debit_note`, depends only on `account`).
- `account.move.l10n_latam_document_type_id`, `l10n_latam_document_number` —
  `addons/l10n_latam_invoice_document/models/account_move.py`.
  `l10n_latam.document.type` has `code`, `doc_code_prefix`, `internal_type`
  (`invoice`/`debit_note`/`credit_note`/`all`), `country_id`, `report_name`. **Note:**
  `l10n_do` does _not_ depend on `l10n_latam_invoice_document`; this module does (Data
  section).
- `account.move.line` — `addons/account/models/account_move_line.py`: `display_type`,
  `sequence`, `product_id`, `name`, `quantity`, `product_uom_id`, `price_unit`,
  `discount`, `price_subtotal`, `price_total`, `tax_ids`, `balance`, `amount_currency`,
  `currency_rate`.
- `account.tax` — `addons/account/models/account_tax.py`: `amount`, `amount_type`,
  `type_tax_use`, `tax_scope`, `price_include`, `price_include_override`,
  `tax_group_id`, `invoice_label`, `children_tax_ids`.
- `res.partner` — `odoo/addons/base/models/res_partner.py`: `name`, `vat`, `ref`,
  `street`, `street2`, `city`, `state_id`, `country_id`, `email`, `phone`, `is_company`,
  `commercial_partner_id`. `l10n_latam_identification_type_id` from
  `addons/l10n_latam_base/models/res_partner.py` (generic types only: `it_vat`,
  `it_pass`, `it_fid`; no Dominican cédula/RNC types in Community).
- `res.company` — `odoo/addons/base/models/res_company.py`: `name`, `partner_id`, `vat`,
  `street`, `street2`, `city`, `state_id`, `country_id`, `phone`, `email`, `website`,
  `currency_id`.
- `res.country.state` DO records: `base.state_DO_01` (Distrito Nacional) …
  `base.state_DO_32` (Santo Domingo) in `odoo/addons/base/data/res.country.state.csv`.
  **The two digits of each XML id equal the DGII province prefix** (`state_DO_NN` ↔
  `NN0000`; checked for all 32), but the `code` field holds letter abbreviations (`DN`,
  `AZU`…), so an explicit mapping is still needed.
- `res.currency.name` (ISO 4217) — `odoo/addons/base/models/res_currency.py`.
- `product.template.type` (`consu`/`service`/`combo`), `default_code`, `barcode` —
  `addons/product/models/product_template.py`.
- `account.payment.term.name`, `line_ids.nb_days` —
  `addons/account/models/account_payment_term.py`.
- `res.partner.bank.acc_number`, `bank_id`, `bank_name` —
  `odoo/addons/base/models/res_bank.py`.
- `account.incoterms.code` — `addons/account/models/account_incoterms.py`.
- Reversal/debit wizards have a `reason` field
  (`account/wizard/account_move_reversal.py`,
  `account_debit_note/wizard/account_debit_note.py`), but it is only copied into
  `account.move.ref` as free text, not stored on its own.
- l10n*do chart data (`addons/l10n_do/data/template/`): sale taxes `tax_18_sale` (18 %
  ITBIS), `tax_0_sale` ("ITBIS Exempt", 0 %), `tax_tip_sale` (10 % tip),
  `ret_5_income_gov` (−5 % ISR, sale). Purchase taxes include `tax_16_purch` (16 %),
  `tax_2_telco` (2 % CDT), `tax_10_telco` (10 % ISC), and many negative withholding
  taxes
  (`ret*\*`, groups `tax_group_itbis`, `tax_group_isr`, `tax_group_ret`). **There is no 16 % sale tax and no separate "0 % taxed" vs "exempt" sale tax.** Fiscal positions useful for picking the type: `position_gov`(→45),`position_especial`(→44),`position_nonformal`(→41),`position_exterior`
  (→47).

#### A.8.1 Document level

| e-CF field                                                       | Proposed source                                                                                                                               | Notes                                                                                                                                                                                                                                                                                     |
| ---------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `TipoeCF`                                                        | `l10n_latam_document_type_id.code` (DO document types `31`…`47` added by this module)                                                         | Defaults and allowed types: R7, R8. Fiscal positions of `l10n_do` may also suggest the type (`position_gov` → 45, `position_especial` → 44, `position_nonformal` → 41, `position_exterior` → 47) (our design: the fiscal position wins over the partner category when it maps to a type). |
| `eNCF`                                                           | NEW e-NCF field on the move, drawn from the authorised-range model (R13–R18); the move's `name` shows the same value (R16)                    | Numbers can only come from DGII-authorised ranges.                                                                                                                                                                                                                                        |
| `FechaVencimientoSecuencia`                                      | NEW expiry date on the authorised-range record                                                                                                | Omit on 32/34.                                                                                                                                                                                                                                                                            |
| `IndicadorNotaCredito` (34)                                      | computed (R123): `invoice_date` − `FechaNCFModificado` > 30 days → 1, else 0; with 1, no ITBIS on the lines                                   | Needs a NEW manual reference date when the credited document is not in Odoo (paper NCF).                                                                                                                                                                                                  |
| `IndicadorEnvioDiferido`                                         | not emitted in this version (Q16)                                                                                                             |                                                                                                                                                                                                                                                                                           |
| `IndicadorMontoGravado`                                          | `0` on every type that allows it and has ITBIS-taxed lines (R33: amounts always exclude ITBIS)                                                | Tax-included prices are converted to tax-excluded amounts before writing.                                                                                                                                                                                                                 |
| `TipoIngresos`                                                   | NEW field (move, defaulted from journal or company), default `01`                                                                             | No Community equivalent.                                                                                                                                                                                                                                                                  |
| `TipoPago`                                                       | computed: `invoice_date_due` ≤ `invoice_date` (or immediate payment term) → 1, else 2; NEW flag for "free of charge" → 3                      |                                                                                                                                                                                                                                                                                           |
| `FechaLimitePago`                                                | `invoice_date_due`                                                                                                                            | Only when `TipoPago`=2.                                                                                                                                                                                                                                                                   |
| `TerminoPago`                                                    | `invoice_payment_term_id.name`, cleaned to `[\s\d\w]` and cut to 15 characters                                                                | Optional.                                                                                                                                                                                                                                                                                 |
| `TablaFormasPago/FormaPago`, `MontoPago`                         | not emitted in this version (optional on every type) (our design)                                                                             | Gift-voucher payment (`FormaPago` 5) is out of scope.                                                                                                                                                                                                                                     |
| `TipoCuentaPago`, `NumeroCuentaPago`, `BancoPago`                | `partner_bank_id.acc_number`, `partner_bank_id.bank_name`; account type NEW                                                                   | Optional.                                                                                                                                                                                                                                                                                 |
| `FechaDesde` / `FechaHasta`                                      | NEW optional dates (service period)                                                                                                           | Optional.                                                                                                                                                                                                                                                                                 |
| `TotalPaginas` + `Paginacion`                                    | computed by the printed-representation layout                                                                                                 | Can be left out when the RI is printed on one page.                                                                                                                                                                                                                                       |
| `RNCEmisor`                                                      | `company_id.vat` with non-digits removed; must be 9 or 11 digits                                                                              |                                                                                                                                                                                                                                                                                           |
| `RazonSocialEmisor`                                              | `company_id.name` (legal name, max 150)                                                                                                       | Odoo keeps one company name; if the trade name differs, see `NombreComercial`.                                                                                                                                                                                                            |
| `NombreComercial`                                                | NEW company field (trade name)                                                                                                                | Optional.                                                                                                                                                                                                                                                                                 |
| `Sucursal`                                                       | NEW (branch name) or journal name                                                                                                             | Optional.                                                                                                                                                                                                                                                                                 |
| `DireccionEmisor`                                                | `company_id.street` + `street2` (max 100)                                                                                                     | Required.                                                                                                                                                                                                                                                                                 |
| `Municipio`                                                      | NEW company/partner field: DGII municipality code (Tabla III)                                                                                 | No Community source (`city` is free text).                                                                                                                                                                                                                                                |
| `Provincia`                                                      | `company_id.state_id` → DGII code via a NEW mapping (e.g. a NEW `res.country.state` field holding `NN0000`)                                   |                                                                                                                                                                                                                                                                                           |
| `TelefonoEmisor`                                                 | `company_id.phone`, reformatted `999-999-9999`; omit if it does not fit                                                                       |                                                                                                                                                                                                                                                                                           |
| `CorreoEmisor`, `WebSite`                                        | `company_id.email`, `company_id.website`                                                                                                      |                                                                                                                                                                                                                                                                                           |
| `ActividadEconomica`                                             | NEW company field                                                                                                                             | Optional.                                                                                                                                                                                                                                                                                 |
| `CodigoVendedor`                                                 | `invoice_user_id` (login or id)                                                                                                               | Optional; not on 41/43/47.                                                                                                                                                                                                                                                                |
| `NumeroFacturaInterna`                                           | not emitted (the move's `name` is the e-NCF itself, R16)                                                                                      |                                                                                                                                                                                                                                                                                           |
| `NumeroPedidoInterno`                                            | digits only: no direct source (`invoice_origin` is alphanumeric)                                                                              | Leave out.                                                                                                                                                                                                                                                                                |
| `FechaEmision`                                                   | `invoice_date`                                                                                                                                |                                                                                                                                                                                                                                                                                           |
| `RNCComprador`                                                   | `commercial_partner_id.vat` with non-digits removed (9/11 digits)                                                                             | Leave out for 32 under 250k when the partner has no RNC.                                                                                                                                                                                                                                  |
| `IdentificadorExtranjero`                                        | `commercial_partner_id.vat` when the partner is foreign (`country_id` ≠ DO) or its `l10n_latam_identification_type_id` is passport/foreign ID |                                                                                                                                                                                                                                                                                           |
| `RazonSocialComprador`                                           | `commercial_partner_id.name` (max 150)                                                                                                        |                                                                                                                                                                                                                                                                                           |
| `ContactoComprador`                                              | `partner_id.name` + `partner_id.phone` (max 80)                                                                                               | Optional.                                                                                                                                                                                                                                                                                 |
| `CorreoComprador`                                                | `partner_id.email`                                                                                                                            | Optional.                                                                                                                                                                                                                                                                                 |
| `DireccionComprador`, `ProvinciaComprador`, `MunicipioComprador` | `commercial_partner_id.street`/`street2`, `state_id` (via mapping), NEW municipality code                                                     | Optional.                                                                                                                                                                                                                                                                                 |
| `PaisComprador` (46)                                             | `commercial_partner_id.country_id.name` (letters only, ≥ 3 characters)                                                                        | Optional.                                                                                                                                                                                                                                                                                 |
| `FechaEntrega`                                                   | `delivery_date`                                                                                                                               | Optional.                                                                                                                                                                                                                                                                                 |
| `ContactoEntrega`, `DireccionEntrega`, `TelefonoAdicional`       | `partner_shipping_id.name`, its street, its phone                                                                                             | Optional; only if it differs from the buyer.                                                                                                                                                                                                                                              |
| `NumeroOrdenCompra`                                              | `ref` (customer reference)                                                                                                                    | Optional.                                                                                                                                                                                                                                                                                 |
| `FechaOrdenCompra`                                               | NEW                                                                                                                                           | Optional.                                                                                                                                                                                                                                                                                 |
| `CodigoInternoComprador`                                         | `commercial_partner_id.ref`                                                                                                                   | Optional.                                                                                                                                                                                                                                                                                 |
| `CondicionesEntrega` (46)                                        | `invoice_incoterm_id.code`                                                                                                                    | Optional.                                                                                                                                                                                                                                                                                 |
| Other export/transport fields (46)                               | NEW optional fields                                                                                                                           | Not needed for an MVP.                                                                                                                                                                                                                                                                    |
| `TipoMoneda`                                                     | `currency_id.name` mapped to Tabla II (D17); only when ≠ DOP                                                                                  |                                                                                                                                                                                                                                                                                           |
| `TipoCambio`                                                     | 1 / `invoice_currency_rate`, rounded to 4 decimals                                                                                            | DOP per foreign unit; must be < 1000 (D14).                                                                                                                                                                                                                                               |
| `InformacionReferencia/NCFModificado`                            | 34: e-NCF of `reversed_entry_id`; 33: e-NCF of `debit_origin_id` (also on own vendor notes, R116); NEW manual field otherwise (R115, R119)    |                                                                                                                                                                                                                                                                                           |
| `FechaNCFModificado`                                             | `invoice_date` of the origin document, or NEW manual date                                                                                     |                                                                                                                                                                                                                                                                                           |
| `CodigoModificacion`                                             | NEW selection on the move (1–5); defaults and rules R12, R120; code 5 only on 31 (R126)                                                       | Odoo's reversal wizard does not record this.                                                                                                                                                                                                                                              |
| `RazonModificacion`                                              | NEW char field filled from the reversal/debit wizard `reason` (max 90)                                                                        | Today the reason only ends up in `ref`.                                                                                                                                                                                                                                                   |
| `RNCOtroContribuyente`                                           | NEW optional field, "RNC of the original issuer" (R119)                                                                                       | Rare.                                                                                                                                                                                                                                                                                     |
| `FechaHoraFirma`                                                 | NEW datetime stored at signing time, printed in GMT-4                                                                                         |                                                                                                                                                                                                                                                                                           |
| Signature / security code                                        | NEW stored fields: signed XML (attachment), first 6 characters of the signature hash                                                          | Also needed for the RFCE and the QR.                                                                                                                                                                                                                                                      |

#### A.8.2 Line level (`invoice_line_ids` with `display_type == 'product'`)

| e-CF field                                                                                                                                             | Proposed source                                                                                                                                                                                                                                       | Notes                                                                                                                         |
| ------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| `NumeroLinea`                                                                                                                                          | running counter 1..n over the product lines                                                                                                                                                                                                           | Section/note lines are skipped; notes could go to `DescripcionItem`.                                                          |
| `CodigosItem`                                                                                                                                          | (`Interna`, `product_id.default_code`); (`EAN`, `product_id.barcode`)                                                                                                                                                                                 | Optional.                                                                                                                     |
| `IndicadorFacturacion`                                                                                                                                 | NEW classification on `account.tax` ("DGII ITBIS bucket": 1/2/3/4, or 0 non-billable)                                                                                                                                                                 | Needed because `amount`=0 cannot tell 3 (0 %) from 4 (exempt). Fallback: 18 → 1, 16 → 2. Forced to 4 on 43/44/47 and 3 on 46. |
| `Retencion/IndicadorAgenteRetencionoPercepcion`                                                                                                        | `1` when the line has a withholding tax                                                                                                                                                                                                               | Required on every line for 41/47.                                                                                             |
| `MontoITBISRetenido`, `MontoISRRetenido`                                                                                                               | absolute value of the line's withholding tax amounts, split by the NEW tax classification ("ITBIS withholding" / "ISR withholding"); l10n_do withholding taxes are negative-percent taxes in groups `tax_group_itbis`/`tax_group_isr`/`tax_group_ret` | The tax group alone is ambiguous (negative ITBIS taxes share the ITBIS group with positive ones), so classify explicitly.     |
| `NombreItem`                                                                                                                                           | `product_id.name` or first line of `name` (max 80)                                                                                                                                                                                                    |                                                                                                                               |
| `IndicadorBienoServicio`                                                                                                                               | `product_id.type == 'service'` → 2, otherwise 1; lines without a product → NEW default (or `account.tax.tax_scope`)                                                                                                                                   | Forced to 2 on 47.                                                                                                            |
| `DescripcionItem`                                                                                                                                      | `name` (max 1000)                                                                                                                                                                                                                                     | Optional.                                                                                                                     |
| `CantidadItem`                                                                                                                                         | `quantity` rounded to 2 decimals (> 0)                                                                                                                                                                                                                | Odoo may hold more decimals: covered by the ±1 line tolerance.                                                                |
| `UnidadMedida`                                                                                                                                         | NEW DGII code on `uom.uom` (Tabla IV) via `product_uom_id`                                                                                                                                                                                            | Optional.                                                                                                                     |
| `PrecioUnitarioItem`                                                                                                                                   | `price_unit` without ITBIS, converted to DOP when the document is in another currency (≤ 4 decimals)                                                                                                                                                  | R33.                                                                                                                          |
| `DescuentoMonto` / `TablaSubDescuento`                                                                                                                 | from `discount`: one `SubDescuento` with `TipoSubDescuento`=`%`, `SubDescuentoPorcentaje`=`discount`, `MontoSubDescuento` = price × quantity × discount/100                                                                                           |                                                                                                                               |
| `RecargoMonto` / `TablaSubRecargo`                                                                                                                     | from a negative `discount`: one `SubRecargo` with `TipoSubRecargo`=`%`, `SubRecargoPorcentaje` = −`discount`, `MontoSubRecargo` = price × quantity × −`discount`/100 (R114)                                                                           | Refused on 43 and 47.                                                                                                         |
| `TablaImpuestoAdicional/TipoImpuesto`                                                                                                                  | NEW "DGII additional tax code" on `account.tax` (Tabla I), e.g. `tax_tip_sale` → 001, CDT → 002, telecom ISC → 004                                                                                                                                    | Max 2 per line.                                                                                                               |
| ISC alcohol/tobacco fields (`CantidadReferencia`, `UnidadReferencia`, `Subcantidad`, `CodigoSubcantidad`, `GradosAlcohol`, `PrecioUnitarioReferencia`) | NEW product fields                                                                                                                                                                                                                                    | Suggest out of scope for the first version. Producers/importers of alcohol and tobacco would need them.                       |
| `OtraMonedaDetalle/PrecioOtraMoneda`, `MontoItemOtraMoneda`                                                                                            | `price_unit`, `price_subtotal` (document currency) when `currency_id` ≠ DOP                                                                                                                                                                           |                                                                                                                               |
| `MontoItem`                                                                                                                                            | DOP amount of the line without ITBIS: `price_subtotal` converted with the move's rate; for DOP documents equal to `price_subtotal`                                                                                                                    | Never negative: a negative product line is either a global discount (R104) or refused (R29).                                  |

#### A.8.3 Totals

All totals are computed by the generator from the lines, grouped by
`IndicadorFacturacion` and by additional-tax code, using the formulas in A.5. Odoo's own
`amount_untaxed` / `amount_tax` / `amount_total` serve as a cross-check. Odoo may round
tax per line (`tax_calculation_rounding_method` = `round_per_line`), while DGII rounds
`MontoGravadoI1 × 18 %` on the aggregate, so the two can differ by a few cents. That
stays within DGII's tolerance (A.5). Decision (R31, R32): the XML carries Odoo's own
rounded amounts, so that `MontoTotal` equals the move's total in DOP; the module checks
that the difference from DGII's recomputation stays within tolerance.

#### A.8.4 Global adjustments (`DescuentosORecargos`, R104–R113)

| e-CF field                              | Odoo Community 19.0 source                                                                                                                                                                        | Notes                                  |
| --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------- |
| (which lines)                           | product lines with `extra_tax_data['computation_key']` starting `global_discount` (set by `sale.order.discount`, copied by `_prepare_invoice_line`), or whose product has the NEW adjustment kind | R104; not items, not numbered as items |
| `TipoAjuste`                            | `D` for discount lines (negative `price_subtotal`), `R` for surcharge lines (positive)                                                                                                            | R105                                   |
| `IndicadorFacturacionDescuentooRecargo` | the NEW billing indicator of the line's ITBIS tax (R30), 4 when none                                                                                                                              | R106; 0 is refused                     |
| `DescripcionDescuentooRecargo`          | first line of `name` of the entry's first line, max 45                                                                                                                                            | R108                                   |
| `TipoValor` / `ValorDescuentooRecargo`  | `%` with 100 × amount ÷ Σ `MontoItem` of the indicator when those items carry different additional-tax codes; else `$` without value                                                              | R108, Q28                              |
| `MontoDescuentooRecargo`                | sum of the absolute `balance` of the entry's lines (DOP)                                                                                                                                          | Tax-excluded (R109)                    |
| `MontoDescuentooRecargoOtraMoneda`      | sum of the absolute `price_subtotal` of the entry's lines in the move's currency                                                                                                                  | Only on non-DOP moves                  |
| `IndicadorNorma1007`                    | none                                                                                                                                                                                              | Never written (Q26)                    |

Down-payment deductions (R131–R132) use the same mapping. The differences: the lines are
those with a `computation_key` starting `down_payment` (or `is_downpayment` set, when
`sale` is installed) and a negative `price_subtotal`; they are grouped by
`computation_key`; the description follows R132.3 (the deposit invoice is found through
`sale_line_ids` → `sale.order.line.invoice_lines`, R134); `TipoAjuste` is always `D`.
Community builds these lines in `account.tax._prepare_down_payment_lines` and
`sale.order._create_invoices` (quantity −1). Under the advance-payment setting (R140)
deductions are not mapped to `DescuentosORecargos` at all. They give `MontoAvancePago`
(the deductions' untaxed amount plus their ITBIS and additional taxes, in DOP, from
`account.move._get_rounded_base_and_tax_lines`) and `ValorPagar` (`MontoTotal` −
`MontoAvancePago`).

Community's helpers `account.tax._prepare_global_discount_lines` and
`_dispatch_global_discount_lines` (`addons/account/models/account_tax.py`) show how
Community builds these lines (one per tax combination, proportional to each group's
tax-excluded base) and how it spreads them back over the other lines. The implementation
may reuse them (LGPL-3) for R110's shares, but the XML amounts come from the lines as
posted.

---

### A.9 ANECF, ACECF and ARECF

**ANECF** (voiding unused e-NCF; _Formato Anulación de e-NCF v1.0_; XSD
`ANECF v.1.0.xsd`). Root `ANECF`, then the signature.

| Path                                                      | Type / limit           | Rule                                                            |
| --------------------------------------------------------- | ---------------------- | --------------------------------------------------------------- |
| `Encabezado/Version`                                      | `1.0`                  |                                                                 |
| `Encabezado/RncEmisor`                                    | 9 or 11 digits         | Must be an authorised e-issuer with ranges of the voided types. |
| `Encabezado/CantidadeNCFAnulados`                         | integer, max 10 digits | Sum of the counts of all detail lines.                          |
| `Encabezado/FechaHoraAnulacioneNCF`                       | `dd-MM-yyyy HH:mm:ss`  | Time the request was generated.                                 |
| `DetalleAnulacion/Anulacion`                              | 1–10 repetitions       | One per e-CF type.                                              |
| `…/Anulacion/NoLinea`                                     | 1–10, sequential       |                                                                 |
| `…/Anulacion/TipoeCF`                                     | one of the ten types   |                                                                 |
| `…/Anulacion/TablaRangoSecuenciasAnuladaseNCF/Secuencias` | 1–10,000 repetitions   | One consecutive range each.                                     |
| `…/Secuencias/SecuenciaeNCFDesde`                         | 13-character e-NCF     | Same type as the line; > 0; ≤ `SecuenciaeNCFHasta`.             |
| `…/Secuencias/SecuenciaeNCFHasta`                         | 13-character e-NCF     | Same series and type as `Desde`; ≥ `Desde`.                     |
| `…/Anulacion/CantidadeNCFAnulados`                        | integer                | Sum of the numbers in the line's ranges.                        |

Example (fictional): voiding E310000000001 and E310000000005–E310000000050 of type 31,
plus E440000000010–E440000000046 of type 44, gives line 1 (type 31, two ranges, count
47), line 2 (type 44, one range, count 37), header count 84. DGII refuses numbers
already used and answers with `rnc`, `codigo`, `nombre`, `mensajes`; a partial success
lists the numbers it could not void. An invoice already sent to DGII or the buyer is
voided with a credit note, never with ANECF.

**ACECF** (commercial approval received by the issuer; _Formato Aprobación Comercial
v1.0_). Root `ACECF`, element `DetalleAprobacionComercial` with: `Version` 1.0;
`RNCEmisor` (must be ours); `eNCF` (13); `FechaEmision` (`dd-MM-yyyy`, must equal the
e-CF's); `MontoTotal` (must equal the e-CF's); `RNCComprador` (must equal the e-CF's
buyer); `Estado` 1 approved / 2 rejected; `DetalleMotivoRechazo` (max 250, only with
`Estado` 2); `FechaHoraAprobacionComercial` (`dd-MM-yyyy HH:mm:ss`); then the signature.
DGII accepts approvals only for e-CF it has accepted. The buyer's file name is
`<RNC buyer><e-NCF>.xml`.

**ARECF** (receipt returned by the buyer; _Formato Acuse de Recibo v1.0_). Root `ARECF`,
element `DetalleAcusedeRecibo` with: `Version` 1.0; `RNCEmisor`; `RNCComprador`; `eNCF`;
`Estado` 0 received / 1 not received; `CodigoMotivoNoRecibido` (only with `Estado` 1: 1
specification error, 2 signature error, 3 duplicate submission, 4 buyer RNC does not
match); `FechaHoraAcuseRecibo` (`dd-MM-yyyy HH:mm:ss`, 24-hour); then the signature. A
receipt is neither approval nor rejection.

**Seed** (`Semilla v.1.0.xsd`): root `SemillaModel` with `valor` (string) and `fecha`
(date-time with offset); the issuer signs it unchanged apart from whitespace removal
(R40).
