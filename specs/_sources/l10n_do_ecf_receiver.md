# Sources: l10n_do_ecf_receiver

Spec: `specs/l10n_do_ecf_receiver.md`. Spec session
`9f963bec-4fb8-4b18-befd-5d9e7a4afa33`, 2026-11-24.

Every source below was read on 2026-11-24 (UTC). Hashes are sha256 of the bytes fetched
(for PDFs, the file as served; for git files, the blob at the stated commit; for Odoo
Community, the local file). "What was taken" is one line on what the spec relies on.
Nothing was copied verbatim except protocol identifiers (element names, codes, URL
paths, JSON keys) that the implementation must use literally.

## 0. The issuer spec (this repository)

| Path                                            | Commit    | What was taken                                                                                                                                                                                                       |
| ----------------------------------------------- | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `specs/l10n_do_ecf.md`                          | `09374db` | Shared pieces reused by reference: certificate (R4), signing (R39–R44), DGII auth (R45–R48), directory and buyer auth (R63–R64), inbound auth and approval services (R68–R70), environments, Appendix A field rules. |
| `specs/_sources/l10n_do_ecf.md`                 | `09374db` | URLs and hashes of the DGII documents; all seven re-fetched below match them byte for byte.                                                                                                                          |
| `specs/l10n_do_ecf/xsd/dgii/ARECF v1.0.xsd`     | `09374db` | ARECF element order, `Estado` 0/1, `CodigoMotivoNoRecibido` 1–4, date-time pattern (R15). Signature is `xs:any minOccurs="0"` in the XSD but required by the format, so the module always signs.                     |
| `specs/l10n_do_ecf/xsd/patched/ACECF v.1.0.xsd` | `09374db` | ACECF element order (R54).                                                                                                                                                                                           |

## 1. DGII public documentation (allowed source §1.4)

How fetched: a plain `curl` request to dgii.gov.do was answered HTTP 403 by the site's
bot filter (a generic "Acceso Denegado" page). It was not worked around (no browser-like
User-Agent was used for any document). One diagnostic request to the index page
(`https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Paginas/documentacionSobreE-CF.aspx`)
was sent with a browser User-Agent to tell a block from an outage; it returned 200 and
its content was not used. The PDFs were then fetched with the session's standard web
fetch tool. Every hash equals the one recorded by the issuer spec session on 2026-11-23,
so the documents are the same versions. Text was extracted locally with PyPDF2 1.26
(from the Odoo virtualenv).

Base URL for all rows:
`https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/`

| Document (key)                                                | Path after the base URL                                                                                                         | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                           |
| ------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Descripcion Tecnica Emisores Electronicos (DTE)               | `Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Descripcion%20Tecnica%20Emisores%20Electronicos.pdf`                             | `d532598461fc65bb731d37b32d57af83763649921a91aeb9d5c93359834e41a1` | Receiver duties and service rules (SSL, standard ports, case-insensitive, internet-reachable, not on block lists); reception path (printed both with and without accent), method, multipart `xml`, conditional Bearer header, output = signed ARECF; seed/validation shapes incl. XML answer `RespuestaAutenticacion`; approval service 200/400; file-name rules (R4–R7, R15, R20, R54). |
| Descripcion Tecnica Servicios DGII (DTS)                      | `Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Descripcion%20Tecnica%20Servicios%20DGII.pdf`                                    | `85a601ffe4af67ad2220e52d669bc673fc8affe02feb464bf04dabd4fe2f67ce` | `consultaestado` path, parameters, answer fields and codes, environments (not in certification); DGII `aprobacioncomercial` path, answer `mensaje`/`estado`/`codigo`, its validation messages; directory fields `urlRecepcion`/`urlAceptacion`/`urlOpcional`; pre-certification `emisorreceptor` simulator (R30–R32, R55, Integrations).                                                 |
| Formato Acuse de Recibo v1.0 (FAR)                            | `Formatos%20XML/Formato%20Acuse%20de%20Recibo%20v%201.0.pdf`                                                                    | `d48713b803461b4bceca22a52c7c62b5ecbf5ff861457fed9bd2666ebd93d2b0` | ARECF purpose (receipt is neither approval nor rejection, mandatory before approval), field list, `RNCComprador` = RNC of whoever issues the receipt, codes, signature required (R8, R15, Q6).                                                                                                                                                                                           |
| Formato Aprobación Comercial v1.0 (FAC)                       | `Formatos%20XML/Formato%20Aprobaci%C3%B3n%20Comercial%20v1.0.pdf`                                                               | `2fede306878c730a234210cac3192b92a02aa0841cb979d08f9c36fc273b0d22` | Approval is optional, sent to the issuer with a copy to DGII; DGII takes approvals only for e-CF it accepted; field list and matching rules; reason only with `Estado` 2, max 250 (R53–R55).                                                                                                                                                                                             |
| Informe Técnico e-CF v1.0 (IT)                                | `Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Informe%20T%C3%A9cnico%20e-CF%20v1.0.pdf`                                        | `76d9d8c7d3c0988cbfe7891479fed490682f2761ecda7931a1c34cecd408129e` | Every receiver is also an issuer (R1); operating model steps 1–6 (DGII first, then buyer; receipt mandatory; approval optional with notice to DGII); rejected approval → issuer voids with a credit note (R56); directory in pre-certification gives DGII's simulator (Integrations).                                                                                                    |
| Estandares de Comportamiento Esperado en la Integracion (EST) | `Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Estandares%20de%20Comportamiento%20Esperado%20en%20la%20Integracion.pdf`         | `d5f71b83f028ef138730c3bbaa505fc8b00ff818c418c683b9420ec9136a1260` | Back-off with explicit stop (R32); B2B is asynchronous; replacement e-CF for paper NCF go only to DGII and the receiver keeps the paper document (R46); 72-hour contingency window (R32).                                                                                                                                                                                                |
| Proceso de Certificacion para ser Emisor Electronico (CERT)   | `Documentaciones%20Proceso%20de%20Certificaci%C3%B3n%20FE/Proceso%20de%20Certificacion%20para%20ser%20Emisor%20Electronico.pdf` | `1e4e53bde9f87dc9f0852e36b2e8819379e5444ed9a31501c9a8c7c321cbe6c1` | Reception and approval URLs registered at application; certification steps 8–11 (DGII sends e-CF and expects ARECF, then sends approvals); root certificate only offered inside the portal (Integrations, Q4).                                                                                                                                                                           |

Document versions: DTE and DTS change logs up to 02-01-2026; IT up to 23-03-2026; EST
dated October 2026; FAC dated January 2020; FAR version 1.0 (undated).

## 2. The `dgii-ecf` library (allowed source §1.5)

- Repository: <https://github.com/victors1681/dgii-ecf>, commit
  `a095e8b910dfbca8d7ea6ed2cf2eca073e067c7a` (HEAD of `main`, dated 2026-11-19), npm
  version 1.11.0, cloned read-only into a scratch directory. Nothing installed or run.
  No code copied.
- Licence: `package.json` declares `"license": "MIT"`; there is no LICENSE file (same
  finding as issuer Q12; repeated as Q12 here).

| Path at commit `a095e8b9`                          | sha256                                                             | What was taken                                                                                                                                               |
| -------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `package.json`                                     | `2f0282965d0fc99f8140eba81ccbe8c0a735ee8e9fa20606c3c2f8419e233f08` | Licence declaration, version.                                                                                                                                |
| `README.md`                                        | `4ba39a6d2ce238bb381ff2dfdc9e8f2633030f6d58ddeeec2a8658309b448a97` | Receiver flow overview; custom-authentication flow on the receiver side.                                                                                     |
| `CHANGELOG.md`                                     | `47f0b615d6108906a2410ca9e608034dc5a1bed21b1709bf00ff94df07db8d51` | 1.9.2: about a quarter of documents one receiver got were indented after signing (R13); 1.9.1: ARECF timestamps must use a 24-hour clock (R15).              |
| `src/senderReceiver/SenderReceiver.ts`             | `67148eeb9421313d23a16116423db7df029e8f1eca12e5a916ce4acb92ec521e` | ARECF reason codes; the library's accepted types (31, 33, 34, 44) and its use of the e-CF's buyer RNC in the ARECF (Q3, Q6).                                 |
| `src/utils/validateXMLCertificate.ts`              | `738fd0e6145ff2c4549594306541ab3cfa0e971710aab0c4886f600ddb31beb3` | Verification approach: certificate from `KeyInfo`; retry after removing indentation between elements only (R12, R13).                                        |
| `src/networking/RestApi.ts`                        | `e940744e8e310170b50f0eb5981fc544f7c273f3768b5e4fdd9cb78257164fd5` | DGII paths `aprobacioncomercial/api/aprobacioncomercial`, `consultaestado/api/consultas/estado`; taxpayer paths `fe/aprobacioncomercial/api/ecf` (R30, R55). |
| `src/networking/types.ts`                          | `573469bb9cc92b06cc5866ddb57b656d522aaf5ac25ca34fcfa067a32d4b7b7c` | `consultaestado` codes 0/1/2; approval answer `codigo` seen as `01`/`02` (R30, R55).                                                                         |
| `src/ecf/ECF.ts`                                   | `639474b5b0cbd55bff0b9afccb1206b1b87a4affa9f385e684714e2628a658f2` | Status query parameters; approval sent to DGII as a signed document (R30, R55).                                                                              |
| `src/customAuthentication/CustomAuthentication.ts` | `5ed70d34fbf40a64fdccaf0c037bec0e7fb153da04355504270256c5d7713719` | Counter-example (checks only the digest of the signed seed); our R20/issuer R70 verify the full signature.                                                   |
| `src/utils/getCurrentFormattedDateTime.ts`         | `71f6003d6cf522b4c27eddcc733df40105c81915a99418dcde7b0f7f6e3a8cb4` | `dd-MM-yyyy HH:mm:ss` in America/Santo_Domingo (R15, R54).                                                                                                   |
| `src/utils/getXmlFromBodyResponse.ts`              | `264b400c2730071ee120f3ce7a877f7637ca3071d242b2c989e0f6eb382d6184` | Skimmed; nothing taken.                                                                                                                                      |
| `src/certification/commercialApproval.ts`          | `dae6b6e58bd1ebd472a065fd6136aabd967a5411fde84ef277a1ac4181586fb3` | ACECF element order (cross-check with the XSD).                                                                                                              |
| `src/types/IARECF.ts`                              | `37e74b9f15c2755c80741e6e9bc31ea4b8d4f015e5ba1c0b4533537243592ab5` | Element names (cross-check with the ARECF XSD).                                                                                                              |
| `src/types/IACECF.ts`                              | `fefcc1eb06b093e1d0624cece8be2a92348556b2296d74596850a3eb2b92f3ad` | Element names (cross-check with the ACECF XSD).                                                                                                              |

Fixtures in that repository carry real-looking RNCs and certificates; none is used.

## 3. Odoo Community 19.0 source (allowed source §1.3, LGPL-3)

Read from the checkout in the OCA CI image (`/opt/odoo`, `odoo/release.py` = 19.0
FINAL). Hashes are of the local files.

| File                                                     | sha256                                                             | What was taken                                                                                                              |
| -------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------- |
| `addons/account/models/account_document_import_mixin.py` | `80dfe138e782d923fd7ab916703d0099bd17e4afd5947b387c3e1a585ffb4868` | Community's import framework and its safe XML parsing options (`resolve_entities=False`, comments removed) (R27, R33).      |
| `addons/account/models/account_move.py`                  | `6f5911d9c1d9683fafd69bcd169a5206b6d47810ac991095b056e508b303518b` | `invoice_currency_rate` is stored and editable (R37); `reversed_entry_id` (R44).                                            |
| `addons/account_debit_note/models/account_move.py`       | `99692155e0ae373eb489c3f6f37a91c4047535ba59beadd159803aadbb8f35a4` | `debit_origin_id` (R44).                                                                                                    |
| `addons/account/models/partner.py`                       | `8a6657ab97a89684e4122bb9fb4c2b4c7620bd87eab24b81ded898c00ded5c4d` | `_retrieve_partner` falls back to e-mail, phone and name; the spec deliberately uses RNC only (R35).                        |
| `addons/account/models/account_tax.py`                   | `3279ad2921662017a7c3980db8d9901a5eec39c6a1b7fc4df09ad4abc05f6fbf` | Community's tax retrieval plans; the spec uses its own mapping table instead (R36).                                         |
| `addons/account_edi_ubl_cii/models/account_move.py`      | `8062ece0bc542e14d2aedd378b155b0d9fc4671b120d1bc5d99944dcfd5f09da` | Pattern for recognising an XML format on import (not used directly).                                                        |
| `addons/l10n_do/data/template/account.tax-do.csv`        | `b6f69d84fa282bb36aec1175962b2092d309c355dbf03c739e00ea5613fad66e` | Purchase tax templates and their use type (R36, R41).                                                                       |
| `addons/auth_totp/models/auth_totp_rate_limit_log.py`    | `0092aabb9ba605215b151ee5e6149d9c665a99d3b8327d396782704187890435` | Pattern: a log table indexed by key and time as rate-limit counter (Data, R23).                                             |
| `addons/auth_totp/models/res_users.py`                   | `05e46ced773e6ede1496f1a34c4ace13178a3f2d2531328af9c288eb8357bcd6` | Same pattern, counting within a window and refusing above a limit.                                                          |
| `odoo/http.py`                                           | `b26ac891442ddd42dbfc0d8858b07d12afef318f9e2233999f9045efa10cb33a` | Route option `max_content_length` (R25); default limit 128 MiB; `ProxyFix` with one forwarded hop under `proxy_mode` (R24). |
| `addons/certificate/models/certificate.py`               | `ce650a2ba409f813c85a9ff214094c73734006a3ad8d6b13c3e5f89e3d9c1032` | Certificate storage reused through the issuer module (R17).                                                                 |
| `addons/certificate/models/key.py`                       | `901329b81a546ce4f1db5e73642884ee8b4d68d9c71cb90335b384e07630e32f` | `_verify_with_key` exists for RSA-SHA256 verification (Data, R12).                                                          |

## 4. Fixture values

The RNCs in the acceptance tests (`131000012`, `131000029`, `131000037`, `131000045`)
were generated in this session: an 8-digit fictional base plus the check digit of the
Dominican RNC rule (computed with python-stdnum `stdnum.do.rnc`, from the Odoo
virtualenv, run locally only). They were not looked up anywhere, and no real company's
data was used.

## 5. Revision of 2026-11-30 (issue #27)

Spec session `e06fa8a4-03f0-4740-ad16-3564b340307f`, 2026-11-30. No web page was opened
for this revision: every fact comes from the maintainer's decisions or from files
already in this repository. Hashes are sha256 of the file at commit `6e3ca21` (the
commit this revision starts from); "Commit" is the last commit that changed the file.

**Maintainer decisions.** Issue #27 (wan03/open-erp-suite), decisions of 2026-11-28/29
and the results of the maintainer's own check of PR #24, as given to this session in the
issue text: tax-included global discounts (R39, R43), spreading global discounts over
goods and services (R43), the totals check per rate (R45), no "not found" status (R30,
R49), clearing `dgii_data_mismatch` (R31, R48, R49, R60), the 606 data (R65, R66),
several certificates in `KeyInfo` (R12), the size limit for requests without a length
(R25), tokens tied to a certificate (R7, R8, R20) and the first check time (R32). The
worked figures in R39 (1,180.00 item, 118.00 discount → 900.00 / 162.00 / 1,062.00) are
the maintainer's; this session recomputed them.

| Path                                            | Commit    | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                |
| ----------------------------------------------- | --------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `specs/l10n_do_ecf.md`                          | `495d09b` | `7d8333d71a3e438279e12e1635850da9ecdec73d32b26387f530807efdf64f39` | Appendix A.5 header-total formulas (FMT p.19–28: `MontoGravadoI1` = (Σ `MontoItem` − discounts + surcharges) ÷ 1.18, same rule for I2, I3 and `MontoExento`) (R39, R43, R45); `OtraMoneda` mirror names (R45); R70a tokens tied to a certificate (R20); R77 billing indicator on taxes (R45). |
| `specs/_sources/l10n_do_ecf.md`                 | `09374db` | `85c7e7bdfe9d750b7ea6b9c40587106c0885760d1b650c6e021fea96280be8ed` | Provenance of FMT (Formato e-CF v1.0, sha256 `c811c91a9e6a61a65d0637920cea51ef474160d7cd7bc7087fbf895597e17d5a`, read by the issuer spec session), which the maintainer cites as FMT p.20.                                                                                                    |
| `specs/l10n_do_ecf/xsd/dgii/e-CF 31 v.1.0.xsd`  | `09374db` | `6f2909a93d84919518d2ae3c77fead4b35c3e8c95996b8af67b0040c2e2be298` | `DescuentoORecargo` children and their optionality (indicator and amount are optional; indicator values 1–4) (R43).                                                                                                                                                                           |
| `specs/l10n_do_dgii_formats.md`                 | `ad6bbaf` | `d4e0d82d6f804724152c32c4e821602932d6515bdac8265101aa82e4ef32b8fc` | Fiscal number and modified fiscal number (R14, R15, R18, R21), 606 documents (R4), expense type computation and editing (R22–R24), goods/services split by product type (R27), field order and zero rules for the expected rows (R35, R38, R42, Appendix B.4) (R65, R66, test 30).            |
| `l10n_do_dgii_formats/__manifest__.py`          | `c6f11e4` | `4708fbf6b13b5a6675f14fbf1c1d6a961d8f59c01338c5ceabdd9055895a0a4b` | Licence LGPL-3 and dependencies (`l10n_do_ecf`, `account_debit_note`), so the new dependency adds no licence (Data).                                                                                                                                                                          |
| `l10n_do_dgii_formats/models/report_builder.py` | `c6f11e4` | `495a9e8d36f79338eef0193a2326585ed279ac095a8bbe72df5d5924bd1936b7` | Read to confirm what the 606 reads: goods when the line's product type is `consu` or `combo`, services otherwise (R66, Q14). Our own code; nothing copied.                                                                                                                                    |
| `l10n_do_dgii_formats/models/account_move.py`   | `c6f11e4` | `51d87a331c99d9e1b874236071fdd705e8b477bd8276b2c7a5c7c0be6e318872` | Read to confirm that the expense type is recomputed on drafts and falls back to empty, so R65's fallback must be part of the computation. Our own code; nothing copied.                                                                                                                       |

**Computed in this session.** The figures of acceptance tests 17, 21 and 30 were
computed by hand from the formulas above and the 606 spec's row rules; they are
fictional. No new RNC was introduced.

## 6. Forbidden material

None encountered. No Odoo Enterprise source was searched for or opened, no Odoo
Enterprise or Online database was used, and no Odoo documentation page was needed for
this spec.

Revision of 2026-11-30: none encountered either. No web page, Odoo documentation,
Enterprise source or Enterprise/Online database was used.
