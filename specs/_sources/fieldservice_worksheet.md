# Sources: fieldservice_worksheet and fieldservice_worker_day

Spec: `specs/fieldservice_worksheet.md` (modules `fieldservice_worksheet` and
`fieldservice_worker_day`). Spec session `5df6da10-25ab-4075-bcdb-7962da07aa6d`,
2026-12-31. Every source below was read on 2026-12-31 (UTC) by this session; no helper
session was used.

**Hashes.** Each hash is the sha256 of the bytes fetched:

- for git files, the file at the stated commit;
- for Community files, the file in the CI image (`/opt/odoo`, Odoo 19.0);
- for web pages and API answers, the bytes as served. Pages are dynamic and their hashes
  will not reproduce; they are recorded for completeness.

**What was copied.** Nothing was copied word for word into the spec except: module,
model, field, method, group, record and route names of OCA and Community code (so the
implementer can find them); the URL format of Google Maps directions links and the
`geo:` and `tel:` URI forms; Spanish defined terms and article numbers of the law. Every
Spanish text in the spec (labels, messages, notices, the signature statement) is our own
wording.

**Clean-room notes.**

- No Odoo Enterprise source, package, instance, trial or screenshot was opened or
  searched for.
- Odoo's public 19.0 user documentation (§1) was read only for _what the worksheet
  feature does_. No sentence, label, screen or example was reused, and the spec's design
  (fixed question kinds, choice by type and category, completion blockers, the phone
  screen and its offline behaviour) is our own.
- Forbidden material encountered: none.
- Pages that answered HTTP 403, where we stopped and did not look for another copy: the
  DGII copies of Ley 126-02 and Ley 11-92 (§3).

## 1. Odoo public user documentation (allowed source §1.1)

Read from the public documentation's source, `https://github.com/odoo/documentation`,
commit `2388a413179adbe2b36eebf8f63dd82d44a53a28` (branch `19.0`, the commit the
services survey read), fetched as raw files from `raw.githubusercontent.com`. CC-BY-SA.
Used for features only. The file list of the folder was read through the public GitHub
contents API (dynamic, no hash).

| File (under `content/applications/`)        | sha256                                                             | What was taken (in our words)                                                                                                                                     |
| ------------------------------------------- | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `services/field_service/worksheets.rst`     | `846cbe5857fc46e8d76309200bdd7ff9682904576b0bac647528d07cd9acb271` | That a field service product can offer worksheet templates per kind of job, filled on site, with fields that must be filled (spec §0.3). Same hash as the survey. |
| `services/field_service/creating_tasks.rst` | `4a42ed90b5d6ff0b7cda62ae63447370e8965c07304dcd699b018951d1197148` | Background only: jobs come from sales, tickets or by hand. Nothing used beyond the survey. Same hash as the survey.                                               |

## 2. OCA source (allowed source §1.3)

### 2.1 OCA/field-service, branch 19.0

`https://github.com/OCA/field-service`, commit
`a24a071f83b13836d6a150d39c5ef873fa4099b2` (2026-12-09), shallow clone into a scratch
folder outside the repository. AGPL-3. Only read; nothing was run.

| File                                                     | sha256                                                             | What was taken (spec §0.1)                                                                                                               |
| -------------------------------------------------------- | ------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `fieldservice/__manifest__.py`                           | `3c258152c8c8a19c0240c92b8fb82fa1f99a0284777950d47a6c4dfc8d042312` | Version 19.0.1.5.1, licence AGPL-3, depends.                                                                                             |
| `fieldservice/models/fsm_order.py`                       | `0467266c0f006b97d6269900f08f398d5ba45fa5c47e4c393ca567a235c405e8` | Order fields, `action_complete()` with `bypass_order_completed_stage`, the `write()` refusal, signature fields, `sequence` (F1–F3, R24). |
| `fieldservice/models/fsm_stage.py`                       | `ca56a1cd04e910abec6552c8c28efedc2491ea42239255be0b2ef2506b1fe8cf` | `is_closed`, `require_signature` on stages (F1, R17).                                                                                    |
| `fieldservice/models/fsm_template.py`                    | `6709a2bf5976443c2ba5319f8d19a82fb1f9a73c192fa091fcde51b9b3f14962` | Order template fields (F4, R11).                                                                                                         |
| `fieldservice/models/fsm_order_type.py`                  | `1eac996664758ee0747a96b774716dd6095e2421a4c20932408f39c115589b19` | Order type has only a name and an internal type (F4).                                                                                    |
| `fieldservice/models/fsm_category.py`                    | `feb98130d9f37f67dafc02c6049243e6c7ef5c6da12db463c8654952a663049e` | Categories (R5, R12).                                                                                                                    |
| `fieldservice/models/fsm_person.py`                      | `aa7dcf01c411a8c387a3443fcce9f9e3dcacf90642982877e7a5d795bb1d1126` | Worker `_inherits` `res.partner`; no user field (F6, R37).                                                                               |
| `fieldservice/models/fsm_location.py`                    | `8d0921d3d7421cbd93c7c5c3ce64db92a775f160cc763821de9a4bfa98288b0e` | Location `_inherits` `res.partner`; directions text (F8, R50).                                                                           |
| `fieldservice/security/res_groups.xml`                   | `8c7dff68ffcf7ad48f9a9b7adcc32b390677566b1b75832cde070bca0351ff25` | The four groups and their implications (F5, R36).                                                                                        |
| `fieldservice/security/ir_rule.xml`                      | `64bd41db7aef7c7480806ef2c7a6a371047359e2c48980f6fd5d0d13f4899457` | `fsm_order_own_rule` filters by company only; `fsm_order_user` is `[(1, '=', 1)]` (F5, R38).                                             |
| `fieldservice/security/ir.model.access.csv`              | `904057f70bb7c4ee306be45bc69f063b281572a72a4e55ca9374f0b4ad9dcd16` | Order access per group (R38).                                                                                                            |
| `fieldservice/views/fsm_order.xml`                       | `b9309cf3c774547221aad65d5168588191aa5c8c6d01a097044755dd20ed42ed` | "My Orders" filter through `person_id.partner_id.user_ids` (F6); Complete and Sign buttons.                                              |
| `fieldservice/wizard/fsm_order_sign_wizard.py`           | `733d7b7eee94aca380ac1af85161f11087a6d3adb7598864af5010973af61f0f` | What the sign wizard writes and posts (F3, R72).                                                                                         |
| `fieldservice/report/fsm_order_report_template.xml`      | `4f471a45453ebcf81d8c4c74850b9b797d4cb4d3ad9d9e35f3d167b9e8e8ead2` | Report template id and its content (F7, R27).                                                                                            |
| `fieldservice/data/fsm_stage.xml`                        | `dc04c0a84b40f68cd551c991c7e18ef1d9076fb5247b1ad9746867b36f398186` | Shipped stages New, Completed, Cancelled; no "in progress" stage (R57).                                                                  |
| `fieldservice_sign/models/fsm_order.py`                  | `5e5c8d09eab4b4964deeb29f189db55296ad82a022e6ac418a3276d96f765352` | `_check_signature_requirements_before_complete()` and its conditions (F9, R75).                                                          |
| `fieldservice_sign/models/res_company.py`                | `74f88515eca71a8c0fdce35eb182698142f4dc3478cd5bc883072c7544f45124` | Company flags of signature capture and requirement (F9, R68).                                                                            |
| `fieldservice_activity/models/fsm_order.py`              | `88c3bcdacc53c8a0a80f27498ad94e13568720ec58c6d542d69cd8936c264c3d` | Required activities block `action_complete()` (F12).                                                                                     |
| `fieldservice_activity/models/fsm_activity.py`           | `2577a68a8d6c252cac443c43e7197dceea30b1d31675c6157609f1c6693ef08d` | Activity states (F12).                                                                                                                   |
| `fieldservice_route/models/fsm_order.py`                 | `926a8fb3af9402314bd7073ab4e872c54635c45157e3bdd9702edb3b788c5659` | `dayroute_id`, `_tz_name_for_route_day()` (F11, R1).                                                                                     |
| `fieldservice_route/models/fsm_route_dayroute.py`        | `564f03441cfc5c1e9c7c9303ad04f8ae52bab31dc63ec93e5dc15f1853990aba` | Day routes have orders but no sequence of their own (F11, R45).                                                                          |
| `fieldservice_timesheet/__manifest__.py`                 | `b05b2978309f2577f3ae913cf7df56e4ca4e5abd52b1eb6f5c8bb5d4f069404e` | Depends on `hr_timesheet` and `fieldservice_project` (F10).                                                                              |
| `fieldservice_timesheet/models/fsm_order.py`             | `c2357084ad4ddc0262fcc8ecdaebfda777ae3cc0c75d47de15774e3fc4661f07` | `timesheet_ids` on the order (F10).                                                                                                      |
| `fieldservice_timesheet/models/hr_timesheet.py`          | `65f76346268c62d015bb69903311f8befc9d47d6c4f4691cb8fc955a0078f9cf` | `account.analytic.line.fsm_order_id` (F10, R61).                                                                                         |
| `fieldservice_timesheet/views/fsm_order.xml`             | `cb79f666ae48633025abe1fdc908054f32d9c79755dbc94c4fe1625e25b0af77` | The timesheet tab needs `project_id` (F10, R62).                                                                                         |
| `fieldservice_project/models/fsm_order.py`               | `a36116673dc5312f758b3d578307017f8cdce7b90662cf13e3acc2932055654b` | `project_id`, `project_task_id` on the order (R61).                                                                                      |
| `fieldservice_stage_validation/models/validate_utils.py` | `c978a68ad6c201e58a2ea54027750a5f04d362c9aea2d30823b87ca76bd77e78` | Stage field validation (F13).                                                                                                            |
| `fieldservice_stock/models/fsm_order.py`                 | `dac19fe03b6e99e53819d19752781e869dec4ee8fe9769a41705c6099fdb8193` | Pickings and moves linked to orders; no material lines (F14).                                                                            |

### 2.2 OCA/field-service open pull requests

Listed through `https://api.github.com/repos/OCA/field-service/pulls?state=open`
(unauthenticated, dynamic, no hash). Only titles and descriptions were read, not diffs.

| PR    | Base | Head commit                                | Updated    | What was taken                                                                                    |
| ----- | ---- | ------------------------------------------ | ---------- | ------------------------------------------------------------------------------------------------- |
| #1748 | 19.0 | `3960e7182735e8575ed6c8d01493e5d67fc49fdb` | 2026-12-14 | Material lines on the order that create draft delivery moves; not merged (F14, R67, Q1).          |
| #1746 | 19.0 | `f4aeb750d9a0921af815abcc7d1ccbbadb7fdc2b` | 2026-12-14 | A worker type (employee or external); not merged, not relied on (F15).                            |
| #1751 | 19.0 | `415a262206d87f86bdbc7c1c085c83a7de94841c` | 2026-12-14 | Timesheets for employee workers, depends on #1746; not merged, not relied on (F15, R62).          |
| #1747 | 19.0 | `2219f803a4f2ff1ec2193d4d50d2932718c8faa9` | 2026-12-14 | Lets portal and "own" users read their own signature requests; background for R38. Not relied on. |

Other 19.0 titles seen in the same list (geoengine, Google Maps, recurring, activity
fixes) were not relevant.

## 3. Dominican law (allowed source §1.4)

Text was extracted locally with `pdfminer.six` (MIT), installed in a scratch virtual
environment outside the repository. Everything in the spec is paraphrased. **This is not
legal advice.**

| #   | Document                                         | URL                                                                                                                                              | sha256                                                             | What was taken (spec §2.1, sections H and H2)                                                                                                                                                                                                                                              |
| --- | ------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 3.1 | Ley 172-13 (INDOTEL copy)                        | <https://indotel.gob.do/wp-content/uploads/2025/04/Ley-172-13-Sobre-proteccion-de-Datos-personales.pdf>                                          | `4a220b2750e926759ff6160496c4e6956f6d107a0d1925ac95f526232bc0d816` | Arts. 1–2 (scope), 4.4, 5.2(a), 5.3, 5.4, 5.5, 5.6, 5.8, 27 (labour, commercial or contractual relationship item, numbered 4) (§2.1 points 1–5; L1 custom option, L2, L3; §2.2). Same hash as the repository's earlier reading in `specs/_sources/sign_oca_workflow.md` §3.5.              |
| 3.2 | Ley 11-92, Código Tributario (DGII consolidated) | <https://dgii.gov.do/legislacion/leyesTributarias/Documents/Codigo%20Tributario%20y%20Leyes%20que%20lo%20modifican%20y%20complementan/11-92.pdf> | — (HTTP 403, an HTML "Acceso Denegado" page of 6153 bytes)         | **Not read in this session.** We stopped. Art. 50(h) as amended by Ley 495-06 is cited from `specs/_sources/sign_oca_workflow.md` §3.7 (another session's reading, hash `6f8ad483da5a46eb4421739758a7790221bfbf45bed0c3b7e09bdbd7bfd2c11e` there) for L1's `10` option (§2.1 point 6, Q6). |
| 3.3 | Ley 126-02 (DGII copy)                           | <https://dgii.gov.do/legislacion/leyesTributarias/Documents/Otras%20Leyes%20de%20Inter%C3%A9s/126-02.pdf>                                        | — (HTTP 403, same page)                                            | **Not read.** We stopped. Nothing in this spec relies on it; the spec makes no claim about the legal effect of the on-site signature (§2.2).                                                                                                                                               |

## 4. Published standards and public API documentation (allowed source §1.4)

| Source                                                                                                                       | sha256                                                             | What was taken                                                                                                                                         |
| ---------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Google Maps URLs, "Get started", <https://developers.google.com/maps/documentation/urls/get-started>                         | `f0f5b8b4729e72988e7182aaf07bc9d44427705348517787d4623b4d387e4d98` | The directions link `https://www.google.com/maps/dir/?api=1&destination=…`; `api=1` is required; destination as coordinates or URL-encoded text (R48). |
| RFC 5870, "A Uniform Resource Identifier for Geographic Locations ('geo' URI)", <https://www.rfc-editor.org/rfc/rfc5870.txt> | `a3bf93084c422508bbf64976e9adee1eae88d688a2e7f7fc3a531aa44ceb3bb1` | The form `geo:<lat>,<lon>` (R48).                                                                                                                      |
| RFC 3966, "The tel URI for Telephone Numbers", <https://www.rfc-editor.org/rfc/rfc3966.txt>                                  | `38d9aeec48d7f07120bd603f70b2da478218ffd3356eb362a651a31d0ff816bd` | The `tel:` link form; visual separators may be dropped (R49).                                                                                          |
| Web platform APIs (IndexedDB, Service Worker, Web Crypto, Geolocation, Storage): general knowledge, not fetched              | —                                                                  | The browser features the day screen uses (section P, Integrations).                                                                                    |

## 5. Name checks

- The PyPI JSON API `https://pypi.org/pypi/odoo-addon-<name>/json` answered HTTP 404 for
  `fieldservice-worksheet` and `fieldservice-worker-day` (dynamic, no hash).
- The root folders of OCA/field-service branches 16.0, 17.0, 18.0 and 19.0, listed
  through the public GitHub contents API, contain no module whose name includes
  `worksheet`, `day`, `mobile` or `survey` (`fieldservice_survey` exists only on 14.0
  and older, as the survey found).

## 6. Odoo Community 19.0 (allowed source §1.3)

These are the CI image's files. LGPL-3.

| File                                                         | sha256                                                             | What was taken                                                                                  |
| ------------------------------------------------------------ | ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------- |
| `addons/web/static/src/service_worker.js`                    | `a803396fa7d7b8af95225472eb7b30e7f60cace2745c0486b81c0b120101ff80` | What Community's service worker caches and its offline page (C1, R99).                          |
| `addons/web/static/src/webclient/webclient.js`               | `124f6da103aabc7f5e395a850075bc0b56c04c48f010591486b326f07045a8c2` | The service worker is registered with scope `/odoo` (C1).                                       |
| `addons/web/controllers/webmanifest.py`                      | `75b7dc2a8a5aadcf72bee2cea1e1e3bdf7f0536b3b593c9b89885d7be1acc3a3` | Scoped app manifest and install routes (C2, R100).                                              |
| `addons/web/static/src/core/utils/indexed_db.js`             | `3e61c8333c901a5afb51ae036d762d6767040ebe4e1d79ab1785d76e32d1d96d` | The `IndexedDB` helper and its quota error (C3, R79, R81).                                      |
| `addons/web/static/src/core/utils/files.js`                  | `94139a38b09da0f73c71668fc15e880b7df9ed9dae5d1fba72569a94444b86cc` | `resizeBlobImg()` (C4, R96).                                                                    |
| `addons/web/static/src/core/signature/name_and_signature.js` | `91285f7413a5c3aa9454a1f82ff7b6f3a98ec10ce06fc7f76cfea12074d4436d` | The drawing pad component (C5, R70).                                                            |
| `odoo/tests/common.py`                                       | `91b42a1ae7468b3dd3bc7820ebacd6fdf51ca3aea27524fa5c049cf115cc3f92` | `HttpCase.browser_size`, `touch_enabled`, device emulation (C6, tours).                         |
| `addons/pos_self_order/tests/self_order_common_test.py`      | `6cef34bbe9bbe5fa698208457b21baae53e8ee999733d19ab33c0d3fbdb2a946` | Community's phone tours use `375x667` (C6).                                                     |
| `addons/hr_timesheet/models/hr_timesheet.py`                 | `2583c2e701e5ba4ccbbb211947874b66ec81be5bf1cc43ddccefdcfa14e94584` | Timesheet line fields and the employee lookup per company (C7, R61).                            |
| `addons/product/models/product_template.py`                  | `65ed4f6f57299c14eb9a4e4045f286e65780914307f61605e52287e7e2038de7` | Product types `consu`, `service`, `combo` (C8, R65).                                            |
| `addons/base_geolocalize/models/res_partner.py`              | `7826d5574d1d1d5559af66539f99362ca4b1d9ae21cf4ede20148ac750614a0e` | `partner_latitude`, `partner_longitude` default 0.0 (F8, R48).                                  |
| `odoo/addons/base/models/ir_module.py`                       | `78806c723d5a8e59e7ae5e266915bf5053168fb768a26e41367e20785dc7ccc3` | `button_upgrade()` also marks installed modules that depend on the upgraded one (R38, test 21). |

## 7. Repository documents

- `specs/services-survey.md` (§2.1 F6, F8, F11; §5.1; §7 V4, V5; open questions Q3, Q4)
  and its sources file (the documentation commit and hashes, the OCA commit).
- `specs/sign_oca_workflow.md` section L and its sources §3: the pattern of legal
  choices with sources and a history of decisions (reused as a pattern, not its
  content), and the earlier reading of Ley 11-92 (§3.2 above).
- `standards/clean-room.md`, `standards/naming.md`, `standards/testing.md`,
  `standards/licences.md`, `specs/_template.md`.
