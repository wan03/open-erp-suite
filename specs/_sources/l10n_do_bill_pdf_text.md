# Sources: l10n_do_bill_pdf_text (and l10n_do_bill_qr)

Spec: `specs/l10n_do_bill_pdf_text.md`. Spec session
`cca190df-090d-431d-8c75-9f150429c6d4`, 2026-12-31.

Everything below was read on 2026-12-31 (UTC). Hashes are sha256 of the bytes read: for
PDFs, the file as served; for repository files, the file at the stated commit; for Odoo
Community, the local file in the OCA CI image. "What was taken" is one line on what the
spec relies on. Nothing was copied verbatim except protocol identifiers (URL parameter
names, codes), the labels that appear on Dominican fiscal documents (they are what the
rules must find), and short Spanish legal phrases cited by article number.

No Odoo Enterprise source, no Odoo Enterprise or Online database, and no proprietary
module was searched for, opened or used. Odoo's public user documentation was **not**
used for this spec. No form was submitted, no account was used, and no live service was
called (the PyPI JSON API was read as a public document).

## 0. This repository

Branch `fleet/spec-301`, based on `19.0` at `5648506`.

| Path                                   | Last commit | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                |
| -------------------------------------- | ----------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `specs/office-tools-survey.md`         | `79c934a`   | `0feef0076ba78322c47f651210d7dcfa7f7a5fd0d60e7b446c427878dc9b20ee` | Items T2 and T3 (§6): names, scope, dependencies, risks (library licences); §3.3 (when a PDF needs reading; QR content; never a second bill; no call to DGII's check URL); R11 (read bills stay drafts), R13–R14 (nothing leaves the server; DGII's page only by a user); V4–V6.              |
| `specs/l10n_do_ecf_receiver_import.md` | `7429757`   | `b1068c17e22a5e67ac79c6960cd1a8b3a8b6595652a8d3ab7ea2235ab90c81ec` | The XML route: entry points and plug-in order (R6–R11), upload result and e-mail flow (R13–R15), auto-post (R16), hand-typed duplicates (R21), lock (R20), building into a draft (R28.3), notes (R32), setting S1 and how legal settings work (R36–R37), retention (R51).                     |
| `specs/l10n_do_ecf_receiver.md`        | `8a25dd3`   | `5fd6fbfdf608ab1f59a5fc328719e817f1ad278fcee5b95b5692a496169b5477` | Duplicates (R14), bill building (R33–R47), supplier matching by RNC (R35), tax mapping (R36), totals check and its tolerance (R45), test environments (R47), review and posting (R48–R50), deleting a bill (R52), 606 data and goods product (R65–R66), record fields (R61), fakes (R62–R63). |
| `specs/l10n_do_ecf.md`                 | `183bbbc`   | `ea00e38294eaf4002453b3ff6dd2b574589b4bdcfd0970eb7d550fbc8a972c69` | QR block and verification URL, parameter order and encoding (R83–R84, test 14), security code (R42), environments (R89), test mark (R86), billing indicators (R77), e-NCF types (Appendix A.4), tolerance of one peso per line (Appendix A.5).                                                |
| `specs/l10n_do_dgii_formats.md`        | `8a25dd3`   | `78ef3c81da52243e1dae1c988827a328712ce4c27045aef7224b8fe7dfd0d5f0` | Fiscal number fields and normalisation (R14–R15), duplicate NCF on posting (R17), modified NCF (R18), reported NCF (R21), expense type (R22–R24), goods and services split (R27), DGII tax categories (R28), ITBIS treatment (R30), NCF types and the 606 pattern (Appendix B.1–B.3).         |
| `specs/l10n_do_rnc_registry.md`        | `8a25dd3`   | `fe471422e0e684356e57da70a0f6fc5b9bfd35fda26d91a110579cfd50fef78b` | Number normalisation and check digits (R6–R11), the registry check method (R12), `check_vat_do` extension (R13), warnings on bills (section I).                                                                                                                                               |
| `standards/clean-room.md`              | `1885718`   | `7812f85a194fb949291c70ef8c4650784c40954aee857616e6b93c99572fa187` | Allowed sources and the spec format.                                                                                                                                                                                                                                                          |
| `standards/naming.md`                  | `1885718`   | `4ff65f2dd7d6cd9bc7767cda52999229f861826a7391df5b97f25fa5fb253230` | Module names (`l10n_do_` prefix, no Enterprise names), `docs/module-names.md`.                                                                                                                                                                                                                |
| `standards/licences.md`                | `c42e684`   | `4f5bb023ac9dbce5c0d23b70cb00a863849ac1f3938d988879140c38ae682a3d` | Which library licences are allowed (MIT, BSD, Apache-2.0) and that others need a PR (Q2).                                                                                                                                                                                                     |

## 1. Laws and regulations (allowed source §1.4)

How fetched: with the session's web fetch tool, which saved the served PDF; the hash is
of that file. (A plain `curl` to `dgii.gov.do` is refused by the site's bot filter, as
earlier sessions recorded; it was not tried again or worked around.) Text was extracted
locally with PyPDF2 1.26.0 (run in isolated mode, from a script kept outside the scratch
directory holding the PDF). The first two hashes equal those recorded in
`specs/_sources/l10n_do_ecf_receiver_import.md`, so the same documents were read.

| Document                                             | URL                                                                                                             | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ---------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Ley 32-23 de Facturación Electrónica                 | <https://dgii.gov.do/transparencia/baseLegal/Documents/Leyes/Ley%2032-23.pdf>                                   | `903b558494dae6dcde587ef9d84ababc891faf917c2a11416d722919c7dd1caf` | Art. 8 Párrafo II (the printed representation is delivered, as an exception, to non-electronic receivers or to electronic receivers in contingency, so that they can prove and report purchases and support credit or consumption); Art. 14 (an e-CF supports expenses and credits once sent and validated through the system); Art. 15(1)–(2) (credit-fiscal and consumer invoices); Art. 20 and its Párrafo II (the printed representation carries DGII's graphic elements to ease the buyer's verification). Used for P1 and S1's extension. |
| Decreto 254-06 (Reglamento de comprobantes fiscales) | <https://dgii.gov.do/legislacion/reglamentos/Documents/2006/254-06.pdf>                                         | `9c2f73f767cae2503de67a24660268849e1969893bda3c31f9e39d69cedbda86` | Art. 4(a)–(d) (document classes; consumer invoices "sin valor de crédito fiscal"); Art. 7 (pre-printed content: document name, NCF, issuer RNC and name); Art. 8 (data at issue: `E` before exempt items, amounts without taxes, ITBIS and other taxes stated separately, total, issue date) → R43.3, Appendix A, check `tax_breakdown_missing`; Art. 27 and Párrafo I (buyers must check validity through DGII's means, at their own risk if they do not) → P2, P3, R49.                                                                       |
| Norma General 06-2018 sobre Comprobantes Fiscales    | <https://dgii.gov.do/legislacion/normasGenerales/Documents/NG%20sobre%20Comprobantes%20Fiscales/Norma06-18.pdf> | `3f99bb6ce35dd263b4dc200cf496643ce5621b188d59691e6a2bd64f9460bc1c` | Art. 2 (consumer invoice / credit invoice); Art. 6 (sequences may be issued within a validity of up to two calendar years including the year of authorisation); Art. 7 (single format: top right the document type, the NCF and, only for documents with fiscal value, the sequence's expiry date, and for notes the modified NCF; top left issuer RNC, name, branch, issue date; lower left the customer's RNC and name); Art. 12 (formal duties, sanctioned) → R22, R43.2, P2, Appendix A.                                                    |

## 2. DGII's public pages (allowed source §1.4)

Found with two web searches restricted to `dgii.gov.do`: "Norma General 06-2018 DGII
comprobantes fiscales fecha de vencimiento secuencia NCF" and "DGII ITBIS tasa 18% 16%
Código Tributario artículo 341 Ley 253-12". The pages below were read with the web fetch
tool, which returns a reading of the page rather than its bytes, so no hash could be
made.

| Page                                                                                                                                                                                                                                                                     | sha256        | What was taken                                                                                                                                                                                                           |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| ITBIS: <https://dgii.gov.do/cicloContribuyente/obligacionesTributarias/principalesImpuestos/Paginas/Itbis.aspx>                                                                                                                                                          | not available | General ITBIS rate 18 % from 2016, citing Ley 253-12 Art. 23 Párrafos I–II (R43.1).                                                                                                                                      |
| Help answer CA1836 (ITBIS and its rate): <https://ayuda.dgii.gov.do/conversations/itbis/ca1836-qu-es-el-impuesto-a-la-transferencia-de-bienes-industrializados-y-servicios-itbis-y-cul-es-la-tasa-que-debo-pagar-por-concepto-de-este-impuesto/5f3c17628cd858ce879ad034> | not available | Rates 18 % (general) and 16 % (reduced), citing Ley 11-92 Art. 345 as modified by Ley 253-12 Art. 23 (R43.1).                                                                                                            |
| Help answer CA222 (do NCF expire?): <https://ayuda.dgii.gov.do/conversations/nmero-de-comprobante-fiscal-ncf/ca222-los-nmeros-de-comprobantes-fiscales-ncf-tienen-fecha-de-vencimiento/5f3c176b8cd858ce879cd7d3>                                                         | not available | Credit-invoice sequences are used within two calendar years; e-CF sequences until 31 December of the year after approval; consumer-invoice, credit-note and single-income-record sequences do not expire (R22.1, R43.2). |

The searches also listed DGII's NCF guides, a technical report on e-CF, news items and
help threads on invoice formats; they were not opened and nothing was taken from them.
No page giving the exact URL of DGII's public NCF validity query was read (Q6).

## 3. Odoo Community 19.0 source (allowed source §1.3, LGPL-3)

Read from the checkout in the OCA CI image (`/opt/odoo`). Hashes are of the local files.

| File                                                     | sha256                                                             | What was taken                                                                                                                                                                                                                                       |
| -------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `addons/account/models/account_document_import_mixin.py` | `80dfe138e782d923fd7ab916703d0099bd17e4afd5947b387c3e1a585ffb4868` | `_create_records_from_attachments` makes one record per group before decoding; `extract_pdf_embedded_files`; `_get_import_file_type` (`pdf` only); `_unwrap_attachment`; decoder priority; `_should_attach_to_record` (images from e-mail) (R6, R7). |
| `addons/account/models/account_move.py`                  | `2b29c6381b0d014387284be600964e7b9b6ba110de80616512fdd6e4768c045b` | `_message_post_after_hook` (alias grouping; decoding on existing bills only for active internal users); `_extend_with_attachments`; `_autopost_bill` and its conditions; `duplicated_ref_ids` (R7, R12, R13).                                        |
| `addons/account/models/account_journal.py`               | `d91fe3da3a17d2ba67d448093a12b73cbc491fbac8a6955041e5fb14b6451921` | `create_document_from_attachment` returns one form or a list (R12.1).                                                                                                                                                                                |
| `addons/base_vat/models/res_partner.py`                  | `18a21124e1a6321d7acdd5e102aeb98c3c14da641ebb9349eacb5306bf56b5c8` | `check_vat_do` exists and is the RNC/cédula check used by check `rnc_check_digit` (R20, R44).                                                                                                                                                        |
| `addons/l10n_do/data/template/account.tax-do.csv`        | `b6f69d84fa282bb36aec1175962b2092d309c355dbf03c739e00ea5613fad66e` | Purchase taxes used in the tests: `tax_18_purch`, `tax_18_purch_serv`, `tax_16_purch`, `tax_0_purch`, `tax_tip_purch`, `tax_18_property_cost` (R41, R51, tests).                                                                                     |
| `odoo/tools/pdf/__init__.py`                             | `683eec1c0ea44ac87be2fad83b7f01537e324a4375bdb3e85c3c9e437629f772` | Community's own PDF layer wraps PyPDF2 or pypdf, whichever is present; the CI image has PyPDF2 1.26 only, so text extraction needs `pypdf` declared by the module (R1).                                                                              |

## 4. OCA source (allowed source §1.3)

`https://github.com/OCA/edi`, branch `19.0`, commit
`b05c3a5f6979ebf5438f0921d819579d091a9745` (2026-12-09), cloned shallow into a scratch
directory. AGPL-3. Read to decide whether to build on it; no code was copied.

| File                                                                          | sha256                                                             | What was taken                                                                                                                                              |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `base_import_pdf_by_template/__manifest__.py`                                 | `6012ae3005b938645e27d00ed893b3bb3794751665dfa37add93f8c69f7fc354` | AGPL-3; depends on `mail`; external dependency `pypdf`.                                                                                                     |
| `base_import_pdf_by_template/models/base_import_pdf_template.py`              | `8232d1d826cea908b08e27e07a83902fb711634d2d14ddbdafda066a5ad0488a` | Templates: auto-detect pattern, per-field regular expressions mapped to fields of the target model, fixed values, search of related records.                |
| `base_import_pdf_by_template/wizards/wizard_base_import_pdf_upload.py`        | `45bf8fe58abafe3a4b53abe9f20d50a9c1492e6291aff8ef27578296eb4948c1` | Values are written into the record through a form and saved directly; differences are only logged in the chatter (why section E keeps its own layouts, Q1). |
| `base_import_pdf_by_template/wizards/wizard_base_import_pdf_mixin.py`         | `52160ad04509056045727c5aa1d2a34a2d7f6a01d3886e613794545e85a68a6f` | Text per page with `pypdf`'s `extract_text()`.                                                                                                              |
| `base_import_pdf_by_template/models/mail_thread.py`                           | `841621feaf1cd3650db50ab7655252f787db99dbb2aec14b7190b3186068ec48` | Alias processing only with `process_pdf_template` in the alias defaults.                                                                                    |
| `base_import_pdf_by_template/readme/CONFIGURE.md`                             | `0f7040f50a603baeeaf564b47301e9e10e08e67cfd31601cc20a4a41a325f6ac` | How templates are configured (to compare set-up effort).                                                                                                    |
| `base_import_pdf_by_template_account/__manifest__.py`                         | `e2bda3e69c815d23cdb6525bd6d66dd9c9a2680230ffe5ed85e966a07e886a44` | AGPL-3; depends on `account` and the base module.                                                                                                           |
| `base_import_pdf_by_template_account/models/account_document_import_mixin.py` | `239d58b09cfe86ddee0c1bea2b6430f52c8d9049b517ed08836b965e376077dc` | PDF decoder with priority 20 in `_get_edi_decoder` when templates exist for the model (R7.4: our priority 25).                                              |

Name check for `l10n_do_bill_pdf_text_rnc_registry` (and again for the two survey
names): the PyPI JSON API answered HTTP 404 for `odoo-addon-l10n_do_bill_pdf_text`,
`odoo-addon-l10n_do_bill_qr` and `odoo-addon-l10n_do_bill_pdf_text_rnc_registry`.
`git ls-remote https://github.com/OCA/l10n-dominican-republic` asked for credentials,
which GitHub does for a repository that does not exist publicly; no credentials were
given. The survey's own check of OCA's module lists (survey §6) covers the other
repositories.

## 5. Python libraries (allowed source §1.5)

PyPI JSON API (`https://pypi.org/pypi/<package>/json`), fetched with `curl` into a
scratch directory. The hash is of the JSON document as served (it changes with each
release).

| Package     | Version read | sha256 of the JSON                                                 | What was taken                                                                                                                                                                                                                                    |
| ----------- | ------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `zxing-cpp` | 3.2.3        | `c348ba4679d23a23b2b909fbc0cc8dfd03eafa3b387e9568457a71b08e5731ad` | Licence Apache-2.0; Python ≥ 3.10 (the CI image has 3.10); no required Python dependency; `read_barcodes` accepts Pillow images (R31).                                                                                                            |
| `pypdfium2` | 5.16.1       | `35057e07d96c1b5196317d6b3d0a825bfb8fad459b0c126ccecb2c6b3cf20613` | Licence "BSD-3-Clause, Apache-2.0, dependency licenses"; PDFium under a BSD-style licence and its bundled dependencies under other licences shipped with the wheel (Q2); `PdfDocument(bytes)`, `page.render(scale=…)`, `bitmap.to_pil()` (R31.3). |
| `pypdf`     | 7.4.2        | `88b1106d43f89ced809f72c50158474598a2ed6792c7b3bf67389d1962ca3db9` | Licence BSD-3-Clause; Python ≥ 3.10; Pillow only as an optional extra (R1, R16, R31.1).                                                                                                                                                           |

The survey (`specs/_sources/office-tools-survey.md` §4) recorded the same licences on
the same day.

## 6. Fixture values

The RNCs `199009012`, `199009029`, `199009037`, `199009045` and the fixture F31/F32
e-NCF come from the import spec's tests. `199009053` (Servicios Raros SRL) was chosen
here; its check digit was computed with registry R9 (weights 7, 9, 8, 6, 5, 4, 3, 2: sum
of products 206, remainder 8, expected digit 3). `199009020` fails it on purpose
(expected 9). All start with `199`, the fictional range of `scripts/check-fixture-ids`.
Security codes `Xy7+pQ` and `Ab3dE9`, all names and amounts are invented.

## 7. Encountered forbidden material

None.
