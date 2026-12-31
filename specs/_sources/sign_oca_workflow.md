# Sources: sign_oca_workflow

Spec: `specs/sign_oca_workflow.md` (modules `sign_oca_workflow`,
`sign_oca_workflow_whatsapp`, `sale_sign_oca_workflow`, `contract_sign_oca_workflow`).
Spec session `6ecebdb2-2e02-4882-9f0c-c7c0bc4f13f4`, 2026-12-31. Every source below was
read on 2026-12-31 (UTC). The session ran one read-only helper session for the legal
texts and NIST (§3, §4). It was a sub-session of the same spec session under the same
rules. It downloaded files outside the repository and reported URLs, hashes and
paraphrases. This file records them.

**Hashes.** Each hash is the sha256 of the bytes fetched:

- for git files, the file at the stated commit;
- for Community files, the file in the CI image (`/opt/odoo`, Odoo 19.0);
- for web pages, the bytes as served. Pages are dynamic and their hashes will not
  reproduce; they are recorded for completeness.

**What was copied.** Nothing was copied into the spec word for word except these:
module, model, field, method, route and bundle names of OCA and Community code (so the
implementer can find them); Meta's JSON field names and values for the authentication
template message; Spanish defined terms from the laws (for example _firma digital
segura_, _acto bajo firma privada_); and article numbers. Every Spanish text in the spec
(consent text, statement, e-mails, messages) is our own wording.

**Clean-room notes.**

- No Odoo Enterprise source, package, instance, trial or screenshot was opened or
  searched for.
- Odoo's public 19.0 user documentation (§1) was read only for _what features exist_
  (signing order, validity, reminders, refusal, signer replacement, certificate). No
  sentence, label or screen was reused. The spec's design (steps, states, texts, events,
  certificate content) is our own and does not follow the documentation's structure.
- Forbidden material encountered: none.
- Pages that answered HTTP 403, where we stopped and did not try another way: the Código
  de Comercio on poderjudicial.gob.do (§3.8).

## 1. Odoo public user documentation (allowed source §1.1)

Read from the public documentation's source, `https://github.com/odoo/documentation`,
branch `19.0`, commit `2388a413179adbe2b36eebf8f63dd82d44a53a28` (the same commit the
survey read; hashes match the survey's sources §1.2). The files were fetched as raw
files from GitHub. CC-BY-SA. Used for features only.

| File                                                                 | sha256                                                             | What was taken                                                                                                                                                                    |
| -------------------------------------------------------------------- | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `content/applications/productivity/sign/request_signatures.rst`      | `f0eab8577c2efee1182ed95bc30cfee6618b9222864dbb47c4a540a2e3eb8dd7` | That a signing tool can have a signing order, a validity date after which the link stops working, reminders every N days, replacement of a signer, and cancellation of a request. |
| `content/applications/productivity/sign/security_authentication.rst` | `9526bde4c3ff714b4c0d919c2120175740bc58547865c8389084fa96a0a6f12c` | That a signing tool can offer a hash per signature, a completion certificate with signing events, IP addresses and times, and extra signer checks by one-time code.               |
| `content/applications/productivity/sign/sign_document.rst`           | `4f7b867d8a9c3f49f49bfb6d458a49311d426c5caea6dc774f6e9b0823d4e11b` | That a signer may refuse with a reason, which closes the request and notifies the others. Our R61 differs: it does not pass the reason to the other signers.                      |
| `content/applications/productivity/sign/validity.rst`                | `204eeea45fd0453d911b862c310ecbfc4e97c46ded602d64ba80fd949ed39be6` | Background only (the tool produces simple electronic signatures). Nothing used.                                                                                                   |

## 2. OCA source (allowed source §1.3)

### 2.1 OCA/sign, `sign_oca`

`https://github.com/OCA/sign`, branch `19.0`, commit
`924cb2052b81aa1c1832c54aedb1a51c425d8616` (2026-12-26). The repository was cloned with
`--filter=blob:none`. The PyPI release `odoo-addon-sign_oca` `19.0.1.1.0.2` was checked
through `https://pypi.org/pypi/odoo-addon-sign-oca/json` (dynamic, no hash). Licence
AGPL-3.

| File                                                                                    | sha256                                                                                                                                 | What was taken (spec §0.1)                                                                                                                                                      |
| --------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `sign_oca/__manifest__.py`                                                              | `91b829cb26829fa070dfe08e25b143b9b17c2a353dfc9b502eaf03a757d1eb25`                                                                     | Version, licence, depends (`portal`), asset bundles incl. `oca_sign.assets_frontend_sign` (F13).                                                                                |
| `sign_oca/models/sign_oca_request.py`                                                   | `885ff25c09819ae8b6936b6212d3fdbd333dc80d669e10d053b785b65d3673f1`                                                                     | States, `action_send`, `action_sign` (rewrites `data`, SHA-1, value-only items), `_check_signed`, `cancel`, log actions, `get_info`, inalterability chain (F1–F5, F7, F8, F10). |
| `sign_oca/models/sign_oca_template.py`                                                  | `d33ac69b216e3ffe2cfa1b24facebef0e7d67dda25cc1c1984f92381b538d30d`                                                                     | Template items and roles, `_prepare_sign_oca_request_vals_from_record` (F12).                                                                                                   |
| `sign_oca/models/sign_oca_role.py`                                                      | `c57a636f04d2ddf03dabd33d9a48733b9d2353f273e262d05e8b4755abd838e8`                                                                     | Partner selection policies of roles (R118).                                                                                                                                     |
| `sign_oca/models/res_company.py`                                                        | `fd2ef9d43d054eb18c02892c9e8277605b82c2ee978e67faf3d90110c9087284`                                                                     | `sign_oca_send_sign_request_copy` (F10, R91).                                                                                                                                   |
| `sign_oca/controllers/main.py`                                                          | `1a8d2e67f09ed8eb14baae1d049081464ba89e64d7da9b021093ef8d395ebf22`                                                                     | Public routes and their use of `_document_check_access` (F6); download route.                                                                                                   |
| `sign_oca/security/security.xml`, `security/ir.model.access.csv`                        | `90656503718697ccb74d76f1f0fc871c34f31abec833535c862479a220fdf422`, `a6e5571df1fda11b7a63765a677c5f23e582e1d88db5d5af511950646eab70e7` | Groups and record rules: who can read signers (F6, R143).                                                                                                                       |
| `sign_oca/reports/signature_certificate.xml`                                            | `6d169ac454283f3cee563ed0e311d322823c2d7911a323422706bb552280a9c2`                                                                     | Contents of the existing certificate report (F11).                                                                                                                              |
| `sign_oca/data/data.xml`                                                                | `460671395a9f9650db9d0b84def1dae4788409f4c3778c85e7661c11df450d79`                                                                     | Shipped field types and roles (F9).                                                                                                                                             |
| `sign_oca/wizards/sign_oca_template_generate.py`                                        | `e8886a501d741fc9c69d48b09ef3b4186f72d9a31b1e28623833f4e1f4cdb1ff`                                                                     | Request creation from a template, `sign_now` (R16).                                                                                                                             |
| `sign_oca/readme/ROADMAP.md`                                                            | `480ca4ec371b693f100d6d95ca42e08a7a88cd9395d8107a9fa46401468419d6`                                                                     | The roadmap mentions OTP and a certificate-based seal.                                                                                                                          |
| `sign_oca/static/src/components/sign_oca_pdf_portal/sign_oca_pdf_portal.esm.js`, `.xml` | `bf71e4608d761512b9990ba7d0aea044ca4dea5eb717ae22a8e87763a79feda7`, `320777c3bb31424e0a631d8acb9fee5b6da92200b502a2e6ebbeb61dbb7a4ef4` | Component and template names to extend (F13, R6).                                                                                                                               |
| `sign_oca/static/src/components/sign_oca_pdf/sign_oca_pdf.esm.js`                       | `9b0cabcc052671dd099967e549e57749fac2efac37a5906e1a5f46320c2ef7e7`                                                                     | Back-end signing through `orm.call("action_sign")` (R98).                                                                                                                       |
| `sign_oca/static/src/js/sign_oca.esm.js`                                                | `702736e7ac8ae5a6265a3f3fd26e4ebba31afec611d2abd85ce695874739486c`                                                                     | "Sign from template" action menu (F12).                                                                                                                                         |
| `sign_oca/views/sign_portal_oca_templates.xml`                                          | `d980c0159b33b6e709dac5f48c8ec3862676b9313d790a3d25b09ddaa8a1eee6`                                                                     | Portal list of the user's requests.                                                                                                                                             |

Module names on other branches (`git ls-tree` of `origin/16.0`, `17.0`, `18.0`, `19.0`):
`agreement_sign_oca`, `crm_sign_oca`, `hr_personal_equipment_request_sign_oca`,
`maintenance_sign_oca`, `project_task_sign_oca`, `sign_oca`. None equals our four names
(spec §1).

### 2.2 OCA/sign open pull requests

These were listed through the public GitHub API
(`https://api.github.com/repos/OCA/sign/pulls?state=open`, unauthenticated, dynamic, no
hash). Only the titles and descriptions were read, not the diffs.

| PR   | Base | Head commit                                | Updated    | What was taken (spec §0.2)                                                                                                    |
| ---- | ---- | ------------------------------------------ | ---------- | ----------------------------------------------------------------------------------------------------------------------------- |
| #177 | 18.0 | `0e633afcbf0025ce82864074ab6e7448629b7a6e` | 2026-11-28 | Signing order as a `sequence` per signer with an "all"/"any" policy and a row lock. Hence our different field name (R19, Q8). |
| #176 | 18.0 | `527ea31e817699de962580e7a7db1c48247ca469` | 2026-11-30 | Access fixes on download and signing (related to section K).                                                                  |
| #183 | 18.0 | `9029ad6fa4ef93126ea432e8b3f468fa2ab88a73` | 2026-12-26 | Values from the record and value-only signing (related to F8).                                                                |
| #184 | 19.0 | `9330f16dae02437f6a43bce66b622f54989b680e` | 2026-12-23 | Hides the access token in the back end (related to R97).                                                                      |
| #171 | 19.0 | —                                          | 2026-12-08 | Title only: required fields in the widget.                                                                                    |

### 2.3 OCA/contract, `contract`

`https://github.com/OCA/contract`, branch `19.0`, commit
`e42aebe6c163a5329f3d43cd8c23e159683407d7` (2026-12-26), shallow fetch. AGPL-3.

| File                                 | sha256                                                             | What was taken                                                                                   |
| ------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------ |
| `contract/__manifest__.py`           | `d9dcbf23058b21584e7dc4f96fc2ac8fd6f57f0bd409754e07b5f5771188cc77` | Version 19.0.1.8.1, licence AGPL-3.                                                              |
| `contract/models/contract.py`        | `028cfad86151142feb93d076aff91e14e692c3fa863626de66db0b3afc8b86dd` | `contract.contract` inherits `portal.mixin` and `mail.thread`; has no state; field names (R130). |
| `contract/report/contract_views.xml` | `ea6bb847bd4239f171081ea0fd94e77c6994b0e4d0db2889a73154b86acc9d5c` | Report `contract.report_contract` (R129).                                                        |

`distribution/profiles/sales.toml` in this repository pins `contract` in the `sales`
profile.

### 2.4 Odoo Community 19.0 (allowed source §1.3)

These are the CI image's files. LGPL-3.

| File                                     | sha256                                                             | What was taken                                                                                                |
| ---------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- |
| `addons/sale/models/sale_order.py`       | `1dbf5ac9415afb29622a85ae569d120f15d8e3b10b852cba01617e99e3bdda35` | `signature`, `signed_by`, `signed_on`, `require_signature`, `_has_to_be_signed`, `validity_date` (R122–R127). |
| `addons/sale/controllers/portal.py`      | `c98d07b749ea78ab447ba8d686d4d38b32abcc4253cd8ae4d905e3d2c251354d` | What Community's portal signature stores and that it confirms when no payment is due (§0.3).                  |
| `addons/portal/models/portal_mixin.py`   | `09bb21f1fdf2682ab558e3c0fce4f979a33e33ad85b0147f3f98c4c6a48fb582` | Tokens are `uuid4` (R93).                                                                                     |
| `addons/portal/controllers/portal.py`    | `32bdcbecfff924e0167437a8f1146292f79d03fff1f9acf95a5b84b8e6fa7931` | `_document_check_access` skips the token when the user can read the record; constant-time comparison (F6).    |
| `odoo/addons/base/data/res.lang.csv`     | `03ad14c6ae9ec594bfdce2426ffae95961a9452add265d9f991877470a449553` | `es_DO` exists (test data).                                                                                   |
| `odoo/addons/base/models/res_partner.py` | `bc891cfd47e529fec445be3b498a70061afd94f7ecfacf4264ed766631ca7f5c` | Partners have `phone` and no `mobile` field (§0.3, R135).                                                     |

### 2.5 This repository

`mail_gateway_whatsapp_document` at commit `ccf0b34` of `19.0` (the branch point of this
work). We read its spec (`specs/mail_gateway_whatsapp_document.md`, sections C–F) and
its code: `models/mail_gateway_whatsapp.py` (`_whatsapp_block`, `_whatsapp_post`,
`_whatsapp_error`, `_whatsapp_deliver`, the stored `whatsapp_request` payload) and
`tests/common.py` (`FakeMeta`). We took the names of the helpers the bridge reuses
(R136–R140). We also saw that a send through the notification path stores the payload,
which is why R138 bypasses that path.

## 3. Dominican law (allowed source §1.4)

The helper session read these. Text was extracted locally with `pdfminer.six`.
Everything in the spec is paraphrased. **This is not legal advice.**

| #   | Document                                         | URL                                                                                                                                                                                 | sha256                                                             | What was taken (spec §2.1, section L)                                                                                                                                                                                   |
| --- | ------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 3.1 | Ley 126-02 (DGII copy)                           | <https://dgii.gov.do/legislacion/leyesTributarias/Documents/Otras%20Leyes%20de%20Inter%C3%A9s/126-02.pdf>                                                                           | `51f64d91125afa59614deea934955b5a25588008eac7fdf767cdf6dc067acbf1` | Arts. 4, 6, 7–8, 9, 10, 11 (retention conditions incl. transmission data), 13, 14, 17, 31–34, 62 (points 1–3, 6–8; L1, L2, L3; R16, R112). Same hash as the survey's S1.                                                |
| 3.2 | Decreto 335-03 (DGII copy)                       | <https://www.dgii.gov.do/legislacion/reglamentos/Documents/2003/335-03.pdf>                                                                                                         | `ce4e52db4d6ccae606589e1cc94a0fc3a4860182fe219e75d411899f54255fd1` | Art. 1.15 (time stamp), 1.17 (electronic signature by agreement), 87.2 (parties may agree mechanisms), 88.1–88.4 (retention periods follow each subject's rules) (points 4, 8; L1, L4). Same hash as the survey's S4.   |
| 3.3 | INDOTEL Res. 067-2025, annex I                   | <https://indotel.gob.do/wp-content/uploads/2025/08/Res._067-2025_Contiene_la_Norma_sobre_Servicios_de_Confianza_y_Norma_de_procedimiento_de_acreditacion_y_autorizacion_signed.pdf> | `f22760f3cb6013305a5f4a7340c264c6c039186c530cbb6c8572eaf0e0d479a1` | Arts. 6.1(d), (t)–(v), 7.2 (advanced level), 8, 9–10, 12.1, 24–25, 28–29, 44, 46; that no rule sets a trail or code for simple or advanced signatures (points 1, 3–5, 9, 10; R110, R111). Same hash as the survey's S7. |
| 3.4 | Ley 32-23                                        | as the survey's sources §5, S16                                                                                                                                                     | (survey S16)                                                       | Art. 6 (e-CF signed with an authorised certificate), through the survey's §1.3 point 12 (point 11; R112). Not re-read.                                                                                                  |
| 3.5 | Ley 172-13 (INDOTEL copy)                        | <https://indotel.gob.do/wp-content/uploads/2025/04/Ley-172-13-Sobre-proteccion-de-Datos-personales.pdf>                                                                             | `4a220b2750e926759ff6160496c4e6956f6d107a0d1925ac95f526232bc0d816` | Arts. 4.4, 5.2–5.5, 5.8, 6, 8, 15, 27.4, 28 (points 13–16; L2, L3, R36, R113).                                                                                                                                          |
| 3.6 | Ley 172-13 (Presidencia copy)                    | <https://www.presidencia.gob.do/sites/default/files/statics/transparencia/marco-legal/leyes/Ley-172-13.pdf>                                                                         | same bytes as 3.5                                                  | Cross-check only.                                                                                                                                                                                                       |
| 3.7 | Ley 11-92, Código Tributario (DGII consolidated) | <https://dgii.gov.do/legislacion/leyesTributarias/Documents/Codigo%20Tributario%20y%20Leyes%20que%20lo%20modifican%20y%20complementan/11-92.pdf>                                    | `6f8ad483da5a46eb4421739758a7790221bfbf45bed0c3b7e09bdbd7bfd2c11e` | Art. 50(h) as amended by Ley 495-06 (ten years, any physical or electronic document about the operations), Art. 44(f) (point 12; L4).                                                                                   |
| 3.8 | Ley 30-26 (DGII)                                 | <https://dgii.gov.do/legislacion/leyesTributarias/Documents/Codigo%20Tributario%20y%20Leyes%20que%20lo%20modifican%20y%20complementan/30-26.pdf>                                    | `755b032ca4eb97a82053e41938ab7a4078747fdd81d78cb7287786f19720ed39` | Text search only for retention terms; no change to Art. 50(h) found. Not read in full.                                                                                                                                  |
| 3.9 | Ley 358-05 (Pro Consumidor copy)                 | <https://www.proconsumidor.gob.do/files/Ley_General_de_Proteccin_de_los_Derechos_del_Consumidor_o_Usuario_No__358-05.pdf>                                                           | `e28ed37f73d2e4ee31e9c03e05490c3b5e9e5b1ad6d3b9ee56b541f0147ff09a` | Arts. 62, 81–83 (point 17; R36 wording rule). A scanned copy with OCR errors; later amendments were not checked.                                                                                                        |
| —   | Código de Comercio                               | <https://poderjudicial.gob.do/wp-content/uploads/2021/06/Codigo_Comercio.pdf>                                                                                                       | — (HTTP 403)                                                       | **Not read.** We stopped and did not look for another copy (point 12; Q9).                                                                                                                                              |

The helper also downloaded a Senate PDF about Ley 479-08 (companies). Its status was
unclear and it has no retention clause, so it was **not relied on**.

## 4. Published standards (allowed sources §1.4 and §1.6)

| Source                                                                                                       | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                 |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| NIST SP 800-63B-4 (July 2025), <https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-63B-4.pdf> | `d9ab89576b5ae2cfb3ba37781110788dea27a85a5079496dbfc1a79834670afd` | §3.1.3.1 (e-mail is not an out-of-band authenticator; encrypted messaging is), §3.1.3.2 (at least 6 digits, 10 minutes, single use, throttling, a new code does not reset failures), §3.2.2 (at most 100 consecutive failures), §3.2.12 (approved random generator) (point 18; R41, R43, R45). |
| SHA-256: FIPS 180-4 (general knowledge, not fetched)                                                         | —                                                                  | The digest used everywhere; Python's `hashlib.sha256` implements it.                                                                                                                                                                                                                           |

## 5. Name checks

The PyPI JSON API was queried at `https://pypi.org/pypi/odoo-addon-<name>/json` for
`sign-oca-workflow`, `sign-oca-workflow-whatsapp`, `sale-sign-oca-workflow`,
`contract-sign-oca-workflow`, `sale-sign-oca`, `contract-sign-oca` and `sign-oca-otp`.
All answered HTTP 404 (dynamic, no hash). OCA/sign module names are listed in §2.1.

## 6. Meta WhatsApp Cloud API, authentication templates (allowed source §1.4, public API documentation)

The pages were fetched with `curl` and their text extracted locally. The page shows an
update date of 2026-10-05.

| URL                                                                                                                                         | sha256                                                             | What was taken                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| ------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <https://developers.facebook.com/docs/whatsapp/business-management-api/authentication-templates/>                                           | `9e46dee850bb0a8b2683f7196fca0c725b28117198f41e2f3120e7389dd66c78` | One-time codes must be sent with an authentication template. Its text is fixed by Meta, with an optional security line and an optional expiry line. Button kinds: one-tap, zero-tap, copy code (R134).                                                                                                                                                                                                                                                                                                                                                      |
| <https://developers.facebook.com/docs/whatsapp/business-management-api/authentication-templates/copy-code-button-authentication-templates/> | `99bf7e09be62d4f243ee5ef5425be9860038d1b4cf2033f9ab1dc223ac30814d` | Creation: category `authentication`, optional `code_expiration_minutes` (1–90) and `message_send_ttl_seconds`, button `otp` / `copy_code`. Sending: the message JSON of R137 with the code in the body parameter and in the `url` button parameter (index `"0"`); code at most 15 characters; authentication templates must go to a phone number, and a BSUID gives error 131062 (R137, R139). The page also says to start a handshake first. That applies to app-based one-tap and zero-tap buttons and is not used by a copy-code template (our reading). |

## 7. Web Cryptography API (allowed source §1.4, published standard)

| URL                                   | sha256                                                             | What was taken                                                                                                 |
| ------------------------------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------- |
| <https://www.w3.org/TR/WebCryptoAPI/> | `9af25a5b64401d444a1f20db8d3051bb7195f2387cdfb8dca57eb9c551126937` | `SubtleCrypto.digest` supports SHA-256. The interface is limited to secure contexts (`[SecureContext]`) (R82). |

## 8. Repository documents

- `specs/office-tools-survey.md` (PR #226): §1.1 (G3, G5–G7, G9–G11), §1.3 (Dominican
  law and the lawyer list), §6 row T4.
- `specs/crm_lead_suggestion.md` section B: the pattern of legal choices with sources
  and a history of decisions. We reused the pattern, not its content.
- `standards/clean-room.md`, `standards/naming.md`, `standards/testing.md`,
  `specs/_template.md`.
