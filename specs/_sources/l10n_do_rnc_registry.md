# Sources: l10n_do_rnc_registry

Spec: `specs/l10n_do_rnc_registry.md` (modules `l10n_do_rnc_registry` and
`l10n_do_rnc_registry_dgii_formats`). Spec session
`a4e13bca-a3ac-4bc0-a360-953f4c31563f`, 2026-11-30 (issue #48).

Every source was read on 2026-11-30 (UTC) unless stated. Hashes are sha256 of the bytes
fetched (for ZIPs, the file as served; for files inside a ZIP, the extracted member; for
local files, the file in the CI image or the repository at commit `ec9832d`). HTML pages
embed dynamic content (view state, tokens), so their hashes will not reproduce; they are
recorded for completeness. "What was taken" is one line on what the spec relies on.
Nothing was copied into the spec verbatim except DGII's column names, status and regime
values, URLs and file names, which the implementation must match, and two short phrases
of DGII's terms quoted in Q1 so the maintainer can judge them.

**How DGII's site was fetched.** As the formats spec already recorded, `dgii.gov.do`
answers HTTP 403 to some client names (measured today: `curl/8.5.0` and
`python-requests/2.31.0` get 403, `Python-urllib/3.10` and `l10n_do_rnc_registry/19.0`
get 200). Pages and files were fetched with `curl` sending a desktop-browser
`User-Agent`; the header checks of the spec's R24 were made with the names listed. No
login, form submission, cookie or per-number query was used. The RNC consultation form
was **not** submitted. DGII's mobile-application web service named in `python-stdnum`
was **not** contacted. `robots.txt` (§1.6) disallows only SharePoint system paths. All
pages used are linked from DGII's public site.

**How the files were measured.** The two ZIPs were downloaded to a scratch directory
outside the repository, listed with `unzip -l`, and extracted into their own empty
directories. Their contents were measured with short Python scripts (standard library
only, run with `python3 -I` from a separate directory, reading the files by path): byte,
line and field counts, byte-value distribution, column profiles, check-digit pass rates,
and a comparison of the two lists by number. PDFs were converted to text with `pypdf`
7.2.0 in a scratch virtual environment. No record of DGII's lists is reproduced in the
spec or in this file; only aggregate counts are. The scratch files are not part of the
repository.

## 1. DGII public material (allowed source §1.4)

### 1.1 The taxpayer list downloads

| File                                                                                                     | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| -------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://dgii.gov.do/app/WebApps/Consultas/RNC/RNC_CONTRIBUYENTES.zip> (ZIP as served, 26,909,290 bytes) | `55e45eca50c3dd9d81d1f1ae5eabf1b262529c527b6ad8206c515e30105bc37c` | HTTP headers (`Content-Type: application/x-zip-compressed`, `Last-Modified: Sat, 28 Nov 2026 05:01:12 GMT`, `ETag "f2f38d7df57edd1:0"`); 304 answers to `If-Modified-Since` and `If-None-Match`; one member (R19, R24, R26).                                                                                                                                                                                                                                                                                        |
| member `RNC_Contribuyentes_Actualizado_28_Nov_2026.csv` (117,052,783 bytes, dated 2026-11-28 05:00)      | `a0e47672607e0035a5e4c2be7dd347bb581bbc26e6845942f36400b00fcab79e` | Header and six columns; quoting; LF line ends; not UTF-8, Latin-1 bytes (`D3` = Ó); 2 bytes in 80–9F; 800,816 records; number lengths 9/11/8 (507,025 / 293,790 / 1); no duplicates; no line breaks in fields; maximum lengths 115 (name) and 199 (activity); 67,940 empty dates, all others `DD/MM/AAAA`; status counts of R15; regime values NORMAL/RST/PST (R20, R29, R30, R32).                                                                                                                                 |
| <https://dgii.gov.do/app/WebApps/Consultas/RNC/DGII_RNC.zip> (ZIP as served, 23,044,973 bytes)           | `efc3d2cbd966caf1f8fd952c7fcd7968277bdd645c6c2e0be15315c9a4242fab` | HTTP headers (`Last-Modified: Sat, 21 Nov 2026 07:07:42 GMT`, `ETag "522308779dd1:0"`); one member under `TMP/` (R19, R24).                                                                                                                                                                                                                                                                                                                                                                                         |
| member `TMP/DGII_RNC.TXT` (91,723,836 bytes, dated 2026-11-21 06:00)                                     | `827d40f033a1f5f224057ea706812ef7827fef35f8a176ae78b0ebc8bc723324` | No header; CR LF; 11 `\|` fields; fields 5–8 always one space; 799,886 physical lines, 799,858 records, 16 records broken over 2–4 lines inside names; 437 tabs inside names; names cut at 65 and activities at 30 characters; one `00/00/0000` date, years 1005–2048; 350,087 empty trade names; check-digit pass rates (506,413 of 506,418 RNCs, the 5 failures all on stdnum's exception list; 293,405 of 293,439 cédulas, the 34 failures all beginning `402`, none on stdnum's list) (R9, R10, R21, R29, R31). |
| Comparison of the two members by number                                                                  | —                                                                  | 799,723 numbers in both, 135 only in the TXT, 1,093 only in the CSV; start dates identical for all shared numbers (used to identify the TXT columns); 1,297 status differences in one week, mostly `SUSPENDIDO` → `ACTIVO` (1,135); 23,655 name differences (truncation) (R21, R23).                                                                                                                                                                                                                                |
| Number ranges                                                                                            | —                                                                  | No 9-digit number in either list begins with `19`; no 11-digit number begins with `9`; the highest 9-digit numbers begin `1338…` and `4304…`. Basis for the fictional ranges of R80 and Q12. The numbers `131000002`, `131000012`, `131000029` and `131000037` used as fictional fixtures in other specs and tests are listed taxpayers (reported in the PR, not used here).                                                                                                                                        |

### 1.2 The RNC consultation pages

| Page                                                                            | sha256                                                             | What was taken                                                                                                                                                                                                                                                                        |
| ------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://dgii.gov.do/herramientas/consultas/Paginas/RNC.aspx>                   | `5088649885565b41967929680c0f87176a99362fe4ee5d58427b62a264acb0dc` | The page "RNC Contribuyentes" embeds the consultation application in an iframe (R19).                                                                                                                                                                                                 |
| <https://dgii.gov.do/app/WebApps/ConsultasWeb2/ConsultasWeb/consultas/rnc.aspx> | `30d42de54e906a0a43fd41b89782342366a0aa717642c3094898795d2c159144` | The two download links (TXT and CSV) under "Descargar Listado de todos los RNC"; the lookup is an ASP.NET form with `__VIEWSTATE`, `__EVENTVALIDATION` and postback buttons, by number (max. 11 characters) or by name (at least 4 characters), not a published interface (R19, R89). |
| <https://dgii.gov.do/herramientas/consultas/Paginas/rnc-Registrados.aspx>       | `12d1683f655854fbea1da6db992ca1216294ac89472d54293fcfe836703e0689` | Registered non-taxpayers are only looked up on a separate form (`ciudadanos.aspx`); no download (R22).                                                                                                                                                                                |
| <https://dgii.gov.do/herramientas/consultas/Paginas/default.aspx>               | `a796da8547cc66b6e68ad8d48095579a7dc5e38166b5529349fd8dcea5f555e3` | Index of consultations (navigation only; nothing taken).                                                                                                                                                                                                                              |
| <https://dgii.gov.do/servicios/consultas/Paginas/RNC.aspx>                      | `55931d2bb567a87b42ab310ed60885a5c817d67076ef489a4dad579ea823136a` | Older address cited in a 2019 help answer; now HTTP 404 (the page moved to `herramientas`).                                                                                                                                                                                           |

### 1.3 Terms of use

| Page                                           | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                                                  |
| ---------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://dgii.gov.do/Paginas/TerminosUso.aspx> | `f3757008594e1750d89be44e1b2c791ab0b7578c14233034e91033a3bcbf9302` | Permission to download and copy material for non-commercial use only, without the right to sell, distribute, compile or create derived works; site information is public except what owners see in the Oficina Virtual; downloadable files such as the RNC database are "updated periodically" and published without commercial purpose; commercial use needs contacting DGII; no warranty (R23, R80, R90, Q1). |

### 1.4 DGII publications

| Document                                                                                                                                                                                                                      | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                                                    |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| "Revista del Registro Nacional de Contribuyentes (RNC)", July 2026: <https://dgii.gov.do/publicacionesOficiales/bibliotecaVirtual/contribuyentes/rnc/Documents/Revista%20del%20Registro%20Nacional%20de%20Contribuyentes.pdf> | `34cc2ff4cd6f795e9c150506f6a3c46593d7d4e884cd01e0d6c347e30bd04050` | Taxpayers vs registered persons; individuals use their cédula as RNC, legal persons and foreigners without cédula get 9 digits; first digit 1 / 4 / 5 meanings and a sequence (no check-digit rule given); meanings of the statuses Activo, Suspendido (18 months without filing), Cese temporal (up to 3 years, may not request or issue NCF), Dado de baja (conditions; no NCF after cessation) (R9, R15, R22). |
| "Preguntas frecuentes Nuevos Contribuyentes": <https://dgii.gov.do/contribuyentesRegistrados/personaFisica/Documents/Preguntas-frecuentes-Nuevos-Contribuyentes.pdf>                                                          | `dd5887b4d4eb3270da67bdf89a58f78d4cb061dcc74b78f1cecf20f2e94e1b78` | Fetched and searched for the check digit and the list; nothing used.                                                                                                                                                                                                                                                                                                                                              |

### 1.5 DGII help community answers (ayuda.dgii.gov.do)

Official answers by DGII staff in DGII's own help forum, read through WebFetch (summary)
and fetched again with `curl` for the hash. Dates of answers are shown only as relative
("hace 1 año").

| Thread                                                                                                                                                                                                                      | sha256                                                             | What was taken                                                                                                                                                                         |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| "Web Services/EndPoint (API) consultar RNC/Cédula" (Nov 2024): <https://ayuda.dgii.gov.do/conversations/discusiones/web-servicesendpoint-api-consultar-rnccdula/672a548fa8084764ff87d221>                                   | `6c0b7e68bbb09c1007e783947b3b0bf1af609e7fecc5787e441bc264bf06f43e` | DGII staff: for now the only channels are the online lookup and the list download; no web service offered; a user notes recent registrations missing from the list (R22, R89).         |
| "Listado de todos los RNC" (Jun 2019): <https://ayuda.dgii.gov.do/conversations/discusiones/listado-de-todos-los-rnc/5f3c17ba8cd858ce87a6b163>                                                                              | `2149cb8e7d218e39d3945311296e4fde2b5dc3db47f337d301c9b606840fadd2` | DGII staff: numbers in the list are valid when filing reports; no list of citizens' numbers is published; a collaborator notes that the file holds taxpayers only (R22, R71).          |
| "RNC Registrados" (May 2025): <https://ayuda.dgii.gov.do/conversations/discusiones/rnc-registrados/683b23e4c6fa945499f53514>                                                                                                | `36e9b20c9aedf668e5fd5ce912d6471edd8e102f3080bab3566cbd4c69eab4e5` | DGII staff point to `DGII_RNC.zip` for the taxpayer list in TXT; no file exists for people registered without taxpayer status; they are looked up on the "RNC Registrados" page (R22). |
| "API de la DGII para búsqueda del nombre a partir del RNC/Cédula" (Jul 2025): <https://ayuda.dgii.gov.do/conversations/discusiones/api-de-la-dgii-para-busqueda-del-nombre-a-partir-del-rnccedula/6879204d336541457bc45b9a> | `d1128d235f39683badd1f32660f3ddefb98b30677a7d379d9edffe075d24d5d8` | DGII staff: the downloaded file includes legal persons; no API mentioned (R22, R89).                                                                                                   |
| "Listado RNC Contribuyentes" (Dec 2024): <https://ayuda.dgii.gov.do/conversations/discusiones/listado-rnc-contribuyentes/676564256bc4e346ab00b470>                                                                          | `4a936dcb2cac515fefe06a7b4d7b8a20b05112a488e0eb5a36a62267770912b0` | A user asks what the date shown with the download means; DGII did not answer it. Basis for using the member timestamp as list date (R32).                                              |

### 1.6 Other DGII files

| File                             | sha256                                                             | What was taken                                                   |
| -------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------- |
| <https://dgii.gov.do/robots.txt> | `c2bc4af0ce9653429af84e66557c75c037b50e678e63bb15220c04a5848af85c` | Only `/_layouts/`, `/_vti_bin/`, `/_catalogs/` disallowed (R25). |

## 2. Measurements made by this session

Everything marked "(measured)" in the spec comes from §1.1 (the files) and from these
HTTP checks against the two download URLs on 2026-11-30 between 07:24 and 07:45 UTC:

- conditional `GET` with `If-Modified-Since: Sat, 28 Nov 2026 05:01:12 GMT` → `304`, 0
  bytes; with `If-None-Match: "f2f38d7df57edd1:0"` → `304`, 0 bytes (R24, R26);
- `HEAD` with client names `curl/8.5.0` → 403, `python-requests/2.31.0` → 403,
  `Python-urllib/3.10` → 200, `l10n_do_rnc_registry/19.0` → 200 (R24, R25).

The Internet Archive's capture index (CDX API) was queried for the two download URLs
(`https://web.archive.org/cdx/search/cdx?url=dgii.gov.do/app/WebApps/Consultas/RNC/DGII_RNC.zip&from=2025`
and the same for `RNC_CONTRIBUYENTES.zip`): 6 and 4 captures since 2025 with growing
sizes (TXT ZIP 20.9 MB in April 2025 to 22.1 MB in March 2026). Too sparse to measure an
update frequency; nothing in the spec relies on it.

## 3. Odoo Community 19.0, python-stdnum and repository code (allowed source §1.3, §1.5)

Files in the CI image (`ghcr.io/oca/oca-ci/py3.10-odoo19.0`, Odoo
`version_info (19, 0, 0, FINAL, 0, '')`, python-stdnum 1.17). python-stdnum is
LGPL-2.1-or-later, so it is available under LGPL-3 (on `standards/licences.md`), and it
is already a dependency of Community `base_vat`.

| File                                                             | sha256                                                             | What was taken                                                                                                                                                                                                                                    |
| ---------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `stdnum/do/rnc.py`                                               | `b0b2886a35c24704da4d7704617e954c701d6b1b4d632c68af0fe163d399b7ed` | Weights 7, 9, 8, 6, 5, 4, 3, 2 and the check-digit formula (`(10 − sum mod 11) mod 9 + 1`, restated in R9 as cases); exception list of 23 numbers; existence of an undocumented DGII mobile web service (`WSMovilDGII`), not used (R9, R11, R89). |
| `stdnum/do/cedula.py`                                            | `c9aaebeae8ed1ed0145281539e94563592a5d851def28a1c0714bb9e27041d06` | Cédula = 11 digits, Luhn check, a long exception list (R10, R11).                                                                                                                                                                                 |
| `stdnum/luhn.py`                                                 | `c3af5fde8a5c3e28c849f2165dadec9d1b16ff83e9f46dba12be1dad37652213` | Luhn: from the right, every second digit doubled, digit sum, total mod 10 = 0 (restated left-to-right for 11 digits in R10).                                                                                                                      |
| `stdnum/do/__init__.py`                                          | `dfdc568001e8c02b5fe52e7f75377915d9cbde0b8cf128b9d91d9677d882489c` | `vat` of the Dominican Republic is the RNC module (R13).                                                                                                                                                                                          |
| `addons/base_vat/models/res_partner.py`                          | `1ad58382e64e4c511e81bae082a4a6f29317de243523cf9c6df3d90f1fc3a5bc` | `check_vat_do` accepts stdnum's RNC or cédula; `_run_vat_checks` raises `ValidationError` on save for an invalid number when the partner has a country; no check without a country (R13, R57, test 2).                                            |
| `odoo/addons/base/models/ir_cron.py`                             | `ee4b0a79704e1dc9ff914ff44347ff62f8de99555434398725e24c494fea783c` | `_commit_progress(processed, remaining=…)` commits a batch and returns the remaining time; a "partially done" job is rescheduled at once (R35, R50).                                                                                              |
| `addons/l10n_pl_edi_batch/tests/test_l10n_pl_edi_batch.py`       | `332e089a943ccd16b305cf5470955ef6932c8dc2bd54ef31d36fc975a88e619c` | Community tests patch `_commit_progress` because the test cursor forbids commits (R86).                                                                                                                                                           |
| `odoo/tests/common.py` (line 1071)                               | —                                                                  | The test cursor raises on commit or rollback (R86).                                                                                                                                                                                               |
| `addons/partner_autocomplete` (manifest)                         | —                                                                  | Community's partner autocomplete depends on IAP (a remote service); not used, the registry is local (R52).                                                                                                                                        |
| `specs/l10n_do_dgii_formats.md` @ `ec9832d`                      | —                                                                  | R4, R11, R12 (own-number rows 13/17, type 11), R46, R47, R55, R58, R60, R65, Q8 (registry out of scope), which section J builds on.                                                                                                               |
| `l10n_do_dgii_formats/models/l10n_do_dgii_report.py` @ `ec9832d` | `2bafb829c05c91bff7b03b1f10bcbbd19bbbf32571630cec90d2f5d7aa1cf56f` | Findings are created inside `_generate`, with severity, field name, message, line; the severity counts are computed from findings, so warnings added afterwards are counted (implementation note in Data).                                        |
| `l10n_do_dgii_formats/models/report_builder.py` @ `ec9832d`      | `1a61b1d06784531765ef8bdf6bd35b19d794506f8ecc806a8f66575e887921a5` | The builder is a plain class without an extension point (same note).                                                                                                                                                                              |

## 4. Odoo public documentation (allowed source §1.1)

| Page                                                                                                          | sha256                                                             | What was taken                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------- |
| <https://www.odoo.com/documentation/master/applications/finance/fiscal_localizations/dominican_republic.html> | `fb1e3534d6cb5754b11f2b0d538bb6f27e8bf9cdc304d3b294ac6900327b8303` | Read for features on RNC validation or a taxpayer list; the part read describes none. Nothing taken. (The 19.0 URL answered 404.) |

## 5. Web searches

Queries (results used only to find the pages above):

- "DGII listado RNC contribuyentes descargar DGII_RNC.zip" (restricted to
  `dgii.gov.do`);
- "dígito verificador RNC DGII algoritmo módulo 11 pesos 7 9 8 6 5 4 3 2": found no DGII
  document with the rule; results pointed to python-stdnum (used from the local copy,
  §3) and to third-party sites, which were not opened;
- "github OCA l10n-dominican-republic l10n_do rnc module": no OCA repository found in
  the results. Results included listings on apps.odoo.com of third-party modules
  (`rnc_validation`, `l10n_do_itbis_return`, …); none was opened (AGENTS.md rule 5).

## 6. Forbidden material

None encountered. No Odoo Enterprise source, instance or third-party proprietary module
was opened.
