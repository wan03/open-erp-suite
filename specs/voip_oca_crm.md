---
module: voip_oca_call_log, voip_oca_crm (phase 1); voip_oca_asterisk (phase 2)
status: ready
spec_session: 54802866-3c7d-473f-a7f3-9b3de813e5c2
date: 2026-11-30
---

# Calls from CRM records on the OCA softphone (voip_oca_call_log, voip_oca_crm, voip_oca_asterisk)

## Purpose

Salespeople want to phone a contact or a lead with one click, see who is calling before
they answer, and find every call afterwards on the record it was about, with its length,
what came of it and a short note. Managers want to see their team's calls. OCA already
ships a browser softphone for 19.0, `voip_oca` (OCA/connector-telephony, AGPL-3): it
registers with a SIP provider over a WebSocket, places and receives calls, and keeps a
basic call list. This spec **builds on `voip_oca`** and adds what it lacks for CRM work,
in thin AGPL-3 modules of our own (AGPL-3 because they depend on `voip_oca`).

This spec covers three modules:

| Phase | Module              | What it adds                                                                                                                                                                                                            |
| ----- | ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1     | `voip_oca_call_log` | Calls linked to the record they were made from; number normalisation and dialling rules; caller identification; outcome, note and wrap-up; a note in the record's chatter; call activities; access rules and companies. |
| 1     | `voip_oca_crm`      | Leads and opportunities as a caller-identification source, the lead pop-up, "create a lead" from an unknown caller, call counts on leads.                                                                               |
| 2     | `voip_oca_asterisk` | Asterisk and FreePBX as a server-side backend through ARI: click-to-call that rings the user's desk phone, hang-up, and call events pushed from the dialplan so desk-phone users get the same pop-up and log.           |

Phase 1 is complete and ready to implement. Phase 2 is specified in full as well, and is
ready to implement once phase 1 is merged (it depends on it). Section 0.5 lists what is
left for later phases.

Users:

- **Salesperson** (Community group "Sales / User: Own Documents Only"): calls contacts
  and leads, answers calls, writes the wrap-up, sees only their own calls.
- **Sales manager** or anyone given our "Calls: All" group: sees and reports on every
  call of their allowed companies, may correct and delete calls.
- **Administrator** (Community "Settings" group): configures PBXs, dialling rules and
  each user's SIP account (configuration screens come from `voip_oca`).

### Terms used in this spec

- **Softphone**: `voip_oca`'s phone in the browser (SIP.js over a WebSocket, RFC 7118),
  with its widget (recent calls, call activities, contacts, keypad).
- **PBX**: a `voip.pbx` record of `voip_oca` (a SIP domain and WebSocket URL).
- **Call**: a `voip.call` record of `voip_oca`.
- **Linked record**: the business document a call belongs to (a contact, a lead, or any
  record with a chatter). Stored as model name and id.
- **E.164**: the international number form `+` country code and national number, no
  spaces (`+18095550100`). Community stores it in `phone_sanitized`.
- **Identification**: finding which contacts and leads a phone number belongs to.
- **Wrap-up**: the short form the user fills in after a call: outcome, note, follow-up.
- **Final state**: a call state after which nothing more happens: `terminated`,
  `rejected`, `missed` or `aborted`.

## 0. Survey and decision (measured on 2026-11-30)

### 0.1 Candidates

All repositories were read at the commits listed in `specs/_sources/voip_oca_crm.md`.

| Module                                       | Repository                      | Newest version and branch | Licence | Maintainers / authors                                   | Last activity                                                  | 19.0 state                                                                                                                                                  |
| -------------------------------------------- | ------------------------------- | ------------------------- | ------- | ------------------------------------------------------- | -------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `voip_oca`                                   | OCA/connector-telephony         | 19.0.1.0.2 on 19.0        | AGPL-3  | maintainer `etobella`; authors Dixmit, OCA              | 19.0: 2026-10-09 (PR #378); 18.0 fix PR #384 open (2026-11-18) | **Merged** on 19.0 by PR #364 (2026-05-19). The only module on the 19.0 branch.                                                                             |
| `base_phone`                                 | OCA/connector-telephony         | 18.0.1.0.0 on 18.0        | AGPL-3  | maintainer `alexis-via`; author Akretion                | 2026-11-25 (translation)                                       | No 19.0 module, no 19.0 PR. Its partner hook names a `mobile` field, which Community 19.0's `res.partner` no longer has.                                    |
| `asterisk_click2dial`                        | OCA/connector-telephony         | 17.0.1.0.0 on 17.0        | AGPL-3  | maintainer `alexis-via`; author Akretion                | 18.0 migration PR #373 open, updated 2026-11-14                | None. Depends on `base_phone`. Uses ARI (`POST /ari/channels` to originate, `GET /ari/channels` to find the caller). No call log.                           |
| `crm_phone`                                  | OCA/connector-telephony         | 14.0                      | AGPL-3  | maintainer `alexis-via`                                 | not migrated after 14.0                                        | None.                                                                                                                                                       |
| `crm_phonecall`                              | OCA/crm                         | 19.0.1.0.1 on 19.0        | AGPL-3  | authors Odoo S.A., Tecnativa, OCA; no `maintainers` key | 2026-11-11 (translation); migrated 2026-05-22                  | **On 19.0.** A hand-entered "phone call" model (`crm.phonecall`) with lead, partner, duration in minutes, states and a report. Not linked to any telephony. |
| `crm_phonecall_summary_predefined`           | OCA/crm                         | on 19.0                   | AGPL-3  | —                                                       | —                                                              | Add-on of `crm_phonecall` (pick a summary from a list).                                                                                                     |
| `voip_oca_call_record`                       | OCA/connector-telephony PR #345 | 18.0, work in progress    | AGPL-3  | —                                                       | closed unmerged 2026-02-15                                     | None.                                                                                                                                                       |
| `sms_*` (twilio, ovh, alternative provider…) | OCA/connector-telephony         | 16.0–18.0                 | AGPL-3  | various                                                 | 19.0: only PR #377 (`sms_global_digital`) open                 | Not telephony; out of scope (Community `sms` covers sending).                                                                                               |

No other WebRTC or SIP softphone module exists in OCA for 17.0, 18.0 or 19.0.

`voip_oca` ships SIP.js 0.21.2 (MIT, by Junction Networks/OnSIP) as a static file. JsSIP
3.13.9 (MIT, Versatica) is the other common browser SIP library; we add neither: we use
the copy `voip_oca` already loads.

### 0.2 Decision

- **Build on `voip_oca`** (depend on it). It is on 19.0, maintained, and already gives
  the softphone, generic SIP over WebSocket, click-to-call on phone fields, a call list
  and the call-activity list. Generic SIP is therefore covered by `voip_oca` itself;
  Asterisk and FreePBX already work with it as a WebSocket SIP server (its 18.0 README
  lists them since PR #372).
- **Write two thin modules** (`voip_oca_call_log`, `voip_oca_crm`) for what `voip_oca`
  does not do (0.4). They extend `voip_oca`'s models by inheritance and copy none of its
  code. They are AGPL-3: OCA's licence check (`manifestoo check-licenses`, run in CI)
  refuses an LGPL-3 module that depends on an AGPL-3 one (verification of PR #102;
  `standards/licences.md`). They are written so that their generic parts could later be
  offered to OCA.
- **Do not port `base_phone`.** We need only number normalisation and matching, which
  Community's `phone_validation` already does (`_phone_format`, `phone_sanitized`). The
  one idea we keep from it is matching the last N digits of a number when the full
  number cannot be normalised (R9), which we specify ourselves.
- **Do not depend on `crm_phonecall` in phase 1.** It is a second, manually entered call
  model; scheduling calls is already done with Community activities of type "Call",
  which `voip_oca` lists. Logging every softphone call there too would split call
  history over two models. Question Q2 offers a bridge later.
- **Asterisk backend (phase 2): write `voip_oca_asterisk` on top of `voip_oca_call_log`
  rather than port `asterisk_click2dial`.** The port would need `base_phone` ported too,
  and would give a second server model and no call log. Our module stores desk-phone
  calls as `voip.call` records, so the log, identification, wrap-up and rules are the
  same for both kinds of phone. We use ARI (HTTP) for commands, which a worker can call
  without a long-lived connection, as `asterisk_click2dial` does. Question Q3 asks
  whether the maintainer prefers the port.

### 0.3 Provided by `voip_oca` (relied on, not re-specified)

- `voip.pbx`: name, SIP `domain`, WebSocket URL `ws_server`, `mode` `test`/`prod`. In
  `test` mode the browser never contacts the PBX.
- On `res.users`: `voip_pbx_id`, `voip_username`, `voip_password`, readable and writable
  by the user. The browser receives them in the session info and registers with SIP.js.
- `voip.call`: `phone_number`, `type_call` (`incoming`/`outgoing`), `state` (`aborted`,
  `calling`, `missed`, `ongoing`, `rejected`, `terminated`), `pbx_id`, `start_date`,
  `end_date`, `activity_name`, `partner_id`, `user_id`; RPC methods `create_call`,
  `accept_call`, `reject_call`, `terminate_call`, `get_recent_calls`.
- The widget: recent calls, call activities (activities whose type has the Community
  category `phonecall`, due today or earlier, assigned to the user), contacts with a
  phone; keypad; transfer, hold, mute; email, open contact, schedule activity, mark
  activity done.
- The patch of Community's phone field: when the softphone is connected, clicking a
  number calls it in the softphone instead of following the `tel:` link. When it is not
  connected (test mode, no credentials, no WebRTC) the `tel:` link works as before.
- On an incoming INVITE the widget opens and the call is created with the caller's SIP
  user part as number.

### 0.4 What `voip_oca` lacks (filled by this spec)

1. Calls are linked only to a partner, found by exact equality of the raw `phone` text.
   Nothing links a call to the lead or document it was made from (R5–R8). Numbers are
   not normalised, so `809-555-0100` and `+18095550100` do not match (R1–R11).
2. No duration, outcome or note, and nothing is written in the record's chatter
   (R12–R22).
3. The state `missed` is never set: a caller who hangs up before answer is logged as
   `rejected`; an outgoing call cancelled before answer is logged `terminated` as if it
   had been talked (R13).
4. Every internal user can read, change and delete every call, of every user and company
   (ACL `base.group_user` 1,1,1,1, no record rule) (R27–R32).
5. No lead identification, lead pop-up or lead creation (R33–R38).

Defects of `voip_oca` 19.0 found while reading it (data for upstream issues; our modules
work around them where a requirement needs it):

- **U1.** `onInvite` rejects a second call with 486 when busy but does not stop: it goes
  on to create a call record, replace the session and ring (R24).
- **U2.** In the widget, "open document" and "send email" from an activity use the
  activity's id as the record id (`resId` returns `activity.id`, not `activity.res_id`),
  and the email composer receives that id as a partner id (R8).
- **U3.** Partner matching on incoming calls uses `phone = <raw number>` only (PR #384
  fixes this on 18.0 with `phone_mobile_search`; not on 19.0).

Opening these upstream is optional and outside this spec's modules (Q6).

### 0.5 Phases

- **Phase 1 (this spec, ready):** `voip_oca_call_log` and `voip_oca_crm`.
- **Phase 2 (this spec, ready after phase 1):** `voip_oca_asterisk`.
- **Later (not specified):** call queues and ring groups; call recording and
  transcription; a reporting dashboard beyond list/pivot; a call list ("power dialler")
  filled from the CRM kanban; an AMI event listener process (the AMI names are recorded
  in Integrations for it); a bridge to `crm_phonecall` (Q2); SMS from the widget.

## 1. Module facts

| Item                 | `voip_oca_call_log`                      | `voip_oca_crm`                                        | `voip_oca_asterisk` (phase 2)              |
| -------------------- | ---------------------------------------- | ----------------------------------------------------- | ------------------------------------------ |
| Version              | `19.0.1.0.0`                             | `19.0.1.0.0`                                          | `19.0.1.0.0`                               |
| Licence              | `AGPL-3`                                 | `AGPL-3`                                              | `AGPL-3`                                   |
| Author               | `open-erp-suite contributors`            | same                                                  | same                                       |
| `development_status` | `Beta`                                   | `Beta`                                                | `Alpha`                                    |
| Depends              | `voip_oca`, `phone_validation`, `mail`   | `voip_oca_call_log`, `crm`                            | `voip_oca_call_log`                        |
| `auto_install`       | no                                       | yes (when its dependencies are installed; our design) | no                                         |
| Python               | `phonenumbers` (`external_dependencies`) | —                                                     | `requests` (already required by Community) |

- `voip_oca` is AGPL-3; depending on it is allowed by `standards/licences.md`. No code
  is copied from it, from `asterisk_click2dial` or from `base_phone`.
- **`phonenumbers` 8.12.57** (Apache-2.0), the version the maintainer pinned for
  `automation_oca_mass_mailing` (#28). Without the library Community keeps numbers as
  typed and nothing here can match, so the manifest declares it and
  `test-requirements.txt` pins it (already decided for the repository; the implementer
  adds the pin if it is not there yet). The agent image of 2026-11-30 does not have it
  installed.
- `voip_oca` is released on PyPI as `odoo-addon-voip_oca` 19.0.1.0.2 (AGPL-3), the same
  version as the 19.0 branch head. `test-requirements.txt` pins
  `odoo-addon-voip_oca==19.0.1.0.2` (Q7).

## Behaviour

Requirements R1–R40 are phase 1; R41–R54 are phase 2. "(our design)" marks behaviour no
source prescribes.

### A. Numbers (`voip_oca_call_log`)

- **R1. Normalisation.** A number is normalised to E.164 with Community's
  `_phone_format` (`force_format="E164"`, `raise_exception=False`) and the country of
  the context: the linked record's country when it has one (Community
  `_phone_get_country`), otherwise the current company's country. A number that
  `phonenumbers` 8.12.57 cannot parse, or finds impossible or invalid, has no normalised
  form. The module adds no parsing rules of its own.

  Examples, company country Dominican Republic (DO): `809-555-0100`, `(809) 555-0100`,
  `8095550100`, `18095550100` and `+1 809 555 0100` all give `+18095550100`;
  `+34 600 00 01 02` gives `+34600000102`; `809-555-01`, `100` and `018095550100` have
  no normalised form.

- **R2. Display form.** Wherever this spec shows a number to the user (pop-up, chatter
  note, call list column "Number"), it uses the international format of `phonenumbers`
  (`+1 809-555-0100`) when the number has a normalised form, and the number as received
  otherwise.

- **R3. Dial string.** Before the softphone dials, the server computes the string sent
  to the PBX in the SIP request URI. Each PBX has a **dial format** (our design):

  | Dial format             | Rule                                                                                                  | `+1 809-555-0100` from a DO company | `+34 600 00 01 02` from a DO company |
  | ----------------------- | ----------------------------------------------------------------------------------------------------- | ----------------------------------- | ------------------------------------ |
  | `e164_digits` (default) | E.164 without the `+`                                                                                 | `18095550100`                       | `34600000102`                        |
  | `e164`                  | E.164 with the `+`                                                                                    | `+18095550100`                      | `+34600000102`                       |
  | `local`                 | `phonenumbers.format_out_of_country_calling_number` from the company's country, then only digits kept | `18095550100`                       | `01134600000102`                     |

  and an optional **outbound prefix** of digits (for example `9`) put in front of the
  result for every number that has a normalised form. A number with no normalised form
  (an internal extension such as `100`, or `*72`) is dialled as typed, with spaces,
  dashes, dots and brackets removed and no prefix. The default `e164_digits` gives the
  same string `voip_oca` sends today for numbers stored with their country code.

  The `local` column is what `phonenumbers` 8.12.57 returns (`1 (809) 555-0100` and
  `011 34 600 00 01 02` before the digits are kept), checked in a scratch environment on
  2026-11-30.

- **R4. Contacts search.** In the widget's contacts tab, the search text also matches
  partners whose number is written differently, through Community's
  `phone_mobile_search` field: searching `8095550100` finds a partner stored as
  `+1 809-555-0100`. Text that is not a number still matches name and email as in
  `voip_oca`.

### B. Calls linked to records

- **R5. Click-to-call keeps the record.** When the user clicks a phone number on a saved
  record (form, list or kanban) and the softphone places the call, the call is created
  with that record as linked record. Its partner is:
  - the record itself when it is a `res.partner`;
  - otherwise the record's main partner as `voip_oca` computes it
    (`activity_main_partner_id`, which is the `partner_id` field when the model has
    one), when set;
  - otherwise the result of identification (R9) when it finds exactly one partner.

  On a record that is not saved yet, the call has no linked record.

- **R6. Calls from the widget.** A call started from the widget's contacts tab is linked
  to that partner. A call started from the recent-calls tab gets the linked record and
  partner of the call it was started from. A call typed on the keypad is linked by
  identification (R9–R11).

- **R7. Calls from an activity.** A call started from the widget's activity tab is
  linked to the activity's record (`res_model`, `res_id`) and to the activity itself,
  and keeps the activity's summary in `activity_name` (as `voip_oca` defines it).
  Community archives done activities in 19.0, so the link stays valid after the activity
  is done.

- **R8. Open the right document.** In the widget, "open document" and "send email" for
  an activity act on the activity's record (`res_model`/`res_id`), and the email
  composer's recipients are the record's main partner, not the activity's id (works
  around U2).

- **R9. Identification.** Given a number, the module looks it up in each registered
  identification source, in order of sequence. Phase 1 registers:

  | Source   | Module              | Sequence | Records searched                                                    |
  | -------- | ------------------- | -------- | ------------------------------------------------------------------- |
  | Contacts | `voip_oca_call_log` | 10       | active `res.partner`                                                |
  | Leads    | `voip_oca_crm`      | 20       | active `crm.lead` with `won_status` `pending` (lead or opportunity) |

  Other modules can register a source (model, sequence, extra domain) without changing
  this one (our design). For each source:
  1. **exact**: records whose `phone_sanitized` equals the normalised number (R1, with
     the receiving user's company country);
  2. **suffix**, only when step 1 finds nothing in **every** source: records whose
     `phone_sanitized` ends with the last N digits of the number (digits only), where N
     is the company's "digits to match" setting (R39, default 8). Skipped when N is 0 or
     the number has fewer than N digits.

  **Records with no stored E.164.** Community computes `phone_sanitized` with the
  record's country, otherwise with the company that is current when the record is saved.
  A record with no country, saved while that company had no country (or another one),
  can thus have none. In each step a source also matches records whose
  `phone_sanitized` is empty when:
  - exact step: one of the record's own number fields normalises (R1: the record's
    country, otherwise the receiving user's company country) to the normalised number;
  - suffix step: the digits of one of the record's own number fields end with the last N
    digits of the number.

  Records that do have a `phone_sanitized` are still compared on it alone (our design,
  issue #112).

  The search runs with the user's own access rights: record rules and the user's allowed
  companies apply, so a record the user cannot read is never found or named (our
  design).

- **R10. Results.** Identification returns all matched partners and leads, at most 10 of
  each, ordered by sequence of source then `write_date` descending then `id` descending,
  and a **best partner**:
  - the only partner matched; or
  - when several partners are matched but they all share one commercial partner
    (`commercial_partner_id`) and exactly one of them is that commercial partner, that
    one; otherwise
  - none ("ambiguous"): the call has no partner until the user picks one (R23).

  Leads matched through their own `phone_sanitized` and open leads whose `partner_id` is
  the best partner are both listed (each lead once).

- **R11. Linking on identification.** A call created by identification (incoming calls,
  keypad calls) gets the best partner as partner and as linked record; in
  `voip_oca_crm`, when exactly one open lead is listed, that lead is the linked record
  instead (and the partner stays the best partner).

### C. What a call records

- **R12. Duration.** A call's duration in seconds is `end_date - start_date` when both
  are set, else 0. It is stored. It is shown as `m:ss` under one hour and `h:mm:ss` from
  one hour (`125` → `2:05`, `3723` → `1:02:03`, `0` → `0:00`).

- **R13. Final states.** The module completes `voip_oca`'s state machine (our design):

  | Event (softphone)                                                     | `voip_oca` today | With this module                            |
  | --------------------------------------------------------------------- | ---------------- | ------------------------------------------- |
  | Outgoing, answered, then hung up by either side                       | `terminated`     | `terminated`                                |
  | Outgoing, the user hangs up before the other side answers             | `terminated`     | `aborted`                                   |
  | Outgoing, the other side sends a final error response (4xx, 5xx, 6xx) | `rejected`       | `rejected`, with the SIP status code stored |
  | Incoming, answered, then hung up                                      | `terminated`     | `terminated`                                |
  | Incoming, the caller hangs up before the user answers                 | `rejected`       | `missed`                                    |
  | Incoming, the user declines                                           | `rejected`       | `rejected`                                  |
  | Incoming while the user is already in a call (R24)                    | (U1)             | `missed`                                    |

  Every final state sets `end_date`. `start_date` is set only when the call was
  answered.

- **R14. Outcome.** Each call has an outcome. When the call reaches its final state the
  module sets a default outcome (our design):

  | Direction | Final state          | SIP status code    | Default outcome |
  | --------- | -------------------- | ------------------ | --------------- |
  | either    | `terminated`         | —                  | `answered`      |
  | outgoing  | `aborted`            | —                  | `no_answer`     |
  | outgoing  | `rejected`           | 486, 600           | `busy`          |
  | outgoing  | `rejected`           | 404, 484, 485, 604 | `wrong_number`  |
  | outgoing  | `rejected`           | 408, 480, 487, 603 | `no_answer`     |
  | outgoing  | `rejected`           | any other, or none | `failed`        |
  | incoming  | `missed`, `rejected` | —                  | `missed`        |

  Outcomes and their labels (our wording): `answered` "Talked", `no_answer` "No answer",
  `busy` "Busy", `voicemail` "Left a voicemail", `wrong_number` "Wrong number", `failed`
  "Could not connect", `missed` "Missed". `voicemail` is only ever set by the user.

- **R15. Company.** A call belongs to the company that was the user's current company
  when it was created.

- **R16. Read-only facts.** After creation, number, direction, user, PBX, company, dates
  and SIP status code change only through the softphone's own methods (accept, reject,
  terminate, miss, fail) and only on the user's own calls. Through the form, list or
  RPC, a user may change only outcome, note, partner and linked record. A "Calls: All"
  member may change those four fields on any call they can read (our design).

### D. Wrap-up and chatter

- **R17. Chatter note.** When a call reaches its final state and has a linked record
  whose model has a chatter (`mail.thread`), one internal note (subtype `mail.mt_note`)
  is logged on that record, authored by the call's user. Its text (our wording, English
  source strings, translatable):
  - outgoing: `Outgoing call to {number} by {user}, {duration}, {outcome}.`
  - incoming: `Incoming call from {number} to {user}, {duration}, {outcome}.`

  where `{number}` is the display form (R2), `{user}` the user's name, `{duration}` per
  R12 and `{outcome}` the outcome label. When the call has a note, the note follows as a
  second paragraph. No note is logged for a call without a linked record. The note is
  logged once per call; the call keeps a reference to it.

- **R18. Wrap-up panel.** When a softphone call reaches its final state, the widget
  shows a wrap-up panel for it instead of returning to the list (our design). The panel
  shows the linked record's name and offers:
  - **Outcome**, preset to the default (R14);
  - **Note**, free text;
  - **Mark the activity done**, shown only when the call is linked to an activity that
    is still active; ticked when the outcome is `answered`;
  - **Schedule a follow-up call**, off by default; when ticked, a date (default: today
    plus the Community "Call" activity type's delay, 2 days in Community's data) and a
    summary (default `Follow-up call`, our wording).

  **Save** applies R19–R21. **Skip** closes the panel and changes nothing (the note of
  R17 is already logged with the default outcome). A new incoming call closes an open
  panel without saving.

- **R19. Saving the wrap-up** stores outcome and note on the call and replaces the body
  of the chatter note of R17 with the new text (Community's message content update, so
  the record keeps exactly one note for the call). If the call has no linked record,
  only the call is updated.

- **R20. Activity done.** With "Mark the activity done" ticked, the activity is marked
  done through Community's `action_feedback`, with the call's note as feedback, or the
  outcome label when there is no note. Community's own access checks for marking an
  activity done apply unchanged.

- **R21. Follow-up.** With "Schedule a follow-up call" ticked, a new activity of
  Community type "Call" (`mail.mail_activity_data_call`) is created on the linked
  record, assigned to the current user, with the chosen date and summary. Not offered
  when the linked record has no activities (`mail.activity.mixin`) or there is no linked
  record.

- **R22. Later edits.** Changing outcome or note on a call later (form or list) also
  updates its chatter note (R19).

### E. Incoming calls and the pop-up

- **R23. Pop-up.** When an incoming call rings, the widget opens (as `voip_oca` does)
  and shows, under the caller's number in display form:
  - the best partner (name, company, photo) when there is one;
  - when identification is ambiguous, the list of matched partners; picking one makes it
    the call's partner and linked record (R11 rules then apply to leads);
  - with `voip_oca_crm`, the listed leads (R34);
  - when nothing matched: "Unknown caller" and the actions of R36.

  Accepting or declining the call does not depend on any of this.

- **R24. Busy.** An incoming call that arrives while the user already has a call in
  progress is rejected with SIP status 486, is logged as an incoming call in state
  `missed` (outcome `missed`) linked by identification, and changes nothing about the
  call in progress: no ringing, no pop-up, the widget keeps showing the current call
  (works around U1).

- **R25. Access in the pop-up.** The pop-up shows only records the receiving user may
  read (R9). It never shows a name it got from a record the user cannot read.

- **R26. Several tabs.** One incoming call gives one call record for the user, however
  many browser tabs receive the INVITE (our design). The softphone sends the INVITE's
  SIP `Call-ID` with `create_call`; when a call of the same user with the same `Call-ID`
  exists, `create_call` returns it instead of creating another. The ringing tone plays
  in one tab only, as in `voip_oca`.

### F. Access and companies

- **R27. Groups** (our design), under a privilege "Calls":
  - **Calls: Own** — implied by `base.group_user`: read the user's own calls (`user_id`
    is the user), create calls for themselves, change outcome, note, partner and linked
    record on them (R16). Cannot delete.
  - **Calls: All** — read every call of the allowed companies, change the four editable
    fields on them, delete calls. Implied by `base.group_system`. With `voip_oca_crm`,
    also implied by `sales_team.group_sale_manager` (Q4).

- **R28. Companies.** A user sees only calls whose company is among their allowed
  companies (a global rule, our design), whatever their group.

- **R29. Linked records.** Linking a call to a record (click-to-call, the RPC, the form)
  requires read access to that record; otherwise the link is dropped silently and the
  call is still created (our design). Only models that exist and are not transient can
  be linked. The linked record's name is stored when it is linked, so lists show it even
  to users who cannot open it later.

- **R30. Softphone methods.** Accept, reject, terminate, miss, fail and save wrap-up act
  only on calls the user owns. Called on another user's call they raise an access error
  and change nothing.

- **R31. PBX and company.** A PBX gets an optional company. A user's PBX must have no
  company or a company among the user's allowed companies; a mismatch is refused when
  saving the user.

- **R32. Credentials.** The module does not change how `voip_oca` stores SIP credentials
  (they must reach the browser to register). The user and preferences forms show the SIP
  password with the password widget (our design).

### G. CRM (`voip_oca_crm`)

- **R33. Lead source.** Registers the lead source of R9 (sequence 20).
- **R34. Leads in the pop-up.** For each listed lead the pop-up shows its name, stage,
  salesperson and expected revenue, open leads only; clicking one opens it in the main
  window and makes it the call's linked record.
- **R35. Click-to-call on leads.** R5 applies: calling from a lead's phone links the
  call to the lead and sets the partner to the lead's `partner_id` when set.
- **R36. Unknown caller.** Besides `voip_oca`'s "create contact" (prefilled phone), the
  pop-up offers "Create a lead": a lead form opens in a dialog with the phone set to the
  number and the salesperson set to the user. When either dialog is saved, the new
  record becomes the call's linked record (and partner, for a contact).
- **R37. Counts.** Lead and opportunity forms get a "Calls" button with the number of
  calls linked to the lead; partner forms (from `voip_oca_call_log`) get one counting
  calls whose partner is the partner or one of its contacts (`child_of`). Counts respect
  R27–R28. Clicking opens the list filtered the same way.
- **R38. Lead link field.** Calls get a stored lead field, set when the linked record is
  a lead, so calls can be filtered and grouped by lead and by sales team (the lead's
  team).

### H. Settings and views

- **R39. Company setting.** "Digits to match" on the company (Settings > General
  Settings, section of `voip_oca` or a new "Calls" block): integer, default 8; 0
  disables suffix matching; values 1 to 5 and above 15 are refused (our design).
- **R40. Views.** A "Calls" menu under CRM (with `voip_oca_crm`) and under Settings >
  Technical (kept from `voip_oca`); list (date, user, direction, number in display form,
  partner, linked record, duration, outcome), form (read-only facts, editable fields per
  R16, button to open the linked record), pivot and graph (count and total duration by
  user, outcome, day). Filters: My calls, Incoming, Outgoing, Missed, Today, Last 7
  days; group by user, outcome, direction, linked model, and (with `voip_oca_crm`) sales
  team. PBX form: dial format, outbound prefix, company.

## Phase 2: `voip_oca_asterisk`

### I. Configuration

- **R41. ARI connection on the PBX.** A PBX can be marked as Asterisk with: ARI base URL
  (for example `https://pbx.example.test:8089`), ARI user and password (visible to
  administrators only), dialplan context for click-to-call (default `from-internal`, our
  design: FreePBX's usual internal context), priority (default 1), ring timeout in
  seconds (1–120, default 30), and an event token (random, 32 characters or more,
  generated on creation, re-generable).
- **R42. Desk phone per user.** A user gets a "Call with" choice: `softphone` (default,
  `voip_oca` behaviour) or `desk phone`, an ARI endpoint (for example `PJSIP/201`) and
  an extension (for example `201`). With `desk phone`, the browser does not register
  with SIP; clicks on numbers go to R44.
- **R43. Connection test.** A "Test connection" button sends
  `GET {ARI URL}/ari/asterisk/info` with HTTP Basic authentication and reports success
  on HTTP 200, or the HTTP status or network error otherwise.

### J. Click-to-call through ARI

- **R44. Originate.** For a desk-phone user, click-to-call (R5–R7 for links) creates the
  call (outgoing, state `calling`) and sends `POST {ARI URL}/ari/channels` with HTTP
  Basic authentication and the query parameters `endpoint` = the user's endpoint,
  `extension` = the dial string (R3), `context`, `priority`, `timeout` = the ring
  timeout, `callerId` = `"<linked record name>" <<dial string>>` (so the user's phone
  shows whom it is calling; our design), and `channelId` = a new UUID stored on the
  call. The JSON body is `{"variables": {"CALLLOG_CALL_ID": "<call id>"}}` (our variable
  name). Connect timeout 5 s, read timeout 10 s (our design).
- **R45. Originate result.** HTTP 200: the call stays `calling` until events arrive
  (R48). HTTP 400, 401, 403, 404, 409, 5xx, a timeout or a connection error: the call is
  set to `aborted` with outcome `failed`, the user sees a notification naming the cause
  (for 401/403: "Asterisk refused the ARI user"), and the error is logged without the
  password. No traceback reaches the user.
- **R46. Hang-up.** While a desk-phone call is `calling` or `ongoing`, the widget offers
  "Hang up", which sends `DELETE {ARI URL}/ari/channels/{channelId}?reason=normal`. HTTP
  204 or 200: done (the hangup event finishes the call). HTTP 404: the channel is
  already gone; the call is finished now as if a `hangup` event with an empty
  `dialstatus` had arrived (R48: `terminated` if it had been answered, otherwise
  `rejected` with outcome `no_answer`). Other errors: notification, call unchanged.

### K. Call events from the dialplan

- **R47. Event endpoint.** `POST /voip_oca_asterisk/event` accepts
  `application/x-www-form-urlencoded` bodies (what Asterisk's `CURL()` function sends by
  default) with an `X-Calllog-Token` header (set with `CURLOPT(httpheader)`). Fields:

  | Field        | Meaning                                                                                               |
  | ------------ | ----------------------------------------------------------------------------------------------------- |
  | `event`      | `ringing`, `answered` or `hangup`                                                                     |
  | `uniqueid`   | the channel's `${UNIQUEID}`                                                                           |
  | `linkedid`   | `${CHANNEL(linkedid)}`, the id of the oldest channel of the call                                      |
  | `call_id`    | `${CALLLOG_CALL_ID}` when the call was originated by R44, else empty                                  |
  | `from`       | caller number (`${CALLERID(num)}`)                                                                    |
  | `to`         | the called extension or number                                                                        |
  | `direction`  | `in` (external caller to an extension) or `out`                                                       |
  | `dialstatus` | on `hangup`: `${DIALSTATUS}` (ANSWER, BUSY, NOANSWER, CANCEL, CONGESTION, CHANUNAVAIL…), may be empty |

  The token identifies the PBX. Unknown or missing token: HTTP 404 with an empty body,
  nothing stored. Missing or invalid `event`/`linkedid`: HTTP 400. Accepted: HTTP 200
  with body `ok`. The endpoint is `auth="none"`, CSRF-exempt, and runs as a technical
  user limited to the PBX's company (our design).

- **R48. Event handling.** Events are matched to a call by `call_id`, else by the PBX
  and `linkedid`:
  - `ringing`, `direction=in`, no matching call: if `to` is the extension of a
    desk-phone user of that PBX, an incoming call is created for that user with
    identification (R9–R11), and the user's browser receives a bus notification that
    opens the pop-up (R23) without a softphone. If no user has that extension, nothing
    is stored (HTTP 200).
  - `answered`: sets `start_date` and state `ongoing`.
  - `hangup`: sets `end_date` and the final state: `terminated` if answered; otherwise
    incoming `missed`, outgoing `rejected` with outcome by `dialstatus` (BUSY → `busy`,
    NOANSWER or CANCEL → `no_answer`, CONGESTION or CHANUNAVAIL → `failed`, empty or
    other → `no_answer`); then R17 (chatter note) and R18 (wrap-up panel, pushed to the
    user's browser by bus).
- **R49. Idempotence.** The same event (`event`, `linkedid`) received twice changes
  nothing the second time. An `answered` or `hangup` for an unknown call is ignored
  (HTTP 200). Events for a call already in a final state are ignored.
- **R50. Stale calls.** A scheduled job, every 15 minutes, finishes desk-phone calls
  that are still `calling` or `ongoing` 4 hours after creation: state `aborted`, outcome
  `failed`, `end_date` = now (our design: events can be lost).
- **R51. Dialplan example.** The module's `readme/CONFIGURE.md` gives a dialplan example
  (our own) for FreePBX's `extensions_custom.conf` that posts the three events with
  `CURL()` and `CURLOPT(httpheader)`, using `Dial()`'s `DIALSTATUS` and the `U()` option
  for the answered event, and `CHANNEL(hangup_handler_push)` for the hangup event. It is
  documentation; tests do not depend on it.

### L. Phase 2 access

- **R52.** ARI password and event token are readable only by `base.group_system`. They
  never appear in session info, bus messages, logs or error notifications.
- **R53.** A desk-phone user's calls follow R27–R30 like softphone calls.
- **R54.** The event endpoint creates and updates calls only for users of the token's
  PBX whose allowed companies include the PBX's company (when the PBX has one).

## Data

All names are ours unless they belong to Community or `voip_oca`.

**`voip.call`** (from `voip_oca`), fields added by `voip_oca_call_log`:

| Field                   | Type                            | Notes                                                                                                                     |
| ----------------------- | ------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `company_id`            | Many2one `res.company`          | required, default current company (R15)                                                                                   |
| `phone_e164`            | Char                            | normalised number (R1), empty when none                                                                                   |
| `dial_string`           | Char                            | what was dialled (R3), outgoing only                                                                                      |
| `res_model`             | Char                            | linked record model                                                                                                       |
| `res_id`                | Many2oneReference (`res_model`) | linked record id                                                                                                          |
| `record_name`           | Char                            | linked record's display name at link time (R29)                                                                           |
| `activity_id`           | Many2one `mail.activity`        | `ondelete="set null"`, with `active_test=False` context (R7)                                                              |
| `duration`              | Integer (seconds)               | stored compute (R12)                                                                                                      |
| `sip_status_code`       | Integer                         | final response code of a rejected outgoing call (R13)                                                                     |
| `sip_call_id`           | Char, indexed                   | SIP `Call-ID` of the dialog (R26)                                                                                         |
| `outcome`               | Selection                       | R14 values                                                                                                                |
| `note`                  | Text                            | wrap-up note                                                                                                              |
| `message_id`            | Many2one `mail.message`         | the chatter note of R17, `ondelete="set null"`                                                                            |
| `candidate_partner_ids` | Many2many `res.partner`         | matches when identification was ambiguous (R10, R23); not stored after a pick (our design: cleared when a partner is set) |

Added by `voip_oca_crm`: `lead_id` (Many2one `crm.lead`, stored compute from
`res_model`/`res_id`, R38), `team_id` (related `lead_id.team_id`, stored).

Added by `voip_oca_asterisk`: `ari_channel_id` (Char), `pbx_linkedid` (Char, indexed
with `pbx_id`), `last_event_keys` (Char, the processed `event:linkedid` pairs, R49).

**`voip.pbx`** (from `voip_oca`): `company_id` (Many2one, optional, R31), `dial_format`
(Selection `e164_digits`/`e164`/`local`, default `e164_digits`), `outbound_prefix`
(Char, digits only, R3). Phase 2: `is_asterisk` (Boolean), `ari_url`, `ari_username`,
`ari_password` (groups `base.group_system`), `ari_context`, `ari_priority`,
`ari_timeout`, `event_token` (groups `base.group_system`).

**`res.company`**: `call_match_digits` (Integer, default 8, R39).

**`res.users`** (phase 2): `call_device` (Selection `softphone`/`desk_phone`),
`ari_endpoint` (Char), `pbx_extension` (Char); unique (`voip_pbx_id`, `pbx_extension`)
when set.

**`res.partner`**: `call_count` (compute, R37). **`crm.lead`**: `call_count` (compute,
R37).

**Identification source registry** (our design): a method on `voip.call` (or an abstract
model) returning, per source, model name, sequence and extra domain; each module extends
it by inheritance.

**RPC surface used by the widget** (our names; the implementer may rename, the tests
follow): `create_call(values)` accepts the extra keys `res_model`, `res_id`,
`activity_id` and returns `voip_oca`'s `format_call()` plus `identification`
(`partners`, `leads`, `best_partner_id`) and `record` (`model`, `id`, `name`);
`fail_call(sip_status_code)`; `miss_call()`; `set_linked_record(res_model, res_id)`;
`save_wrap_up(outcome, note, mark_activity_done, followup_date, followup_summary)`;
`get_dial_string()`.

## Acceptance tests

Common fixtures (all fictional; numbers in the 555-01xx range):

- Company **C1** "Ventas Ejemplo SRL", country DO, `call_match_digits` 8.
- Company **C2** "Ejemplo Iberia SL", country ES.
- PBX **P1** "Test PBX", `mode` `test`, domain `pbx.example.test`, WebSocket
  `wss://pbx.example.test:8089/ws`, dial format `e164_digits`, no prefix, company C1. JS
  unit tests and tours set P1 to `prod` and load the fake SIP agent (Integrations) in
  place of SIP.js, so the softphone is "connected" without any socket.
- Users (all in C1 only unless stated):
  - **Sam** "Sam Seller": Sales / User: Own Documents Only, PBX P1, SIP user `201`.
  - **Otto** "Otto Other": Sales / User: Own Documents Only, PBX P1, SIP user `202`.
  - **Mia** "Mia Manager": Sales / Administrator (so Calls: All with `voip_oca_crm`),
    allowed companies C1 and C2.
- Partners (company C1 unless stated):
  - **Ana** "Ana Pérez", phone `809-555-0100`.
  - **Acme** "Acme Muebles SRL" (company type), phone `+1 829-555-0102`; its contact
    **Bruno** "Bruno Díaz", phone `(829) 555-0102`.
  - **Diego** "Diego Ruiz", company C2, country ES, phone `600 00 01 02`.
- Leads (C1): **L1** "20 sillas de oficina", type opportunity, phone `(809) 555-0101`,
  contact name "Carla Gómez", no partner, salesperson Sam, stage New; **L2** "Mesa de
  reuniones", partner Ana, salesperson Sam, stage New; **L3** "Archivo viejo", phone
  `809-555-0101`, salesperson Sam, marked lost (inactive).
- `phonenumbers` 8.12.57 installed. No test opens a network connection: the softphone
  runs against the fake SIP agent of the Integrations section, ARI against a local fake
  ARI server.

Python (`TransactionCase` unless stated), `voip_oca_call_log` and `voip_oca_crm`:

1. (R1, R2) As Sam in C1, normalising `809-555-0100`, `(809) 555-0100`, `8095550100`,
   `18095550100` and `+1 809 555 0100` each gives `+18095550100` with display
   `+1 809-555-0100`; `+34 600 00 01 02` gives `+34600000102`; `809-555-01`, `100` and
   `018095550100` give no normalised form and display as received.
2. (R3) With P1 at `e164_digits`, `get_dial_string` for `+1 809-555-0100` is
   `18095550100` and for `+34 600 00 01 02` is `34600000102`; at `e164`: `+18095550100`
   and `+34600000102`; at `e164_digits` with outbound prefix `9`: `918095550100`; for
   `100` in every format, with or without prefix: `100`; for `*72`: `*72`; at `local`:
   `18095550100` and `01134600000102`.
3. (R9, R10, R11) As Sam,
   `create_call({"phone_number": "18095550100", "type_call": "incoming"})` gives partner
   Ana, `identification.partners` = [Ana], leads = [L2] (through Ana), linked record L2
   (one open lead), `phone_e164` `+18095550100`.
4. (R9, R11) As Sam, incoming `8095550101` gives no partner, leads = [L1] (L3 is lost
   and not listed), linked record L1.
5. (R9) As Sam, incoming `018095550100` (no normalised form): suffix `95550100` finds
   Ana; result as in test 3. With `call_match_digits` 0 the same call finds nothing.
   Incoming `5550100` (7 digits, fewer than 8, and no normalised form) finds nothing.
6. (R10) As Sam, incoming `8295550102` matches Acme and Bruno; both share commercial
   partner Acme and Acme is one of them, so the best partner is Acme. Then Bruno's
   `parent_id` is cleared: the same call is ambiguous, partner empty, candidates [Bruno,
   Acme] (equal `write_date` inside the test, so `id` descending; Bruno was created
   after Acme).
7. (R9, R25) L1's salesperson is Sam (personal-leads rule). As Otto, incoming
   `8095550101` lists no lead and the call has no linked record; the returned data does
   not contain the text "20 sillas".
8. (R9, R28) As Sam (C1 only), incoming `+34 600 00 01 02` finds nothing (Diego is in
   C2). As Mia with C1 and C2 active, the same number finds Diego.
9. (R5, R29, R35) As Sam,
   `create_call({"phone_number": "+1 809-555-0101", "type_call": "outgoing", "res_model": "crm.lead", "res_id": L1.id})`
   links L1, `record_name` "20 sillas de oficina", no partner, `lead_id` L1. The same
   with `res_model` `res.partner`, `res_id` Ana links Ana and sets partner Ana. As Otto,
   with `res_model` `crm.lead`, `res_id` L1: the call is created without link and
   without error. With `res_model` `res.config.settings` (transient): no link.
10. (R12, R13, R14, R15, R17) As Sam, an outgoing call linked to L1, accepted at
    2026-12-01 10:00:00 and terminated at 10:02:05 (time frozen): company C1, state
    `terminated`, duration 125, outcome `answered`; L1 has exactly one new internal
    note, author Sam's partner, body text
    `Outgoing call to +1 809-555-0101 by Sam Seller, 2:05, Talked.`; the call's
    `message_id` is that note.
11. (R13, R14) Outgoing calls of Sam, never accepted: `fail_call(486)` → `rejected`,
    `busy`; `fail_call(600)` → `busy`; `fail_call(404)` → `wrong_number`;
    `fail_call(480)` → `no_answer`; `fail_call(603)` → `no_answer`; `fail_call(503)` →
    `failed`; `fail_call(0)` → `failed`; `terminate_call()` → `aborted`, `no_answer`,
    duration 0. Incoming, never accepted: `miss_call()` → `missed`, `missed`;
    `reject_call()` → `rejected`, `missed`. Every one has `end_date` set and
    `start_date` empty.
12. (R17) An incoming call from `+1 809-555-0100` linked to Ana, missed at once: Ana's
    note reads `Incoming call from +1 809-555-0100 to Sam Seller, 0:00, Missed.` A call
    with no linked record (incoming `+1 849-555-0104`, no match) logs no note anywhere.
13. (R18, R19, R20) Sam has an activity of type "Call", summary "Llamar a Carla", on L1.
    A call from that activity (`activity_id` set) is answered 10:00:00, terminated
    10:00:40.
    `save_wrap_up("answered", "Quiere cotización el lunes", True, False, False)`: the
    call's outcome and note are saved; L1 still has one call note, whose body is now
    `Outgoing call to +1 809-555-0101 by Sam Seller, 0:40, Talked.` then the paragraph
    `Quiere cotización el lunes`; the activity is archived (done) with feedback
    `Quiere cotización el lunes`; `activity_name` is "Llamar a Carla".
14. (R21) Same call,
    `save_wrap_up("no_answer", "", False, "2026-12-03", "Volver a llamar")`: a new
    active activity on L1, type `mail.mail_activity_data_call`, user Sam, deadline
    2026-12-03, summary "Volver a llamar"; the original activity is untouched. For a
    call without linked record, the follow-up arguments are ignored and no activity is
    created.
15. (R16, R22, R30) As Sam on his own terminated call: writing `outcome` `voicemail` and
    `note` "Dejé mensaje" succeeds and updates the chatter note; writing `duration`,
    `phone_number`, `start_date` or `user_id` raises an access or user error. As Otto,
    `terminate_call` or `save_wrap_up` on Sam's call raises an access error and nothing
    changes.
16. (R27, R28) Calls: Sam has 3 (C1), Otto 2 (C1), and Mia 1 in C2. Sam's search returns
    his 3; Otto's his 2; Mia with C1 and C2 active returns 6, with only C1 active 5. Sam
    cannot unlink his own call (access error); Mia can. Sam cannot create a call with
    `user_id` Otto.
17. (R31) Setting Sam's PBX to a PBX of company C2 is refused (Sam is only in C1); a PBX
    with no company is accepted.
18. (R37, R38) Fixture calls created as superuser, all in C1: two of Sam's linked to L1,
    one of Otto's linked to L1, one of Sam's linked to Bruno, one of Mia's linked to
    Acme. L1's "Calls" count is 3 for Mia and 2 for Sam; Acme's count is 2 for Mia (Acme
    and its contact Bruno) and 1 for Sam; Ana's is 0. Grouping Mia's call list by
    `team_id` puts the three L1 calls under L1's sales team.
19. (R4) As Sam, the widget's contact search `8095550100` returns Ana; `Ana` returns
    Ana; `zzz` returns nothing.
20. (R39) Setting `call_match_digits` to 3 or 16 is refused; 0, 6, 8 and 15 are
    accepted.
21. (R36) As Sam, an unknown incoming call `+1 849-555-0104`; then a lead created
    through the "create a lead" path (the server call the dialog's save triggers, with
    the call id in context): the new lead has phone `+1 849-555-0104`, salesperson Sam,
    and is the call's linked record. Same with a new contact: linked record and partner.
22. (R26) As Sam, `create_call` twice with `type_call` `incoming`, number `18095550100`
    and `sip_call_id` `a84b4c76e66710@pbx.example.test` returns the same call id both
    times; a third time with another `sip_call_id` creates a new call.

JS unit tests (hoot, `web.assets_unit_tests`, mock server, fake SIP agent):

23. (R5, R6) A lead form with phone `(809) 555-0101`, softphone connected (fake agent):
    clicking the number calls `create_call` with `res_model` `crm.lead` and the lead's
    id, and the fake agent receives an INVITE to `sip:18095550101@pbx.example.test` (the
    dial string from the server). In the widget: calling Ana from the contacts tab sends
    `res_model` `res.partner` and Ana's id; calling again from the recent-calls entry of
    the L1 call sends `res_model` `crm.lead` and L1's id; typing `8095550100` on the
    keypad and calling sends no `res_model`.
24. (R8) In the widget's activity tab, an activity with id 7 on lead id 3: "open
    document" opens `crm.lead` id 3; "send email" opens the composer for `crm.lead` id 3
    with recipients the lead's partner.
25. (R13) The fake agent rejects an outgoing INVITE with 486: `fail_call` is called
    with 486. The fake caller cancels an incoming INVITE before answer: `miss_call` is
    called.
26. (R24) During an established call, the fake agent delivers a second INVITE: it is
    answered 486, `create_call` is called once more with state `missed` for the second
    number, the widget still shows the first call, no ringing tone starts.
27. (R18) After a call ends, the wrap-up panel shows with outcome preset per R14 and
    "Mark the activity done" only when the call came from an activity; Save calls
    `save_wrap_up` with the entered values; Skip calls nothing.

Tours (`HttpCase`, real browser, fake SIP agent bundle):

28. (R5, R10, R17, R18, R19) Sam opens L1, clicks the phone number; the widget shows the
    call to "20 sillas de oficina"; the fake far end answers; Sam hangs up; the wrap-up
    panel appears; Sam picks "Talked", types "Envío cotización", saves; L1's chatter
    shows `Outgoing call to +1 809-555-0101 by Sam Seller, …, Talked.` and
    `Envío cotización`.
29. (R23, R34) The fake agent delivers an incoming INVITE from `18095550100`: the widget
    opens with "Ana Pérez" and the lead "Mesa de reuniones" (stage New, Sam); Sam clicks
    the lead; the lead form opens; Sam answers and hangs up; the call is linked to L2.
30. (R36) An incoming INVITE from `18495550104`: the pop-up shows "Unknown caller" and
    `+1 849-555-0104`; Sam clicks "Create a lead", enters the name "Lead desde llamada"
    and saves; the call is linked to the new lead.

Phase 2 (`voip_oca_asterisk`), fake ARI server on `127.0.0.1` (random port), events
through `HttpCase.url_open`:

31. (R41, R43) Test connection: fake answers `GET /ari/asterisk/info` 200 → success; 401
    → failure naming 401; server stopped → failure naming the connection error. The fake
    checks the `Authorization: Basic` header for user `crm-calls` (fixture), password
    `s3cret-test`.
32. (R42, R44) P1 marked Asterisk with ARI URL of the fake, context `from-internal`,
    priority 1, timeout 30; Sam on desk phone, endpoint `PJSIP/201`, extension `201`.
    Click-to-call from L1: the fake receives `POST /ari/channels` with query
    `endpoint=PJSIP/201`, `extension=18095550101`, `context=from-internal`,
    `priority=1`, `timeout=30`, `callerId="20 sillas de oficina" <18095550101>`,
    `channelId` = the call's `ari_channel_id`, and JSON body
    `{"variables": {"CALLLOG_CALL_ID": "<call id>"}}`. Answers 200 with a Channel JSON:
    call stays `calling`. Sam's session info has `voip.mode` `test`, so his browser does
    not register with SIP.
33. (R45) The fake answers 400, 401, 409, 500, or does not answer within the read
    timeout (fake sleeps 11 s; the test patches the timeout to 1 s): each time the call
    becomes `aborted`, `failed`, a notification is sent to Sam, and the log line does
    not contain `s3cret-test`.
34. (R46) Hang-up on the call of test 32: the fake receives
    `DELETE /ari/channels/<id>?reason=normal` and answers 204; the call is unchanged
    until the hangup event. Answering 404 instead: the call is finished (`rejected` for
    outgoing, outcome `no_answer`).
35. (R47, R48) Events for P1's token: `ringing` with `direction=in`, `from=8095550100`,
    `to=201`, `linkedid=1764590400.11` → 200 `ok`, an incoming call for Sam with partner
    Ana and linked record L2, and a bus notification for Sam; `answered` (same linkedid)
    → `ongoing`, `start_date` set; `hangup` with `dialstatus=ANSWER` → `terminated`,
    outcome `answered`, note on L2, a bus notification with the wrap-up for Sam.
36. (R48) For the originated call of test 32: `answered` then `hangup` with
    `call_id=<id>` → `terminated`. A second originated call, `hangup` with
    `dialstatus=BUSY` and no `answered` → `rejected`, `busy`; another with `NOANSWER` →
    `no_answer`; with `CHANUNAVAIL` → `failed`.
37. (R47, R49, R54) Wrong token → 404, empty body, no call. Missing `linkedid` → 400.
    The `hangup` of test 35 sent twice → second time nothing changes (one chatter note).
    `ringing` to extension `299` (no user) → 200, no call. `answered` for an unknown
    linkedid → 200, nothing stored.
38. (R50) A desk-phone call created 4 h 1 min ago in state `ongoing`: the job sets it
    `aborted`, `failed`; one created 3 h 59 min ago is untouched.
39. (R52) Sam's session info and the bus messages of test 35 contain neither
    `s3cret-test` nor the event token; Sam reading `ari_password` on P1 raises an access
    error.

Installation:

40. (R32, R40, all) `voip_oca_call_log` and `voip_oca_crm` install on a database with
    `crm` and `voip_oca`, with and without demo data, and `voip_oca_crm` auto-installs
    when both are present; `voip_oca`'s own tests still pass with our modules installed;
    the "Calls" menu under CRM opens the list of R40; in the user form and the
    preferences form `voip_password` is rendered as a password input.
41. (R9, R10, R11) In C1, a lead with no country and phone `809-555-0171`, saved while a
    company without a country is current, so its `phone_sanitized` is empty. As Sam,
    incoming `809-555-0171` and incoming `018095550171` each list the lead, and the call
    is linked to it.

## Integrations

- **SIP over WebSocket (RFC 7118)** through SIP.js 0.21.2 (MIT), as loaded by
  `voip_oca`. The WebSocket sub-protocol is `sip`; Via transport `WS`/`WSS`; SIP URIs
  with `transport=ws`. We add no library. Asterisk serves it through its HTTP server
  (TLS port 8089 in its WebRTC guide) with a PJSIP transport `protocol=wss` and
  endpoints with `webrtc=yes`.
- **SIP responses** used by R13/R14: 404, 408, 480, 484, 485, 486, 487, 600, 603, 604
  (RFC 3261 codes, mapped per Asterisk's hangup-cause table where it overlaps).
- **Community `phone_validation`**: `_phone_format`, `_phone_format_number`,
  `_phone_get_country`, `mail.thread.phone` (`phone_sanitized`, `phone_mobile_search`),
  `phonenumbers` 8.12.57.
- **Asterisk REST Interface (phase 2)**: HTTP Basic auth (`ari.conf` user).
  `GET /ari/asterisk/info`; `POST /ari/channels` (query `endpoint` required,
  `extension`, `context`, `priority`, `label`, `app`, `appArgs`, `callerId`, `timeout`
  default 30, `channelId`, `otherChannelId`, `originator`, `formats`; body `variables`;
  errors 400 invalid parameters, 409 channel id exists);
  `DELETE /ari/channels/{channelId}` (query `reason_code` or `reason` in `normal`,
  `busy`, `congestion`, `no_answer`, `timeout`, `rejected`, `unallocated`,
  `normal_unspecified`, `number_incomplete`, `codec_mismatch`, `interworking`,
  `failure`, `answered_elsewhere`; errors 400, 404). Channel model fields: `id` (same as
  AMI `Uniqueid`), `name`, `state`, `caller` {`name`, `number`}, `connected`,
  `accountcode`, `dialplan`, `creationtime`, `protocol_id`. ARI events (not used in
  phase 2, recorded for later): `StasisStart`, `ChannelStateChange`, `Dial` (`caller`,
  `peer`, `dialstatus`), `ChannelDestroyed` (`cause`, `cause_txt`).
- **Asterisk dialplan (phase 2)**: `CURL(url,post-data)` (POST when post-data is given,
  default content type `application/x-www-form-urlencoded`), `CURLOPT(httpheader)`,
  `CURLOPT(conntimeout)`, `CURLOPT(httptimeout)`; `Dial()` variables `DIALSTATUS`
  (`ANSWER`, `BUSY`, `NOANSWER`, `CANCEL`, `CONGESTION`, `CHANUNAVAIL`, …),
  `ANSWEREDTIME`, `DIALEDTIME`, and option `U(routine^args)`;
  `CHANNEL(hangup_handler_push)`.
- **Asterisk Manager Interface (recorded for a later AMI listener; not used in phases
  1–2)**: TCP port 5038, messages of `Key: Value` lines ended by `\r\n` and a blank
  line. Actions: `Originate` (`ActionID`, `Channel`, `Exten`, `Context`, `Priority`,
  `Application`, `Data`, `Timeout` in ms, `CallerID`, `Variable`, `Account`,
  `EarlyMedia`, `Async`, `Codecs`, `ChannelId`, `OtherChannelId`, `PreDialGoSub`; result
  event `OriginateResponse`), `Hangup` (`ActionID`, `Channel` exact or `/regex/`,
  `Cause`). Events: `Newchannel`, `Newstate`, `DialBegin`, `DialEnd` (`DialStatus`
  ABORT, ANSWER, BUSY, CANCEL, CHANUNAVAIL, CONGESTION, CONTINUE, GOTO, NOANSWER),
  `BridgeEnter`, `Hangup` (`Cause`, `Cause-txt`); common fields `Channel`,
  `ChannelState`, `ChannelStateDesc`, `CallerIDNum`, `CallerIDName`, `ConnectedLineNum`,
  `ConnectedLineName`, `Context`, `Exten`, `Priority`, `Uniqueid`, `Linkedid`.

**Test doubles** (no network in CI, `standards/testing.md` §2):

- **Fake SIP agent** (our design): a test-only asset that replaces `voip_oca`'s
  `voip_oca.agent_assets` bundle with an object offering the subset of the SIP.js 0.21
  API that `voip_oca` calls (`UserAgent` with `start`, `reconnect`, `makeURI`;
  `Registerer` with `register` and `stateChange`; `Inviter` with `invite`, `cancel`,
  `bye`, `refer`; `SessionState`; an `Invitation` with `accept`, `reject`,
  `remoteIdentity.uri.user`), plus test controls: answer, reject with a status code,
  hang up from the far side, deliver an incoming INVITE from a number, cancel it. It
  records every request URI it was asked to dial. PBX mode `prod` points to
  `wss://pbx.example.test` but the fake never opens a socket. This fakes the library,
  not the SIP wire protocol: a real WebRTC session cannot be set up in CI without media,
  so the "fake server following the published protocol" of `testing.md` is applied at
  the ARI level (phase 2) but not at the SIP level (Q5).
- **Fake ARI server** (phase 2): an HTTP server in the test process on `127.0.0.1`,
  implementing `GET /ari/asterisk/info`, `POST /ari/channels`,
  `DELETE /ari/channels/{id}` with Basic auth and the status codes above, recording
  requests.

## Out of scope

- Changing `voip_oca`'s registration, audio, transfer, hold or mute.
- Call recording, voicemail retrieval, transcription, call queues, conference, IVR.
- Buying numbers or configuring a provider account from Odoo.
- SMS (Community `sms`), WhatsApp (separate issue).
- Storing calls in `crm.phonecall` (Q2).
- Making `voip_oca`'s server store SIP passwords encrypted.
- An AMI listener process (later phase; names recorded above).
- Upstream pull requests to `voip_oca` (Q6).

## Open questions

Each has a default; implementation follows the default until the maintainer answers.
They are also in the PR's questions file.

- **Q1. Two modules or one in phase 1?** Default: two (`voip_oca_call_log` without CRM,
  `voip_oca_crm` with it), so Helpdesk or Project can use the call log without CRM.
- **Q2. `crm_phonecall`.** Default: no dependency and no bridge in phases 1–2. If
  wanted, a later bridge module creates a `crm.phonecall` (state "Held", duration in
  minutes) for each finished call linked to a lead.
- **Q3. Asterisk: our `voip_oca_asterisk` or port `base_phone` + `asterisk_click2dial`
  to 19.0 upstream?** Default: our module (one call log for softphone and desk phones;
  ARI commands; dialplan-pushed events). Porting would be work for OCA with no call log.
- **Q4. Do sales managers see all calls?** Default: yes, `sales_team.group_sale_manager`
  implies "Calls: All" when `voip_oca_crm` is installed. Alternative: only calls of
  their teams' leads plus their own.
- **Q5. SIP-level test double.** Default: fake the SIP.js API (above) and keep a real
  SIP-over-WebSocket fake server out of CI. Alternative: a Python WebSocket server that
  answers REGISTER and INVITE per RFC 3261/7118, with Chrome's fake media flags;
  costlier and fragile.
- **Q6. Upstream reports for U1–U3.** Default: none from implementation sessions (no
  GitHub access); the maintainer decides whether to open them.
- **Q7. How to pin `voip_oca`.** Default: `odoo-addon-voip_oca==19.0.1.0.2` from PyPI in
  `test-requirements.txt` (and in `distribution/` when it exists), matching 19.0 branch
  head `d2d8f2577118aad31a591b784a8c7911c301c87d`.
