---
module: fieldservice_worksheet, fieldservice_worker_day
status: ready
spec_session: 5df6da10-25ab-4075-bcdb-7962da07aa6d
date: 2026-12-31
---

# Field service worksheets and the technician's day on a phone

## Purpose

A Dominican company that installs, repairs or maintains equipment at its customers'
sites sends technicians out every day. The office needs each job to be reported the same
way (checks, readings, photos), needs to know that nothing required was skipped before a
job is closed, and needs the customer's signature on what was done. The technician needs
one screen on a phone, used with one hand, often with a weak or no mobile signal, that
shows only their own jobs for the day and never loses what they typed, photographed or
had signed.

Users: the **field service manager**, who designs worksheet templates and makes the
legal choices; the **dispatcher** (office), who assigns jobs and checks why a job is not
complete; the **technician**, who works from the phone screen; the **customer's
representative**, who signs on the technician's phone.

This spec covers issue #302: items V4 (`fieldservice_worksheet`) and V5
(`fieldservice_worker_day`) of `specs/services-survey.md` §7. Both extend OCA's
`fieldservice` (19.0, released). "(our design)" marks behaviour that no source
prescribes and that this spec chose. "**OCA**" marks behaviour that the OCA modules
already have at the commit read (sources §2) and that our modules rely on. Where a legal
rule is open to interpretation the spec gives a **legal choice** (sections H and H2)
with neutral options and their sources; the business chooses, and the module records who
chose and when. **Nothing in this spec is legal advice.**

### Terms used in this spec

| Term                  | Meaning                                                                                                                                                                               |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Order                 | One `fsm.order` (**OCA**): a job at a location, assigned to a worker.                                                                                                                 |
| Worker                | One `fsm.person` (**OCA**): a contact who does field work. It `_inherits` `res.partner`.                                                                                              |
| Technician            | An internal user in our group «Técnico de campo» (R36) whose partner is the partner of a worker.                                                                                      |
| Own order             | An order whose `person_id` or one of whose `person_ids` is a worker linked to the user (R37).                                                                                         |
| Worksheet template    | Our model: a named, ordered list of questions for one kind of job (section B).                                                                                                        |
| Question              | One line of a worksheet template, of one of six fixed kinds (R6).                                                                                                                     |
| Worksheet             | Our model: the copy of a template attached to one order, with its answers (section C).                                                                                                |
| Line                  | One question copied into a worksheet, with its answer.                                                                                                                                |
| Blocker               | A reason why an order cannot be completed yet, with a Spanish message (section E).                                                                                                    |
| Day screen            | The phone page `/mi-dia` of `fieldservice_worker_day` (sections J–N).                                                                                                                 |
| Device store          | The browser's IndexedDB database the day screen keeps on the phone (section P).                                                                                                       |
| Change                | One thing the technician did on the phone (an answer, a timer tap, a material, a photo, a signature, a completion), kept in the device store and sent to the server once (section P). |
| Outbox                | The ordered list of changes in the device store not yet confirmed by the server.                                                                                                      |
| Snapshot              | The data of the technician's day as last downloaded from the server (R44, R92).                                                                                                       |
| Offset                | Server time minus phone time, measured at each sending (R60).                                                                                                                         |
| Legal choice          | One of the settings L1–L3 of sections H and H2. No default; who chose and when is kept.                                                                                               |
| C, ANA, O1, WT, Q1, … | The common test data of the acceptance tests.                                                                                                                                         |

---

## 0. What exists today (checked on 2026-12-31)

### 0.1 OCA `field-service` 19.0 (AGPL-3)

Read at commit `a24a071f83b13836d6a150d39c5ef873fa4099b2` (2026-12-09), the same commit
as the services survey (sources §2). Facts this spec builds on:

| #   | Fact (checked in code)                                                                                                                                                                                                                                                                      | Consequence for this spec                                                                 |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| F1  | `fsm.order` has `stage_id`, `is_closed` (related to the stage), `type` (`fsm.order.type`), `category_ids`, `template_id` (`fsm.template`), `person_id`, `person_ids`, `scheduled_date_start`, `date_start`, `date_end`, `todo` (instructions), `resolution`, `location_id`, `company_id`.   | Our fields and rules attach to these.                                                     |
| F2  | Completion is `action_complete()`, which writes the stage `fieldservice.fsm_stage_completed` with the context key `bypass_order_completed_stage`. `write()` refuses that stage without the key («Cannot move to completed from Kanban»).                                                    | Our completion check hooks both `action_complete()` and `write()` (R24).                  |
| F3  | The order has `signature`, `signed_by`, `signed_on`, and a wizard `fsm.order.sign.wizard` that writes them and posts the image in the chatter.                                                                                                                                              | The phone signature writes the same three fields (R72).                                   |
| F4  | `fsm.template` (order template) has `instructions`, `category_ids`, `duration`, `type_id`, `team_id`. `fsm.order.type` has only `name` and `internal_type`.                                                                                                                                 | R11 adds a worksheet template to the order template; R12 chooses by type and category.    |
| F5  | Groups: `group_fsm_user_own` «User (only own documents)», `group_fsm_user`, `group_fsm_dispatcher`, `group_fsm_manager`. The record rule `fieldservice.fsm_order_own_rule` of `group_fsm_user_own` filters **only by company**, not by worker; `group_fsm_user` has a rule `[(1, '=', 1)]`. | A user of the "own" group sees every order of the company today. R38 fixes that.          |
| F6  | Users are linked to workers only through the partner: the "My Orders" filter is `person_id.partner_id.user_ids = uid`.                                                                                                                                                                      | R37 uses the same link.                                                                   |
| F7  | The order report `fieldservice.report_fsm_order_document` prints name, template, assignee, description, instructions and resolution.                                                                                                                                                        | R27 adds the worksheet to it.                                                             |
| F8  | `fsm.location` `_inherits` `res.partner`; with Community `base_geolocalize` it has `partner_latitude`, `partner_longitude` (0.0 when unknown) and `phone`.                                                                                                                                  | Directions and call links (R48, R49).                                                     |
| F9  | `fieldservice_sign`: company flags `fsm_signature_capture`, `fsm_require_signature_to_complete`, `fsm_document_signing`, `fsm_require_document_signed_to_complete`; `action_complete()` raises if a required signature or signed document is missing.                                       | The phone shows the signature step when capture is on (R68); R75 lists these as blockers. |
| F10 | `fieldservice_timesheet`: `account.analytic.line.fsm_order_id`; the timesheet tab needs `project_id` on the order (`fieldservice_project`).                                                                                                                                                 | Time from the phone becomes timesheet lines only when the order has a project (R61, R62). |
| F11 | `fieldservice_route`: day routes (`fsm.route.dayroute`) group orders per worker and date; it has no order sequence inside a day route. `_tz_name_for_route_day()` picks the worker's time zone (partner, then calendar, then user, then UTC).                                               | Route order is by scheduled start (R45); "today" uses that time-zone rule (R1).           |
| F12 | `fieldservice_activity`: a checklist per order template; required items block `action_complete()`.                                                                                                                                                                                          | Not a dependency. Its check still runs when installed (R77).                              |
| F13 | `fieldservice_stage_validation`: a stage can require order fields to be set.                                                                                                                                                                                                                | Not a dependency; unaffected.                                                             |
| F14 | No released 19.0 module records **materials used** on the order; PR #1748 (open, 2026-12-14) proposes material lines that create deliveries.                                                                                                                                                | R65–R67 record materials ourselves, without stock moves (Q1).                             |
| F15 | Open PRs #1746 (worker type employee/external) and #1751 (timesheets for employee workers) are not merged.                                                                                                                                                                                  | Not relied on. R62 handles a worker without an employee.                                  |

### 0.2 Odoo Community 19.0 (LGPL-3)

| #   | Fact (checked in the CI image, `/opt/odoo`)                                                                                                             | Use                                   |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------- |
| C1  | `web` registers a service worker `/web/service-worker.js` with scope `/odoo` only, and serves an offline page `/odoo/offline`.                          | Our page lives outside `/odoo` (R99). |
| C2  | `web` serves installable app manifests for any path: `/web/manifest.scoped_app_manifest?app_id=…&path=…&app_name=…` and the install page `/scoped_app`. | R100.                                 |
| C3  | `web/static/src/core/utils/indexed_db.js` exports an `IndexedDB` helper class (read, write, invalidate, quota error `IDBQuotaExceededError`).           | The device store may use it (R79).    |
| C4  | `web/static/src/core/utils/files.js` exports `resizeBlobImg(blob, {width, height})`, which redraws an image on a canvas.                                | Photo resizing (R96).                 |
| C5  | `web/static/src/core/signature/name_and_signature.js` is the drawing pad component Community uses for signatures.                                       | The phone signature pad (R70).        |
| C6  | `odoo/tests/common.py`: `HttpCase` has `browser_size` (default `1366x768`) and `touch_enabled`; Community's own phone tours use `375x667`.              | Phone-sized tours (acceptance tests). |
| C7  | `hr_timesheet`: `account.analytic.line` with `employee_id`, `project_id`, `task_id`, `unit_amount`, `date`, `name`.                                     | R61.                                  |
| C8  | `product`: product `type` `consu` (goods), `service`, `combo`.                                                                                          | R65.                                  |

### 0.3 Public documentation (features only)

Odoo's public 19.0 user documentation describes worksheets as templates per kind of job,
filled on site, with fields that must be filled (sources §1). That is the feature this
spec covers. Our design differs on purpose: a **fixed set of question kinds** instead of
a form designer, templates chosen **by order type, category or order template**, and
required answers that **block completion** of the job rather than saving of the form.

---

## 1. Modules, steps and what can run at the same time

| Module                    | What it does                                                                                                                                                                    | `depends`                                                                                           |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| `fieldservice_worksheet`  | Worksheet templates and questions, the worksheet on each order, answers in the back office, completion blockers and the «Pendiente para completar» box, report, retention (L1). | `fieldservice`                                                                                      |
| `fieldservice_worker_day` | The technician group and own-order rule, the phone day screen, its device store and sending protocol, timer and timesheets, materials, on-site signature, legal choices L2–L3.  | `fieldservice_worksheet`, `fieldservice_route`, `fieldservice_sign`, `fieldservice_timesheet`, `hr` |

Common facts for both modules:

- Version `19.0.1.0.0`, licence **AGPL-3** (they extend AGPL-3 models of OCA's
  `fieldservice`; no OCA code is copied; `standards/licences.md`), author
  `"open-erp-suite contributors"`, `development_status` `"Alpha"`, `readme/` with
  DESCRIPTION.md, USAGE.md, CONTRIBUTORS.md and CONFIGURE.md, tests in `tests/`,
  `CLEANROOM.md` naming this spec.
- No new Python library. No new JavaScript library: the day screen uses Community's OWL,
  `@web/core` utilities (C3–C5) and browser APIs (IndexedDB, Service Worker,
  `crypto.subtle`, `crypto.randomUUID`, Geolocation, `navigator.storage`).
- Names follow `standards/naming.md`: no "Odoo", no Enterprise app name; `fieldservice_`
  is OCA's prefix. Neither name exists in OCA `field-service` 16.0–19.0 nor on PyPI
  (sources §5). `docs/module-names.md` gets one line per module in the implementation
  PRs.
- Every user-visible string is ours, translatable, with a Spanish (`es`) translation in
  `i18n/es.po`. The Spanish texts in this spec are the ones to ship; the English source
  strings are the implementer's. The day screen is shown in Spanish whatever the user's
  language when no translation exists (our design: the technicians of the target
  businesses read Spanish).
- Tests never open a network connection. Maps and telephone links are only built as
  text; nothing calls a map service.

**Issues and parallel work** (our design). Each line can be one issue:

1. **I1 — worksheets** (`fieldservice_worksheet`, sections A–H for L1, R1–R35, tests
   1–19 and tour 60). **First**: I2 and I3 use its models.
2. **I2 — day server** (`fieldservice_worker_day` models, rules, controllers, settings
   L2–L3; sections H2, I, L–O server side, P server side (R85–R88, R95, R101), Q; tests
   20–45 and back-office tour 59). Needs I1 merged.
3. **I3 — day screen** (`fieldservice_worker_day` `static/`, service worker, device
   store; sections J, K, N–P client side; tests 46–48 and tours 50–58). It may start
   **at the same time as I2**, against the API contract of section R with a fake server
   in its JavaScript unit tests; it merges after I2 and adds the tours, which need both.

I1 can itself start at once. Nothing else in this repository has to change first.

---

## 2. The legal position, and what the modules say about it

### 2.1 What the official texts say (facts, paraphrased; sources §3)

1. Ley 172-13 applies to personal data in any data bank that allows processing, public
   or private (arts. 1–2). The name, identity number, image and location of a technician
   or of a customer's representative are personal data in our reading.
2. Data collected must be true, adequate and relevant to the purpose (art. 5.2.a), and
   only collected when adequate, relevant and **not excessive** for explicit and
   legitimate purposes (art. 5.8).
3. Processing needs the free, express and informed consent of the person, given in
   writing or an equivalent (art. 5.4), after being told the purpose, the recipients and
   the rights of access, correction and deletion (art. 5.3).
4. Consent is **not** needed when the data come from a commercial, **labour** or
   contractual relationship and are necessary for it (art. 27, item on commercial,
   labour or contractual relationships, numbered 4 in the law's list).
5. The keeper of the data must take technical and organisational measures against
   alteration, loss and unauthorised access (art. 5.5), and keep them secret (art. 5.6).
6. The minimum period to keep documents about a taxpayer's operations: Ley 11-92 art.
   50(h), as amended by Ley 495-06, sets ten years for any physical or electronic
   document about the operations. **This session could not re-read that text** (the DGII
   server answered HTTP 403); the fact is taken from this repository's earlier reading,
   recorded in `specs/_sources/sign_oca_workflow.md` §3.7 (sources §3).

Points 2–4 pull in different directions for a technician's location and for a signer's
identity number: whether they are necessary for the job (no consent needed) or excessive
(not to be collected) is a matter of interpretation. Point 6 is clear for tax documents,
but whether a worksheet is such a document depends on the business. Hence legal choices
L1–L3 (sections H and H2). No tax rule applies otherwise: neither module creates an
invoice, a fiscal receipt or an e-CF.

### 2.2 Rules built in (not choices)

- **No continuous tracking.** The day screen never reads the phone's location except at
  the two moments of L2, and never in the background (R105). Our reading of art. 5.8; no
  option enables tracking.
- **Photos carry no location.** Photos are re-encoded on the phone before they are kept,
  which drops their embedded metadata, including GPS position (R96). Art. 5.8.
- **Photo notice.** Above each photo question the screen shows the company's editable
  notice, by default «Fotografíe solo el equipo y el trabajo realizado. Evite que
  aparezcan personas o documentos personales.» (R52; our design, art. 5.8).
- **Device data are removed** when the technician signs out with nothing left to send
  (R91). Art. 5.5.
- **No claim of legal effect.** Neither the screen nor the report says that the on-site
  signature has any particular legal value. The report prints the facts only (R27, R72).

---

## Behaviour

### A. General

- **R1. "Today".** The technician's today is the local date, in the time zone that
  `fieldservice_route`'s `_tz_name_for_route_day(person=<worker>)` returns for the
  technician's worker (F11). All times shown on the day screen and in Spanish messages
  are in that time zone; the back office shows times in the user's time zone, as
  Community does. All times are stored in UTC.
- **R2. Formats.** Dates on the day screen and in messages are `DD/MM/AAAA`, times
  `HH:MM` (24 h). Numbers use a dot for decimals (our design; the format of Dominican
  official forms).
- **R3. Spanish.** Every string the technician, dispatcher, manager or signer sees is
  given in Spanish in this spec, or is a field label the implementer writes in English
  with a Spanish translation. Messages with a count use the singular when the count is 1
  («1 cambio sin enviar», «1 foto»); the plural forms are the ones written here.

### B. Worksheet templates (`fieldservice_worksheet`)

- **R4. Where.** Menu Servicio de campo > Configuración > «Plantillas de hoja de
  trabajo». Managers (`group_fsm_manager`) create, edit and archive; dispatchers read.
- **R5. Template fields.** «Nombre» (required, up to 100 characters), «Activa»,
  «Compañía» (required, default the current company; our design: one company per
  template keeps the legal choice of R9 unambiguous), «Secuencia» (integer, default 10),
  «Tipos de orden» (many order types), «Categorías» (many order categories), «Preguntas»
  (ordered lines), «Notas internas».
- **R6. Question kinds (fixed).** Exactly six:

  | Value     | Label (es)     | Answer                                   |
  | --------- | -------------- | ---------------------------------------- |
  | `section` | «Sección»      | none: a heading                          |
  | `yes_no`  | «Sí / No»      | yes, no, or no answer                    |
  | `number`  | «Número»       | a decimal number or no answer            |
  | `text`    | «Texto»        | free text or no answer                   |
  | `choice`  | «Opción única» | one option of the question, or no answer |
  | `photo`   | «Fotos»        | zero or more photos                      |

  The module creates no database field or view per question and evaluates no code or
  expression from a template (our design: no form designer, survey §7 V4 risk).

- **R7. Question settings and checks.** Every question has «Pregunta» (required, up to
  200 characters), «Ayuda» (optional, up to 500), «Obligatoria» (not for `section`),
  and:
  - `number`: «Mínimo» and «Máximo» (optional), «Decimales» (0–3, default 0), «Unidad»
    (optional, up to 20). If both limits are set and Mínimo > Máximo: «El mínimo no
    puede ser mayor que el máximo.»
  - `text`: «Longitud máxima» (1–2000, default 500).
  - `choice`: options, each with a label of up to 100 characters. Fewer than two
    options, or two options with the same label (ignoring case and surrounding spaces):
    «Una pregunta de opción única necesita al menos dos opciones distintas.»
  - `photo`: «Mínimo de fotos» (1–10, default 1; used only when the question is
    required) and «Máximo de fotos» (1–10, default 3). If Mínimo > Máximo: «El mínimo de
    fotos no puede ser mayor que el máximo.»
  - A `section` marked required: «Una sección no puede ser obligatoria.»
- **R8. Conditions.** A question may have «Mostrar solo si»: an **earlier** `yes_no` or
  `choice` question of the same template and one expected value (yes, no, or one of its
  options). Otherwise: «La condición debe referirse a una pregunta anterior de tipo Sí /
  No u Opción única.» A question is **visible** when it has no condition, or when its
  source question is visible and answered with the expected value. A hidden question is
  not shown on the phone, not printed, and never a blocker. If it already had an answer,
  the answer is kept (our design: nothing entered is deleted) and comes back if the
  question becomes visible again.
- **R9. Activation gate.** A template cannot be made active while legal choice L1 of its
  company is empty: «Antes de activar plantillas, un responsable debe elegir el plazo de
  conservación en Ajustes > Servicio de campo.» New templates are created inactive.
- **R10. Templates already used.** Editing a template never changes worksheets that
  already exist (R13). A template that has been copied into any worksheet cannot be
  deleted: «Esta plantilla ya se usó en órdenes; archívela en lugar de borrarla.»
- **R11. Order templates.** OCA's order template (`fsm.template`) gets «Plantilla de
  hoja de trabajo» (optional, active templates of the same company or of none).

### C. Which worksheet an order gets

- **R12. Choice of template.** When an order is created, and when its `template_id`,
  `type` or `category_ids` change while its worksheet has no answer, the module picks:
  1. the order template's «Plantilla de hoja de trabajo», if set and active;
  2. else the active worksheet templates of the order's company whose «Tipos de orden»
     contain the order's `type`: the lowest «Secuencia», then the lowest id;
  3. else those whose «Categorías» share at least one category with the order: same
     tie-break;
  4. else none: the order has no worksheet.

  If the pick differs from the current worksheet's template (and no answer exists), the
  worksheet is replaced. If the pick is none and no answer exists, the worksheet is
  removed.

- **R13. Copy.** A worksheet copies, for each question in sequence: kind, label, help,
  required, limits, decimals, unit, maximum length, options, photo limits and condition,
  plus the template's name. Later edits of the template do not change it.
- **R14. Manual change.** Dispatchers may set or clear «Plantilla de hoja de trabajo» on
  the order while no line has an answer. When an answer exists the field is read-only
  and a write through code raises «Ya hay respuestas; no se puede cambiar la plantilla.»
  A button «Volver a copiar la plantilla» (dispatchers, only without answers) copies the
  current version again.
- **R15. Existing orders.** Orders that exist when the module is installed get no
  worksheet automatically (our design: no surprise blockers on open jobs). A dispatcher
  may set one (R14).
- **R16. One per order.** An order has at most one worksheet (database constraint).
- **R17. Closed orders.** While the order's stage is closed (`is_closed`), its answers
  cannot change: «La orden está cerrada; las respuestas no se pueden cambiar.» If the
  order is moved back to an open stage, they can again.

### D. Answering

- **R18. Back office.** The order form gets a tab «Hoja de trabajo»: the template name
  and the visible lines in sequence, with an answer widget per kind, a mark
  «Obligatoria» and the progress «%(r)s de %(t)s obligatorias respondidas». Anyone who
  may write the order may answer.
- **R19. Validation** (the same rules on the server for every channel; the phone checks
  them too, R54):
  - `yes_no`: yes, no or empty.
  - `number`: a finite number. With limits: «El valor debe estar entre %(min)s y %(max)s
    %(unidad)s.» (only one limit: «El valor debe ser al menos %(min)s %(unidad)s.» / «El
    valor debe ser como máximo %(max)s %(unidad)s.»). The value is rounded half-up to
    the question's decimals **before** the limit check. «%(unidad)s» and the space
    before it are omitted when the question has no unit.
  - `text`: surrounding spaces removed; empty after that means no answer. Longer than
    the maximum: «El texto tiene %(n)s caracteres; el máximo es %(max)s.»
  - `choice`: the option must belong to that line, else «La opción elegida no pertenece
    a esta pregunta.»
  - `photo`: the file content (not its name) must be JPEG, PNG or WebP: «Solo se aceptan
    fotos JPEG, PNG o WebP.»; at most 8 MB: «La foto supera 8 MB.»; no more than the
    maximum: «Esta pregunta admite como máximo %(max)s fotos.» Photos are stored as
    attachments of the line.
  - A line that is not visible (R8) can still be written through code, but the phone
    does not send answers for hidden lines.
- **R20. Who and when.** Each answer keeps «Respondida por» (user), «Respondida el»
  (server time) and «Origen» (`office` «Oficina» / `phone` «Teléfono»), and an integer
  version that increases on each change.
- **R21. Answer history.** Each change of an answer (including clearing it, adding or
  removing a photo) adds a row to «Historial de respuestas» on the order: question, old
  value as text, new value as text, user, time, origin. Read-only for everyone.
- **R22. Clearing.** A required answer may be cleared while the order is open; it
  becomes a blocker again.

### E. Completion blockers and «Pendiente para completar»

- **R23. Blockers.** `fsm.order._fsm_completion_blockers()` returns an ordered list of
  `(code, message)`. Other modules extend it. `fieldservice_worksheet` adds, for each
  visible required line in sequence:
  - not `photo`, no answer: `worksheet_missing` «Falta responder: %(pregunta)s»;
  - `photo` with fewer photos than its minimum: `worksheet_photos` «%(pregunta)s: tiene
    %(n)s de %(min)s fotos obligatorias.»
- **R24. Completion refused.** `action_complete()` and any `write()` that moves an order
  into `fieldservice.fsm_stage_completed` (F2) raise, when the list is not empty:

  «No se puede completar %(orden)s:» followed by one line «- %(mensaje)s» per blocker,
  at most 10, then «- y %(n)s más» if there are more.

  `fieldservice_sign` and `fieldservice_activity` keep their own checks. Because the
  module load order of `fieldservice_worksheet` and `fieldservice_sign` is not fixed,
  `fieldservice_worker_day` (which depends on both) overrides `action_complete()` once
  more and runs the full blocker list first, so the user sees the one combined Spanish
  message. Cancelling an order is never blocked by a worksheet.

- **R25. The box.** On the order form, while the order is open and the list is not
  empty, a box «Pendiente para completar» lists every blocker message, then any
  information lines other modules add (R95). A stored integer «Pendientes para
  completar» (count of blockers, not information lines) feeds a search filter «Con
  pendientes para completar» and an optional list column. It is recomputed when an
  answer, photo, worksheet, signature or stage changes.
- **R26. Kanban.** The order card shows a badge «%(n)s pendientes» when the count is
  above zero.

### F. Report

- **R27. Worksheet on the order report.** `fieldservice.report_fsm_order_document` (F7)
  gets, after the resolution, a section «Hoja de trabajo: %(plantilla)s» with the
  visible lines in sequence: sections as sub-headings; for each question its label and
  its answer: «Sí» / «No», the number with its decimals and unit (`245.5 psi`), the
  text, the option label, or the photos (at most three per row, each 6 cm wide); an
  unanswered question shows «Sin respuesta». No history, no user names. Orders without a
  worksheet print as before.
- **R28. Materials and signature on the report** are added by `fieldservice_worker_day`
  (R67, R72).

### G. Retention

- **R29. Retention date.** When an order with a worksheet is completed, the worksheet
  gets «Conservar hasta» = completion date (local) + the years of legal choice L1 of the
  order's company at that moment.
- **R30. No deletion before it.** Until that date nobody, including managers and code
  without `sudo`, can delete the worksheet, its lines, their photo attachments, the
  answer history, or (with `fieldservice_worker_day`) the order's signature records and
  materials: «Esta hoja de trabajo se conserva hasta el %(fecha)s.» The order itself is
  already protected by OCA (only orders in the default stage can be deleted).
- **R31. After the date.** Nothing is deleted automatically (our design). Managers may
  delete.

### H. Legal choices

- **R32. Where.** Servicio de campo > Configuración > Ajustes, block «Decisiones legales
  de hojas de trabajo y jornada del técnico», visible to managers only. Each choice is a
  company field with **no default**. Each option shows its label, its effect and its
  sources, in Spanish, as text. Under each choice: «Elija con el criterio de su asesor
  legal. La aplicación no decide por usted y guarda quién eligió y cuándo.»
- **R33. L1 (in `fieldservice_worksheet`). `fsm_worksheet_retention`: minimum time a
  completed worksheet, its photos and its signature are kept.** Label «Plazo mínimo de
  conservación de hojas de trabajo».

  | Value    | Label (es)                                         | Effect                                                                                                                  | Sources shown                                                                                                             |
  | -------- | -------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
  | `10`     | «10 años»                                          | Years = 10 (R29).                                                                                                       | «Ley 11-92, art. 50, literal h (modificado por la Ley 495-06): documentos relativos a las operaciones del contribuyente.» |
  | `custom` | «Otro plazo, según la norma que indique su asesor» | Two more fields become required: «Años» (integer 1–50) and «Norma que fija el plazo» (text, up to 200). Years = «Años». | «Ley 172-13, art. 5, numerales 2 y 8: datos adecuados, pertinentes y no excesivos para su finalidad.»                     |

  `custom` without both fields: «Indique los años y la norma que fija el plazo.»

- **R34. History of decisions.** Every change of L1, L2 or L3 (and of the years and norm
  of L1) creates a `fsm.legal.decision`: company, setting, old value, new value, the
  sources text shown with the new option at that moment, user, time, and an optional
  note («Nota»). Read-only for everyone, never deleted; menu Servicio de campo >
  Configuración > «Historial de decisiones legales» (managers).
- **R35. Changes apply forward.** Changing L1 changes «Conservar hasta» only for orders
  completed afterwards (our design: a shorter period chosen later must not shorten what
  was already being kept).

### I. Technician access (`fieldservice_worker_day`)

- **R36. Group.** «Técnico de campo» (privilege Servicio de campo), implying
  `fieldservice.group_fsm_user_own` and Community's timesheet user group. It gives
  access to the day screen.
- **R37. Own order.** An order is own for a user when its `person_id` or one of its
  `person_ids` is an active worker whose partner has the user among its `user_ids` (F6).
  The role is «Responsable» when through `person_id`, else «Apoyo».
- **R38. Own-order rule.** The module sets the domain of OCA's rule
  `fieldservice.fsm_order_own_rule` (F5) to: the order's company is one of the user's
  companies **and** the order is own (R37). Users with `group_fsm_user` or above still
  see every order of their companies through OCA's other rule. The worksheet, its lines,
  photos (attachments follow the line), answer history, and every model of this module
  that belongs to an order get rules for `group_fsm_user_own` with the same condition
  through their order. Because the rule is OCA's record, an upgrade of `fieldservice`
  would reset it; Odoo upgrades the modules that depend on an upgraded module in the
  same run, so our data is loaded again after it (checked by test 21). Q2 asks the
  maintainer to propose the fix upstream.
- **R39. Server checks.** Every day-screen endpoint checks that the user is a technician
  and that each order it touches is own and open; the controllers never use `sudo()` to
  read orders. A change for an order that is not own is rejected with `not_own_order`
  (R87) and kept (R88).
- **R40. Unlinked user.** A technician whose partner is not the partner of any active
  worker sees only «Su usuario no está vinculado a un técnico de servicio de campo. Pida
  a la oficina que lo vincule.»
- **R41. Several companies.** The day includes own orders of every company in the user's
  allowed companies (the endpoints run with all of them active). The setup gate (R43)
  and the legal choices that apply to an order are those of the order's company; the
  gate of the page itself uses the user's default company. When the day contains orders
  of more than one company, each card shows the company name (our design).

### J. The day list

- **R42. Address.** The page is `/mi-dia` (authenticated). A visitor without a session
  is sent to Community's login page and back to `/mi-dia` afterwards.
- **R43. Setup gate.** While L1, L2 or L3 of the user's current company is empty the
  page shows only «La empresa aún no completó la configuración de la jornada del
  técnico. Avise a su supervisor.» and the API answers `setup_incomplete` (R87).
- **R44. What the day contains.** For the user's own orders:
  - «Hoy»: open orders whose scheduled start falls on today (R1);
  - «Atrasadas»: open orders whose scheduled start is before today, at most 20, oldest
    first;
  - «Completadas hoy»: orders completed today, collapsed, read-only.

  Not listed: orders without scheduled start, cancelled orders, orders of other days
  (our design: the dispatcher's tools plan, the phone executes).

- **R45. Route order.** Inside «Hoy»: scheduled start, then OCA's `sequence`, then name
  (F11: day routes have no sequence of their own).
- **R46. Card.** Time («09:00»), order name, role if «Apoyo», location name, street and
  city, order type, worksheet progress «%(r)s/%(t)s» (required answered / required
  visible), and a status: «Por iniciar», «En curso» (a time interval exists),
  «Completada — por enviar» (completion queued), «Completada», «Con cambios no
  aplicados» (R88).
- **R47. Card actions.** «Cómo llegar» (R48) and «Llamar» (R49, only when the location
  has a phone), usable without opening the order.
- **R48. Directions link.** Company setting «Aplicación para cómo llegar»
  (`fsm_day_directions_app`, not a legal choice, default `google`):
  - `google` «Google Maps»: `https://www.google.com/maps/dir/?api=1&destination=<d>`,
    where `<d>` is `<lat>,<lon>` when both of the location's coordinates are non-zero
    (F8), else the street and city joined by `", "` and encoded with `+` for spaces
    (`urllib.parse.quote_plus`);
  - `geo` «Aplicación de mapas del teléfono (geo:)»: `geo:<lat>,<lon>` (RFC 5870); with
    no coordinates the `google` form is used.

  Coordinates are written with at most six decimals and no trailing zeros (`19.4517`,
  `-70.697`). The link opens in a new tab or app. The server never contacts a map
  service.

- **R49. Call link.** `tel:` followed by the location's phone with every character other
  than digits and a leading `+` removed (`809-555-0101` → `tel:8095550101`), RFC 3966.
- **R50. Instructions.** The order's instructions (`todo`) and the location's directions
  are shown as text without HTML (tags stripped, line breaks kept).

### K. The order on the phone

- **R51. Layout.** Sections in this order: header (name, time, customer, address, R47
  actions), «Instrucciones», «Tiempo», «Hoja de trabajo», «Materiales», «Notas de
  cierre», «Firma del cliente» (R68), «Completar». A bar fixed at the bottom holds the
  main action for the state: «Iniciar», then «Pausar» / «Reanudar», then «Completar
  orden».
- **R52. Answering.** One control per kind: two large buttons «Sí» and «No»; a number
  field with the numeric keyboard (`inputmode="decimal"`) and the unit beside it; a text
  area with a counter «%(n)s/%(max)s»; a list of large radio buttons for options; for
  photos, «Tomar foto» (camera, `capture="environment"`), «Elegir de la galería», the
  company's photo notice (section 2.2), thumbnails, and «Quitar» on each. Every answer
  has «Borrar respuesta». Conditions (R8) apply as the technician answers.
- **R53. Required marks.** Required questions show «Obligatoria»; the worksheet header
  shows «%(r)s de %(t)s obligatorias respondidas».
- **R54. Checks on the phone.** The phone applies R19 with the same messages. An invalid
  value stays in the field and in the device store as a draft, with the message under
  it, and is not sent until it is corrected (our design: nothing typed is lost, nothing
  invalid is sent).
- **R55. One hand, small screen.** Usable at 360 × 640 CSS pixels in portrait without
  horizontal scrolling; every control at least 48 × 48 CSS pixels; text at least 16
  pixels (avoids the browser's zoom on focus); the main actions in the bottom bar (our
  design).
- **R56. Notes.** «Notas de cierre»: plain text up to 5000 characters. Sent as a change
  (R82); the server stores it in the order's `resolution`, each line as an escaped
  paragraph.

### L. Time

- **R57. Start.** «Iniciar» starts a time interval for the technician on the order. The
  first start sets the order's `date_start` if empty. No stage changes (our design: OCA
  ships no "in progress" stage).
- **R58. One at a time.** A technician has at most one running interval. Starting
  another order asks «Se detendrá el tiempo de %(orden)s. ¿Continuar?» and stops the
  running interval at the same instant.
- **R59. Pause, resume, complete.** «Pausar» stops the interval; «Reanudar» starts a new
  one; completing (R77) stops a running one.
- **R60. Phone clock.** Every sending carries the phone's current time. The server
  computes the offset (its receive time minus that time, in whole seconds). If the
  offset is more than 120 seconds either way, every time in that sending (interval
  starts and stops, signature time, completion time) is corrected by adding it;
  otherwise times are used as sent (our design). Times as sent are kept too.
- **R61. Timesheet lines.** When an interval stops on the server, it creates one
  `account.analytic.line` (C7, F10): `fsm_order_id` = the order, `project_id` = the
  order's project, `task_id` = the order's task, `employee_id` = the user's employee in
  the order's company, `date` = local date of the start, `unit_amount` = minutes / 60
  rounded to two decimals, `name` = «Tiempo en sitio %(orden)s».
- **R62. Intervals not logged.** No line is created, and the interval gets state «Por
  revisar» with a reason, when: the order has no project («La orden no tiene
  proyecto.»); the user has no employee in the order's company («El técnico no tiene
  empleado en %(compañía)s.»); the interval is longer than 12 hours («Intervalo de más
  de 12 horas.»). An interval under one minute gets state «Muy corto» and no line.
- **R63. Office.** The order gets a tab «Tiempo del técnico» (dispatchers): intervals
  with technician, start, stop, minutes, state and reason. Dispatchers may edit start
  and stop of an interval «Por revisar» and press «Registrar en horas», which applies
  R61 (or shows the reason again). Intervals «Por revisar» are not blockers.
- **R64. End.** Completion from the phone sets the order's `date_end` to the corrected
  completion time.

### M. Materials

- **R65. Which products.** Goods (`consu`) with «Se usa en servicio de campo» (a new
  boolean on the product, default off) and active. The day screen downloads up to 2000
  of them (name, internal reference, unit) and searches them on the phone by name or
  reference, ignoring case and accents.
- **R66. Lines.** «Agregar material»: a product and a quantity greater than zero
  (rounded to the unit's rounding), or «Otro material» with a description (up to 200
  characters) and a quantity in «Unidades». The technician may remove lines they added
  while the order is open. Server checks: product not allowed «Este producto no está
  disponible para servicio de campo.»; quantity not positive «La cantidad debe ser mayor
  que cero.»
- **R67. Where they go.** Lines are stored on the order (tab «Materiales usados», read
  by dispatchers) and printed on the report in a section «Materiales usados». They
  create no stock move, delivery or sale line (Q1).

### N. On-site signature

- **R68. When.** The section «Firma del cliente» is shown when the order's company has
  `fsm_signature_capture` (F9).
- **R69. What the customer sees first.** «Firma del cliente» opens a summary: order
  name, date, location, the visible answered lines (photo questions as «%(n)s fotos»),
  the materials, the total time of the intervals («1 h 15 min»), and the company's
  statement, by default «Con mi firma confirmo que se realizó el servicio descrito
  arriba.» (editable company field «Texto que acompaña la firma»).
- **R70. Signing.** «Nombre de quien firma» (required, 2–100 characters); with L3 =
  `name_id` also «Cédula o pasaporte» (required, 5–20 letters, digits or dashes);
  Community's drawing pad (C5) in draw mode only. «Aceptar firma» is disabled until a
  stroke exists; «Borrar» clears the pad.
- **R71. Kept at once.** On «Aceptar firma» the phone builds the summary as canonical
  JSON (keys sorted, UTF-8, no insignificant spaces), computes its SHA-256, and writes
  the summary, its hash, the PNG of the drawing, the name (and number) and the phone
  time to the device store **before** anything is sent. A drawing not yet accepted is
  not kept if the page closes: an unfinished signature is not a signature (our design);
  the customer signs again.
- **R72. On the server.** A received signature creates a signature record (section Data)
  and writes the order's `signature` (the PNG), `signed_by` (the name) and `signed_on`
  (the corrected capture time) (F3). It posts «Firmado en sitio por %(nombre)s.» with
  the PNG in the order's chatter. A previous valid signature of the order becomes
  «Sustituida». The report shows the image, the name, the date and time, and «Huella del
  resumen firmado (SHA-256): %(hash)s».
- **R73. Changes after signing.** The signature becomes «Sustituida» with reason
  «Cambios después de la firma», the order's three signature fields are cleared, and a
  chatter note is posted, when, after the signature, the server applies: a change from
  the **same phone** with a higher device sequence number (R82) to answers, photos,
  materials, notes or time; or any change to answers, materials or notes from the back
  office. Changes queued on the phone **before** the signature but received after it do
  not count. A change from any other phone counts too, another technician's included
  (settled in issue #335, section R.1). The phone then shows «La firma ya no corresponde
  porque hubo cambios después de firmar. Pida al cliente que firme de nuevo.»
- **R74. Re-signing** creates a new record; old ones stay (R30).
- **R75. Signature blockers.** `fieldservice_worker_day` adds to R23: with
  `fsm_require_signature_to_complete`, no valid signature → `signature_missing` «Falta
  la firma del cliente.»; with `fsm_require_document_signed_to_complete`, no signed
  request → `document_missing` «Falta el documento firmado por el cliente.» (F9's
  conditions, shown in advance).

### O. Completion from the phone

- **R76. Button.** «Completar orden» is enabled when the phone's own evaluation of the
  blockers it knows (R23, R75 signature) is empty; otherwise it shows the list.
  Confirmation: «¿Completar %(orden)s? Después no podrá cambiar las respuestas.»
- **R77. On the server.** A `complete` change stops a running interval at the corrected
  time, then calls `action_complete()` (so every module's checks run: worksheet,
  `fieldservice_sign`, `fieldservice_activity` if installed). Success: the order is in
  the completed stage with `date_end` set (R64). Failure: the change is rejected with
  `blocked` and the message of the error; the order stays open.
- **R78. After.** The phone shows the order read-only under «Completadas hoy» once the
  server confirmed; until then the card says «Completada — por enviar» and the order can
  still be opened and changed (a change cancels the queued completion, which is removed
  from the outbox if not yet sent; our design).

### P. Weak or no connection: keeping, sending, retrying

This section is the answer to survey Q4. The day screen **opens and works without a
connection** once the day was downloaded on that phone, and **everything entered is kept
on the phone until the server confirms it**.

- **R79. Device store.** One IndexedDB database per server database and user:
  `fsm_day:<database name>:<user id>`, with stores for the snapshot, the product list,
  the outbox, blobs (photos and signatures), drafts and metadata (device id, last
  sending, last snapshot time). The device id is a random UUID made on first use.
- **R80. Write first.** Every input is written to the device store **before** any
  network call: typed text 300 ms after the last key and at once on leaving the field,
  when the page is hidden (`visibilitychange`) and on `pagehide`; taps (Sí/No, options,
  start, pause, materials, quitar) at once; photos once resized (R96); signatures on
  accept (R71). The control shows its value as kept only after the store confirms the
  write.
- **R81. Store failure.** If a write to the device store fails (full storage, private
  mode), the screen shows a message that cannot be dismissed: «No se pudo guardar en el
  teléfono. No cierre esta pantalla y libere espacio.» The value stays on the page and
  the write is retried every 5 seconds until it succeeds. Nothing is sent before it is
  stored.
- **R82. Changes.** Each change has an id (`crypto.randomUUID()`), a device sequence
  number (strictly increasing per device), kind, order, payload, phone time, and for
  answers the line's version the phone knew (`base_version`). Unsent changes of the same
  kind for the same answer line or the same notes are merged: only the newest value is
  sent.
- **R83. Sending.** One request at a time, in sequence order: batches of up to 20
  changes and 256 KB; a photo or signature alone in its own request, only after every
  earlier change was confirmed. Sending starts 1 second after a change, on the browser's
  `online` event, when the page is shown, every 30 seconds while the outbox is not
  empty, and on «Enviar ahora».
- **R84. Retry.** On a network error, a timeout (30 s for batches, 120 s for a photo or
  signature), or an HTTP 5xx, the same request (same ids) is sent again after 2, 4, 8,
  16, 32, then every 60 seconds.
- **R85. Once only.** The server records each change by (user, change id), unique. A
  change received again returns the stored result with state `duplicate` and has no new
  effect. For a photo or signature the server computes the SHA-256 of the bytes
  received; if it differs from the one sent, nothing is stored and the result is
  `corrupt`; the phone sends the file again up to 3 times, then marks it «Foto dañada en
  el teléfono; tómela de nuevo.» (or «Firma dañada en el teléfono; pida al cliente que
  firme de nuevo.») and keeps it.
- **R86. Results.** The server applies the changes of a batch in order, each in its own
  savepoint, and returns one result per change: `applied`, `duplicate` or `rejected`
  with a code and a Spanish message. A rejected change does not stop the following ones.
- **R87. Rejection codes.**

  | Code               | Message (es)                                                                    |
  | ------------------ | ------------------------------------------------------------------------------- |
  | `not_own_order`    | «Esta orden no está asignada a usted.»                                          |
  | `order_closed`     | «La orden ya está cerrada o cancelada.»                                         |
  | `unknown_line`     | «La hoja de trabajo de esta orden cambió; esta respuesta ya no tiene pregunta.» |
  | `invalid_value`    | the R19, R66 or R70 message                                                     |
  | `blocked`          | the R24 message                                                                 |
  | `too_large`        | «El archivo es demasiado grande.»                                               |
  | `corrupt`          | «El archivo llegó dañado; se enviará de nuevo.»                                 |
  | `setup_incomplete` | the R43 message                                                                 |
  | `not_linked`       | the R40 message                                                                 |

- **R88. Rejected changes are kept.** The server keeps each rejected change with its
  payload. The order gets a tab «Cambios del teléfono no aplicados» (dispatchers) with
  the technician, time, kind, the value as text and the message, and a button «Marcar
  como resuelto» that requires a note. The phone lists them under «No aplicados» with
  the message until the technician taps «Entendido»; the card shows «Con cambios no
  aplicados» meanwhile.
- **R89. Session ended.** When the server answers that the session expired, sending
  stops and a banner says «Su sesión terminó. Entre de nuevo para enviar %(n)s cambios.»
  with a button to the login page and back. The outbox is kept and resumes after login
  as the same user.
- **R90. Another user on the same phone.** Each user's store is separate (R79). If
  another user's store on the phone has unsent changes, the screen says «En este
  teléfono hay %(n)s cambios sin enviar de otro usuario.» Nobody else can see or send
  them.
- **R91. Signing out.** «Salir» on the day screen: with an empty outbox the user's
  device store is deleted, then Community's logout runs. With unsent changes: «Tiene
  %(n)s cambios sin enviar. Quedarán guardados en este teléfono hasta que vuelva a
  entrar. ¿Salir?»; the store is kept.
- **R92. Snapshot.** Downloaded when the page opens with a connection, after a batch
  that completed an order or was rejected, and every 5 minutes while online. What the
  screen shows is the snapshot plus the unsent changes replayed over it.
- **R93. Opening without a connection.** The service worker (R99) serves the page. With
  a stored snapshot the screen shows it with «Sin conexión. Datos del %(fecha)s a las
  %(hora)s.» Without one: «Necesita conexión la primera vez que abre su jornada en este
  teléfono.»
- **R94. Status line.** Always visible at the top: «Todo enviado», «%(n)s por enviar»,
  «Enviando…», «Sin conexión — %(n)s por enviar», and «%(n)s no aplicados» when any. An
  unsent answer, photo, material or signature shows a small mark «Sin enviar».
- **R95. What the office sees of the phone.** Every sending also carries the device id,
  app version, the number of unsent changes and, per order, the number of unsent changes
  and the phone time of the oldest. The server keeps the latest values per device and
  per order. On the order, the «Pendiente para completar» box (R25) adds the information
  line «Teléfono de %(técnico)s: %(n)s cambios sin enviar desde las %(hora)s (última
  conexión %(hora2)s).» when that number is above zero. It is not a blocker: the office
  can still complete the order.
- **R96. Photos on the phone.** Resized before being stored so the longest side is at
  most 1600 pixels, re-encoded as JPEG at quality 0.8 (C4; this drops embedded
  metadata). The original file is not kept. Above 3 MB after resizing: «La foto es
  demasiado grande.»
- **R97. Space.** When the page opens and before each photo the screen checks
  `navigator.storage.estimate()`; with less than 50 MB free: «Queda poco espacio en el
  teléfono para fotos (%(mb)s MB).» It asks once for persistent storage
  (`navigator.storage.persist()`).
- **R98. Clean-up on the phone.** A photo or signature is removed from the device store
  only after the server confirmed it (`applied` or `duplicate`) and a later snapshot
  contains it.
- **R99. Service worker.** Served at `/mi-dia/sw.js` with scope `/mi-dia` (C1:
  Community's covers only `/odoo`). It caches the page shell and its asset bundle so the
  page opens offline. The page shell holds no session or user data (they come from the
  API, R44), so it is safe to cache. API answers are never cached by the service worker.
  A new version is activated, and the page reloaded, only when the outbox is empty and
  no field has focus.
- **R100. Install as an app.** The page links Community's scoped manifest (C2) with
  `app_id=fieldservice_worker_day`, `path=/mi-dia`, `app_name=Mi jornada`.
- **R101. Conflicts** (our design):
  - **Answers:** the phone's value is applied even if the office changed the answer
    after `base_version`; the technician on site is the source of the answer. When that
    happens the order's chatter gets «La respuesta de %(pregunta)s se cambió desde el
    teléfono; antes la oficina había puesto: %(valor)s.» Both values stay in the history
    (R21).
  - **Notes:** the phone's text replaces `resolution`; if the office had changed it
    since the phone's snapshot, the previous text is posted in the chatter.
  - **Order reassigned** while the phone was offline: `not_own_order`.
  - **Order closed or cancelled:** `order_closed`.
  - **Worksheet replaced** (line gone): `unknown_line`.

### Q. The office's view

- **R102. Order tabs** (dispatchers and above): «Tiempo del técnico» (R63), «Materiales
  usados» (R67), «Firmas en sitio» (signature records with state, signer, time, summary
  hash and a download of the summary JSON), «Cambios del teléfono no aplicados» (R88),
  «Ubicación al iniciar y completar» (only with L2 = `events`).
- **R103. Filters.** «Con cambios no aplicados» and «Con tiempo por revisar».

### H2. Legal choices L2 and L3 (`fieldservice_worker_day`)

- **R104. L2. `fsm_day_location_mode`: whether the technician's location is kept at
  start and at completion.** Label «Ubicación del técnico».

  | Value    | Label (es)                                                                        | Effect | Sources shown                                                                                                                                                                         |
  | -------- | --------------------------------------------------------------------------------- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `none`   | «No guardar la ubicación del técnico»                                             | R105   | «Ley 172-13, art. 5, numeral 8: solo datos adecuados, pertinentes y no excesivos.»                                                                                                    |
  | `events` | «Guardar la ubicación al iniciar y al completar cada orden, si el teléfono la da» | R105   | «Ley 172-13, art. 27, numeral 4: no se requiere consentimiento para datos de una relación laboral o contractual que sean necesarios para ella; art. 5, numeral 3: deber de informar.» |

- **R105. Effect of L2.** With `events`, on «Iniciar» and on «Completar orden» the phone
  asks the browser once for its position (no high accuracy, timeout 10 s, cached
  position up to 60 s old) and adds latitude, longitude and accuracy in metres to the
  change. Refusal, timeout or no position: the change is sent without it and marked
  «Ubicación no disponible»; the work is never blocked. The first time, the screen shows
  «La empresa guarda la ubicación de este teléfono al iniciar y al completar cada orden.
  No se registra su ubicación en ningún otro momento.» with «Entendido». With `none`,
  the phone never asks, and the server discards any position it receives. In no mode is
  the position read at any other moment.
- **R106. L3. `fsm_day_signer_id_mode`: what is asked of the person who signs on site.**
  Label «Datos de quien firma en sitio».

  | Value     | Label (es)                              | Effect | Sources shown                                                                                                                                                                     |
  | --------- | --------------------------------------- | ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
  | `name`    | «Solo el nombre»                        | R70    | «Ley 172-13, art. 5, numeral 8: solo datos adecuados, pertinentes y no excesivos.»                                                                                                |
  | `name_id` | «Nombre y número de cédula o pasaporte» | R70    | «Ley 172-13, art. 5, numeral 2, literal a: datos adecuados y pertinentes a la finalidad; art. 27, numeral 4: datos de una relación comercial o contractual necesarios para ella.» |

  With `name`, the server discards any identity number it receives.

- **R107. Setup gate** for the day screen: R43.

---

## Data

### `fieldservice_worksheet`

| Model (ours)                    | Purpose and main fields                                                                                                                                                                                                                                                                                                                                                                         |
| ------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `fsm.worksheet.template`        | `name`, `active` (default False), `company_id` (required), `sequence`, `order_type_ids` (`fsm.order.type`), `category_ids` (`fsm.category`), `question_ids`, `note`.                                                                                                                                                                                                                            |
| `fsm.worksheet.question`        | `template_id`, `sequence`, `kind` (R6), `label` (translatable), `help`, `required`, `number_min`, `number_max` (with flags telling whether each is set), `number_digits`, `unit`, `text_max`, `photo_min`, `photo_max`, `option_ids`, `condition_question_id`, `condition_yes_no` (`yes`/`no`), `condition_option_id`.                                                                          |
| `fsm.worksheet.question.option` | `question_id`, `sequence`, `label`.                                                                                                                                                                                                                                                                                                                                                             |
| `fsm.worksheet`                 | `order_id` (unique, required, cascade), `template_id`, `template_name`, `line_ids`, `retention_until` (date).                                                                                                                                                                                                                                                                                   |
| `fsm.worksheet.line`            | The copied question fields of R13 (`condition_line_id` instead of the question), plus the answer: `value_yes_no` (`yes`/`no`/empty), `value_number` + `value_number_set`, `value_text`, `value_option_id` (`fsm.worksheet.line.option`), photos as `ir.attachment` (`res_model` = this model), `answered_by`, `answered_on`, `answer_origin` (`office`/`phone`), `version`, computed `visible`. |
| `fsm.worksheet.line.option`     | `line_id`, `sequence`, `label` (copied).                                                                                                                                                                                                                                                                                                                                                        |
| `fsm.worksheet.answer.log`      | `line_id`, `order_id`, `old_value`, `new_value` (text), `user_id`, `date`, `origin`.                                                                                                                                                                                                                                                                                                            |
| `fsm.legal.decision`            | `company_id`, `setting` (`fsm_worksheet_retention`; `fieldservice_worker_day` adds `fsm_day_location_mode` and `fsm_day_signer_id_mode` with `selection_add`), `old_value`, `new_value`, `sources_text`, `user_id`, `date`, `note`. No write or unlink for anyone.                                                                                                                              |

Extended: `fsm.order` (`worksheet_id`, `worksheet_template_id`, `fsm_blocker_count`
stored, `_fsm_completion_blockers()`); `fsm.template` (`worksheet_template_id`);
`res.company` (`fsm_worksheet_retention`, `fsm_worksheet_retention_years`,
`fsm_worksheet_retention_norm`, `fsm_photo_notice`), shown through
`res.config.settings`.

### `fieldservice_worker_day`

| Model (ours)            | Purpose and main fields                                                                                                                                                                                                                                                                                                        |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `fsm.day.change`        | Every change received: `user_id`, `device_id`, `client_id` (UUID; unique with `user_id`), `device_seq`, `order_id`, `kind`, `payload` (JSON), `device_time`, `received_at`, `offset_seconds`, `state` (`applied`/`rejected`), `code`, `message`, `result` (JSON), `resolved`, `resolved_by`, `resolved_on`, `resolution_note`. |
| `fsm.day.device`        | `user_id`, `device_id`, `app_version`, `last_seen`, `pending_count`, `user_agent`.                                                                                                                                                                                                                                             |
| `fsm.day.order.pending` | Per (device, order): `pending_count`, `oldest_pending_device_time`, `reported_at`.                                                                                                                                                                                                                                             |
| `fsm.day.interval`      | `order_id`, `user_id`, `employee_id`, `start`, `stop`, `start_device`, `stop_device`, `state` (`running`, `logged`, `to_review`, `too_short`), `review_reason`, `timesheet_id` (`account.analytic.line`).                                                                                                                      |
| `fsm.day.material`      | `order_id`, `product_id` (or empty), `description`, `quantity`, `uom_id`, `user_id`, `client_id`.                                                                                                                                                                                                                              |
| `fsm.day.signature`     | `order_id`, `signer_name`, `signer_id_number`, `image` (attachment), `summary_json`, `summary_sha256`, `captured_at` (corrected), `captured_device_time`, `received_at`, `device_id`, `device_seq`, `user_id`, `state` (`valid`/`superseded`), `superseded_reason`.                                                            |
| `fsm.day.checkpoint`    | Only with L2 = `events`: `order_id`, `user_id`, `event` (`start`/`complete`), `latitude`, `longitude`, `accuracy_m`, `available` (bool), `device_time`, `received_at`.                                                                                                                                                         |

Extended: `product.template` (`fsm_day_material_ok`); `res.company`
(`fsm_day_location_mode`, `fsm_day_signer_id_mode`, `fsm_day_directions_app`,
`fsm_day_signature_statement`); the rule `fieldservice.fsm_order_own_rule` (R38); the
group of R36.

`fsm.day.change` rows in state `applied` older than 90 days are deleted by a daily
scheduled action; rejected rows are kept until resolved and then 90 days more (our
design: the server only needs them for retries and the office's review).

---

## Screens

Back office: the order form (tab «Hoja de trabajo», box «Pendiente para completar», tabs
of R102), the template form (questions in an editable list with a side form for
settings), settings (R32), the decision history list. Phone: `/mi-dia` list, order page,
signature page, «No aplicados» list. No screen, icon, label or layout is taken from any
other product; the implementer designs them from this spec.

---

## R. Day screen API (contract between I2 and I3)

All JSON routes are `type="jsonrpc"`, `auth="user"`, under `/mi-dia/api/`. Times are ISO
8601 UTC strings. Errors that concern the whole call (not linked, setup incomplete) are
returned as `{"error": {"code": …, "message": …}}`.

**`/mi-dia/api/day`** — params `{"device_id"}`. Returns:

```json
{
  "server_time": "2027-03-15T12:00:00Z",
  "user": {"id": 7, "name": "Ana Rosario", "tz": "America/Santo_Domingo"},
  "settings": {
    "location_mode": "events",
    "signer_id_mode": "name",
    "photo_notice": "…",
    "signature_statement": "…"
  },
  "orders": [
    {
      "id": 101,
      "name": "OS-0101",
      "company": "Climatización Ejemplo SRL",
      "section": "today",
      "role": "assigned",
      "scheduled_start": "2027-03-15T13:00:00Z",
      "type": "Mantenimiento A/C",
      "location": {
        "name": "Farmacia Los Pinos",
        "street": "Calle Duarte 25",
        "city": "Santiago de los Caballeros",
        "directions_url": "https://www.google.com/maps/dir/?api=1&destination=19.4517,-70.697",
        "call_url": "tel:8095550101"
      },
      "instructions": "…",
      "notes": "",
      "worksheet": {"template": "…", "lines": []},
      "materials": [],
      "intervals": [],
      "signature_capture": true,
      "signature_required": true,
      "signature": null,
      "blockers": [{"code": "worksheet_missing", "message": "Falta responder: …"}],
      "rejected": []
    }
  ]
}
```

Each worksheet line: `id`, `sequence`, `kind`, `label`, `help`, `required`, `min`,
`max`, `digits`, `unit`, `max_length`, `options` (`[{id, label}]`), `photo_min`,
`photo_max`, `condition` (`{line_id, yes_no | option_id}` or null), `answer` (`yes_no`,
`number`, `text`, `option_id` or `photos: [{id, url}]`; photo URLs are Community's
`/web/image` URLs, subject to the rules of R38), `version`.

**`/mi-dia/api/products`** — the R65 list: `[{id, name, code, uom}]`.

**`/mi-dia/api/sync`** — params:

```json
{
  "device_id": "3f0c…",
  "app_version": "19.0.1.0.0",
  "device_time": "2027-03-15T12:05:00Z",
  "pending": {
    "total": 3,
    "orders": [{"order_id": 101, "count": 3, "oldest": "2027-03-15T12:01:00Z"}]
  },
  "changes": [
    {
      "id": "6b1d…",
      "seq": 41,
      "order_id": 101,
      "kind": "answer",
      "device_time": "2027-03-15T12:01:00Z",
      "base_version": 0,
      "payload": {"line_id": 5551, "value": "yes"}
    }
  ]
}
```

Kinds and payloads: `answer` `{line_id, value}` (`"yes"`/`"no"`/number/text/option id/
`null`); `photo_remove` `{line_id, photo}` (attachment id, or the change id of a photo
not yet confirmed); `timer_start` / `timer_stop` `{location?}`; `material_add`
`{material: <client id>, product_id | description, quantity}`; `material_remove`
`{material}`; `notes` `{text}`; `complete` `{location?}`; `location` is
`{latitude, longitude, accuracy}` or `{"available": false}`.

Returns
`{"server_time", "offset_seconds", "results": [{"id", "state", "code", "message", "data"}]}`,
`state` one of `applied`, `duplicate`, `rejected`.

**`/mi-dia/api/blob`** — `type="http"`, `POST`, multipart, with Community's CSRF token.
Fields: `device_id`, `id`, `seq`, `order_id`, `kind` (`photo`/`signature`), `sha256`,
`device_time`, `file`; for photos `line_id`; for signatures `signer_name`,
`signer_id_number`, `summary` (the JSON text), `summary_sha256`, `location`. Returns one
result object as above. Maximum request size 10 MB (`too_large`).

**`/mi-dia`** — the page shell; **`/mi-dia/sw.js`** — the service worker (R99).

**`/mi-dia/session`** — `type="jsonrpc"`, `auth="user"`, never cached by the service
worker. Returns `{"db", "uid", "csrf_token"}`: the page needs the database and the user
to open the device store (R79) and the token for `/mi-dia/api/blob`. A closed session
answers Community's session-expired error (R89).

### R.1 Settled when the server and the phone screen were joined (issue #335)

- **Names.** The group of R36 is `fieldservice_worker_day.group_fsm_day_technician`.
  `section` is one of `today`, `late`, `done`; `role` is `assigned` or `support`.
- **An answer as the server sends it.** A line's `answer` is `null` or an object with
  one key: `{"yes_no": "yes"|"no"}`, `{"number": 245.5}`, `{"text": "…"}`,
  `{"option_id": 7}` or `{"photos": [{"id", "url"}]}`.
- **Materials**: `[{"id", "product_id", "name", "code", "quantity", "uom", "mine"}]`.
  `id` is the reference the phone gave the line (`material` in `material_add`), the one
  `material_remove` names; `product_id` is null for «Otro material»; `name` is the
  product's name or the description; `mine` is true when the user added the line (R66:
  only those can be removed).
- **Intervals**: `[{"id", "start", "stop", "state"}]`, only the user's own on the order
  (R58: another technician's running time is not the user's).
- **Signature**: the latest signature record of the order,
  `{"id", "state", "signer_name", "captured_at", "summary_sha256", "superseded_reason"}`,
  or null.
- **Rejected changes**: the user's unresolved rejected changes of the order,
  `[{"id", "kind", "code", "message", "received_at"}]`; `id` is the change id.
- **Results** of `/sync` and `/blob`: `{"id", "state", "code", "message", "data"}`;
  `code` and `message` are null when the change was applied. `data` of a photo is
  `{"line_id", "attachment_id", "url", "version"}`, of a signature `{"signature_id"}`,
  of an answer `{"line_id", "version"}`; null when rejected.
- **Times of a photo or a signature.** `device_time` is when the photo was taken or the
  signature accepted; the phone also sends `sent_time`, its clock when it sends the
  file, which gives the offset of R60 for that request (without it, the offset measured
  at the phone's last sending is used).
- **What a blob's answer means.** A redirect, or an HTML page instead of JSON, means the
  session ended (R89): sending stops and the file waits on the phone. A plain HTTP 413
  (for example from a proxy) is treated as `too_large`: the file stays on the phone and
  the change is listed under «No aplicados» with «El archivo es demasiado grande.»; it
  is not sent again.
- **R73, whoever makes the change.** A change applied after the signature voids it,
  whichever phone sends it, another technician's included: what the customer signed is
  no longer what the order says. The only exception stays the one of R73: a change the
  signing phone had queued before the signature (lower device sequence number of that
  phone), which the signed summary already showed.
- **The same words on both sides.** For the same case the phone and the server give the
  same Spanish message (R19, R54, R66, R70, R87, the blockers of R23 and R75). The
  Spanish terms that differ by place stay in their place: «Iniciar», «Tiempo» and «No
  aplicados» on the phone (R51, R88); «Inicio», «Hora» and «No aplicado» for the
  interval's start, the checkpoint's time and a change's state in the office.
- **Open questions** of issues #324 and #325 take their defaults.

---

## Acceptance tests

### Common data

All names, numbers and places are fictional.

- **Clock.** Tests freeze time at **2027-03-15 12:00:00 UTC** (Monday 08:00 in
  `America/Santo_Domingo`, UTC−4, no daylight saving).
- **Company C** «Climatización Ejemplo SRL», country Dominican Republic, partner time
  zone `America/Santo_Domingo`. Legal choices: L1 = `10`, L2 = `events`, L3 = `name`
  (unless a test says otherwise), set by U_JEFE. `fieldservice_sign`:
  `fsm_signature_capture` and `fsm_require_signature_to_complete` on (worker-day tests
  only). Directions app `google`.
- **Users** (all in C, time zone `America/Santo_Domingo`):
  - ANA «Ana Rosario», login `ana.tecnico`, group «Técnico de campo»; employee E_ANA in
    C; worker P_ANA whose partner is ANA's partner;
  - LUIS «Luis Batista», login `luis.tecnico`, «Técnico de campo»; worker P_LUIS; **no
    employee**;
  - MARTA «Marta Cabral», login `marta.despacho`, `group_fsm_dispatcher`;
  - JEFE «Rafael Peña», login `jefe.campo`, `group_fsm_manager`;
  - SINP «Pedro Ozuna», login `pedro.sinvinculo`, «Técnico de campo», no worker.
- **Project** PRJ «Servicio de campo» (timesheets allowed), company C.
- **Order types** T_MANT «Mantenimiento A/C», T_INST «Instalación». **Category** CAT_E
  «Electricidad».
- **Locations** (company C): L_PINOS «Farmacia Los Pinos», street «Calle Duarte 25»,
  city «Santiago de los Caballeros», phone «809-555-0101», latitude 19.4517, longitude
  −70.6970; L_ROSA «Colmado Doña Rosa», street «Av. Estrella Sadhalá 300», city
  «Santiago de los Caballeros», no phone, latitude 0, longitude 0.
- **Worksheet template WT** «Mantenimiento de aire acondicionado», company C, types
  [T_MANT], sequence 10, active:

  | Line | Kind      | Label                     | Settings                                            |
  | ---- | --------- | ------------------------- | --------------------------------------------------- |
  | S1   | `section` | «Inspección»              |                                                     |
  | Q1   | `yes_no`  | «¿El equipo enciende?»    | required                                            |
  | Q2   | `number`  | «Presión de refrigerante» | required, min 0, max 600, 1 decimal, unit «psi»     |
  | Q3   | `choice`  | «Estado del filtro»       | required, options «Limpio», «Sucio», «Dañado»       |
  | Q4   | `photo`   | «Foto del filtro dañado»  | required, min 1, max 3, shown only if Q3 = «Dañado» |
  | Q5   | `text`    | «Observaciones»           | optional, max 500                                   |

- **Worksheet template WT2** «Revisión eléctrica», company C, categories [CAT_E],
  sequence 20, active: Q6 `yes_no` «¿Tiene conexión a tierra?», required.
- **Products**: M1 «Filtro de aire 20x25», reference `FIL-2025`, goods, unit «Unidades»,
  `fsm_day_material_ok`; M2 «Gas refrigerante R-410A», `GAS-410`, goods, unit «kg»,
  flagged; M3 «Servicio de instalación», service, not flagged.
- **Orders** (company C, project PRJ, names set explicitly):

  | Order | Name    | Type   | Category | Location | `person_id` | `person_ids` | Scheduled start (UTC) | Stage     |
  | ----- | ------- | ------ | -------- | -------- | ----------- | ------------ | --------------------- | --------- |
  | O1    | OS-0101 | T_MANT |          | L_PINOS  | P_ANA       |              | 2027-03-15 13:00      | New       |
  | O2    | OS-0102 | T_MANT |          | L_ROSA   | P_ANA       |              | 2027-03-15 15:00      | New       |
  | O3    | OS-0103 | T_MANT |          | L_PINOS  | P_LUIS      |              | 2027-03-15 14:00      | New       |
  | O4    | OS-0104 | T_INST | CAT_E    | L_ROSA   | P_ANA       |              | 2027-03-14 14:00      | New       |
  | O5    | OS-0105 | T_MANT |          | L_PINOS  | P_LUIS      | P_ANA        | 2027-03-15 17:00      | New       |
  | O6    | OS-0106 | T_MANT |          | L_PINOS  | P_ANA       |              | 2027-03-16 13:00      | New       |
  | O7    | OS-0107 | T_MANT |          | L_PINOS  | P_ANA       |              | none                  | New       |
  | O8    | OS-0108 | T_MANT |          | L_PINOS  | P_ANA       |              | 2027-03-15 19:00      | Cancelled |

- **Phone requests in server tests** are made with `HttpCase.url_open` / JSON-RPC as the
  user, device id `11111111-1111-4111-8111-111111111111`, unless stated.

### Worksheets (I1, `TransactionCase` unless stated)

1. (R12, R13, R15) After setup, O1 has a worksheet from WT with six lines in the order
   S1, Q1–Q5; O4 (T_INST, CAT_E) has one from WT2 with one line; an order of type T_INST
   without category has no worksheet. A template WT3 «Instalación básica» for T_INST,
   created and activated afterwards, does not give that existing order a worksheet.
2. (R11, R12) Order template FT «Mantenimiento estándar» with worksheet template WT2. A
   new order of type T_MANT with template FT gets WT2.
3. (R10, R13, R16) Renaming WT's Q1 to «¿Enciende?» leaves O1's line «¿El equipo
   enciende?». Deleting WT raises «Esta plantilla ya se usó en órdenes; archívela en
   lugar de borrarla.» Creating a second worksheet for O1 raises the database's
   unique-constraint error.
4. (R12, R14) Changing O1's type to T_INST and category to CAT_E (no answers) replaces
   the worksheet by WT2. Back to T_MANT, answer Q1 = yes, then set worksheet template
   WT2 by code: «Ya hay respuestas; no se puede cambiar la plantilla.»
5. (R7) Question checks: number min 10 max 5 → «El mínimo no puede ser mayor que el
   máximo.»; choice with options «Sí» and « sí » → «Una pregunta de opción única
   necesita al menos dos opciones distintas.»; required section → «Una sección no puede
   ser obligatoria.»; photo min 4 max 3 → «El mínimo de fotos no puede ser mayor que el
   máximo.»
6. (R8) Q4 with condition on Q5 (text) → «La condición debe referirse a una pregunta
   anterior de tipo Sí / No u Opción única.»; Q1 with condition on Q3 (later) → same.
7. (R19) O1, Q2: 600.04 → stored 600.0; 600.05 → «El valor debe estar entre 0 y 600
   psi.»; 12.35 → stored 12.4; −1 → same error as 600.05. A number question with only
   max 10 and no unit, value 11 → «El valor debe ser como máximo 10.»
8. (R19) Q5 with 501 characters → «El texto tiene 501 caracteres; el máximo es 500.»;
   value « » → no answer.
9. (R19) Q4: a PDF file named `filtro.jpg` → «Solo se aceptan fotos JPEG, PNG o WebP.»;
   a 9 MB PNG → «La foto supera 8 MB.»; a fourth JPEG → «Esta pregunta admite como
   máximo 3 fotos.»
10. (R8, R23) O1 with Q3 = «Limpio» and nothing else: blockers are exactly
    `[("worksheet_missing", "Falta responder: ¿El equipo enciende?"), ("worksheet_missing", "Falta responder: Presión de refrigerante")]`.
    With Q3 = «Dañado» and no photo, a third blocker
    `("worksheet_photos", "Foto del filtro dañado: tiene 0 de 1 fotos obligatorias.")`.
11. (R8) O1: Q3 = «Dañado», one photo on Q4, then Q3 = «Limpio»: Q4 still holds its
    photo, is not visible, is not a blocker; Q3 = «Dañado» again: Q4 visible with the
    photo.
12. (R3, R24) O1 with no answers: `action_complete()` raises exactly «No se puede
    completar OS-0101:\n- Falta responder: ¿El equipo enciende?\n- Falta responder:
    Presión de refrigerante\n- Falta responder: Estado del filtro». The same through
    `with_context(bypass_order_completed_stage=True).write({"stage_id": completed})`.
    `action_cancel()` succeeds.
13. (R24) A template with 12 required yes/no questions on a new order: the error lists
    10 lines and ends with «- y 2 más».
14. (R22, R25, R26) `fsm_blocker_count` of O1 is 3; after answering Q1–Q3 (Q3 «Limpio»)
    it is 0. Filter «Con pendientes para completar» finds O2 and not O1. Clearing Q1
    again makes it 1.
15. (R27) O1 answered Q1 yes, Q2 245.5, Q3 «Dañado», one photo on Q4, Q5 empty: the
    rendered report HTML contains «Hoja de trabajo: Mantenimiento de aire
    acondicionado», «Inspección», «¿El equipo enciende?» followed by «Sí», «245.5 psi»,
    «Dañado», one `<img` inside the worksheet section, and «Observaciones» followed by
    «Sin respuesta». With Q3 «Limpio», «Foto del filtro dañado» is absent.
16. (R20, R21) MARTA sets Q2 to 245.5 then 250: two history rows, old «» → new «245.5
    psi», old «245.5 psi» → new «250.0 psi», user MARTA, origin «Oficina»; version 2.
17. (R17) O1 completed (all answered): writing Q5 raises «La orden está cerrada; las
    respuestas no se pueden cambiar.»
18. (R9, R32–R34) Company C2 «Otra Empresa Ejemplo SRL» with no L1: activating a
    template of C2 raises «Antes de activar plantillas, un responsable debe elegir el
    plazo de conservación en Ajustes > Servicio de campo.» JEFE sets L1 = `custom`
    without years → «Indique los años y la norma que fija el plazo.»; with 5 years and
    norm «Norma interna de ejemplo» → one `fsm.legal.decision` (setting
    `fsm_worksheet_retention`, old empty, new `custom`, user JEFE, date frozen time,
    sources text containing «Ley 172-13»). Writing or deleting that decision raises an
    access error for JEFE.
19. (R29–R31, R35) O1 completed at frozen time with L1 = `10`: `retention_until` =
    2037-03-15. Deleting Q4's photo attachment as JEFE → «Esta hoja de trabajo se
    conserva hasta el 15/03/2037.» Then L1 changed to `custom`, 5 years: O1 keeps
    2037-03-15; O2 completed afterwards gets 2032-03-15. With the clock moved to
    2037-03-16, JEFE can delete the photo.

### Day server (I2)

20. (R36–R38) As ANA, `env["fsm.order"].search([])` returns O1, O2, O4, O5, O6, O7, O8
    and not O3. As LUIS: O3 and O5. As MARTA: all eight. As ANA, reading O3's worksheet
    lines raises an access error. ANA's user has `fieldservice.group_fsm_user_own` and
    the timesheet user group only through «Técnico de campo».
21. (R38) `fieldservice.fsm_order_own_rule`'s domain is the module's. Calling
    `button_upgrade()` on the `fieldservice` module record marks
    `fieldservice_worker_day` to upgrade too (so its data is reloaded after OCA's).
22. (R42, R43, R100, R107) With C's L3 emptied, `/mi-dia/api/day` as ANA returns error
    `setup_incomplete` with «La empresa aún no completó la configuración de la jornada
    del técnico. Avise a su supervisor.» An anonymous `GET /mi-dia` is redirected to
    Community's login page with `redirect=/mi-dia`. As ANA with the choices complete,
    the page's HTML links Community's scoped manifest with
    `app_id=fieldservice_worker_day` and `path=/mi-dia`.
23. (R40) As SINP, `/mi-dia/api/day` returns error `not_linked`.
24. (R1, R41, R44–R46, R50, R68) `/mi-dia/api/day` as ANA: section `today` = [OS-0101,
    OS-0102, OS-0105] in that order, OS-0105 with role `support`; `late` = [OS-0104];
    O6, O7, O8 and O3 absent. ANA's partner time zone is `America/Santo_Domingo`, so O4
    (2027-03-14 14:00 UTC, 10:00 local on the 14th) is late. With O1's instructions
    `<p>Llevar <b>escalera</b></p><p>Llamar antes</p>`, its `instructions` is «Llevar
    escalera\nLlamar antes». With ANA also allowed in C2 and an order OS-0201 of C2
    assigned to P_ANA at 2027-03-15 16:00 UTC, the answer contains it with `company`
    «Otra Empresa Ejemplo SRL». With C's `fsm_signature_capture` off, OS-0101 has
    `signature_capture` false.
25. (R48, R49) In the same answer: OS-0101 `directions_url` =
    `https://www.google.com/maps/dir/?api=1&destination=19.4517,-70.697`, `call_url` =
    `tel:8095550101`; OS-0102 `directions_url` =
    `https://www.google.com/maps/dir/?api=1&destination=Av.+Estrella+Sadhal%C3%A1+300%2C+Santiago+de+los+Caballeros`,
    `call_url` null. With directions app `geo`: OS-0101 `geo:19.4517,-70.697`, OS-0102
    the Google form.
26. (R85) Sync as ANA with changes c1 (seq 1, O1, `answer` Q1 `"yes"`) and c2 (seq 2,
    O1, `answer` Q2 245.5): results `applied`, `applied`. The same request again:
    `duplicate`, `duplicate`; Q1 and Q2 unchanged; history rows for O1: 2.
27. (R86, R87) Batch c3 (`answer` Q2 700) and c4 (`answer` Q3 option «Limpio»): c3
    `rejected` `invalid_value` «El valor debe estar entre 0 y 600 psi.», c4 `applied`.
28. (R85) Blob for O1 Q4 (Q3 = «Dañado») with a 200 KB JPEG and a wrong `sha256`:
    `corrupt`, no attachment. Same id with the right hash: `applied`, one attachment.
    Same request again: `duplicate`, still one attachment.
29. (R60, R61) Sync with `device_time` = 2027-03-15T11:50:00Z (phone 10 min behind) and
    `timer_start` (device_time 11:50:00Z) on O1; then a sync with `device_time`
    12:35:00Z, the frozen clock moved to 12:45:00Z, and `timer_stop` (device_time
    12:35:00Z). The interval is 12:00:00Z–12:45:00Z, state `logged`; one analytic line:
    order O1, project PRJ, employee E_ANA, date 2027-03-15, `unit_amount` 0.75, name
    «Tiempo en sitio OS-0101». O1 `date_start` = 12:00:00Z. With a phone 90 s behind
    instead, times are used as sent.
30. (R62, R63, R103) LUIS on O3, start and stop 30 minutes apart: interval `to_review`,
    reason «El técnico no tiene empleado en Climatización Ejemplo SRL.», no analytic
    line. ANA on O1, an interval of 13 h: `to_review` «Intervalo de más de 12 horas.»;
    40 s: `too_short`. O2 with its project removed: «La orden no tiene proyecto.» MARTA
    edits the 13 h interval to 2 h and presses «Registrar en horas»: a line of 2.0 h.
    Filter «Con tiempo por revisar» finds O3.
31. (R58, R59) ANA starts O1 at 12:00, then O2 at 12:20 (same sending): O1's interval
    stops at 12:20 and O2's starts at 12:20. ANA pauses O2 at 12:30 and resumes it at
    12:40: O2 has two intervals, 12:20–12:30 (logged) and one running from 12:40.
32. (R28, R65–R67) `material_add` M1 quantity 2 → applied, a line on O1; M3 →
    `invalid_value` «Este producto no está disponible para servicio de campo.»; M2
    quantity 0 → «La cantidad debe ser mayor que cero.»; «Otro material» «Cinta
    aislante» 1 → applied. `/mi-dia/api/products` returns M1 and M2 only. The report of
    O1 has «Materiales usados» with «Filtro de aire 20x25», «2», «Cinta aislante».
33. (R28, R72) Signature blob for O1, name «Pedro Almonte», summary JSON S,
    `summary_sha256` = SHA-256 of S: O1 `signed_by` «Pedro Almonte», `signature` set,
    `signed_on` = the corrected capture time; one signature record `valid` with that
    hash; chatter «Firmado en sitio por Pedro Almonte.» The report shows «Huella del
    resumen firmado (SHA-256):» and the hash.
34. (R73, R74) Signature with device seq 10; then change seq 9 (sent late) `answer` Q5
    «Limpieza general»: signature stays `valid`. Then seq 11 `answer` Q5 «Cambio»:
    signature `superseded`, reason «Cambios después de la firma», O1 `signed_by` empty,
    blockers include «Falta la firma del cliente.» MARTA changing Q5 in the back office
    after a new signature also supersedes it. After ANA collects a new signature, O1 has
    two signature records: one `superseded`, one `valid`.
35. (R64, R75, R77) O1 fully answered, no signature: `complete` → `rejected` `blocked`,
    message «No se puede completar OS-0101:\n- Falta la firma del cliente.»; O1 open.
    After a signature: `complete` → `applied`, O1 in the completed stage, `date_end` =
    corrected time, any running interval stopped.
36. (R56, R101) MARTA sets Q2 = 250 (version 1). ANA's phone sends Q2 = 245.5 with
    `base_version` 0: applied, Q2 = 245.5, chatter «La respuesta de Presión de
    refrigerante se cambió desde el teléfono; antes la oficina había puesto: 250.0 psi.»
    A `notes` change «Se limpió el filtro.\nTodo <b>bien</b>.» stores `resolution` as
    two paragraphs with the tag escaped (`&lt;b&gt;`).
37. (R87, R88, R101–R103) O2 reassigned to LUIS. ANA's `answer` on O2 → `rejected`
    `not_own_order`; a `fsm.day.change` row in state `rejected` with the payload. MARTA
    sees it in «Cambios del teléfono no aplicados»; «Marcar como resuelto» without a
    note raises a required-field error; with note «Se pasó a Luis» it is resolved.
    Filter «Con cambios no aplicados» finds O2.
38. (R87) `answer` on O8 (cancelled) → `order_closed`. `answer` with a line id of WT2 on
    O1 → `unknown_line`.
39. (R95) Sync with pending `{total 3, orders: [{O1, 3, oldest 12:42:00Z}]}` at frozen
    time 12:45:00Z: O1's box shows «Teléfono de Ana Rosario: 3 cambios sin enviar desde
    las 08:42 (última conexión 08:45).» MARTA can still complete O1 once its blockers
    are gone.
40. (R104, R105) L2 = `events`: `timer_start` with location 19.45170, −70.69700,
    accuracy 25 → one checkpoint `start` with those values. `complete` with
    `{"available": false}` → checkpoint `available` False. L2 = `none`: a location in
    the payload creates no checkpoint and is not stored in the change's payload.
41. (R106) L3 = `name_id`: signature without number → `invalid_value` «Falta el número
    de cédula o pasaporte de quien firma.»; with «999-0000001-1» → stored. L3 = `name`:
    a number sent is not stored.
42. (R30) O1 completed at frozen time (retention date 2037-03-15). Deleting its
    signature record or a material as JEFE → «Esta hoja de trabajo se conserva hasta el
    15/03/2037.»
43. (R89) A sync with an expired session returns Community's session-expired error and
    stores nothing.
44. (R39) A blob for O3 as ANA → `not_own_order`, stored as rejected, no attachment.
45. (R87) A blob of 11 MB → `too_large`.

### Day screen units (I3, JavaScript unit tests with a fake server)

46. (R79, R80, R82, R83, R98) Typing «Ruido» in Q5 writes a draft within 300 ms and one
    outbox change; typing «Ruido fuerte» before sending leaves one change with «Ruido
    fuerte». Changes are sent in sequence order; a photo is sent only after earlier
    changes were confirmed. The device database is named `fsm_day:<database>:<user id>`.
    A confirmed photo stays in the device store until the next snapshot lists it, and is
    removed then.
47. (R81, R90) With the device store's write failing, the message «No se pudo guardar en
    el teléfono. No cierre esta pantalla y libere espacio.» is shown, no request is
    made, and the value is stored once the store accepts writes again. With a store of
    user 7 holding 2 unsent changes, opening the screen as user 8 shows «En este
    teléfono hay 2 cambios sin enviar de otro usuario.»
48. (R84, R91, R97, R99) With the fake server failing twice, the third attempt is made
    after 2 s + 4 s with the same change ids. The service worker's cache list contains
    `/mi-dia` and the day screen's bundle and does not contain any `/mi-dia/api/` URL.
    «Salir» with an empty outbox deletes the device database; with 2 unsent changes it
    asks «Tiene 2 cambios sin enviar. Quedarán guardados en este teléfono hasta que
    vuelva a entrar. ¿Salir?» and keeps it. With `navigator.storage.estimate()`
    reporting 30 MB free, opening shows «Queda poco espacio en el teléfono para fotos
    (30 MB).»

### Browser tours (`HttpCase`, I3)

Tours 50–58 run with `browser_size = "390x844"` and `touch_enabled = True` (C6). A
test-only asset in `web.assets_tests` lets a tour **block the day screen's network**
(`block` / `unblock`, and `dropNextResponse`, which lets the next request reach the
server and then discards the answer). Its state is kept in `sessionStorage` so it
survives a page reload. Signatures are drawn by tour steps that dispatch pointer events
on the pad.

50. (R44–R47, R51–R53, R55, R57, R66, R69–R72, R76–R78, R94; journey "a normal day") ANA
    opens `/mi-dia`: «Hoy» shows OS-0101 «09:00», OS-0102 «11:00», OS-0105 «13:00»
    «Apoyo»; «Atrasadas» shows OS-0104. She opens OS-0101, taps «Iniciar», answers «Sí»,
    «245.5», «Limpio», adds «Filtro de aire 20x25» × 1, opens «Firma del cliente», types
    «Pedro Almonte», draws, taps «Aceptar firma», taps «Completar orden» and confirms.
    The status line reads «Todo enviado»; OS-0101 is under «Completadas hoy». On the
    server: O1 completed, three answers, one material, one valid signature, one analytic
    line.
51. (R2, R54, R80, R92, R93, R94; journey "signal lost in the middle of an answer") ANA
    opens OS-0102. Network blocked. She taps «Sí» on Q1 and types «Compresor con ruido»
    in «Observaciones». Status: «Sin conexión — 2 por enviar»; both show «Sin enviar».
    She reloads the page (still blocked): both values are shown, with the banner «Sin
    conexión. Datos del 15/03/2027 a las 08:00.» Network unblocked: «Todo enviado»; on
    the server Q1 = yes and Q5 = «Compresor con ruido», each with one history row. She
    types «700» in Q2: the message «El valor debe estar entre 0 y 600 psi.» shows and
    the status stays «Todo enviado».
52. (R85, R96; journey "photo cut off") ANA on OS-0101 chooses «Dañado» and adds a photo
    from a test image file with `dropNextResponse` set: the photo is received, the
    answer is lost, the screen retries, and the status ends «Todo enviado». On the
    server Q4 has exactly one attachment whose longest side is at most 1600 pixels.
53. (R71, R73, R78, R83; journey "signature without signal") ANA answers OS-0101 online,
    then the network is blocked; she collects the signature of «Pedro Almonte» and taps
    «Completar orden»: the card shows «Completada — por enviar». She reloads (still
    blocked): the card and signature are still there. Network unblocked: O1 is completed
    on the server with the signature, and the card moves to «Completadas hoy».
54. (R73; journey "change after signing") ANA signs OS-0101, then changes Q5: the
    signature section shows «La firma ya no corresponde porque hubo cambios después de
    firmar. Pida al cliente que firme de nuevo.» and «Completar orden» lists «Falta la
    firma del cliente.»
55. (R87, R88; journey "order taken away while offline") ANA opens OS-0102, network
    blocked, answers Q1; the tour's server step reassigns O2 to LUIS; network unblocked:
    «No aplicados» lists «Esta orden no está asignada a usted.», OS-0102 is no longer in
    «Hoy» after the snapshot, and «Entendido» clears the entry from the phone.
56. (R37–R39; journey "only my orders") LUIS opens `/mi-dia`: only OS-0103 and OS-0105.
    Opening the order page of O1 by its address shows «Esta orden no está asignada a
    usted.»
57. (R89; journey "session ended") ANA has two unsent answers (Q1 «Sí», Q3 «Sucio» on
    OS-0102); the tour's server step deletes her session; network unblocked: banner «Su
    sesión terminó. Entre de nuevo para enviar 2 cambios.» She logs in again and is back
    on `/mi-dia` with «Todo enviado»; both answers are on the server.
58. (R40, R43) SINP sees «Su usuario no está vinculado a un técnico de servicio de
    campo. Pida a la oficina que lo vincule.» With C's L2 emptied, ANA sees «La empresa
    aún no completó la configuración de la jornada del técnico. Avise a su supervisor.»

Back-office tours (default desktop size):

59. (R25, R95, I2; journey "why is it not complete") MARTA opens OS-0101 with Q1
    answered only and ANA's phone having reported 2 unsent changes: the box «Pendiente
    para completar» lists «Falta responder: Presión de refrigerante», «Falta responder:
    Estado del filtro», «Falta la firma del cliente.» and the line about ANA's phone;
    pressing «Completar» shows an error with the three blockers.
60. (R4–R9, R18, I1; journey "design a template and answer it") JEFE creates template
    «Revisión de bomba de agua» with a required `yes_no` and a `number` with unit «m»,
    activates it, assigns it to a new order through «Plantilla de hoja de trabajo»,
    answers both questions on the order's «Hoja de trabajo» tab and completes the order.

---

## Integrations

- **Google Maps URLs** (public documentation, sources §4): only the format of the
  directions link `https://www.google.com/maps/dir/?api=1&destination=…`. No API key, no
  request from the server.
- **RFC 5870** (`geo:` URI) and **RFC 3966** (`tel:` URI), for links only.
- **Browser APIs**: IndexedDB, Service Worker, Web Crypto (`crypto.subtle.digest`,
  `crypto.randomUUID`), Geolocation (only per R105), Storage (`navigator.storage`). The
  day screen must be served over HTTPS (these APIs require a secure context), as the
  distribution already is.

## Out of scope

- Native mobile apps, push notifications, background sync while the page is closed.
- Days not yet downloaded on the phone; tomorrow's orders on the phone.
- Map views, route planning or optimisation (survey V13, F5).
- Stock moves, deliveries, sale lines or invoices from materials (Q1); invoicing of
  hours beyond what Community does with timesheets on a billable project (Q3).
- Showing worksheets to customers in the portal.
- Designing templates on the phone; more question kinds; several worksheets per order;
  template versions beyond the copy of R13.
- Sending documents for signature (`fieldservice_sign` document signing stays in the
  back office).
- Attendance, overtime or payroll from the timer (the timer is service time, not
  attendance).
- Continuous location tracking (excluded by design, section 2.2).
- Back-office visibility of locations and contacts for technicians (Q4).

## Open questions

Each has a default, so implementation can start without waiting. They are repeated in
the PR's questions file.

- **Q1. Materials and OCA PR #1748.** Our materials are a record without stock moves.
  When #1748 (material lines that create deliveries) is merged on 19.0, should our lines
  feed it? _Default: yes, in a follow-up issue; until then, materials are only a
  record._
- **Q2. Fixing OCA's "only own" rule.** R38 changes the domain of OCA's
  `fsm_order_own_rule`, which today filters by company only. _Default: do it in
  `fieldservice_worker_day` as specified, and the maintainer proposes the same fix to
  OCA `field-service`; when it is merged, our override is removed._
- **Q3. Billing hours from orders** (survey F11, folded into V5). _Default: out of
  scope; the timesheet lines carry project and task, so Community's billing of
  timesheets applies when the project is billable. Nothing more is built._
- **Q4. What else a technician sees in the back office.** OCA and Community rules let a
  user of the "own" group read every location and contact of the company. _Default:
  unchanged; the day screen shows only the locations of own orders. A follow-up issue
  can restrict the back office further if customers ask._
- **Q5. Survey Q4 changed.** The survey's default was "needs a connection; keeps unsaved
  input in the page". This spec goes further (section P): work continues offline once
  the day is downloaded, and input is kept in the device store. _Default: as this spec
  says._
- **Q6. Source of L1's ten-year option.** This session could not re-read Ley 11-92 (the
  DGII server answered 403) and relies on this repository's earlier reading. _Default:
  keep the option and its source as written; the maintainer may ask for a re-check._
