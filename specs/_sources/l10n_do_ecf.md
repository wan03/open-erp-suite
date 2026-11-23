# Sources: l10n_do_ecf

Spec: `specs/l10n_do_ecf.md`. Spec session `88ed2b2c-cb9d-4748-947c-51374164f92b`, 2026-11-23.

Every source below was read on 2026-11-23 (UTC). Hashes are sha256 of the bytes fetched (for PDFs and XSDs, the file as served; for git files, the blob at the stated commit). "What was taken" is one line on what the spec relies on. Nothing was copied verbatim except protocol identifiers (element names, codes, URL paths) and the legends that DGII prescribes for printed documents.

## 1. DGII public documentation (allowed source §1.4)

Index page: <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Paginas/documentacionSobreE-CF.aspx> — sha256 of the HTML as fetched `02c837f9803d13c22b7706e857f6986daf296d3575992cecb4185f4e9a3901b8` (the page embeds dynamic content, so the hash will not reproduce; it is recorded for completeness). All 33 documents linked under "Documentación sobre e-CF" were downloaded:

| Document | URL | Read | sha256 | What was taken |
|---|---|---|---|---|
| Proceso de Certificacion para ser Emisor Electronico.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaciones%20Proceso%20de%20Certificaci%C3%B3n%20FE/Proceso%20de%20Certificacion%20para%20ser%20Emisor%20Electronico.pdf> | 2026-11-23 | `1e4e53bde9f87dc9f0852e36b2e8819379e5444ed9a31501c9a8c7c321cbe6c1` | Certification steps (application, data tests, simulation, printed-representation review, communication tests, production URLs, sworn statement); the three URLs an issuer registers (R63, R88); out-of-scope note on test sets (Q2). |
| Proceso-Certificacion-EmisorElectronico-Proveedor-Servicios-FECertificado.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaciones%20Proceso%20de%20Certificaci%C3%B3n%20FE/Proceso-Certificacion-EmisorElectronico-Proveedor-Servicios-FECertificado.pdf> | 2026-11-23 | `74f2a6542d6a1ec9183d67dba9765d8d6d688206d64f3b0ad9192ef6982a7c3c` | Skimmed: shorter certification path when using a certified provider; nothing specific taken. |
| ACECF v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/ACECF%20v.1.0.xsd> | 2026-11-23 | `072f65de202df8ec136a8d4493e0592172690a4e181047245401cc2e7b23c095` | Structure of the commercial approval the module receives and validates (R64). |
| ANECF v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/ANECF%20v.1.0.xsd> | 2026-11-23 | `af2e6a16c2900dfa55264d6ebec58ccbbbb25c1eb9821ee18ccc44fc142d0e78` | Structure of the number-voiding request (R67, Appendix A.7). |
| ARECF v1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/ARECF%20v1.0.xsd> | 2026-11-23 | `c6d186167159110959eb3f54706ecc7462ad9128fc2c3e03440c8352b1c66f10` | Structure of the receipt returned by electronic buyers (R60). |
| RFCE 32 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/RFCE%2032%20v.1.0.xsd> | 2026-11-23 | `6aad535875661b05eef072963295202fc94b3b320b257791feb8d3c39a5f8ee6` | Element list and order of the consumer summary, incl. CodigoSeguridadeCF (R54, Appendix A.6). |
| Semilla v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/Semilla%20v.1.0.xsd> | 2026-11-23 | `bebef2033c930a30c8cef45b513db00403423125a7f3f48e100a73e3e355f67e` | Shape of the authentication seed (R40). |
| e-CF 31 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2031%20v.1.0.xsd> | 2026-11-23 | `6f2909a93d84919518d2ae3c77fead4b35c3e8c95996b8af67b0040c2e2be298` | Schema used as oracle for type 31; element order, patterns, FechaHoraFirma (R21, Appendix A). |
| e-CF 32 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2032%20v.1.0.xsd> | 2026-11-23 | `151676df03c61335b4ac1eca97f99395488d57ea92793b49353602871e651f3c` | Schema/oracle for type 32 (R21, Appendix A). |
| e-CF 33 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2033%20v.1.0.xsd> | 2026-11-23 | `087cd71beba11c19cf548e22b96363cb4aa210dc6f5c3c8a62122a42c88d2866` | Schema/oracle for type 33 (R21, Appendix A). |
| e-CF 34 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2034%20v.1.0.xsd> | 2026-11-23 | `6c62ebabdea9a6f6d62ae85d9e1c2eb788f44f3f0b61945fe116700c4eaac2da` | Schema/oracle for type 34 (R21, Appendix A). |
| e-CF 41 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2041%20v.1.0.xsd> | 2026-11-23 | `eae1993c637375bc1cbe80932411d87f5680cd54e77e4d1b2752d72a6c8b2ab3` | Schema/oracle for type 41 (R21, Appendix A). |
| e-CF 43 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2043%20v.1.0.xsd> | 2026-11-23 | `776f030980c2c50cf0221e9263c55f367c8631727adff00ab45e2c7c1abafc52` | Schema/oracle for type 43 (R21, Appendix A). |
| e-CF 44 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2044%20v.1.0.xsd> | 2026-11-23 | `19834f37a9f0e2db40f00c80d07c2bf92f9019f23474480f32cef1ba06af4e67` | Schema/oracle for type 44 (R21, Appendix A). |
| e-CF 45 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2045%20v.1.0.xsd> | 2026-11-23 | `030492cc8ef7d1a09a89b16b241f8e5c4920dfd09c0b629b1db8e68406ecd6ca` | Schema/oracle for type 45 (R21, Appendix A). |
| e-CF 46 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2046%20v.1.0.xsd> | 2026-11-23 | `e7f8613ade25c7efb88e84d34d7c0ad330d1b22238ad9ef90c80aed01911d67b` | Schema/oracle for type 46 (R21, Appendix A). |
| e-CF 47 v.1.0.xsd | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Documentaci%C3%B3n%20T%C3%A9cnica%20%28XSD%29/e-CF%2047%20v.1.0.xsd> | 2026-11-23 | `14daf18f52f63dd80e439a18fb60a102d74e71243ee90ee253367f61ce8e1994` | Schema/oracle for type 47 (R21, Appendix A). |
| Formato Acuse de Recibo v 1.0.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Formatos%20XML/Formato%20Acuse%20de%20Recibo%20v%201.0.pdf> | 2026-11-23 | `d48713b803461b4bceca22a52c7c62b5ecbf5ff861457fed9bd2666ebd93d2b0` | ARECF fields, Estado 0/1 and not-received reason codes 1–4 (R60). |
| Formato Anulación de e-NCF v1.0.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Formatos%20XML/Formato%20Anulaci%C3%B3n%20de%20e-NCF%20v1.0.pdf> | 2026-11-23 | `a4f58709c05c3d149d45f7ef90e8a4e646af10a048ac590bc20038182547567f` | ANECF fields, limits (10 lines, 10,000 ranges), when voiding is allowed vs. credit note (R67–R69). |
| Formato Aprobación Comercial v1.0.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Formatos%20XML/Formato%20Aprobaci%C3%B3n%20Comercial%20v1.0.pdf> | 2026-11-23 | `2fede306878c730a234210cac3192b92a02aa0841cb979d08f9c36fc273b0d22` | ACECF fields, Estado 1/2, rejection reason, date formats; validations to apply on receipt (R64). |
| Formato Comprobante Fiscal Electrónico (e-CF) V1.0.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Formatos%20XML/Formato%20Comprobante%20Fiscal%20Electr%C3%B3nico%20%28e-CF%29%20V1.0.pdf> | 2026-11-23 | `c811c91a9e6a61a65d0637920cea51ef474160d7cd7bc7087fbf895597e17d5a` | Field-by-field format and obligation codes per type, code tables (Appendix A; R21–R33). |
| Formato Resumen Factura Consumo Electrónica v1.0.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Formatos%20XML/Formato%20Resumen%20Factura%20Consumo%20Electr%C3%B3nica%20v1.0.pdf> | 2026-11-23 | `24f650b527a37fb6a8deb2d985c14dade1db6be62113fa47d2bd0c066565e0e8` | RFCE content and its link to the full type-32 e-CF (R53–R54, Appendix A.6). |
| Descripcion Tecnica Emisores Electronicos.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Descripcion%20Tecnica%20Emisores%20Electronicos.pdf> | 2026-11-23 | `d532598461fc65bb731d37b32d57af83763649921a91aeb9d5c93359834e41a1` | File-name rule, escaped characters, QR reserved characters, no empty tags, signing rules (SHA-256, SN = RNC/cédula, no whitespace preservation, no change after signing), services an issuer must expose (R20, R22, R23, R35, R63, R80). |
| Descripcion Tecnica Servicios DGII.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Descripcion%20Tecnica%20Servicios%20DGII.pdf> | 2026-11-23 | `85a601ffe4af67ad2220e52d669bc673fc8affe02feb464bf04dabd4fe2f67ce` | Environments and their paths, pre-certification ranges/expiry, every DGII endpoint, request/response shapes, status codes, secuenciaUtilizada, token lifetime, QR URL parameters and QR version 8 (R40–R62, R67, R80, R85, R89, Integrations). |
| Estandares de Comportamiento Esperado en la Integracion.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Estandares%20de%20Comportamiento%20Esperado%20en%20la%20Integracion.pdf> | 2026-11-23 | `d5f71b83f028ef138730c3bbaa505fc8b00ff818c418c683b9420ec9136a1260` | Required/forbidden integration behaviour: token reuse, back-off and stop conditions, no blind re-send, directory cache, environment separation, keep-alive/timeouts, recovery after outages (R41, R42, R47, R48, R58, R86, R91, R98). |
| Informe Técnico e-CF v1.0.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Informe%20T%C3%A9cnico%20e-CF%20v1.0.pdf> | 2026-11-23 | `76d9d8c7d3c0988cbfe7891479fed490682f2761ecda7931a1c34cecd408129e` | Type list and purposes, e-NCF structure and expiry rule, operating model (DGII first, then buyer), RFCE model, corrections only by notes, tolerance and rounding rules, other-tax examples, printed-representation content and layout, QR, contingency per Decreto 587-24 (R7–R11, R15–R16, R24, R28–R29, R53, R58, R76–R83, R91–R95). |
| Representación Impresa (Modelos ilustrativos).pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Informe%20y%20Descripci%C3%B3n%20T%C3%A9cnica/Representaci%C3%B3n%20Impresa%20%28Modelos%20ilustrativos%29.pdf> | 2026-11-23 | `3f8da8532607d691c1930ccbac097a2ab92743788bd8543ab9d712606748ccb1` | Viewed the illustrative layouts (embedded images): position of header blocks, QR, security code, signature date, contingency and deferred-sending legends (R76–R81). No layout copied. |
| Firmado de e-CF.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Instructivos%20sobre%20Facturaci%C3%B3n%20Electr%C3%B3nica/Firmado%20de%20e-CF.pdf> | 2026-11-23 | `bb32bb04c170ac3e954166414dae583b28c4e3314578acdd532d15119d04b98e` | Signature structure and algorithms (C14N 1.0, RSA-SHA256, SHA-256 digest, enveloped transform, Reference URI="", X509Certificate in KeyInfo, Signature appended to root) (R34–R39). Sample code not used. |
| Instructivo App Firma Digital.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Instructivos%20sobre%20Facturaci%C3%B3n%20Electr%C3%B3nica/Instructivo%20App%20Firma%20Digital.pdf> | 2026-11-23 | `9ad6e0162b230cad718d94a256b44d497d0a70d865cc818add84fc62374e5d18` | Downloaded, not used. |
| Instructivo Delegaciones de Roles de Facturación Electrónica.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Instructivos%20sobre%20Facturaci%C3%B3n%20Electr%C3%B3nica/Instructivo%20Delegaciones%20de%20Roles%20de%20Facturaci%C3%B3n%20Electr%C3%B3nica.pdf> | 2026-11-23 | `bd730c9678bcacdfc66f46a21d7b62570f3a1d7d9c68f6e79ba5a210af11d029` | Downloaded, not used beyond the fact that a certificate holder must be delegated for the RNC (R4). |
| Instructivo de Contingencia de FE.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Instructivos%20sobre%20Facturaci%C3%B3n%20Electr%C3%B3nica/Instructivo%20de%20Contingencia%20de%20FE.pdf> | 2026-11-23 | `f8cc0113c710245560b17c757d07dd2031086e82bc6ff127425599e8ac9ccd98` | Contingency kinds, 72-hour and 15-day limits, legend text, declaration in Oficina Virtual (R91–R95). |
| Instructivo-Facturador-Gratuito-de-FE.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Instructivos%20sobre%20Facturaci%C3%B3n%20Electr%C3%B3nica/Instructivo-Facturador-Gratuito-de-FE.pdf> | 2026-11-23 | `692520bf207eb7869e958d75bc70bb8d7de858fc65fdb3723f8a8e9be02cf28a` | Downloaded, not used (DGII's own free invoicing tool). |
| Solicitud Usuario Administrador de e-CF.pdf | <https://dgii.gov.do/cicloContribuyente/facturacion/comprobantesFiscalesElectronicosE-CF/Documentacin%20sobre%20eCF/Instructivos%20sobre%20Facturaci%C3%B3n%20Electr%C3%B3nica/Solicitud%20Usuario%20Administrador%20de%20e-CF.pdf> | 2026-11-23 | `9e0c746772507f4ee9d921fe54b37c9183dfab4fed16ff366f9c3ae41b180aa4` | Downloaded, not used. |

Laws, downloaded from DGII's legislation pages; both PDFs are scanned images without a text layer, so they were **not read directly**. Their content enters the spec only through the DGII documents above that cite them (Informe Técnico §19 and the contingency instructions cite Decreto 587-24 Arts. 40–43; the integration-standards guide cites Ley 32-23, Decreto 587-24 and Norma General 01-2020).

| Document | URL | Read | sha256 | What was taken |
|---|---|---|---|---|
| Ley 32-23 de Facturación Electrónica | <https://dgii.gov.do/legislacion/leyesTributarias/Documents/Otras%20Leyes%20de%20Inter%C3%A9s/32-23.pdf> | 2026-11-23 | `05b0772fc6f5bb83d594a02361d7dc34950af4d0c76354527c3d2ba0b1448729` | Nothing directly (no text layer). |
| Decreto 587-24 (Reglamento de la Ley 32-23) | <https://dgii.gov.do/legislacion/decretos/Documents/2024/Decreto587-24.pdf> | 2026-11-23 | `7ba06d99b8161df768ac437bfdb211d6070d0ac4806b78ce5be1953b8eae23fc` | Nothing directly (no text layer); see Q11. |

### Document versions relied on

- *Descripción Técnica Servicios DGII*: change log up to 02-01-2026.
- *Descripción Técnica Emisores Electrónicos*: change log up to 02-01-2026.
- *Informe Técnico e-CF v1.0*: change log up to 23-03-2026 (contingency per Decreto 587-24).
- *Estándares de Comportamiento Esperado en la Integración*: dated October 2026.
- *Proceso de Certificación para ser Emisor Electrónico*: dated July 2025.
- XSDs: all version 1.0, as served on 2026-11-23.

### XSDs as test oracles

`standards/testing.md` §3 makes DGII's XSDs the oracle for generated XML. The implementation session has no web access, so the XSDs listed above must be added to the module (suggested path `l10n_do_ecf/data/xsd/`) by someone with web access, byte-identical to the hashes above (see spec Q3). No DGII certification test set is public (it is downloaded from DGII's certification portal after login), so no DGII fixture is used; tests use fictional data generated by a script.

## 2. The `dgii-ecf` library (allowed source §1.5)

- Repository: <https://github.com/victors1681/dgii-ecf>, commit `a095e8b910dfbca8d7ea6ed2cf2eca073e067c7a` (HEAD of `main`, 2026-11-19), npm version 1.11.0. Read only; nothing installed or run. No code copied.
- **Licence:** `package.json` line 11 says `"license": "MIT"` (file sha256 `2f0282965d0fc99f8140eba81ccbe8c0a735ee8e9fa20606c3c2f8419e233f08`); the npm registry record says MIT (`https://registry.npmjs.org/dgii-ecf/latest`, sha256 `baf49d9f8375cc6ee88057c6d796d5aae9f05d1228284a586eaedb066970a274`). There is **no LICENSE file** in the repository or in the npm tarball (`dgii-ecf-1.11.0.tgz`, sha256 `c809adecdc4e0a1637992341c1090459d20f1af452d2aa8a9c0e2be55458e037`), and GitHub detects no licence. Raised as spec Q12.

| Path at commit `a095e8b9` | sha256 | What was taken |
|---|---|---|
| `README.md` | `4ba39a6d2ce238bb381ff2dfdc9e8f2633030f6d58ddeeec2a8658309b448a97` | Overall flow; file-name rule; type-32 routing at 250,000 |
| `CHANGELOG.md` | `47f0b615d6108906a2410ca9e608034dc5a1bed21b1709bf00ff94df07db8d51` | DGII quirks: over-length fields burn the e-NCF; bulk directory query retired (2026); 24-hour clock in timestamps; plain-text 400 on non-delegated certificate (R23, R40, R58) |
| `src/networking/RestApi.ts` | `e940744e8e310170b50f0eb5981fc544f7c273f3768b5e4fdd9cb78257164fd5` | Endpoint paths, multipart field `xml`, explicit Content-Length (R44) |
| `src/networking/restClient.ts` | `ae756d8fc1dba01a093d9922794cf11b446239753e8b588f226dc96193bb481a` | Environment segments and hosts; Bearer header |
| `src/networking/types.ts` | `573469bb9cc92b06cc5866ddb57b656d522aaf5ac25ca34fcfa067a32d4b7b7c` | Response fields; status codes 0–4 (R45) |
| `src/networking/DgiiApiError.ts` | `67b9ef380b293be515af05cc73167503fc6062b9913b0455baf6f6e6f7814f31` | Shapes of DGII error bodies (R44) |
| `src/ecf/ECF.ts` | `639474b5b0cbd55bff0b9afccb1206b1b87a4affa9f385e684714e2628a658f2` | "Already received?" check through the TrackId list, preference order of statuses (R48) |
| `src/Signature/Signature.ts` | `ebb40c7bc7e47c867832ff219a2b8bf97ee037b2d63650d9a09e4f642faa7606` | Signature algorithms, whitespace/comment stripping before signing (R34, R35) |
| `src/Signature/custom/Digest.ts` | `2e749866ff07ba664b25b33544815e7d2cc171a4bf31b85c901c8712d26fbecd` | Confirms standard inclusive C14N yields DGII's digest |
| `src/P12Reader.ts` | `4fb1e0cfdb9c9202154d3ff84dc30303e1f8379c45a372596d808e86e123c877` | Pitfall: first certificate in a PKCS#12 may be a CA (R4) |
| `src/utils/generateQRCode.ts` | `dedd3f0fb6ec37fa00f9f640ab8c0308f78991d447ac49b51e6678b9fc961e10` | QR URL parameters, order, per-value encoding, buyer omitted for 43/47 (R80) |
| `src/utils/__tests__/generateQRCode.test.ts` | `d74066f01916fea90ffd2fb557ad9719d2e4db77eed0c86ff79cbff4cba0915b` | Expected URLs per environment |
| `src/utils/getCodeSixDigitfromSignature.ts` | `c804d48529bd4de11638d61a40976661904b429957b55805ad80581b733e57ce` | Security code = first 6 characters of `SignatureValue` (R37) |
| `src/utils/isSummaryInvoice.ts` | `dc9ab441a94508d1060243c73b36876f74bdd6c2d7cffa9d47c7d15d7b880c2b` | 250,000.00 belongs to the full-e-CF side (R53) |
| `src/utils/convertECF32ToRFCE.ts` | `498d098f44384a25519a7ff6cbe2971e7cc6bc1bab2781e942ab687a3e394973` | Which e-CF fields the RFCE copies (R54) |
| `src/utils/limitEcfFieldLengths.ts` | `c91f5545c6b028f2c342be91de8c7fce495a039a67ec223ed08acd5e797c78f1` | Cross-check of free-text maximum lengths (R23) |
| `src/utils/validateXMLCertificate.ts` | `738fd0e6145ff2c4549594306541ab3cfa0e971710aab0c4886f600ddb31beb3` | Inbound signature verification approach (R60, R64) |
| `src/senderReceiver/SenderReceiver.ts` | `67148eeb9421313d23a16116423db7df029e8f1eca12e5a916ce4acb92ec521e` | ARECF content and reason codes (R60); which types that receiver accepts (Q9) |
| `src/customAuthentication/CustomAuthentication.ts` | `5ed70d34fbf40a64fdccaf0c037bec0e7fb153da04355504270256c5d7713719` | Counter-example: checks only the digest of a signed seed; our R65 must verify the signature |
| `src/types/IANECF.ts` | `f741c1ff11b05c8a1e43bccf4a7a20d8fd1bc502ff88596d3624749461324cfb` | Element names (cross-check of the ANECF XSD) |
| `src/types/IACECF.ts` | `fefcc1eb06b093e1d0624cece8be2a92348556b2296d74596850a3eb2b92f3ad` | Element names (cross-check of the ACECF XSD) |
| `src/types/IARECF.ts` | `37e74b9f15c2755c80741e6e9bc31ea4b8d4f015e5ba1c0b4533537243592ab5` | Element names (cross-check of the ARECF XSD) |
| `src/types/IRFCE.ts` | `ecb12430368c445c0cf7f7595f875b990a5754a78f9fb8c6a7d53c1499b56a1f` | Element names (cross-check of the RFCE XSD) |
| `src/ecf/__tests__/ECF.test.ts` | `703d21e4b7fa045d7cfafd668e96c52617ccf784dd8e5016f8257bf655f8c527` | Observed: re-sending an accepted e-NCF yields a new, rejected TrackId; unknown e-NCF → HTTP 400 "not found" (R48) |
| `src/ecf/__tests__/ECF.customerDirectory.test.ts` | `68863332dbf13f8d46d8c75671573278f8e3297af58a36c67dbe8e200d5fa2cc` | Directory entry shape in pre-certification (R58, R62) |
| `src/ecf/__tests__/sample/mockToken.json` | `bebbd38051014f918879490f7d1a8d3aa8c8f108c8646c71129dd5dda447d3de` | Token lifetime 1 h (R41) |

Fixtures in that repository carry real-looking RNCs and certificates; none is used (AGENTS.md rule 24).

## 3. Odoo Community 19.0 source (allowed source §1.3, LGPL-3)

Read from the Community checkout shipped in the OCA CI image (`/opt/odoo`, `odoo/release.py` = 19.0 FINAL; no git metadata). Hashes are of the local files.

| File | sha256 | What was taken |
|---|---|---|
| `addons/l10n_do/__manifest__.py` | `8f6a57150ecfbacaa3739800dfd17d5a51ec4bce8cf505d389e0da95bb7ded97` | Community `l10n_do` is chart + taxes only; no NCF logic |
| `addons/l10n_do/data/template/account.tax-do.csv` | `b6f69d84fa282bb36aec1175962b2092d309c355dbf03c739e00ea5613fad66e` | Tax ids/rates to preset billing indicators (R27, R73, R75) |
| `addons/l10n_latam_invoice_document/models/account_move.py` | `7d3640accda028667c4b46535a97045708bba50f4ca81264b67d9f3b3374f25d` | Document type on moves, naming hooks (R6, R15) |
| `addons/l10n_latam_invoice_document/models/l10n_latam_document_type.py` | `ed1a8d25ddbdd3bd9dbaf41e35615da2d20285372bd54c336817bf7c64d454cc` | Document-type fields `code`, `doc_code_prefix`, `internal_type` (R6) |
| `addons/certificate/models/certificate.py` | `ce650a2ba409f813c85a9ff214094c73734006a3ad8d6b13c3e5f89e3d9c1032` | PKCS#12 storage, validity, `_sign` (R4, R34) |
| `addons/account/models/account_move_send.py` | `722c4d0463f2b2c19003c9397e1fcb6924a8b4d584c8b473febf075a18c6dbbc` | Send-wizard hooks (Data section) |
| `addons/l10n_es_edi_verifactu/__manifest__.py` | `acec8ec585a00102dfb3bda2fe595578887f2cd15db6a9f512e4d3fbe5e35625` | Pattern: certificate + document model + send hook + cron |
| `addons/base_vat/models/res_partner.py` (`check_vat_do`) | not hashed | RNC/cédula validation exists in Community (R9) |
| `addons/l10n_es_edi_facturae/xml_utils.py` | not hashed | Pattern for lxml C14N + certificate signing (Data section) |
| `requirements.txt` | `f788198a2368e4f38e6a2bdaee2f35af096bcc23943b6c753a9f0192a2dda9f8` | lxml, cryptography, qrcode, python-stdnum already required |

## 4. Survey of other open-source Dominican localisations (allowed sources §1.3, §1.5)

Purpose: find parts to depend on instead of rewriting (issue #1). Rule applied: licence and manifest checked before reading any code; repositories without a licence or with a proprietary licence were not read beyond LICENSE, manifest metadata and README.

| Source | Version / commit | Licence | sha256 | Finding |
|---|---|---|---|---|
| OCA: GitHub search of `OCA/l10n-*`; `https://github.com/OCA/l10n-dominican-republic` (404) | 2026-11-23 | — | — | OCA has no Dominican repository; nothing to depend on. |
| <https://github.com/indexa-git/l10n-dominicana> branch 17.0 | `3ff311ae740b8459fa5604de4b42c02b223673bd` | LGPL-3 (LICENSE `da7eabb7bafdf7d3ae5e9f223aa5bdc1eece45ac569dc21b3b037520b4464768`; manifest LGPL-3) | manifest `492bf0b94297fff47482f5f8224a78e37a4dfae3ac60b06eabda684531f70f8e` | One module, `l10n_do_accounting`: NCF/e-NCF document types E31–E47, expiry per type, taxpayer classification, QR link. No XML, signing or DGII client. No 18.0/19.0 branch (migration PR unmerged). Not depended on; used only as a cross-check of the type list. |
| same, branch 16.0 | `1715f57aee64617d5e05cf588890bd9d76891ca7` | LGPL-3 | manifest `e6749292c5c21b9400047d81a29d6ab50029dd34e843661a8556e1a4b67c7d26` | Same content. |
| glecf/ecf-dgii-para-odoo (`l10n_do_ecf_glecf`) | tree `5b208a4e…` | **OPL-1** (proprietary) | LICENSE `41ab0dd4…` | Forbidden; code not opened. |
| ithesk/odoo_dgii_ecf; JoelStalin/odoo-l10n-do-ecf; devartstech/l10n_do_ecf; ssarante/l10n_do-18 | trees `d3f9a1c9…`, `8bca2509…`, `90be76ac…`, `07ac02aa…` | manifest says LGPL-3, **no licence file** | — | Not clearly licensed; not read beyond README/manifest. Several rely on paid intermediaries. |
| CristianBackend/l10n_do_ncf (19.0); ithesk/l10n_do_e_cf_tests; alpsystems/dosa-ecf-connector | trees `6491207c…`, `06e93040…`, `110bd437…` | LGPL-3 | LICENSE `c76178f6…`, `446ceda1…`, `e3a994d8…` | B-series NCF/reports with licence-key phone-home; certification test helper; connector to a commercial service. None fits as dependency. |
| python-stdnum 1.19 / 2.2 (PyPI sdists) | 1.19, 2.2 | LGPL-2.1-or-later | sdist 1.19 `133ec82f56390ea74c190569e98f2fb14b869808b1d54785708f22d0fead8b3f`; 2.2 `e95fcfa858a703d4a40130cb3eaac133c60d8808a7f3c98efeedac968c2479b9` | `stdnum.do.rnc/cedula` validate check digits (used through `base_vat`); `stdnum.do.ncf` validates e-NCF format only. Not imported directly (licence not on our table; Q10). |
| PyPI metadata: `signxml` 5.3.1, `xmlsec` 1.3.18, `xmlsig` 1.0.1, `qrcode` 8.2, `py-dgii-ecf` 0.10.0, `ecf-dgii` 1.1.0 | 2026-11-23 | Apache-2.0; MIT (+native lib); conflicting LGPL/AGPL labels; BSD-3-Clause; MIT; MIT/Apache mismatch | signxml `45e5b318…`, xmlsec `adef364c…`, xmlsig `649a4e65…`, qrcode `87f60f9e…` | None needed: signing is built from lxml + `certificate`; `signxml` needs a newer `cryptography` than Odoo pins. |
| <https://raw.githubusercontent.com/lincolnloop/python-qrcode/main/LICENSE> | main | BSD-3-Clause | `40dfb903c94ee3f789500131311186548ecba5cefd3557623d7700e2522ab994` | qrcode is BSD (already an Odoo requirement). |

## 5. Odoo public documentation (allowed source §1.1, behaviour only)

| Page | sha256 | What was taken |
|---|---|---|
| <https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations.html> | `35d1c9ab68a2a9c4938ba99a56347aa0aa81629208e3e87004435cba362043fe` | 19.0 has no Dominican Republic page. |
| <https://www.odoo.com/documentation/20.0/applications/finance/fiscal_localizations/dominican_republic.html> | `4d996ac0f8f574dfd78024f6b420dacb79fbd489186aa0408bdfbe9469030a66` | Read by the survey helper. It describes an e-CF flow for types 31–34 that delegates signing and submission to a paid provider. **Nothing was taken from it**: every behaviour in the spec comes from DGII's documents. Recorded because it was read. |

## 6. Forbidden material

None encountered. No Odoo Enterprise source was searched for or opened; no Odoo Enterprise or Online database was used. The proprietary module listed in §4 was identified from its licence file only. Two search results that imitated DGII pages (phishing) were not opened.
