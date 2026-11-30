# Sources: l10n_do_bank_payment_file

Spec: `specs/l10n_do_bank_payment_file.md`. Spec session
`89095f7a-3aa9-48e6-9558-a271944425cc`, 2026-11-30 (issue #86, survey P8).

Every source was read on 2026-11-30 (UTC). Hashes are sha256 of the bytes fetched (for
files inside an archive or workbook, the file as served). HTML pages carry dynamic
content, so their hashes will not reproduce; they are recorded for completeness. "What
was taken" is one line on what the spec relies on. Nothing was copied into the spec
verbatim except Banesco's Spanish field names and codes (`C`, `D`, `PP`, `PN`, `B`, `A`,
`L`, `S`, `C`, `L`, `R`), the routing numbers and the institution codes, which the
implementation must reproduce so that the bank accepts the file.

**How pages were fetched.** With `curl` (default user agent) and, for the bank survey, a
web search engine. Where a bank's site answered with a bot-protection page (HTTP 403
from Akamai or Imperva), we tried once more with a desktop-browser `User-Agent`, and
when that was also refused we stopped and did not look for another way in (§3). No
login, form, cookie or upload was used, and no bank tool was operated: Banesco's online
converter (§2.6) was opened only to see what kind of page it is, and no file was sent to
it.

**How files were read.** PDFs were converted to text with `pypdf` 5.1.0, and the images
of example files inside them were extracted with `pypdf` and Pillow and looked at.
Banesco's Excel templates were opened as data only with `openpyxl` (cell values, cell
formats, data-validation rules and prompts) and their VBA project was listed with
`olevba` 0.60.2 (oletools) to check for code; it holds only empty event handlers. No
macro was run. Tools, downloads and the scratch scripts that rendered the expected test
records (to check the spec's arithmetic and record lengths) were kept in scratch
directories outside the repository and are not part of anything.

## 1. Odoo Community and OCA source (allowed source §1.3)

### 1.1 OCA bank-payment-alternative, branch 19.0, commit `8738c44e322afbd652e11f09f5c1b911dfac54d7` (2026-11-17)

Cloned from <https://github.com/OCA/bank-payment-alternative>. Licence AGPL-3. PyPI
`odoo-addon-account-payment-batch-oca` newest release 19.0.2.2.0.3 (the survey's pin).

| File                                                                    | sha256                                                             | What was taken                                                                                                                                                                                                                                                 |
| ----------------------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `account_payment_batch_oca/__manifest__.py`                             | `466d69a01295cef9857d60a71992ea1c4f67cef15ce0a12098d0b2e448130ec2` | Version 19.0.2.2.0, AGPL-3, dependencies (R1, R2).                                                                                                                                                                                                             |
| `account_payment_batch_oca/models/account_payment_order.py`             | `11e1c575484a4a690d308ce28b1df724c8b247c99f77c70eb1b9a8124328abc2` | Order states; `draft2open` collects payment-line errors and creates lots and payments; `generate_payment_file` per method code; `open2generated` attaches the file; `generated2uploaded` posts and reconciles; `_prepare_filename` (R20, R31, R47, section E). |
| `account_payment_batch_oca/models/account_payment_line.py`              | `514fb54dfd1cd9e6a62501ba01c605a0819d4021451e88633263248c8a4b10bc` | Lot grouping by date and currency; payment grouping by partner, bank account and communication type; `_draft2open_payment_line_check`; payment reference joined with `-`; payment date rules (R25, R37).                                                       |
| `account_payment_batch_oca/models/account_payment_lot.py`               | `fe9a844016af19b8c6b3d6039f4d8b7c6edb4f0195aa4d0634da204ea94e9e0b` | A lot has one date and one currency (R25).                                                                                                                                                                                                                     |
| `account_payment_batch_oca/models/account_payment.py`                   | `1f7e56ecbdb29cd325e6ccff6a3987fc0a2e62f135041363321f3bf4fbaecddb` | Payments link to order, lot and lines.                                                                                                                                                                                                                         |
| `account_payment_batch_oca/models/account_payment_method_line.py`       | `e022f64d766bc34300c271d8bfc2e9cf266ac472b514f7ce42fdc9a25369a0d4` | Method-line options (default execution date type, grouping) that R19 extends.                                                                                                                                                                                  |
| `account_payment_batch_oca/models/account_move.py`                      | `8d087ae2e0e46a88281dc571a593919042571d4ed14c5de1e1a7e8cb98877396` | Communication of a bill = payment reference, else reference, else number (test data).                                                                                                                                                                          |
| `account_payment_batch_oca/data/payment_seq.xml`                        | `86516a0e4e2d641fb7cdc08c4af4bd907f0008a7377691f7e826ec9a0ae8e3d5` | Order references `PAY` + 4 digits (test 10).                                                                                                                                                                                                                   |
| `account_payment_base_oca/__manifest__.py`                              | `81b9e610347e5ffd5903a1123508e568d9652114caef2bef1ff982ce421d0891` | AGPL-3; depends on `account_payment_method_base` (OCA/account-payment).                                                                                                                                                                                        |
| `account_payment_base_oca/models/account_payment_method.py`             | `3d1fbd730072730264aa73e16ec8f0bf21321e0ab45891967d4b0d2be39132b1` | "Bank account required" on payment methods (R16).                                                                                                                                                                                                              |
| `account_payment_base_oca/models/account_payment_method_line.py`        | `dc63183891ad1a088315755cb2477eaa348a24a96c040007cda95e4d98ca5ac3` | Fixed/variable link of method lines to journals.                                                                                                                                                                                                               |
| `account_payment_base_oca/models/res_bank.py`                           | `0c700591fee30bb46bd85a25a759a072cb4250a0ed76b5ea736243598819124c` | BIC constraint (8 or 11 characters, pattern) that decides which codes can be stored as BIC (Appendix A).                                                                                                                                                       |
| `account_payment_sepa_credit_transfer/models/account_payment_order.py`  | `98800221e287df902a7bf296bd4d0ad8fc36a90e059694f5adb75a69387f4ed2` | How a format module answers `generate_payment_file` for its own code only (R17).                                                                                                                                                                               |
| `account_payment_sepa_credit_transfer/models/account_payment_method.py` | `343caa200da163af3c5e0bc2af6b8d5a941ed2bc4458df63c67e17bd434418eb` | `_get_payment_method_information` with mode `multi`, type `bank` (R16).                                                                                                                                                                                        |
| `account_payment_sepa_credit_transfer/models/account_payment.py`        | `204444e8e147c806724743a7fee80856287eaa4458eeb2de99c41be297ed6522` | Adding the method code to the codes that use a bank account (R18).                                                                                                                                                                                             |
| `account_payment_sepa_credit_transfer/data/account_payment_method.xml`  | `2f79826de84f9d47432ed9e09fa843f9db9ba3b66560a0363e3e782ea60a588d` | Flags set on a format's payment method (R16).                                                                                                                                                                                                                  |

Also checked: <https://github.com/OCA/l10n-dominican-republic> and
<https://github.com/OCA/l10n-dominicana> answer 404 (no OCA Dominican repository, so no
name clash); PyPI has no `odoo-addon-l10n-do-bank-payment-file`.

### 1.2 Odoo Community 19.0 (agent image, `version_info (19, 0, 0, 'final', 0, '')`)

| File                                              | sha256                                                             | What was taken                                                                                                                                                                                    |
| ------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `odoo/addons/base/models/res_bank.py`             | `c6220886b2abd11e785e8cb8ea0cc79cc2041f13699032fb67689f53912be208` | `res.bank` fields (BIC, country); `res.partner.bank` fields (`bank_id`, `acc_holder_name`, `currency_id`, `allow_out_payment`); `sanitize_account_number` removes non-word characters (R24, R44). |
| `odoo/addons/base/models/res_partner.py`          | `33681c5713a6cac6679c47551b435359626cd63fc0012eb977d6bb7568ffe4cf` | Partners have `email` and `phone` (no mobile field in 19.0) (R45, R46).                                                                                                                           |
| `addons/account/models/account_payment_method.py` | `e906519d13ddf48466b6d92fd5208fb7d5393723ea70037ea17d7fbdcd125ec5` | `_get_payment_method_information` (mode, journal types) (R16).                                                                                                                                    |
| `addons/account/models/account_payment.py`        | `98e46b8767d7be62848efd853626da369ca56d6c5b00aa9bbc156c200eb21c2f` | `_get_method_codes_using_bank_account` (R18).                                                                                                                                                     |
| `addons/account/models/res_partner_bank.py`       | `dbc82db7473d0e391b713dfcbc179b889cae54ee17f309877fd4b26ee108eadb` | Trusted accounts ("send money") and their locking.                                                                                                                                                |
| `addons/*/models/res_config_settings.py` (grep)   | —                                                                  | Enterprise module names exposed by Community's settings (`account_batch_payment`, …), to avoid a name clash (R1).                                                                                 |
| `addons/l10n_do/` (listing)                       | —                                                                  | Community's Dominican localisation ships no banks.                                                                                                                                                |

## 2. Banesco Banco Múltiple, Dominican Republic (bank's public publications)

### 2.1 Guide to the payroll and supplier file, October 2026 edition (the current one)

<https://www.banesco.com.do/wp-content/uploads/2026/10/Guia-Plantilla-Pago-de-Nomina-BanescOnline.pdf>
— 4 pages, PDF created 2026-10-15 — sha256
`a7b21b3ab4b2bf7c3d62e8114311b2418e2e60cef13c685f45d72334ec26ed80`.

Taken: header and detail record layouts (field names, lengths, positions, default
values, accepted types, required/optional); legend (record types C/D, indicators B/A/L,
account types S/C/L/R; accounts left-aligned); rules 1–5 (no separators in accounts,
bank codes and amounts; bank code empty for Banesco, routing with check digit for ACH,
institution code for LBTR; no special characters; two implied decimals; zero-padding of
totals, count and amounts); notes (first file validated by the bank; four days before
the first payment); the ACH routing list (26 rows, all DOP) and the LBTR code list (50
rows of 12-character codes); two example files shown as images (headers with `PN`,
12-digit debit account, date `07/15/2021`, records with `B`, `A`, `L` and account types
`S`, `C`, `L`, `R`, LBTR code `BANSDOSDXXXX`, email and phone fields, and a variant
without phone). Used for section 0, R8, R32–R37, R42, Appendix A, Appendix B, Q4, Q6,
Q7.

### 2.2 Same guide, 2023 edition (offered on the page for automating the file from an ERP)

<https://www.banesco.com.do/wp-content/uploads/2023/10/Guia-Plantilla-Pago-de-Nomina-BanescOnline.pdf>
— 5 pages, PDF created 2023-10-05 — sha256
`d18af3f7c2998a77d89ef9d81da962cdca17fcf1ca830d2370d222d31cab43c5`.

Taken: the same layout (identical lengths and positions); its ACH list (with Banco
Múltiple Activo `253113210`) and 11-character LBTR list; two example files (date
`18/10/2022` day first; a 10-digit debit account left-aligned with two spaces; ACH bank
codes left-aligned in the 12-character field; email starting at position 123 and phone
at 173, left-aligned). Used for R35, R36 item 4, Q4, Q5, Q6, Appendix A notes.

### 2.3 Excel entry templates

| File                                                                                                                     | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://www.banesco.com.do/wp-content/uploads/2026/04/2026-Formulario-Pago-de-lotes-BanescOnline.xlsm> (April 2026)     | `a228a4731028d088dbd986157ade080d2876bf1e50ff76066f5fd5b0513b58fd` | Hidden list sheet: transaction codes PN/PP, indicators B/L/A, account types (savings, current, credit card, loan), ACH list (21 rows, with Activo) and LBTR list (11-character BICs plus a separate `X` column); data-validation prompt for the date "dd/mm/aaaa, e.g. 30/09/2022"; debit account cell formatted with 12 zeros; description under 31 characters; name up to 30 (R36, Q4, Q5, Q6, Appendix A notes). |
| <https://www.banesco.com.do/wp-content/uploads/2023/10/Formulario-Pago-Nomina-BanescOnline-final-05062023-3.xlsm> (2023) | `1ba6abbe38afc412793a3e5c6bd40ddb6f2e1b2fd48df26249a024beb8d700b5` | Same prompts and validations as the 2026 template (confirms the date prompt).                                                                                                                                                                                                                                                                                                                                       |

### 2.4 Superseded 2019 layout

<https://rdprodpwebstordata.blob.core.windows.net/filesbanesco/Layout_Nomina_proveedores.pdf>
(found through web search; PDF created 2019-03-12) — sha256
`d87a4ce8feb752d9e33f49e90fdfeea62ced3c92ed4b9a8637c66611bb8b1dbd`.

Taken: only that an older layout had a different header, a trailer record (`T`) and
8-digit routing numbers with a separate check digit; not implemented (R32).

### 2.5 Payroll and supplier-payment page

<https://www.banesco.com.do/empresas/canales/soluciones-de-nomina-y-pago-a-proveedores/>
— sha256 `03c2c31e14cbb985975091ba31449b897b44194b7381d71d62ffb8da85d75dd5`.

Taken: links to §2.1–§2.3; the process (fill the Excel, run it through the bank's
converter-validator or generate the file from an ERP, upload it with the portal's "load
a batch from a file" option, approve it within the value date) (R48, section 0).

### 2.6 Online converter page

<https://www.banesco.com.do/pagosmasivos/> — sha256
`d5bd8417209b2b5915eb0bed526abfd0a732da64e9db1c4d7b5385bdd91b9ec2`.

Taken: nothing about the format. It is a server-side application (Blazor Server), so its
rules cannot be read without uploading data, which we did not do (Q4 stays open).

## 3. Other banks' public pages (section 0)

### 3.1 Pages that refused automated access (stopped)

| URL                                                                                          | Answer                                                     |
| -------------------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| <https://www.banreservas.com/empresarial/soluciones-especializadas/tubanco-empresas/>        | HTTP 403, Akamai "Access Denied" (browser UA as well)      |
| <https://www.banreservas.com/canales-banreservas/tubanco-empresas/>                          | HTTP 403, Akamai (browser UA as well)                      |
| <https://popularenlinea.com/empresarial/paginas/servicios/ib-empresarial.aspx>               | HTTP 403, Imperva/Incapsula challenge (browser UA as well) |
| <https://popularenlinea.com/empresarial/paginas/servicios/internet-banking-empresarial.aspx> | HTTP 403, Imperva/Incapsula challenge (browser UA as well) |
| <https://www.bancocaribe.com.do/cuenta/empresas/cuenta-de-nomina-electronica>                | HTTP 403                                                   |
| <https://sectorturismo.banreservas.com/assets/documents/Nomina%20electronica.pdf>            | TLS certificate not verifiable; not fetched                |

For Popular and the two Banreservas TuBanco pages, what section 0 says comes from the
search engine's result titles and summaries only (§4), not from the pages.

### 3.2 Pages and documents read

| Source                                                                                                                                                                                    | sha256                                                             | What was taken                                                                                                                                                           |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Banreservas, <https://www.banreservas.com/empresarial/soluciones-especializadas/nomina-electronica/> (answered 200)                                                                       | `4db47afd913e20eb51a94b0cbcda6d94a809f0f1ad9de1fd59c6003d86806c29` | Payroll service: customer fills an Excel sheet and authorises emails to which payroll files are sent; no layout.                                                         |
| BHD, <https://bhd.com.do/homepage-empresarial/pagos-recaudos/servicios-de-pagos/product-detail/50> (payroll)                                                                              | `9233a6cf6532419e7abc799965604b2961993f1e51a2d11da4d4bf9d835a22ed` | Payroll paid singly or in batches through Internet Banking Empresarial; no layout.                                                                                       |
| BHD, <https://bhd.com.do/homepage-empresarial/pagos-recaudos/servicios-de-pagos/product-detail/167> (Multipagos Empresarial)                                                              | `5169a91336c1c2cbcb172738b4812fee6756598242dbfa56c37fd223ca67efd1` | Host-to-host shared folder, PGP-encrypted files, for ACH, payroll, LBTR and supplier payments; no layout (section 0, Out of scope). Also read once through a fetch tool. |
| Scotiabank RD, <https://do.scotiabank.com/banca-corporativa/administracion-de-efectivo/scotiaconnect.html>                                                                                | `886b0732a9e14ba14ea827c17660f41191da64664aae517e30c5f35de6109cfc` | List of ScotiaConnect manuals; no layout or template linked.                                                                                                             |
| Scotiabank RD, `…/files/manuales/transaccional/pago_suplidores_nomina_diferentes_bancos.pdf` (under `https://do.scotiabank.com/content/dam/scotiabank/international/dominican-republic/`) | `b934dc7ba83ae6b6a6c8659dbab438e183fbc5610c4b29ff18ffec376dac9cd1` | Upload takes a `.TXT` file produced by the bank's own Excel; errors reported by line; no layout.                                                                         |
| Scotiabank RD, same folder, `pagos_lotes_con_plantillas.pdf`                                                                                                                              | `0127a8fe5b25a235c93fa52565ecb1894baace9f6e0ca04e30ab929317dec479` | Batch payments from templates kept in the portal; no file layout.                                                                                                        |
| Scotiabank RD, same folder, `pagos_al_instante_lbtr.pdf`                                                                                                                                  | `a5a8dab2e9cfb4ea71455047d6330226b8bf98f43a33ee4bfa9f11e1bd292f2e` | LBTR payments are entered one at a time in the portal; no file.                                                                                                          |
| Banco Santa Cruz, <https://bsc.com.do/nomina-empresarial>                                                                                                                                 | `32d760844273b251a844ca7f2cc86a636404289f151046554799a217de6701f2` | Payroll product page; no layout or template linked.                                                                                                                      |

## 4. Web searches (bank survey)

Run with the session's web search tool on 2026-11-30. Results were read as titles and
short summaries; only the pages in §2 and §3 were opened. None returned a Dominican
bank's upload layout other than Banesco's.

1. Banreservas supplier-payment file layout (open web) — no Banreservas layout.
2. Banco Popular Dominicano supplier/ACH payment file (open web) — none; led to §2.1.
3. BHD bulk payment file layout (open web) — none.
4. "estructura del archivo" bulk payments, Dominican Republic (open web) — none.
5. Restricted to `banreservas.com`: business banking bulk-payment manual — product pages
   and fee schedules only.
6. Restricted to `popularenlinea.com`: payroll/supplier file upload — product pages and
   fee schedules only (twice, standard and extended).
7. Restricted to `bhd.com.do`, `static.bhd.com.do`: bulk-payment file format — product
   pages only (twice).
8. Restricted to the domains of Scotiabank RD, Santa Cruz, Promerica, Caribe, BDI,
   Vimenca, APAP, López de Haro, Ademi, LAFISE, Cibao, Qik, Citi, BanAmérica, JMMB:
   payroll/supplier file templates — contracts, fee schedules and product pages only.
9. Dominican payroll file with ACH routing and account type (open web) — led to §2.5.
10. Scotiabank RD file upload (open web) — led to §3.2.
11. Santa Cruz, Promerica, Caribe, BDI, Vimenca guides (open web) — none for the DR.
12. ACH Dominicana customer file standard (open web) — none; no public customer-file
    standard of the Dominican ACH found.
13. Open-source generators for Popular, BHD or Banreservas files (open web) — none
    found.
14. Santa Cruz, APAP, Caribe, Promerica "pago a proveedores" upload template (open web)
    — led to §2.4.

Results from banks in other countries (Mexico, Costa Rica, Panama, Guatemala, Honduras,
Colombia, Argentina, Uruguay, USA) were not used. Third-party copies of bank documents
(for example on document-sharing sites) were not opened, because they are not the bank's
own publication.

## 5. General knowledge (allowed source §1.6)

- The 3-7-1 weighted check digit of US ABA routing numbers, used for R6 after checking
  that it holds for all 27 published Dominican routing numbers.
- Unicode compatibility decomposition (NFKD) for removing accents (R42).

## 6. Forbidden material

None encountered. No Odoo Enterprise source, instance or documentation was searched for
or opened. Odoo's documentation was not needed for this spec.
