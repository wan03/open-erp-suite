# Sources: l10n_do_ecf revocation checks

Spec: `specs/l10n_do_ecf_revocation.md`. Spec session
`4e798943-986a-498b-a619-e48225e5c6fe`, 2026-11-30.

Everything below was read or fetched on **2026-11-30, between 04:15 and 04:30 UTC**.
Hashes are the sha256 of the bytes fetched. HTML pages are hashed as served. Some embed
dynamic content, so their hashes may not reproduce. They are recorded for completeness.
Nothing was copied verbatim except protocol identifiers, URLs, certificate subject names
and numbers.

Allowed-source categories (`standards/clean-room.md` §1):

- the INDOTEL register and the certification authorities' own published certificates,
  CRLs, policies and practice statements are public technical documents of the Dominican
  digital-signature framework (§1.4, standards and law);
- RFC 5280, RFC 6960, RFC 6761 and RFC 9110 are RFCs (§1.4);
- `cryptography` and OpenSSL are open-source libraries (§1.5), used only as measuring
  tools.

No Odoo documentation, Odoo product, Enterprise source or proprietary module was
consulted. **Encountered forbidden material: none.**

## 1. Register of accredited authorities

| Source                                | URL                                                                | sha256                                                             | What was taken                                                                                                                                                                                                                                                                               |
| ------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| INDOTEL, "Entidades de Certificación" | <https://indotel.gob.do/firma-digital/entidades-de-certificacion/> | `c13fa0daae3b8fc2385f90a0a7f1f2091e34f1b50fdff9ac2987b71c0bbfe949` | The eight authorities (Avansi, Cámara de Comercio y Producción de Santo Domingo, OGTIC, Lleidanet Dominicana, Novosit, Thomas Signe Copel, ABA, Digito), their authorising resolutions, and the URL each one gives for its CA certificate (Appendix B.1). Thomas Signe has no download link. |
| INDOTEL, "Unidades de Registro"       | <https://indotel.gob.do/firma-digital/unidades-de-registro/>       | `567d9ab9a12144f35b24864b909b58f4a475018e2503e9ab171827da88a229fa` | DGII, Banreservas and DGA are registration units, not CAs. So DGII issues no certificates of its own, and no CA list was needed from DGII.                                                                                                                                                   |

Web searches were used to find these pages, with queries about INDOTEL's register, DGII
certificate providers, and each CA's repository. Search result snippets were not used as
facts. Two snippets mentioned a DGII form saying that two entities issue tax-process
certificates. That form was not opened, and nothing was taken from it.

## 2. Authorities' repository pages

| Authority    | URL                                                                                                                   | sha256                                                             | What was taken                                                                                                                                                                           |
| ------------ | --------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Avansi       | <https://www.avansi.com.do/certificados> (redirects to `https://www.viafirma.do/certificados/`)                       | `90980d1b126b252b6b1315472660f197bc1d301dca1035046de8ff308dad387f` | Only that INDOTEL's link redirects to Viafirma's site, which links to the CPS repository.                                                                                                |
| Avansi       | <https://cps.viafirma.do/>                                                                                            | `b25e2f092be76857878225ecb1542d72a400fd6340d3fe7b97032cad61abd5ab` | The list of root and sub-CA certificates (CA003–CA008) and of policy PDFs.                                                                                                               |
| Cámara       | <https://camarasantodomingo.do/digifirma/Certificados-Raiz.html> (redirects to `https://digi.camarasantodomingo.do/`) | `7415ff697ff37624fa6776af7b78852c2ce3322763f53f60d37843135f3980c2` | Only the redirect.                                                                                                                                                                       |
| Cámara       | <https://digi.camarasantodomingo.do/informacion-adicional/certificados-raiz/>                                         | `a5a12173d9fcc38d6e11e7749ab5fe4e831e56298ec3b574a1bdaf2ebbab1487` | Root and sub-CA certificate links. CRL links (`CCPSD.crl`, the legacy `MasterCRL` on port 8080) and the OCSP link (B.3, B.5).                                                            |
| Cámara       | <https://digi.camarasantodomingo.do/solicitud-en-linea/certificado-facturacion-electronica/>                          | `90fa5cf20d27cf93d648497e067ede183eb3561007752e631498304b4614ccb3` | The certificate's listed properties are the holder's name, identity document, email and country (QV1).                                                                                   |
| OGTIC        | <https://ca.ogtic.gob.do/ra/ogtic/>                                                                                   | `fba20d890dec7e1592a871eed1323339485d5d196abf182cf02e3e8dd8c7fdee` | Nothing (an RA portal). It led to `ca.ogtic.gob.do`.                                                                                                                                     |
| OGTIC        | <https://ca.ogtic.gob.do/>                                                                                            | `540a83f3837a8838e18a0887f56fd2bf3a1a0f801a2d05ba8807d74d0ef1b3a2` | Links to `cer/ogticroot.crt`, `cer/ogticqualifiedcertificates.crt` and the policy PDFs.                                                                                                  |
| OGTIC        | <https://ca.ogtic.gob.do/politicas/>                                                                                  | `63b384d324c3a6900ceec7baeca5c34497171a0e2e4fe6028e7463381a7987ff` | The same links.                                                                                                                                                                          |
| Novosit      | <https://novofirma.com/RootCertificate>                                                                               | `e8d1f5ba320aa95725e033e8fce25451e0c695a1467f901b289a266047e83805` | A script-driven page. Its script (next row) gives the certificate URLs.                                                                                                                  |
| Novosit      | <https://novofirma.com/_next/static/uMzRnk5do_tLSEGQzwtWE/pages/RootCertificate.js>                                   | `e97ddfd6a691d377d113f55bce1791c99817be86466c8fbe64b876dd37217a3d` | Certificates are served at `https://novofirma.com/img/Certificates/<NAME>.crt`, with names `NOVOSIT_CA1`, `UANATACA_ROOT_CA` and `NOVOSIT_TSU`.                                          |
| Novosit      | <https://novofirma.com/legal>                                                                                         | `1dbb9096a0416317a52c4cbb3b85cca61bd17bd060d171edd52e7bcf7735ebf1` | Links to its 2025 policy and practice PDFs (section 4).                                                                                                                                  |
| ABA          | <https://firmadigital.aba.org.do/>                                                                                    | `c0bfcf6436ac09a4eafa45f21b16f7b80d9e3997f6b55e0ba6c159543b124d21` | A script-driven page.                                                                                                                                                                    |
| ABA          | <https://firmadigital.aba.org.do/static/js/main.cce7b24a.js>                                                          | `34bf688d0d1d062e2ca757d6d2c9da3637d5062cca84bde09c4d126a9b34674f` | The CA certificate link `static/media/Certificado.832b41245a6a77ec2d03.cer`.                                                                                                             |
| Thomas Signe | <https://www.thomas-signe.co/>                                                                                        | `1ce27807b151e44353efa1cb3883cc19ba68c4b15df6e31f1e7b939bfeb762b6` | No certificate repository found (QV6). A search pointed to Colombian practice statements on a third-party wiki. They were not opened, because they do not cover the Dominican operation. |
| Digito       | <https://digito.do/>                                                                                                  | `971feb87cc096907bc8ade4573deaee3ec09476886e27625372e3cda786350fd` | Links to `pki.digito.do/CAs/DigitoRootCA.crt`, `DigitoIssuingCADO02.crt` and `crl.digito.do/CRLs/…crl`.                                                                                  |
| Digito       | <http://pki.digito.do/>, <http://pki.digito.do/CAs/>, <http://crl.digito.do/CRLs/>                                    | (HTTP 400 error pages)                                             | No directory listing.                                                                                                                                                                    |
| Lleidanet    | <https://certs.esigna.es/>, <https://certs.esigna.es/root/>                                                           | (HTTP 404 error pages)                                             | No directory listing.                                                                                                                                                                    |

## 3. CA certificates (fetched and parsed)

They were parsed with `cryptography` 3.4.8. Fingerprints are the sha256 of the file. For
DER files that is the certificate fingerprint. `ccpsd_root`/`ccpsd_sub1` were PEM. Taken
from each: subject, issuer, validity, signature algorithm, basic constraints, CRL
Distribution Points, and AIA (Appendix B.1, B.2).

| Certificate                               | URL                                                                                                   | sha256 of file                                                     |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| AVANSI CERTIFICACION (root)               | <https://cps.viafirma.do/CA003_AVANSICERTIFICACION.crt>                                               | `6820b7514b2438c24ae3b5ddb697c08fbd570c205d47ea073d5ddfc617d324cb` |
| AVANSI CERTIFICADOS DIGITALES             | <https://cps.viafirma.do/CA004_AVANSICERTIFICADOSDIGITALES.crt>                                       | `77c7cc9f0626f6a7fdd4027f8cec6fa10005410e7960283ebb506ff846798867` |
| VIAFIRMA QTSP ROOT CA                     | <https://cps.viafirma.do/CA005_VIAFIRMAQTSPROOTCA.crt>                                                | `00378d7583d928125416a986de8567ef358ae954d840e707e61790cf65deaf06` |
| VIAFIRMA TSA SUB CA                       | <https://cps.viafirma.do/CA006_VIAFIRMATSASUBCA.crt>                                                  | `45139684f62a6d70a5b8b2456b9f1d63cf5a5720123f48fac1c16bebbe3e4e24` |
| VIAFIRMA QUALIFIED CERTIFICATES (2021)    | <https://cps.viafirma.do/CA007_VIAFIRMAQUALIFIEDCERTIFICATES.crt>                                     | `d5a0f0d4e30084a214bc03740e03a90db9373597ebdc38bb26ab49ba78477e9d` |
| VIAFIRMA QUALIFIED CERTIFICATES (2023)    | <https://cps.viafirma.do/CA008_VIAFIRMAQUALIFIEDCERTIFICATES.crt>                                     | `c7d04abe8f58d6b59caf14670e426e60b83aa63d152ed6cfcac3a423ae876021` |
| digifirma CA Raíz                         | <https://digi.camarasantodomingo.do/assets/documents/certificado-raiz/digifirma-ca-raiz.crt>          | `18822cacd247afee88df0453387b294f3e9d7397b32d5f59b9fa0adce0349694` |
| digifirma CA Subordinada 1 (and "cadena") | <https://digi.camarasantodomingo.do/assets/documents/certificado-raiz/digifirma-ca-subordinada-1.crt> | `60160b9a0a6ea74111313092f76199b2c8e05e791b9561a083436667f36d9e78` |
| OGTIC ROOT CA                             | <https://ca.ogtic.gob.do/cer/ogticroot.crt>                                                           | `73dc22d876cce886e5181d0dcb158282d7279a6a655ef51c3155bbd9b65891f3` |
| OGTIC QUALIFIED CERTIFICATES              | <https://ca.ogtic.gob.do/cer/ogticqualifiedcertificates.crt>                                          | `ac83c9118b61d0c886bf3423b136ec9542a2e062adf6177491509bee027f19fa` |
| Certification Authority Root Indenova SL  | <https://certs.esigna.es/root/ca_root_indenova_sl.crt>                                                | `148d7812ab418cc6d14d8ca9f36f89dfcca09d8d77a2412e23ef85f6a5b594a1` |
| inDenova SUB CA 003                       | <http://certs.esigna.es/ca/indenova_pki_003.crt>                                                      | `3452e96743442607f21d85084c3db897e37549fed23f135cdbd202e690d52e25` |
| UANATACA ROOT 2016                        | <https://novofirma.com/img/Certificates/UANATACA_ROOT_CA.crt>                                         | `eb71d95881867d3be98cc703f4b251b2200e79bc6cac24225db73a45eca3e43e` |
| NOVOSIT CA1                               | <https://novofirma.com/img/Certificates/NOVOSIT_CA1.crt>                                              | `f4457f0d01c59536bde3852e19e8ae29bf95d2f89d34674c2334d6fe1afefbb9` |
| ABA CA1                                   | <https://firmadigital.aba.org.do/static/media/Certificado.832b41245a6a77ec2d03.cer>                   | `174031c1553c147b60123786f5bd908b8a0c01a2e31520f0a1e68dd2c6553315` |
| Digito Root CA                            | <http://pki.digito.do/CAs/DigitoRootCA.crt>                                                           | `a855459dccb649db801d52b5fdf63988e98ad3970f7c6c345116223a688896bb` |
| Digito Issuing CA DO 02                   | <https://pki.digito.do/CAs/DigitoIssuingCADO02.crt>                                                   | `8cea4726afae80f7b292babda0a003b5f991b68324ba3cd09cc575b6da585cf2` |

Certificate fingerprints, as SHA-256 of the DER: the PEM-served Cámara certificates are
`4f26113cb37ff08773a788dbfe409e361d80f46755b2ffd6fa61c6f4392d9bf6` (root) and
`4b6c87d188e7809354f6ea965e87d7c4f8fe7fbcc0224705d569039b59086095` (Subordinada 1).
UANATACA ROOT 2016 is
`44607b3d0ebd0d2bf181cb62f3cea9766dbb6718743f55b153a320ea99dfb5a6`, inDenova root
`b837261c5c789a2270bd0a991d91cffeb8236f3d4a553682ccb5b1e963c1b3ba`, ABA CA1
`b15018dae5a37144a4564e81d0c78e2a95aaa84b563e946718f6461a2fde01d1`, NOVOSIT CA1
`426aec058f4926ffb7a891d9720ab38189a4b4653580e2bf95bed0e82c148243`. The others are equal
to the file hashes above.

## 4. Policies and practice statements

Text was extracted with PyPDF2 1.26 where the PDF allowed it. Some PDFs gave no usable
text, and nothing was taken from those.

| Document                                                         | URL                                                                                                                                                                    | sha256                                                                                                                                                                                                                                                                                                      | What was taken                                                                                                                                                                                                                                                                        |
| ---------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Viafirma, CP "Certificado para Procesos Tributarios" (PI-TAX-SW) | <https://cps.viafirma.do/CP-VIAFIRMA-DO-PI-TAX-SW.pdf>                                                                                                                 | `2d3f80d8851d09b067cb23442f2bfaf10d5e944def4bc8a9e14aac9008f081a5`                                                                                                                                                                                                                                          | §2.2: revocation sources `viafirmaqtsproot.crl`, `viafirmaqtspsubca008.crl` and OCSP `ocsp008`. §2.4 and §4.9.7–4.9.8: CRLs every 96 h, maximum latency 4 days, OCSP RFC 6960. §3.1: subject `SERIALNUMBER` = `IDC`/`PAS` + country + number (QV1). The profile lists CRL DP and AIA. |
| Viafirma, CP PI-SW, PR-SW, ELECTRONIC-SEAL, BANRESERVAS-PI-SW    | <https://cps.viafirma.do/CP-VIAFIRMA-DO-PI-SW.pdf>, `…/CP-VIAFIRMA-DO-PR-SW.pdf`, `…/CP-VIAFIRMA-ELECTRONIC-SEAL.pdf`, `…/CP-BANRESERVAS-PI-SW.pdf`                    | PI-SW `0c63055e232045c02aec4c534e811b26d219f33944f7682b5127133877cf1fbc`, PR-SW `37f42b35ed541f74c3ffa7ee757409ac455b98b545693ea83d2097d192cc6de7`, SEAL `6630a77aba0fbb0cd172c9542dd750eee264f861c1b1882bb149816bc9ff4f8b`, BANRESERVAS `2b686a893170124bf4f899d478efad6d00fb046f590d9e60cdb8944e711a23a8` | Only the CRL/OCSP URLs they name, which are the same `viafirmaqtsproot`/`viafirmaqtspsubca008`/`ocsp008` set.                                                                                                                                                                         |
| Viafirma, CPS v3.3 (current) and v3.2                            | <https://cps.viafirma.do/PCSC-CPS-VIAFIRMARD.pdf>, `…/PCSC-CPS-VIAFIRMARD-3.2.pdf`                                                                                     | v3.3 `0a110a984551c14217493479534b020a7ac526a9f1905d2dd347a14e1b8106d4`, v3.2 `42a61c9e70da27d648d094150d21141dac85570000953936af3d1ae47d039c32`                                                                                                                                                            | Nothing (no extractable text).                                                                                                                                                                                                                                                        |
| Viafirma, CPS v3.0                                               | <https://cps.viafirma.do/PCSC-CPS-VIAFIRMARD-3.0.pdf>                                                                                                                  | `299a7976bf189f36e8d4f7a81922d95ace89832ffc9f85c5e6f0ba3a6874d74e`                                                                                                                                                                                                                                          | The legacy CRL URLs `crl.avansi.com.do/avansisub.crl` and `crl.viafirma.do/viafirmasubca.crl` (B.3).                                                                                                                                                                                  |
| OGTIC, CP "Ciudadano" software (C-SW)                            | <https://ca.ogtic.gob.do/politicas/CP-OGTIC-C-SW.pdf>                                                                                                                  | `ce87a16f6481433c5c0552edae28fff8172e77dbda47bf159d0a4df48e3b28f9`                                                                                                                                                                                                                                          | CRL `crl.ogtic.gob.do/ogticqualifiedcertificates.crl` (+crl2), OCSP `ca.ogtic.gob.do/ocsp`, CRL issuance 96 h. Subject `SERIALNUMBER` = identity document with an `IDC`/`PAS` prefix (QV1).                                                                                           |
| OGTIC, CP electronic seal                                        | <https://ca.ogtic.gob.do/politicas/CP-OGTIC-ELECTRONIC-SEAL.pdf>                                                                                                       | `67132a7f72ecd6946dfc13613bde5d06db94d090b7d8ea6f91783b225daf9ab8`                                                                                                                                                                                                                                          | The same CRL/OCSP URLs.                                                                                                                                                                                                                                                               |
| Cámara, Declaración de Prácticas de Certificación                | <https://digi.camarasantodomingo.do/assets/documents/politicas/declaracion-practicas-de-certificacion.pdf>                                                             | `e43842f73186944adeb310fb54272da0e0306c9cfa29c0da8763131521f4876e`                                                                                                                                                                                                                                          | Only link annotations, which name `arl_ccpsd.crl` and `ocsp2.camarasantodomingo.do`. The body text could not be extracted.                                                                                                                                                            |
| Cámara, Política de Certificación                                | <https://digi.camarasantodomingo.do/assets/documents/politicas/politica-de-certificacion.pdf>                                                                          | `d4fdc93766401abeecac32ed2dfa0d13b0d971a68e4ffaf0740c3667d6cced84`                                                                                                                                                                                                                                          | Nothing (no extractable text).                                                                                                                                                                                                                                                        |
| Novosit, Declaración de Prácticas 2025 / Políticas 2025          | <https://novofirma.com/Docs/Politica/DECLARACION_PRACTICAS_CERTIFICACION_2025.pdf>, <https://novofirma.com/Docs/Politica/DECLARACION_POLITICAS_CERTIFICACION_2025.pdf> | `d1ff56a568f8d87bde55899752c587f28c36be330b39ae22c0c4607da80e8c10`, `86d59e2dceb9e22e8a7f6f25673f759f56c7c2379566a767b3bf68a0a23da418`                                                                                                                                                                      | Nothing (no extractable text). That is why Novosit's CRL URL was probed (section 5).                                                                                                                                                                                                  |
| Lleidanet, "lleidanetpki perfiles certificados"                  | <https://www.lleida.net/assets/docs/policies/general/lleidanetpki-perfiles-certificados.pdf>                                                                           | `72e4377445ef273b81cf1caf8bc8697bcd9456d7534b9935bea39add3bb402fb`                                                                                                                                                                                                                                          | The inDenova hierarchy: sub-CA `indenova_pki_003.crt`, its CRL `crl.esigna.es/sub/indenova_pki_003.crl` (+crl1), and OCSP `ocsp2.esigna.es` (B.3).                                                                                                                                    |

## 5. CRLs (fetched, parsed and signature-verified)

Each one was parsed with `cryptography` 3.4.8, which gave the issuer, `thisUpdate`,
`nextUpdate`, CRL number, entry count, newest and oldest revocation dates, and
extensions. Each was also verified with `openssl crl -CAfile <issuer>` (OpenSSL 3.0.2):
all verified OK. Where two mirror URLs are given, both served the same bytes. Results
are in Appendix B.3 and B.4.

| CRL                                  | URL(s)                                                                                                                                                                    | sha256                                                             |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| VIAFIRMA QUALIFIED CERTIFICATES 2023 | <http://crl.viafirma.do/viafirmaqtspsubca008.crl>, <http://crl2.viafirma.do/viafirmaqtspsubca008.crl>                                                                     | `fb18bf3b0e2f2eb678dd4487a7cd65530fbfefd9def02c5dabafaaebdc798ef4` |
| VIAFIRMA QUALIFIED CERTIFICATES 2021 | <http://crl.viafirma.do/viafirmasubca.crl>, <http://crl2.viafirma.do/viafirmasubca.crl>                                                                                   | `1a6a4471d5c0468a551d83b0947682a39f90df2e40c39ca6074fc1c5be92bc1e` |
| AVANSI CERTIFICADOS DIGITALES        | <http://crl.avansi.com.do/avansisub.crl>, <http://crl2.avansi.com.do/avansisub.crl> (at 04:26 they answered 301 to `http://avansicrl.firmaprofesional.com/avansisub.crl`) | `16d2cd2dba13f360cd849440a72f1915fa2a47752818c77b63d74607889d5fed` |
| digifirma CA Subordinada 1           | <http://crl1.camarasantodomingo.do/public/pki/crl/CCPSD.crl>                                                                                                              | `cf8f2464491a5e885d7235ecea15883769a892ed8bebe9ef211a33637a7c5f6f` |
| digifirma legacy MasterCRL           | `http://list.camarasantodomingo.do:8080/ca/ee/ca/getCRL?op=getCRL&crlIssuingPoint=MasterCRL`, `http://list2.…`                                                            | none (connection timed out after 12 s)                             |
| OGTIC QUALIFIED CERTIFICATES         | <http://crl.ogtic.gob.do/ogticqualifiedcertificates.crl>, <http://crl2.ogtic.gob.do/ogticqualifiedcertificates.crl>                                                       | `63f9ba3714c9bb86b112dcd95f04f62a4d6f828f47f3d1ac8245cbea716b1da5` |
| inDenova SUB CA 003                  | <http://crl.esigna.es/sub/indenova_pki_003.crl>, <http://crl1.esigna.es/sub/indenova_pki_003.crl>                                                                         | `768fb6d4816a7c32e1a8fde36c06a34dad7b03c4b1f96148d2104101d1f7f6b1` |
| NOVOSIT CA1 (**probed**)             | <http://crl1.uanataca.com/public/pki/crl/novosit.crl>, <http://crl2.uanataca.com/public/pki/crl/novosit.crl>                                                              | `a19283272e9552027a787dd3b3bd1ac0bd230fa222a7e6d4ddb2b74da43ff810` |
| ABA CA1 (**probed**)                 | <http://crl1.uanataca.com/public/pki/crl/ABACA1.crl>, <http://crl2.uanataca.com/public/pki/crl/ABACA1.crl>                                                                | `f26a796ce3074990638138c0ea5a902b9c17349e5b3be169252034135fd66e2d` |
| Digito Issuing CA DO 02              | <https://crl.digito.do/CRLs/DigitoIssuingCADO02.crl> (also over http)                                                                                                     | `96ad966cf121b48967fa02b7811fe9b9eacf40e30744ede71652f4ee95c32196` |
| AVANSI CERTIFICACION (root)          | <http://crl.avansi.com.do/avansiroot.crl>, `crl2.…`, <http://crl.viafirma.do/rootca.crl>, `crl2.…`                                                                        | `abe24d4815cfcd8d6b0091d6d437f75d86796eca10d000dee2742a65d6bbd897` |
| VIAFIRMA QTSP ROOT CA                | <http://crl.viafirma.do/viafirmaqtsproot.crl>, `crl2.…`, <http://qtsp.viafirma.com/tsp/root_ca.crl>, <http://qtsp1.viafirma.com/tsp/root_ca.crl>                          | `1b34d80405e0c48018fdc1c850581e1742f9948a5763af13c1d2bb1be19a6141` |
| digifirma CA Raíz                    | <http://crl1.camarasantodomingo.do/public/pki/crl/arl_ccpsd.crl>, `crl2.…`                                                                                                | `a2ab239e36253da20050dc1a6df9f03ef6b6ef1909a60d826083c221fcb5bc5b` |
| OGTIC ROOT CA                        | <http://crl.ogtic.gob.do/ogticroot.crl>, <http://crl2.ogtic.gob.do/ogticroot.crl>                                                                                         | `81253e4c652c4bb193dcc24e5523cfa6c524d87ab2816417c114597caa0ae287` |
| Indenova root                        | <http://crl.esigna.es/root/ca_root_indenova_sl.crl>                                                                                                                       | `3a2a8578b186d982ffb04df798a97ca7a521473a72546ee6cab63fbc0afd472c` |
| UANATACA ROOT 2016                   | <http://crl1.uanataca.com/public/pki/crl/arl_uanataca.crl>, `crl2.…`                                                                                                      | `7667e2c41c55ef2953e144c296b56a423670f7f9d2adc1b663de07b8bfbc22e7` |
| Digito Root CA                       | <http://crl.digito.do/CRLs/DigitoRootCA.crl>                                                                                                                              | `7bee723373851f68841679b3bc1ff4cecbebf062ad0855e1cc03d89249990079` |

**Probed URLs.** No readable public document gave the end-entity CRL URLs for NOVOSIT
CA1 and ABA CA1. The other CA on the same platform, Cámara's, publishes
`/public/pki/crl/<NAME>.crl`. A few names were therefore tried on
`crl1.uanataca.com/public/pki/crl/`:

- for Novosit: `NOVOSIT.crl` and `NOVOSIT_CA1.crl` gave 404, and `novosit.crl` gave 200;
- for ABA: `ABA.crl`, `aba.crl`, `ABA_CA1.crl`, `abaca1.crl`, `aba_ca1.crl` and
  `abarootca.crl` gave 404, and `ABACA1.crl` gave 200.

Both files that answered verify with the CA's key, so they are that CA's CRL. Whether
the CA's end-entity certificates point to these exact URLs is not confirmed. Two probes
on Digito (`DigitoIssuingCA.crt`, `DigitoIssuingCA.crl`) gave 404 before the real names
were found on digito.do.

A second fetch at 04:26 UTC of all nine issuing-CA CRLs returned the same bytes as the
first fetch at about 04:18, so no list was re-issued in those 8 minutes. The one
exception is Avansi, which now answers with the 301 redirect noted above. Publication
frequency is therefore inferred from `thisUpdate` and the published policies (QV7).

## 6. OCSP queries

They were made with
`openssl ocsp -issuer <CA> -serial <n> -url <responder> -noverify -no_nonce`, or with
`cryptography`'s OCSP request builder for whole certificates. The serials sent were
taken from the CAs' own public CRLs, or were the made-up value `0x1234567890ABCDEF`. No
personal data was sent. Results are in Appendix B.5. Responders queried:

- `http://ocsp.viafirma.do/ocsp008`, `https://ocsp.viafirma.do/ocsp` (HTTP 503) and
  `http://ocsp.viafirma.do`;
- `http://ocsp1.camarasantodomingo.do/public/pki/ocsp/`, `http://ca.ogtic.gob.do/ocsp`
  and `http://ocsp2.esigna.es`;
- `http://ocsp1.uanataca.com/public/pki/ocsp/`, `http://ocsp.avansi.com.do` and
  `http://qtsp.viafirma.com/ocsp`.

## 7. Standards

| Source   | URL                                      | What was taken                                                                                                                                                                                                                                                                                      |
| -------- | ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| RFC 5280 | <https://www.rfc-editor.org/rfc/rfc5280> | CRL structure and fields (§5), CRL Distribution Points (§4.2.1.13), reason codes (§5.3.1), Issuing Distribution Point and Delta CRL Indicator (§5.2.4–5.2.5), CRL validation steps (§6.3, subset in RV10), trust anchors (§6.1). From general knowledge of the RFC; not re-fetched in this session. |
| RFC 6960 | <https://www.rfc-editor.org/rfc/rfc6960> | OCSP response statuses `good`/`revoked`/`unknown`, and the option to answer `revoked` with `certificateHold` for never-issued serials (§2.2). Background for QV6 and B.5. General knowledge; not re-fetched.                                                                                        |
| RFC 6761 | <https://www.rfc-editor.org/rfc/rfc6761> | The reserved `.test` top-level domain for test hostnames. General knowledge; not re-fetched.                                                                                                                                                                                                        |
| RFC 9110 | <https://www.rfc-editor.org/rfc/rfc9110> | Redirect status codes (§15.4). General knowledge; not re-fetched.                                                                                                                                                                                                                                   |

## 8. Repository material read (not external)

- `specs/l10n_do_ecf.md` at `6e3ca21`: R65, R68–R70b, R100, R102 and R103, which this
  spec extends.
- `specs/l10n_do_ecf_receiver.md` at `6e3ca21`: Q4 (trusted roots for supplier
  certificates).
- `l10n_do_ecf/tests/common.py` and `certificates.py` at `6e3ca21`: the fictional RNCs
  131000001 and 131000002, reused in the acceptance tests.

## 9. Revision of 2026-11-30 (issue #40)

Spec session `c3a42eb5-15f3-4aa8-ab60-e1fc6b606228`, 2026-11-30. This revision opened no
web page and fetched nothing. Sections 1–7 are unchanged and still back Appendix B.
**Encountered forbidden material: none.**

| Source                                            | Reference                                                                                        | What was taken                                                                                                                                                                                                                                                                                                                                                                            |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `specs/l10n_do_ecf.md` (this repository)          | commit `772c7c2`, blob sha256 `b1cd395293a7dbf6272af7a66c7e9c06c66417aeaac41f5ee0607ab8252e5887` | R70a.1 (two ways to be trusted), R70a.2 (per-company roots; administrators manage, accounting managers read), R70a.3 (only self-issued anchors; paths only from `KeyInfo`; intermediates never kept), R70a.4 (signing time and receipt time), R70a.5, R70a.6 (same root once per company), R70a.9 (buyer RNC in the certificate), R69, R100, and acceptance test 30's companies and RNCs. |
| Issue #40 (maintainer's decisions)                | <https://github.com/wan03/open-erp-suite/issues/40>, text as given to the session                | The alignment points (access, no stored intermediates, per company, R70a.4 times) and the decisions of 2026-11-30: QV1 settled by R70a.9; QV2 = A; QV3 = A (conditions for automatic application and the chatter note); QV4 = A; QV5 default kept as an open question. The issue was read as the task given by the operator, not fetched from the web.                                    |
| `specs/l10n_do_ecf_revocation.md` (first version) | commit `ce97324` (#39)                                                                           | The text being revised.                                                                                                                                                                                                                                                                                                                                                                   |

The new design choices of this revision are marked "(our design)" in the spec or listed
as open questions: the CRL signer's key on a source (QV8), `no_source` not being
eligible for automatic application (QV9), new sources going on the company's root record
when a root certificate is on two records (RV13), and who receives alerts (RV21).
