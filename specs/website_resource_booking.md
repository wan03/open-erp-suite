---
module:
  resource_booking_policy, resource_booking_question, website_resource_booking,
  resource_booking_crm_lead (phase 1)
status: ready
spec_session: 69cb4e67-e208-4736-a22d-437ed4f0ceb6
date: 2026-11-30
---

# Online booking of meetings on the OCA booking engine (resource_booking_policy, resource_booking_question, website_resource_booking, resource_booking_crm_lead)

## Purpose

Customers want to book a meeting with a company themselves: choose what the meeting is
for, see the free times in their own time zone, pick one, answer a few questions, and
get an email with the time and links to move or cancel it. Staff want those meetings to
land in their Community calendar without double bookings or back-to-back overruns. Sales
want a CRM opportunity for each booked demo. Trainers want several people to book the
same class until it is full.

OCA already ships a booking engine for 19.0, `resource_booking` (OCA/calendar, AGPL-3):
booking types, resources that must be free together, availability from working-time
calendars, conflict checks against calendar events, a tokenised portal page for invited
requesters, and one Community `calendar.event` per booking. This spec **builds on
`resource_booking`** and adds, in thin LGPL-3 modules of our own, what online
self-booking needs.

| Phase | Module                      | What it adds                                                                                                                                                                                                                  |
| ----- | --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1     | `resource_booking_policy`   | Minimum notice separate from the change deadline, a booking horizon, buffers before and after, seats (several bookings sharing one time slot), and a guard against two simultaneous bookings of the same resource.            |
| 1     | `resource_booking_question` | Questions on booking types and the answers on each booking.                                                                                                                                                                   |
| 1     | `website_resource_booking`  | The public booking pages (no login), time zones, the booking form, a page where the booker sees, reschedules or cancels, booking emails with calendar files (confirmation, change, cancellation, reminders), spam protection. |
| 1     | `resource_booking_crm_lead` | An optional lead or opportunity per booking, with the answers and the visitor's UTM origin.                                                                                                                                   |

Phase 1 is specified in full and ready to implement. Section 0.7 lists the later phases.

Users:

- **Visitor**: anyone on the website, not logged in. Books, then manages the booking
  through the link in the email.
- **Portal user**: a customer with a portal login. Books the same way, with name and
  email filled in from the account.
- **Booking user** (OCA group "Resource Booking / User", `resource_booking.group_user`):
  staff who are booked (a person resource) or who book for customers; sees the bookings
  they take part in, with the answers.
- **Booking manager** (`resource_booking.group_manager`): configures booking types,
  resources, questions and policies; publishes types on the website; sees all bookings.
- **Salesperson** (Community `sales_team.group_sale_salesman`): works the opportunities
  created from bookings.

### Terms used in this spec

- **Booking type**: a `resource.booking.type` record of `resource_booking` (for example
  "Product demo, 30 minutes").
- **Combination**: a `resource.booking.combination`: one or more resources
  (`resource.resource`, a person or a thing such as a room) that must all be free. A
  type lists the combinations that can serve it.
- **Booking**: a `resource.booking`. When it has a time it has exactly one meeting
  (`calendar.event`), created by `resource_booking`.
- **Requester**: the customer of a booking (`resource.booking.partner_id`, the first of
  its attendees `partner_ids`).
- **Slot**: a start time that can be offered for a type. `resource_booking` lays slots
  on a grid: from the start of each free interval, every `slot_duration` hours, as long
  as the whole booking fits.
- **Type time zone**: the `tz` of the type's availability calendar
  (`resource_calendar_id.tz`). Slots are computed in it.
- **Display time zone**: the zone in which a page or an email shows times to the booker.
- **Padded interval** of a booking: from its start minus the type's buffer before, to
  its stop plus the type's buffer after.
- **Session**: the bookings of one type, on one combination, with the same start and the
  same stop, when the type has more than one seat per slot.
- **Manager context**: the code runs for a user in `resource_booking.group_manager` and
  the context has no `using_portal` key. This is the test `resource_booking` already
  uses to let managers bypass the change deadline.
- **(our design)** marks behaviour no allowed source prescribes.

## 0. Survey and decision (measured on 2026-11-30)

### 0.1 Candidates

Repositories were read at the commits listed in
`specs/_sources/website_resource_booking.md`.

| Module                                 | Repository           | Newest version and branch | Licence | Maintainers / authors                                       | Last activity                             | 19.0 state                                                                                                                                                                                                   |
| -------------------------------------- | -------------------- | ------------------------- | ------- | ----------------------------------------------------------- | ----------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `resource_booking`                     | OCA/calendar         | 19.0.1.0.2 on 19.0        | AGPL-3  | maintainers `pedrobaeza`, `ows-cloud`; author Tecnativa     | 2026-11-09 (commit 07c5ee9); 20.0 PR #245 | **Merged** on 19.0 by PR #217 (2026-08-11), Production/Stable. Released on PyPI as `odoo-addon-resource_booking` 19.0.1.0.2. On every branch since 12.0.                                                     |
| `web_calendar_slot_duration`           | OCA/web              | 19.0.1.0.0 on 19.0        | LGPL-3  | maintainer `Yajo`; author Tecnativa                         | 2026-03-18                                | Merged on 19.0 (2025-10-19); PyPI 19.0.1.0.0.2. A dependency of `resource_booking`.                                                                                                                          |
| `website_appointment_booking`          | OCA/calendar PR #248 | 19.0.1.0.0, Beta          | AGPL-3  | maintainer `dnplkndll`; authors Ledo Enterprises, ForgeFlow | opened 2026-11-07; no review              | **Open PR**, not released. Public pages `/book/<slug>`, visitor time zone, name and email form, honeypot. Its 18.0 original (#204) has one approval and one "changes requested"; primary target 20.0 (#247). |
| `resource_booking_crm`                 | OCA/calendar PR #244 | 19.0.1.0.0, Beta          | AGPL-3  | maintainer `JordiBForgeFlow`; author ForgeFlow              | opened 2026-11-04; one "commented" review | **Open PR**, not released. A lead or opportunity per scheduled booking, reuse of an open lead, UTM on bookings. 18.0 twin: #243.                                                                             |
| `resource_booking` resource mode       | OCA/calendar PR #238 | 19.0 improvement          | AGPL-3  | Tecnativa                                                   | updated 2026-11-23                        | **Open PR.** Lets a type list resources directly instead of combinations.                                                                                                                                    |
| `resource_booking` per-resource buffer | OCA/calendar PR #221 | 18.0 improvement          | AGPL-3  | `dnplkndll`                                                 | updated 2026-11-09                        | Open, 18.0 only. A cool-down after each booking, set per resource.                                                                                                                                           |
| `resource_booking` booking horizon     | OCA/calendar PR #220 | 18.0 improvement          | AGPL-3  | `dnplkndll`                                                 | updated 2026-11-06                        | Open, 18.0 only. Days ahead a booking may start.                                                                                                                                                             |
| `resource_booking_google_calendar`     | OCA/calendar PR #229 | 18.0                      | AGPL-3  | ForgeFlow                                                   | updated 2026-09-30                        | Open, 18.0 only. Not needed: no Google integration in phase 1.                                                                                                                                               |
| `survey_resource_booking`              | OCA/survey           | 19.0.1.0.0 on 19.0        | AGPL-3  | maintainer `Yajo`; author Tecnativa                         | merged on 19.0 by PR #248 (2026-08-12)    | Released. Sends a survey invitation for a confirmed booking by hand. Not questions on the booking form.                                                                                                      |
| `sale_resource_booking`                | OCA/sale-workflow    | 19.0.1.0.0 on 19.0        | AGPL-3  | maintainer `Yajo`                                           | merged on 19.0 by PR #4524 (2026-08-13)   | Released. Pending bookings from confirmed sale orders. Out of scope (paid bookings).                                                                                                                         |
| `website_sale_resource_booking`        | OCA/e-commerce       | 19.0.1.0.1 on 19.0        | AGPL-3  | maintainer `Yajo`                                           | 19.0 fix merged 2026-09-15                | Released. Pre-booking from the shop. Out of scope.                                                                                                                                                           |
| OCA/website, OCA/crm                   | —                    | —                         | —       | —                                                           | branches 17.0–19.0 read                   | No booking or scheduling module. OCA/website 19.0 has only `website_form_require_legal`.                                                                                                                     |

Other `calendar` modules on OCA 19.0: only `calendar_public_holiday`. No other module in
OCA offers public self-booking for 17.0, 18.0 or 19.0.

### 0.2 Decision

- **Build on `resource_booking` (depend on it).** It is merged and released on 19.0,
  stable, maintained, and already has most of the engine: booking types with duration
  and slot grid, people and things booked together, availability from working-time
  calendars and leaves, conflict checks against calendar events of booked people
  (including all-day and recurring events), assignment of a combination (in order or at
  random), one `calendar.event` per booking with reminders, a change deadline, a
  tokenised portal page, multi-company rules and access groups. Our modules extend its
  models by inheritance and copy none of its code, so they stay LGPL-3 while depending
  on an AGPL-3 module (`standards/licences.md`).
- **Write `resource_booking_policy` and `resource_booking_question` new.** Nothing on
  OCA 19.0 offers seats, buffers, a horizon, a notice separate from the change deadline,
  or questions on the booking itself. PRs #220 and #221 are 18.0 only and differ from
  what we need (#221 has only an after-buffer, set per resource). Both modules are
  generic and could later be offered to OCA/calendar.
- **Write `website_resource_booking` new rather than depend on PR #248.** #248 is not
  merged, not released and not reviewed on 19.0, so implementation sessions cannot
  install it from PyPI; its 20.0 twin is the primary target and may still change. It
  also lacks what the issue asks for (questions, seats, links to reschedule and cancel,
  our booking emails, per-email limits), and extending another module's templates and
  JavaScript while they are still under review would break on every change. Our module
  declares `excludes: ["website_appointment_booking"]` because both add the website
  publishing mixin to `resource.booking.type`. Question Q1 asks the maintainer whether
  to pin #248 instead, as was done for `automation_oca` PR #58.
- **Write `resource_booking_crm_lead` new rather than depend on PR #244**, for the same
  reasons (not merged, not released). It also puts the answers in the opportunity. It
  declares `excludes: ["resource_booking_crm"]` so the two never both create leads (Q2).
- **Do not use `survey_resource_booking`** for questions: it sends a separate survey
  after confirmation, by hand; the issue wants questions on the booking form.

### 0.3 Provided by `resource_booking` 19.0.1.0.2 (relied on, not re-specified)

- `resource.booking.type`: `name`, `duration` (hours, default 0.5), `slot_duration`
  (hours, grid step), `resource_calendar_id` (availability calendar, required),
  `combination_rel_ids` (ordered combinations), `combination_assignment`
  (`sorted`/`random`), `modifications_deadline` (hours, default 24), `alarm_ids`
  (Community `calendar.alarm` copied to meetings), `categ_ids`, `location`,
  `videocall_location`, `requester_advice`, `company_id`, `active`.
- `resource.booking.combination`: `resource_ids`, `forced_calendar_id`; its free time is
  the intersection of its resources' working time.
- `resource.booking`: `type_id`, `partner_ids` (attendees; `partner_id` is the first),
  `combination_id`, `combination_auto_assign`, `start`, `duration`, `stop`, `user_id`
  (organizer), `meeting_id`, `state` computed `pending` / `scheduled` / `confirmed` /
  `canceled`, `is_overdue`, `is_modifiable`, `access_token` (from `portal.mixin`).
  Methods: `_get_available_slots(start_dt, end_dt)` (dict of local date → list of
  tz-aware starts), `_get_intervals`, `_get_best_combination`, `_check_scheduling`
  (constraint), `action_confirm` (accepts the requester's attendance),
  `action_unschedule` (deletes the meeting), `action_cancel` (deletes the meeting,
  archives the booking and clears `access_token`).
- Busy time: while a booking is analysed (context `analyzing_booking`), the calendar
  events of a booked person (organiser and busy, or attendee not declined) and any event
  of another booking using the same resource count as leave. The booking's own meeting
  is ignored, which makes rescheduling work.
- Meeting: created and kept in sync with the booking; organiser `user_id`; attendees are
  the requester and the person resources; reminders from the type; `event_tz` from the
  type calendar; attendee `mail_tz` forced to the type calendar's zone.
- Portal: `/my/bookings`, `/my/bookings/<id>` with token, `/my/bookings/<id>/schedule`
  (month calendar in the type time zone), confirm by a POST form (the route also
  confirms on GET, U5), cancel by GET.
- Groups `group_user` and `group_manager`; record rules (company of the type; users see
  bookings they attend, follow or are booked as a resource; managers see all; portal
  users see their own).

### 0.4 What is missing for online booking (filled by this spec)

1. No public page: a booking must first be created by staff and sent as an invitation
   (R25–R47).
2. Slots and the portal calendar are shown only in the type time zone (R29–R32).
3. The minimum notice before a slot is the change deadline itself
   (`_get_available_slots` starts at now + `modifications_deadline`): a type cannot
   accept bookings two hours ahead while refusing changes in the last 24 hours (R1, R2).
4. No horizon, no buffers, no seats (R3–R13).
5. No questions (R17–R24).
6. No booking emails of its own. Community's invitation links to Community's meeting
   page, not to a page where the customer can reschedule or cancel; cancelling deletes
   the meeting without telling the customer (R56–R66).
7. No CRM link (R67–R77).
8. No guard against two requests booking the same resource at the same moment (R14).

### 0.5 Defects found while reading (data for upstream issues, Q8)

- **U1.** `resource_booking` cancels on a plain GET of `/my/bookings/<id>/cancel` (no
  method restriction, no CSRF). Mail scanners that open links in a received email can
  cancel the booking. Our manage page cancels only by POST (R53), and our module makes
  the portal route itself cancel only by POST (R53a).
- **U2.** The help of `modifications_deadline` says unconfirmed bookings are cancelled
  automatically after the deadline; no code or scheduled action of 19.0.1.0.2 does it.
  We rely only on what the code does: after the deadline, non-managers cannot change or
  cancel the booking.
- **U3.** `_check_scheduling` runs in each request's own transaction with no lock. Under
  PostgreSQL's repeatable-read isolation, two simultaneous requests for the same free
  slot each see the other's booking as absent, and both succeed (R14).
- **U4.** In PR #248, `_check_submission` treats
  `_verify_request_recaptcha_token(...) is False` as a failed check. In Community 19.0
  that method returns nothing and raises `UserError` or `ValidationError` on failure
  (`google_recaptcha`, `website_cf_turnstile`), so the branch never runs and a failed
  check shows an error page. Our module catches the exception (R37).
- **U5.** `resource_booking`'s `/my/bookings/<id>/confirm` also writes on a plain GET
  (no method restriction): with `access_token` and `when` in the address, it sets the
  booking's start and confirms it. Its own schedule page sends a POST with a CSRF token,
  but a link to the route (in an email, for example) opened by a mail scanner schedules
  and confirms, or moves, the booking. Our module makes the route confirm only by POST
  (R53b). (issue #186)
- **U6.** When the start sent to `/my/bookings/<id>/confirm` cannot be booked (outside
  the calendars, or taken), `resource_booking` catches the `ValidationError` and
  redirects to the schedule page with the error, but the request's transaction is then
  committed: the booking keeps the rejected start. R53b does not change it. (found while
  testing R53b, issue #186)

### 0.6 How Community 19.0 can host the public page

- **Routes**: `odoo.http.route` with `auth="public"`, `website=True`, `type="http"`.
  Public routes run as the website's public user; records are read with `sudo()` only
  after the checks of R28, R48. `sitemap=` takes a generator for routes with converters.
- **Publishing**: `website.published.multi.mixin` (Community `website/models/mixins.py`)
  gives `is_published`, `website_published`, `website_id`, `can_publish` and
  `website_url`. `can_publish` is overridable; writing `is_published` without it raises
  `AccessError`.
- **Captcha**: Community `ir.http._verify_request_recaptcha_token(action)` is a no-op in
  `base`; `google_recaptcha` (reCAPTCHA v3) and `website_cf_turnstile` (Cloudflare
  Turnstile) override it, read the token from the request and raise on failure. When no
  key is configured they accept.
- **Calendar**: `calendar.event` stores `start`/`stop` in UTC; attendees get Community's
  invitation (`calendar.attendee._send_invitation_emails`) on creation and a date-change
  email (`_notify_attendees` with the change-date template) when `start` changes.
  `_should_notify_attendee` decides per attendee. Community's `.ics` (`_get_ics_file`)
  has no stable `UID`, no `METHOD` and no `SEQUENCE`, so a client cannot update or
  cancel the entry it imported; we build our own file (R58).
- **Portal**: `portal.mixin` gives `access_token` and `_portal_ensure_token()`; we use
  the booking's token for the manage links.
- **UTM**: `utm.mixin.default_get` fills campaign, source and medium from the
  `odoo_utm_*` cookies of the current request, unless the user is a salesperson.
- **CRM**: `calendar.event.opportunity_id` (Community `crm`) links a meeting to a lead;
  `crm.group_use_lead` tells whether leads are in use.

### 0.7 Phases

- **Phase 1 (this spec, ready):** the four modules above.
- **Later (not specified):** staff approval before a booking is final; a Discuss video
  room per meeting; a website builder block and embedding in other sites; SMS or
  WhatsApp reminders; paid bookings (OCA `sale_resource_booking` exists); guests added
  by the booker; waiting lists; recurring bookings; one shared meeting per group session
  (Q5); keeping and deleting answers after a retention period; questions on
  `resource_booking`'s invitation flow; reports.

## 1. Module facts

| Item                 | `resource_booking_policy`     | `resource_booking_question` | `website_resource_booking`                                        | `resource_booking_crm_lead`        |
| -------------------- | ----------------------------- | --------------------------- | ----------------------------------------------------------------- | ---------------------------------- |
| Version              | `19.0.1.0.0`                  | `19.0.1.0.0`                | `19.0.1.0.0`                                                      | `19.0.1.0.0`                       |
| Licence              | `LGPL-3`                      | `LGPL-3`                    | `LGPL-3`                                                          | `LGPL-3`                           |
| Author               | `open-erp-suite contributors` | same                        | same                                                              | same                               |
| `development_status` | `Beta`                        | `Beta`                      | `Beta`                                                            | `Beta`                             |
| Depends              | `resource_booking`            | `resource_booking`          | `resource_booking_policy`, `resource_booking_question`, `website` | `resource_booking_question`, `crm` |
| `excludes`           | —                             | —                           | `website_appointment_booking`                                     | `resource_booking_crm`             |
| `auto_install`       | no                            | no                          | no                                                                | no                                 |
| Python               | —                             | —                           | `vobject` (already a Community requirement)                       | —                                  |

- `resource_booking` 19.0.1.0.2 and its dependency `web_calendar_slot_duration`
  19.0.1.0.0.2 are on PyPI. `test-requirements.txt` pins
  `odoo-addon-resource_booking==19.0.1.0.2` (Q3). No code is copied from
  `resource_booking`, PR #248 or PR #244.
- The implementer records the four names in `docs/module-names.md`
  (`standards/naming.md` rule 5). None of them equals an Odoo Enterprise app name or an
  OCA module name (checked on OCA/calendar, OCA/website and OCA/crm, all branches, and
  OCA-wide PR titles on 2026-11-30).
- `resource_booking_crm_lead` is not auto-installed: lead creation is a choice per type,
  and installing CRM should not change booking behaviour (our design).

## Behaviour

"(our design)" marks behaviour no source prescribes. All durations are in hours, as in
`resource_booking`, and are entered with the float-time widget.

### A. Scheduling policy (`resource_booking_policy`)

- **R1. Minimum notice.** A booking type has a **minimum notice** (`booking_notice`,
  hours, ≥ 0, default 24.0). A slot is offered only if it starts at or after now plus
  the minimum notice. This replaces the use of `modifications_deadline` as the notice in
  slot listing (`_get_available_slots`); `modifications_deadline` keeps its other
  meaning (after it, non-managers can no longer change or cancel). (our design)
- **R2. Notice is enforced.** Outside manager context, creating a booking with a start,
  or changing its start, to a time earlier than now plus the minimum notice raises a
  `ValidationError` naming the booking. In manager context it is allowed.
- **R3. Horizon.** A booking type has a **horizon in days** (`booking_horizon_days`,
  integer ≥ 0, default 0 = no limit). With N > 0, the last date on which a slot may
  start is today plus N days, both dates taken in the type time zone; slots on later
  dates are not offered. (our design)
- **R4. Horizon is enforced** like R2: outside manager context a start after the horizon
  raises a `ValidationError`.
- **R5. Buffers.** A booking type has a **buffer before** (`buffer_before`) and a
  **buffer after** (`buffer_after`), hours, ≥ 0, default 0. The padded interval of a
  booking b is `[b.start − before(b.type), b.stop + after(b.type))`.
- **R6. Fit with buffers.** A booking b of type T fits when all of these hold:
  1. `resource_booking`'s own rules hold for `[b.start, b.stop)` (inside the type
     calendar and the combination's working time, booked people not busy);
  2. for each resource r of b's combination, b's padded interval does not overlap the
     padded interval of any other active booking that has a meeting and uses r (other
     than bookings of the same session, R10);
  3. for each person resource r, b's padded interval does not overlap any calendar event
     that `resource_booking` counts as busy for r and that is not the meeting of a
     booking (events have no padding). Intervals are half-open: one ending at 10:15 does
     not overlap one starting at 10:15. Slot listing (`_get_available_slots`) offers
     only starts that fit, and `_check_scheduling` refuses bookings that do not fit.
     (our design)
- **R7. Buffers outside working time.** The buffers need not fall inside the type
  calendar or the resources' working time: a 60-minute booking with a 15-minute buffer
  after may end at 17:00 when work ends at 17:00. (our design)
- **R8. Seats configuration.** A booking type has **seats per slot** (`seats_per_slot`,
  integer ≥ 1, default 1) and **seats per booking** (`max_seats_per_booking`, integer ≥
  1, default 1). `max_seats_per_booking` ≤ `seats_per_slot`, or saving raises a
  `ValidationError`. With `seats_per_slot` = 1 the type behaves as without this module.
- **R9. Seats of a booking.** A booking has **seats** (`seat_count`, integer ≥ 1,
  default 1). Outside manager context `seat_count` ≤ `max_seats_per_booking` of its
  type; in any context `seat_count` ≤ `seats_per_slot`. Breaking either raises a
  `ValidationError`.
- **R10. Sessions.** When `seats_per_slot` > 1, the active bookings with a meeting that
  share type, combination, start and stop form a session. Bookings of one session do not
  conflict with each other: rule 2 of R6 and `resource_booking`'s own check ignore each
  other's meetings. The sum of their `seat_count` must not exceed `seats_per_slot`, or
  `_check_scheduling` raises a `ValidationError` saying how many seats are left. A
  session conflicts as usual with everything else: other types, other starts of the same
  type, other durations, personal events. Each booking of a session keeps its own
  meeting, so bookers never see each other in the attendee list or the calendar file.
  (our design, Q5)
- **R11. Seats left.** For each offered slot of a type with seats, the policy module can
  tell the seats left: on a combination with a session at that start, `seats_per_slot`
  minus the seats taken; on a free combination, `seats_per_slot`. The number shown for a
  slot is the largest value over the type's combinations (or the one chosen, R33). A
  slot with no seat left on any combination is not offered. Suggested method:
  `resource.booking._get_available_slot_seats(start_dt, end_dt)` returning a dict from
  tz-aware start to seats left. (our design)
- **R12. Filling sessions first.** When the combination is assigned automatically for a
  type with seats, a combination that already has a session at that start with enough
  seats left for the booking is chosen before a free combination; among several, the
  type's assignment order applies (`sorted`: sequence; `random`: random). (our design)
- **R13. Lowering seats.** Lowering `seats_per_slot` below what a session already holds
  does not invalidate those bookings; that session simply offers no seat until it drops
  below the new number. (our design)
- **R14. Simultaneous bookings.** Before a booking's start, stop, combination,
  `seat_count` or active state is written (on create or write), and before the
  scheduling check runs, the transaction updates a lock counter
  (`resource.resource.booking_lock_seq`, integer, default 0) by +1 on every resource
  that the booking may use: all resources of its combination, or, when the combination
  is assigned automatically, of all combinations of its type. The rows are updated in
  ascending id order by one SQL `UPDATE`. A second transaction that tries to book any of
  those resources at the same time then fails with a serialisation error; Community's
  HTTP layer retries the request, and the retry sees the first booking and refuses the
  slot. (our design, from PostgreSQL's documented repeatable-read behaviour)
- **R15. Install.** On install, every existing booking type gets `booking_notice` = its
  `modifications_deadline`, so slot listing is unchanged until a manager changes it.
- **R16. Portal flow.** `resource_booking`'s own portal scheduling page uses the same
  slot listing, so R1–R13 also apply to invited requesters there.

### B. Questions (`resource_booking_question`)

- **R17. Questions.** A booking type has an ordered list of **questions**
  (`resource.booking.question`): label (`name`, translatable, required, ≤ 255
  characters), **answer kind** (`answer_type`): `line` (one line of text), `text`
  (several lines), `choice` (exactly one option), `choices` (any number of options);
  **required** (boolean); **hint** (`help_text`, translatable, shown under the field);
  `sequence`; `active`.
- **R18. Options.** A `choice` or `choices` question has ordered options
  (`resource.booking.question.option`: `name` translatable required, `sequence`). Saving
  such a question without an option raises a `ValidationError`. `line` and `text`
  questions have no options (any are deleted when the kind changes).
- **R19. Answers.** A booking has **answers** (`resource.booking.answer`): `booking_id`,
  `question_id` (kept as a link, `ondelete="set null"`), `question_label` (the label as
  shown when answering), `answer_type`, `value_text` (the text answer, or the chosen
  option names joined by ", " in option order), `option_ids`, `sequence` (the question's
  sequence when answered). One answer per question per booking. An unanswered optional
  question has no answer record.
- **R20. Validation.** `resource.booking.question._validate_answers(raw)` takes a dict
  from question id to the submitted value(s) (a string, or a list of option ids for
  `choices`) for the questions of one type, and returns either cleaned values or a dict
  from question id to an error message. Rules: a required question needs a non-blank
  value (`choices`: at least one option); `line` ≤ 255 characters after stripping, no
  line break; `text` ≤ 5,000 characters; options must belong to that question and be
  active; unknown question ids are ignored. Leading and trailing spaces are stripped.
  (our design)
- **R21. Backend.** The booking form has an "Answers" tab listing label and answer.
  Booking users who can write the booking can add, change or delete answers there; the
  backend does not enforce "required" (staff may record partial answers). (our design)
- **R22. Answers in the meeting.** When a booking has answers, its meeting description
  ends with a block listing each answer as "label: value", in sequence order, after any
  `requester_advice`. The block is rewritten whenever answers change or the meeting is
  recreated. Values are escaped, not interpreted as HTML. (our design)
- **R23. History.** Renaming or deleting a question or option does not change existing
  answers (`question_label` and `value_text` are kept). (our design)
- **R24. Copy.** Duplicating a booking type duplicates its questions and options.
  Duplicating a booking does not copy its answers.

### C. Public booking pages (`website_resource_booking`)

- **R25. Publishing fields.** A booking type gains `website.published.multi.mixin`
  (`is_published`, `website_id`) and: **page address** (`public_slug`): lowercase ASCII
  letters, digits and single hyphens, 1–64 characters, unique across the database;
  filled from the name on creation when empty (accents removed, other characters turned
  into hyphens, hyphens collapsed and trimmed); a value typed by hand is normalised the
  same way. **Intro** (`public_intro`, translatable HTML, sanitised) shown on the type
  page. **Text after booking** (`public_after_text`, translatable HTML, sanitised) shown
  on the confirmation page and in the confirmation email. **Visitor chooses who**
  (`public_combination_choice`, boolean, default false). **Organiser when no person is
  booked** (`public_organizer_id`, internal user). **Phone** (`phone_requirement`:
  `hidden`, `optional`, `required`; default `optional`). **Future bookings per email**
  (`max_future_bookings_per_email`, integer ≥ 0, default 3, 0 = no limit). **Booking
  emails** (`booking_emails`, boolean, default true). **Reminders** (`reminder_ids`,
  R62). `website_url` is `/booking/<public_slug>`.
- **R26. Rules to publish.** Publishing (`is_published` true) needs `public_slug`, at
  least one combination, and, if any combination of the type has no active person
  resource with an internal user, a `public_organizer_id`; otherwise a `ValidationError`
  says what is missing. Only booking managers can publish or unpublish (`can_publish` is
  true only for `resource_booking.group_manager`).
- **R27. Index page.** `GET /booking` lists the published types that the current website
  may show (R28), ordered by name: name, duration and the intro. With none, the page
  says that no booking is open at the moment. (our design)
- **R28. Which types a website shows.** A type is shown on website W only if it is
  active, published, its `website_id` is empty or W, and its `company_id` is empty or
  W's company. Every `/booking/<slug>…` route answers 404 for a slug that is unknown or
  not shown on the current website. (our design)
- **R29. Display time zone.** Pages show times in the display time zone, chosen in this
  order: the `tz` query parameter when `pytz.timezone()` accepts it; else the logged-in
  user's `tz`; else the type time zone. An invalid `tz` is ignored, never echoed. The
  page always names the zone it uses. (our design)
- **R30. Browser zone and selector.** When the type page or the reschedule page is
  loaded without `tz`, a small script reads the browser's zone
  (`Intl.DateTimeFormat().resolvedOptions().timeZone`) and, if it differs from the zone
  used, reloads the page with `tz` set, keeping the other parameters. The page also has
  a selector of `pytz.common_timezones` (plus the zone in use if it is not among them);
  changing it reloads with the new `tz`. Without JavaScript the page works in the zone
  of R29. (our design)
- **R31. Month and day.** The type page shows one month (query `month=YYYY-MM`; without
  it, the month of `day` when `day` is given, else the current month in the display
  zone). Navigation goes back no further than the current month and forward no further
  than the month of the last bookable date (R3), or 12 months ahead when there is no
  horizon. Days with at least one slot are links (`day=YYYY-MM-DD`); other days are
  plain. Without `day`, the first day of the month with a slot is selected. A month with
  no slot says so and links to the next month that has one, if any within the limit. An
  out-of-range or malformed `month` or `day` falls back to the defaults. (our design)
- **R32. Slots in the display zone.** Slots are computed by the policy module in the
  type time zone and converted to the display zone. They are grouped by their date in
  the display zone, so a slot can belong to a different day (or month) than in the type
  zone. The computation covers the shown month extended by one day on each side, so no
  slot is lost at month edges. Each slot is a link to the details form with `start` in
  UTC (`YYYY-MM-DDTHH:MM:SSZ`), `tz`, and `who` when chosen.
- **R33. Visitor chooses who.** When `public_combination_choice` is on and the type has
  more than one combination, the type page lists the combinations by name plus "Any
  available" (the default). With one chosen (`who=<combination id>`, which must belong
  to the type, else ignored), slots are computed for that combination only and the
  booking gets it with `combination_auto_assign` false. When the option is off, `who` is
  ignored and the combination is assigned automatically (R12). (our design)
- **R34. Seats on the page.** For a type with seats, each slot shows the seats left
  (R11). (our design)
- **R35. Details form.** `GET /booking/<slug>/details?start=…&tz=…[&who=…]` shows the
  type name, the date and time in the display zone with the zone name, the duration, the
  location or the meeting URL, the person or resource when chosen, and a form: name
  (required, ≤ 128 characters), email (required), phone (per `phone_requirement`; ≤ 32
  characters of digits, spaces and `+ ( ) - .`), seats when `seats_per_slot` > 1 (a
  number from 1 to the smaller of `max_seats_per_booking` and the seats left), the
  active questions of the type in sequence order with their hints (`line` single-line
  input, `text` text area, `choice` radio buttons, `choices` checkboxes), a hidden
  honeypot field `website_hp`, and the CSRF token. If `start` is not an offered slot
  (R39), the visitor is sent back to the type page with `error=slot_taken`. (our design)
- **R36. Logged-in bookers.** For a logged-in, non-public user, name and email are
  filled from the user's partner and the email cannot be edited; the booking is for that
  partner. (our design)
- **R37. Submission checks, in order.** `POST /booking/<slug>/details`:
  1. the type is shown on this website (R28), else 404;
  2. a non-blank `website_hp` refuses the post: no record is written, and the form shows
     a generic "could not be verified" message;
  3. `ir.http._verify_request_recaptcha_token("website_resource_booking")` is called; a
     `UserError` or `ValidationError` from it refuses the post the same way;
  4. fields and answers are validated (R20, R35); errors re-render the form with status
     200, a message next to each field in error, and the values entered kept;
  5. the slot is re-checked (R39);
  6. the per-email limit is checked (R40).
- **R38. Spam protection needs no key.** With no captcha module or no key configured,
  step 3 accepts, and the honeypot and per-email limit still apply.
- **R39. Slot re-check.** `start` must parse as an ISO 8601 date-time with an offset or
  `Z`; it is converted to UTC. It must be one of the slots that the listing would offer
  now for the type (and the chosen combination, and the requested seats). Otherwise the
  visitor is redirected (303) to the type page, on the month of that time in the display
  zone, with `error=slot_taken`.
- **R40. Bookings per email.** When `max_future_bookings_per_email` = N > 0, a post is
  refused when the requester (R41) already has N active bookings of this type whose
  start is in the future; the form shows a message saying the limit is reached and
  pointing to the links in the earlier emails. Emails compare in normalised form
  (`email_normalize`), so `MARIA@Example.com` equals `maria@example.com`. (our design)
- **R41. Who the booking is for.** A logged-in user books for their partner (R36).
  Otherwise the module looks for active partners whose `email_normalized` equals the
  normalised email and whose `company_id` is empty or the type's company; it takes the
  one with the lowest id. If none, it creates a partner with the entered name, email,
  phone, `tz` = display zone, `lang` = the website's current language, and `company_id`
  = the type's company (empty if the type has none). An existing partner is never
  changed. (our design, Q7)
- **R42. Booking created.** In one savepoint, with `sudo()`, context `using_portal` and
  `tz` = type time zone, the module creates a booking with: the type; the partner as
  only attendee; `seat_count`; the chosen combination (R33) or automatic assignment;
  `booking_channel` = `website`; `booker_name`, `booker_email`, `booker_phone` as typed;
  `booker_tz` = display zone; the start (which triggers R14 and the checks of R1–R13);
  the organiser `user_id` = the first person resource (lowest id) of the assigned
  combination that has an active internal user, else `public_organizer_id`; then
  `action_confirm()` (the booking becomes `confirmed`), the answers (R19), and an access
  token (`_portal_ensure_token`). The public user is never the organiser of the booking
  or its meeting. The steps live in a model method that the controller calls with
  already validated values (suggested: `resource.booking.type._website_book(values)`),
  so model tests can call it without HTTP. (our design)
- **R43. Lost race.** If the savepoint raises `ValidationError` (the slot was taken in
  the meantime, or R14's retry found it taken), nothing is kept and the visitor is
  redirected as in R39.
- **R44. After booking.** The response is a 303 redirect to
  `/booking/manage/<id>?token=<access_token>&new=1`, which shows the confirmation (R49).
- **R45. Nothing leaks.** Public pages and their HTML never contain other bookings'
  data: no names, emails or counts other than seats left. Combination ids and names
  appear only when `public_combination_choice` is on. Error messages come from a fixed
  list of codes (`slot_taken`, `rejected`, `limit`); unknown codes show nothing.
- **R46. Sitemap.** `/booking` and each `/booking/<slug>` shown on the website are in
  its sitemap; `details` and `manage` routes are not.
- **R47. Channel of other bookings.** Bookings created any other way get
  `booking_channel` = `backend` (backend users) or `portal` (portal users through
  `resource_booking`'s portal). `booker_tz` is then the requester partner's `tz`, else
  the type time zone. (our design)

### D. The booker's manage page (`website_resource_booking`)

- **R48. Access.** `/booking/manage/<int:booking_id>` and its sub-routes need `token`
  equal (constant-time compare, `consteq`) to the booking's non-empty `access_token`;
  otherwise they answer 404 with a page that says the link is not valid any more and
  links to `/booking`. They do not depend on the type being still published. (our
  design)
- **R49. What it shows.** Type name; state in words (confirmed, waiting, cancelled);
  date and time in the display zone (`tz` parameter, else `booker_tz`) with the zone
  name; duration; who or what is booked (combination name); location and meeting URL;
  seats; the answers; a link "add to my calendar" (R50); buttons to reschedule and
  cancel when allowed (R51, R53), or, when the change deadline has passed, a sentence
  saying changes are closed and giving a contact's name and email: the first person of
  the booked combination who has an internal user, otherwise the organiser (a room, for
  example, has no such person) (our design, issue #96). With `new=1` it also shows a
  confirmation heading and the type's `public_after_text`.
- **R50. Calendar file.** `GET /booking/manage/<id>/booking.ics?token=…` returns
  `text/calendar` with one `VEVENT`, `METHOD:PUBLISH`, built as in R58 but without
  `ATTENDEE`. For a booking without a meeting it answers 404.
- **R51. Reschedule page.** `GET /booking/manage/<id>/reschedule?token=…` is allowed
  when the booking is active, has a start, and is modifiable in portal context
  (`is_modifiable` with `using_portal`). It shows the same month and slot picker as the
  type page (R29–R34), for the same type, computed for this booking (its own meeting and
  seats do not count as busy), on the same combination when it was chosen by the
  visitor, otherwise with automatic assignment that tries the current combination first.
  The current start is marked and not offered. When not allowed, the page shows the
  sentence of R49 instead.
- **R52. Reschedule action.** `POST /booking/manage/<id>/reschedule` with `token` and
  `start` re-checks R51's conditions and that `start` is offered (as R39), then writes
  the new start in a savepoint (R14 and R1–R13 apply). On success it redirects (303) to
  the manage page; on failure to the reschedule page with `error=slot_taken`. The
  meeting moves with the booking (`resource_booking`), `ics_sequence` increases by 1,
  and R59 sends the email.
- **R53. Cancel.** `GET /booking/manage/<id>/cancel?token=…` shows the booking and a
  button that POSTs to the same URL; the GET changes nothing. The POST, when the booking
  is active and modifiable in portal context, calls `action_cancel()` in a savepoint
  (meeting deleted, booking archived, token cleared by `resource_booking`), sends R60's
  email, and renders a "cancelled" page directly with a link to book the type again (no
  redirect, since the token no longer works). When not allowed, it shows the sentence of
  R49 and changes nothing.
- **R53a. Portal cancel link (U1).** `website_resource_booking` overrides
  `resource_booking`'s portal route `/my/bookings/<id>/cancel`, which otherwise cancels
  on any request. It accepts GET and POST. Access is checked as `resource_booking` does
  (`access_token`, or a logged-in user who may read the booking); without access, both
  methods redirect to `/my` and change nothing. A GET (or HEAD), whatever its
  parameters, changes nothing: it shows the booking and, when the booking is not
  cancelled and is modifiable in portal context (R54), a button that POSTs the
  `access_token` and the CSRF token to the same URL; otherwise it shows the sentence of
  R49 instead of the button. Only a POST with a valid CSRF token (R83; without one the
  answer is 400) cancels, and only under the same condition: it then cancels as
  `resource_booking` does (`action_cancel()`, so R60's email is sent) and redirects to
  `/my`. A POST when cancelling is not allowed shows the page with R49's sentence and
  changes nothing. The cancel link on `resource_booking`'s own booking page keeps
  working: it now leads to this page. (issue #132)
- **R53b. Portal confirm link (U5).** `website_resource_booking` overrides
  `resource_booking`'s portal route `/my/bookings/<id>/confirm`, which otherwise sets
  the start and confirms on any request. It accepts GET and POST. Access is checked as
  in R53a; without access, both methods redirect to `/my` and change nothing. When
  `when` is missing or is not an ISO 8601 date and time with a UTC offset, both methods
  redirect to the booking's schedule page (`/my/bookings/<id>/schedule`, keeping the
  `access_token`) and change nothing. A GET (or HEAD), whatever its other parameters,
  changes nothing: it shows the booking and the requested time (date and time in the
  type's time zone, with the zone name) and, when the booking is not cancelled and is
  modifiable in portal context (R54), a button that POSTs the `access_token`, `when` and
  the CSRF token to the same URL; otherwise it shows the sentence of R49 instead of the
  button. Only a POST with a valid CSRF token (R83; without one the answer is 400)
  confirms, and only under the same condition: it then sets the start and confirms as
  `resource_booking` does (a time that cannot be booked redirects to the schedule page
  with the error, see U6; otherwise `action_confirm()` and a redirect to the booking's
  portal page). A POST when the condition fails shows the page with R49's sentence and
  changes nothing. The form of `resource_booking`'s schedule page, which already POSTs
  these fields, keeps working. (issue #186)
- **R54. Deadline.** "Modifiable" is `resource_booking`'s `is_modifiable` computed with
  context `using_portal`: false when now is later than start minus
  `modifications_deadline`. Managers in the backend keep their bypass.
- **R55. Old links.** Because `action_cancel()` clears the token, all links of a
  cancelled booking answer the 404 page of R48.

### E. Booking emails (`website_resource_booking`)

- **R56. Who gets them.** When the booking's type has `booking_emails` on, the requester
  partners of the booking (`partner_ids`) with an email get the emails of R57–R63,
  whatever channel created the booking. Staff do not get these emails; they keep
  Community's calendar notifications. The emails are rendered from `mail.template`
  records on `resource.booking` that this module defines, with our own wording. (our
  design)
- **R57. Confirmation.** Sent each time a booking that has no meeting gets one (its
  first scheduling, or a new time after an unschedule). It gives: type name; date, start
  and end time in `booker_tz` with the zone name; duration; who or what is booked;
  location and meeting URL; seats when the type has seats; the answers;
  `public_after_text`; links to the manage page, the reschedule page and the cancel page
  (all with the token; the host is the domain of the type's website, else of the first
  website of the type's company, else `web.base.url`). It carries the calendar file of
  R58 with `METHOD:REQUEST`.
- **R58. Calendar file.** Built with `vobject`: `METHOD` as stated per email; one
  `VEVENT` with `UID` =
  `resource-booking-<booking id>-<database.uuid>@<host of web.base.url>` (stable for the
  life of the booking), `SEQUENCE` = `ics_sequence` (0 at first scheduling), `DTSTAMP` =
  now, `DTSTART`/`DTEND` in UTC, `SUMMARY` = the meeting name, `DESCRIPTION` = plain
  text of the meeting description plus the manage link, `LOCATION`, `URL` = meeting URL
  when set, `ORGANIZER` = the organiser's name and email, `ATTENDEE` = the requester's
  email (not for `PUBLISH`), `STATUS` = `CONFIRMED` or `CANCELLED`. Following RFC 5545
  and RFC 5546 (REQUEST, PUBLISH, CANCEL). If `vobject` cannot be imported, emails go
  without the file and a warning is logged.
- **R59. Change.** When the start of a booking with a meeting changes (any channel),
  `ics_sequence` increases by 1 and the requesters get a "your booking has moved" email
  with the old and the new date and time, the links of R57, and the calendar file with
  `METHOD:REQUEST`.
- **R60. Cancellation.** When a booking that had a meeting is cancelled
  (`action_cancel`) or unscheduled (`action_unschedule`), `ics_sequence` increases by 1
  and the requesters get a "your booking is cancelled" email with the old date and time,
  a link to book the type again (when it is still published) and the calendar file with
  `METHOD:CANCEL` and `STATUS:CANCELLED`. The email is rendered before the meeting is
  deleted so that it can use its data.
- **R61. No double emails.** For a meeting linked to a booking whose type has
  `booking_emails` on, Community's invitation and date-change emails are not sent to the
  requester attendees (`calendar.attendee._should_notify_attendee` returns false for
  them, or an equivalent hook); other attendees still get them. Community's reminder
  alarms on the meeting (`alarm_ids` from the type) are unchanged and go to whoever
  Community sends them to.
- **R62. Reminders.** A booking type has **reminders** (`resource.booking.reminder`:
  `type_id`, `hours_before` > 0, unique per type). (our design)
- **R63. Reminder sending.** A scheduled action runs every 15 minutes. For each active
  booking with a meeting in state `scheduled` or `confirmed` whose type has
  `booking_emails` on, and for each reminder r of the type, it sends one reminder email
  when `start − r.hours_before ≤ now < start`, r has not been sent for this booking, and
  `start − r.hours_before ≥ scheduled_at` (a reminder whose time was already past when
  the booking got its current start is skipped). It then records r in
  `sent_reminder_ids`. Changing the start clears `sent_reminder_ids` and sets
  `scheduled_at` = now. The reminder has the date and time in `booker_tz` and the links
  of R57. A failure on one booking is logged and does not stop the others. (our design)
- **R64. Language.** Emails render in the requester partner's `lang`; dates follow that
  language's formats.
- **R65. Sending.** Emails are queued (`mail.mail`, sent by Community's mail queue), not
  sent inside the booking request. An SMTP failure leaves the `mail.mail` in Community's
  exception state and never undoes the booking. Each email is also logged in the
  booking's chatter as a message to the requester. Sender: the organiser's
  `email_formatted`, else the type company's. (our design)
- **R66. Staff told about cancellations.** When the requester cancels from the manage
  page, the module first subscribes the partners of the internal users booked through
  the combination, then posts on the booking's chatter a message with the subtype
  "Booking cancelled by the customer" (internal, default on), so those followers are
  notified. A reschedule by the requester posts the same way with the subtype "Booking
  moved by the customer". (our design)

### F. CRM (`resource_booking_crm_lead`)

- **R67. Configuration.** A booking type gains: **create a lead** (`create_lead`,
  boolean, default false); **as** (`lead_type`: `lead` or `opportunity`, default
  `opportunity`); **sales team** (`lead_team_id`, `crm.team`, same company);
  **salesperson** (`lead_user_id`, internal user); **tags** (`lead_tag_ids`, `crm.tag`);
  **reuse an open lead** (`lead_reuse`, boolean, default true).
- **R68. When.** When a booking of such a type first gets a meeting (on create or on
  write) and has no lead, a lead is created or reused (R72). Later reschedules do not
  create another.
- **R69. What the lead holds.** `name` = "<type name> – <requester name>"; `type` (R70);
  `partner_id` = requester; `contact_name`, `email_from`, `phone` from the booking's
  `booker_name`, `booker_email`, `booker_phone` when set (website module installed),
  else from the partner; `team_id`, `tag_ids` from the type; `user_id` (R71);
  `company_id` = the type's company; `campaign_id`, `source_id`, `medium_id` from the
  booking (R75); `description` = an HTML block with the booked date and time in the type
  time zone, the duration, the seats when the type has seats, and each answer as "label:
  value" (escaped).
- **R70. Lead or opportunity.** `lead_type` = `lead` creates a lead only when leads are
  in use (`crm.group_use_lead` is among the implied groups of `base.group_user`);
  otherwise an opportunity. (our design)
- **R71. Salesperson.** `lead_user_id` when set; else the first person resource (lowest
  id) of the booking's combination whose user is internal and in
  `sales_team.group_sale_salesman`; else empty, which leaves Community's team assignment
  to act. (our design)
- **R72. Reuse.** With `lead_reuse` on, the most recently created active lead or
  opportunity that is not won (`stage_id.is_won` false), whose `partner_id` is the
  requester's commercial partner or one of its contacts, and whose `company_id` is the
  type's company or empty, is linked instead of creating one, and gets a note "New
  booking: <type>, <date and time>". With none, a new lead is created. (our design)
- **R73. Links.** The booking stores the lead (`lead_id`); the meeting gets
  `opportunity_id` = the lead (so it appears in the lead's meetings); a new lead gets a
  note linking to the booking. The booking form shows a button to the lead; the lead
  form shows a count of its bookings that opens them.
- **R74. Later changes.** Rescheduling posts a note on the lead with the new time;
  cancelling posts a note that the booking was cancelled. The lead itself is never
  changed or archived by these. (our design)
- **R75. Origin.** `resource.booking` inherits `utm.mixin`. Bookings created on the
  public page take campaign, source and medium from the request's UTM cookies through
  `utm.mixin.default_get` (which skips salespeople); none are set otherwise unless
  given.
- **R75a. No marketing consent (review of PR #75).** A lead created from a booking
  carries no marketing consent: booking does not add the booker to any mailing list, and
  nothing on the booking page asks for consent in phase 1. Campaigns of
  `automation_oca_mass_mailing` that target leads reach booking leads only through their
  own filters, as for any lead. Asking for consent on the booking page, with the
  storefront's consent rules (`specs/website_storefront.md` R74–R75), is phase 2.
- **R76. Failure.** Lead creation runs in a savepoint. If it raises, the booking and its
  meeting are kept, a note on the booking says the lead could not be created and why
  (the exception message), and a warning is logged. The visitor sees the normal
  confirmation. (our design)
- **R77. Access.** `lead_id` and the button are visible only to salespeople
  (`groups="sales_team.group_sale_salesman"`); the bookings count on the lead only to
  booking users. Lead creation runs as superuser, so it works for public bookings.

### G. Access, companies and input safety

- **R78. Groups and access.** No new group. Booking managers create, change and delete
  questions, options, reminders and policy fields; booking users read questions and
  options, and read, create and change answers; portal and public users have no access
  to the new models (public pages read them as superuser after R28/R48 checks).
- **R79. Record rules on answers.** A global rule limits answers to bookings whose type
  company is in the user's companies or empty. For booking users, answers follow the
  same domain as `resource_booking`'s user rule on bookings (attendee, follower, or
  booked as a resource); managers see all. Lead fields follow R77.
- **R80. Superuser only after checks.** Public routes use `sudo()` only on the type
  found by R28 or the booking found by R48, and never return records they did not check.
- **R81. Companies.** The public page follows R28; partners (R41) and leads (R69) get
  the type's company; slots only consider the type's combinations (which
  `resource_booking` restricts by company).
- **R82. Websites.** With `website_id` set, a type is shown only on that website.
- **R83. Methods and CSRF.** Every route that writes (`details` POST, `reschedule` POST,
  `cancel` POST) accepts only POST and checks the CSRF token. GET routes never write
  anything except the access token if missing (`_portal_ensure_token`).
- **R84. Input safety.** Names, emails, phones and answers are stored as plain text and
  escaped when shown; HTML fields edited by managers are sanitised by the ORM.

### H. Screens

- **R85. Booking type form.** `resource_booking_policy` adds a "Policy" group: minimum
  notice, horizon, buffer before, buffer after, seats per slot, seats per booking.
  `resource_booking_question` adds a "Questions" tab (list with sequence handle; a
  question form with its options). `website_resource_booking` adds a "Website" tab
  (publish toggle, website, page address, intro, text after booking, visitor chooses
  who, organiser, phone, bookings per email, booking emails, reminders) and a "Go to
  page" smart button. `resource_booking_crm_lead` adds a "CRM" group.
- **R86. Booking form and list.** Seats; the "Answers" tab; channel, booker name, email,
  phone and zone (read-only); lead button. The list gets optional columns for seats and
  channel, and a filter "Booked online" (`booking_channel` = `website`).

## Data

All models extend or sit next to `resource_booking`'s; names are ours.

`resource_booking_policy`

| Model                   | Field                   | Type    | Notes                                           |
| ----------------------- | ----------------------- | ------- | ----------------------------------------------- |
| `resource.booking.type` | `booking_notice`        | Float   | hours ≥ 0, default 24; SQL check                |
|                         | `booking_horizon_days`  | Integer | ≥ 0, 0 = none; SQL check                        |
|                         | `buffer_before`         | Float   | hours ≥ 0; SQL check                            |
|                         | `buffer_after`          | Float   | hours ≥ 0; SQL check                            |
|                         | `seats_per_slot`        | Integer | ≥ 1, default 1; SQL check                       |
|                         | `max_seats_per_booking` | Integer | ≥ 1, default 1, ≤ `seats_per_slot` (constraint) |
| `resource.booking`      | `seat_count`            | Integer | ≥ 1, default 1, tracked                         |
| `resource.resource`     | `booking_lock_seq`      | Integer | default 0, not shown, `copy=False` (R14)        |

`resource_booking_question`

| Model                              | Fields                                                                                                                                                                    |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `resource.booking.question`        | `type_id` (required, cascade), `sequence`, `name`, `answer_type`, `required`, `help_text`, `option_ids`, `active`                                                         |
| `resource.booking.question.option` | `question_id` (required, cascade), `sequence`, `name`, `active`                                                                                                           |
| `resource.booking.answer`          | `booking_id` (required, cascade), `question_id` (set null), `question_label`, `answer_type`, `value_text`, `option_ids`, `sequence`; unique (`booking_id`, `question_id`) |
| `resource.booking.type`            | `question_ids` (One2many, `copy=True`)                                                                                                                                    |
| `resource.booking`                 | `answer_ids` (One2many, `copy=False`)                                                                                                                                     |

`website_resource_booking`

| Model                       | Fields                                                                                                                                                                                                                                                            |
| --------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `resource.booking.type`     | inherits `website.published.multi.mixin`; `public_slug` (unique), `public_intro`, `public_after_text`, `public_combination_choice`, `public_organizer_id`, `phone_requirement`, `max_future_bookings_per_email`, `booking_emails`, `reminder_ids`                 |
| `resource.booking.reminder` | `type_id` (required, cascade), `hours_before` (Float > 0); unique (`type_id`, `hours_before`)                                                                                                                                                                     |
| `resource.booking`          | `booking_channel` (`backend`/`portal`/`website`), `booker_name`, `booker_email`, `booker_phone`, `booker_tz` (selection of zones), `ics_sequence` (Integer, default 0), `scheduled_at` (Datetime), `sent_reminder_ids` (Many2many to `resource.booking.reminder`) |
| data                        | 4 `mail.template` on `resource.booking` (confirmation, change, cancellation, reminder); 2 `mail.message.subtype` (R66); 1 `ir.cron` (R63, every 15 minutes)                                                                                                       |

`resource_booking_crm_lead`

| Model                   | Fields                                                                                     |
| ----------------------- | ------------------------------------------------------------------------------------------ |
| `resource.booking.type` | `create_lead`, `lead_type`, `lead_team_id`, `lead_user_id`, `lead_tag_ids`, `lead_reuse`   |
| `resource.booking`      | inherits `utm.mixin`; `lead_id` (Many2one `crm.lead`, set null, salesman group)            |
| `crm.lead`              | `resource_booking_ids` (One2many), `resource_booking_count` (computed; booking user group) |

Personal data kept: booker name, email, phone and zone on the booking; answers. They
live as long as the booking (no automatic deletion in phase 1).

## Acceptance tests

Tests cite R-numbers in their docstrings (`standards/testing.md`). Model tests are
`TransactionCase` with `freezegun`-style frozen time (`odoo.tests.freeze_time`); page
tests are `HttpCase` (direct HTTP requests with `self.url_open`, and one browser tour
per journey). No test reaches the network: no captcha key is configured, the mail queue
is not run (tests read `mail.mail` records), and captcha failures are simulated by
patching `ir.http._verify_request_recaptcha_token`.

### Fixture F (shared, fictional data)

- Company **Servicios Ejemplo SRL** (country DO), website **Ejemplo** (domain
  `http://ejemplo.test`) for it. Company **Otra Empresa SA**, website **Otra** for it.
- Users of Servicios Ejemplo, all `tz` = `America/Santo_Domingo`, `lang` = `en_US`:
  **Ana Pérez** (`ana@example.com`), **Luis Gómez** (`luis@example.com`), both booking
  users and salespeople; **Marta Díaz** (`marta@example.com`), booking manager.
- Calendar **Office hours**: `tz` America/Santo_Domingo (UTC−4, no daylight saving),
  Monday–Friday 09:00–12:00 and 13:00–17:00. Calendar **Workshop hours**: same zone,
  Tuesday 14:00–16:00 only.
- Resources: **Ana** (person, user Ana, Office hours), **Luis** (person, user Luis,
  Office hours), **Room 1** (thing, Office hours). Combinations **C-Ana** = {Ana},
  **C-Luis** = {Luis}, **C-Room** = {Room 1}.
- Type **Product demo**: duration 0.5, slot 0.5, calendar Office hours, combinations
  C-Ana (sequence 1) then C-Luis (2), assignment `sorted`, `booking_notice` 2.0,
  `modifications_deadline` 24.0, `booking_horizon_days` 14; published on Ejemplo,
  `public_slug` `product-demo`, `phone_requirement` `optional`,
  `max_future_bookings_per_email` 2, `booking_emails` on, one reminder of 24 hours.
  Questions: Q1 "Company name", `line`, required; Q2 "Team size", `choice`, required,
  options "1-10", "11-50", "51+"; Q3 "Anything else?", `text`, optional. CRM:
  `create_lead` on, `lead_type` `opportunity`, team **Sales DO**, tag **Demo booking**,
  `lead_reuse` on.
- Type **Consultation**: duration 1.0, slot 0.5, Office hours, combination C-Luis only,
  `buffer_after` 0.25, `booking_notice` 0, deadline 24.
- Type **Workshop**: duration 2.0, slot 2.0, calendar Workshop hours, combination
  C-Room, `seats_per_slot` 8, `max_seats_per_booking` 3, `booking_notice` 0; published
  on Ejemplo, `public_slug` `workshop`, `public_organizer_id` Marta.
- Type **Room hire**: duration 1.0, slot 1.0, Office hours, combination C-Room.
- Frozen time T0 = **2027-03-08 12:00:00 UTC** (Monday, 08:00 in Santo Domingo) unless a
  test says otherwise. Slot times below are Santo Domingo local unless marked UTC.

### A. Policy (`resource_booking_policy`)

1. (R1) At T0, the slots of Product demo (combination assignment automatic) for
   2027-03-08 are exactly 10:00, 10:30, 11:00, 11:30, 13:00, 13:30, 14:00, 14:30, 15:00,
   15:30, 16:00, 16:30 (12 slots): the 2-hour notice applies, not the 24-hour change
   deadline. With `booking_notice` set to 24.0, the first slot is 2027-03-09 09:00.
2. (R2) At T0, a booking user (not manager) creates a Product demo booking with start
   2027-03-08 13:00 UTC (09:00 local, 1 hour away): `ValidationError`. Marta (manager,
   no `using_portal`) creates the same: it succeeds.
3. (R3, R4) At T0, Product demo offers slots on 2027-03-22 and none on 2027-03-23. A
   booking user writing start 2027-03-23 13:00 UTC gets a `ValidationError`; Marta may.
   With `booking_horizon_days` 0, 2027-04-30 has slots.
4. (R5, R6, R7) At T0. Luis has a Consultation booking 2027-03-09 09:00–10:00, and a
   personal event 2027-03-09 15:00–16:00 (organiser Luis, busy). The Consultation slots
   for 2027-03-09 are exactly 10:30, 11:00, 13:00, 13:30, 16:00. (10:00 is refused by
   the existing booking's padded end 10:15; 14:00 by its own padded end 15:15 against
   the event; 11:00 and 16:00 are offered although their buffer ends after working
   time.)
5. (R6) Same state as test 4. Product demo with C-Luis chosen (`combination_auto_assign`
   false, combination C-Luis): 2027-03-09 10:00 is not offered (inside the padded
   interval of Luis's 09:00 Consultation), 10:30 is.
6. (R5, R6) Consultation with `buffer_before` 0.5 and `buffer_after` 0, Luis with a
   personal event 2027-03-10 13:00–13:30 and nothing else that day: 13:30 is not offered
   (its padded start 13:00 overlaps), 14:00 is.
7. (R8) Saving Workshop with `max_seats_per_booking` 9 raises `ValidationError`;
   `seats_per_slot` 0 is refused by the SQL check.
8. (R9, R10, R11) At T0, on Workshop 2027-03-09 14:00 (18:00 UTC): seats left 8. A
   booking user creates booking B1 (requester Alice Test, `alice@example.com`, 3 seats):
   seats left 5. B2 (Bob Test, 3 seats): 2 left. B3 (Carla Test, 3 seats): the booking
   user gets `ValidationError` saying 2 seats are left; with 2 seats it succeeds. The
   slot is then no longer offered. B1, B2, B3 each have their own meeting; B2's meeting
   attendees include Bob Test and neither Alice Test nor Carla Test. A booking user
   creating B4 on 2027-03-16 14:00 with 4 seats gets `ValidationError` (over
   `max_seats_per_booking`); Marta (manager context) may.
9. (R10) After test 8, Room hire is not offered at 2027-03-09 14:00 or 15:00 (Room 1
   busy with the session).
10. (R12) Workshop given a second combination C-Room2 = {Room 2} (thing, Office hours),
    assignment `sorted` with C-Room2 first. With B1 (3 seats) on C-Room at 2027-03-09
    14:00, a new automatic 2-seat booking at that time gets C-Room (session filled
    first), not C-Room2.
11. (R13) After test 8 (8 seats taken), set `seats_per_slot` 5: B1–B3 stay valid; the
    slot shows no seat; writing `seat_count` 4 on B1 as Marta raises `ValidationError`.
12. (R14) Creating a Product demo booking with automatic assignment increases
    `booking_lock_seq` by 1 on Ana and Luis (all resources of its combinations) and on
    no other resource. Writing only its `name` changes no counter.
13. (R14) Two-connection test (tagged `post_install`, `-at_install`). The test opens two
    real connections with `odoo.sql_db.db_connect(self.env.cr.dbname).cursor()` (not the
    test cursor), creates on the first one, as superuser, a minimal type "Race test"
    (duration 0.5, slot 0.5, Office hours, one combination of a new resource "Race
    resource"), commits it, and registers a cleanup that deletes it through a third real
    connection. Then, at frozen time T0, connection 1 and connection 2 each read the
    type's slots (so both transactions have their snapshot) and each create a booking at
    2027-03-10 10:00 through `odoo.api.Environment` on its own cursor. Connection 1
    commits. Connection 2's create raises `psycopg2.errors.SerializationFailure` (after
    waiting for connection 1, or at its commit). Rolling back connection 2 and creating
    again in a new transaction raises `ValidationError` (slot taken).
14. (R15) Installing `resource_booking_policy` on a database with a type whose
    `modifications_deadline` is 48 gives that type `booking_notice` 48.
15. (R16, `HttpCase` at frozen T0) A pending Product demo booking opened by its
    requester on `/my/bookings/<id>/schedule/2027/3?access_token=…` shows no slot before
    2027-03-08 10:00 and none after 2027-03-22.

### B. Questions (`resource_booking_question`)

16. (R17, R18) Saving a `choice` question without options raises `ValidationError`.
    Changing Q2 to `line` deletes its options.
17. (R20) For Product demo,
    `_validate_answers({Q1: "  Ejemplo Muebles SRL ", Q2: "<id of 11-50>"})` returns
    cleaned values `{Q1: "Ejemplo Muebles SRL", Q2: [<id of 11-50>]}`.
    `{Q2: "<id of 11-50>"}` returns an error for Q1 only. `{Q1: "a"
    - 256, Q2: …}`returns an error for Q1.`{Q1: "x", Q2: "<id of an option of another
      question>"}`returns an error for Q2.`{Q1: "line1\nline2", …}` returns an error for
      Q1. A Q3 value of 5,001 characters returns an error for Q3.
18. (R19, R22) A booking with answers Q1 "Ejemplo Muebles SRL", Q2 "11-50" stores two
    answers with `question_label` "Company name" / "Team size" and `value_text` "Ejemplo
    Muebles SRL" / "11-50"; its meeting description ends with "Company name: Ejemplo
    Muebles SRL" then "Team size: 11-50". An answer `<b>x</b>` appears escaped
    (`&lt;b&gt;`) in the description.
19. (R23) Renaming Q1 to "Organisation" and deleting option "11-50" leave the answers of
    test 18 unchanged.
20. (R24) Duplicating Product demo gives a type with 3 questions and 3 options on its
    Q2; duplicating the booking of test 18 gives a booking with no answers.
21. (R21) Ana (attendee of the booking via C-Ana) can edit an answer from the booking
    form; an internal user who is neither attendee nor follower nor booked cannot read
    the answers (`AccessError`).

### C. Public pages (`website_resource_booking`, `HttpCase`)

Page tests run at real time. Let **D** be the first Wednesday at least 7 days after
today (dates in America/Santo_Domingo); D is within Product demo's 14-day horizon. Tests
set Product demo's `booking_notice` to 0 so every slot of D is offered.

22. (R25) A new type named "Clínica: Evaluación inicial" gets `public_slug`
    `clinica-evaluacion-inicial`; typing " Hello World!! " stores `hello-world`; saving
    a second type with slug `product-demo` is refused by the unique constraint.
23. (R26) Publishing Room hire with no slug, or Workshop without `public_organizer_id`,
    raises `ValidationError`. Ana (booking user) writing `is_published` raises
    `AccessError`; Marta can.
24. (R27, R28, R82) `GET /booking` on Ejemplo lists Product demo and Workshop, not Room
    hire (unpublished). A type of Otra Empresa SA published with `website_id` Otra is
    listed on Otra only; on Ejemplo its `/booking/<slug>` answers 404. Unpublishing
    Product demo makes `/booking/product-demo` and its `details` route answer 404.
25. (R29) `GET /booking/product-demo?tz=Europe/Madrid&day=<D>` names "Europe/Madrid" and
    shows D's 09:00 local slot as 14:00 (or 15:00 when D is in Madrid's summer time: the
    test computes the expected time with `pytz`). `tz=Mars/Base` falls back to
    America/Santo_Domingo and the string `Mars/Base` does not appear in the page.
26. (R32) Product demo with `booking_notice` 0, horizon 0, at a frozen server time of
    2027-03-08 12:00 UTC (`freeze_time` around the request):
    `GET /booking/product-demo?tz=Asia/Tokyo&month=2027-03&day=2027-03-13` lists, for
    2027-03-13, exactly the slots 00:00, 00:30, 02:00, 02:30, 03:00, 03:30, 04:00,
    04:30, 05:00, 05:30 (Friday 2027-03-12 11:00–11:30 and 13:00–16:30 in Santo
    Domingo). `day=2027-03-12` lists the same ten times from Thursday's slots, then
    22:00, 22:30, 23:00, 23:30 from Friday 09:00–10:30 (14 slots). With
    `tz=America/New_York`, 2027-03-12's first slot is 08:00 and 2027-03-15's is 09:00
    (daylight saving begins in New York on 2027-03-14).
27. (R31) At the same frozen time with horizon 14 (last bookable date 2027-03-22):
    `month=2027-02` and `month=2027-13` fall back to March 2027; the March page has no
    link to a previous or a next month. With horizon 30 (last date 2027-04-07) the March
    page links to April, and the April page has slots only up to 2027-04-07 and no link
    to May.
28. (R33) With `public_combination_choice` on, the Product demo page lists "Ana Pérez",
    "Luis Gómez" and "Any available". `who=<C-Luis id>` gives slots of Luis only;
    booking with it gives combination C-Luis and `combination_auto_assign` false.
    `who=<C-Room id>` (not of this type) is ignored. With the option off, no combination
    name appears in the page HTML.
29. (R34, R45) `GET /booking/workshop?day=<the next Tuesday at least 7 days ahead>`
    after one 3-seat booking at 14:00 shows "5" seats left for that slot, and the page
    HTML contains neither the first booker's name nor email.
30. (R35, R37, R41, R42, R44, R19) **Journey tour "book a demo"** (browser): open
    `/booking/product-demo?tz=America/Santo_Domingo&day=<D>`, click 10:00, fill name
    "María Rodríguez", email "maria@example.com", phone "+1 809 555 0101", Company name
    "Ejemplo Muebles SRL", Team size "11-50", submit. The tour ends on the manage page
    showing the confirmation heading and D 10:00 America/Santo_Domingo. Then in Python:
    one new partner "María Rodríguez", `email` maria@example.com, `tz`
    America/Santo_Domingo, company Servicios Ejemplo; one booking: state `confirmed`,
    combination C-Ana, `user_id` Ana, start D 14:00 UTC, `seat_count` 1,
    `booking_channel` `website`, `booker_tz` America/Santo_Domingo, 2 answers; its
    meeting has attendees Ana and María and organiser Ana (`user_id`); neither the
    booking's nor the meeting's `user_id` is the public user.
31. (R36) Logged in as portal user **Pedro Portal** (`pedro@example.com`), the details
    form shows the email read-only; posting a different email in the request still books
    for Pedro's partner and creates no partner.
32. (R37, R38) Posting a valid form with `website_hp=x` creates no booking and no
    partner and shows the "could not be verified" message. Patching
    `_verify_request_recaptcha_token` to raise `UserError` does the same. With no patch
    and no captcha key, a valid post books.
33. (R37) Posting with Company name empty re-renders the form (status 200) with a
    message at Company name, the email field still holding "maria@example.com", and no
    booking created.
34. (R39, R43) Posting a `start` that is D 10:15 local (off the grid), or D 10:00 after
    other bookings took C-Ana and C-Luis at that time, redirects (303) to
    `/booking/product-demo?…error=slot_taken…` and creates nothing. A `start` of D
    14:00:00 written without an offset is refused the same way.
35. (R40) maria@example.com has two future Product demo bookings; a third post with
    `MARIA@Example.COM` is refused with the limit message. After one is cancelled, a
    third post succeeds.
36. (R41) A partner "M. Rodríguez" with `maria@example.com` and company Otra Empresa SA
    exists: a public booking creates a new partner (company mismatch). A partner with
    that email and no company exists: it is reused, and its name stays "M. Rodríguez"
    while the booking's `booker_name` is "María Rodríguez".
37. (R46) `/sitemap.xml` of Ejemplo contains `/booking` and `/booking/product-demo`, not
    `/booking/manage`.
38. (R47) A booking created by Ana in the backend has `booking_channel` `backend` and
    `booker_tz` = the requester's `tz`.

### D. Manage page

Tests D use the booking of test 30 (María, D 10:00) unless stated, with
`modifications_deadline` 24.

39. (R48, R55) `/booking/manage/<id>` with no token, a wrong token, or the token of
    another booking answers 404 with the "link not valid" page. With the right token it
    answers 200 even after Product demo is unpublished.
40. (R49) The page shows "Product demo", D 10:00 America/Santo_Domingo, 30 minutes, "Ana
    Pérez", the two answers, and the reschedule and cancel buttons. With `tz=UTC` it
    shows 14:00 UTC.
41. (R50, R58) `booking.ics` parses with `vobject`: `METHOD:PUBLISH`, `UID`
    `resource-booking-<id>-<database.uuid>@<host>`, `SEQUENCE:0`, `DTSTART` D 14:00 UTC,
    `DTEND` D 14:30 UTC, `ORGANIZER` with `ana@example.com`, no `ATTENDEE`,
    `STATUS:CONFIRMED`.
42. (R51, R52, R59) **Journey tour "move my booking"** (browser): open the manage page,
    click reschedule, pick D+1 day 11:00, confirm. Then: booking start (D+1) 15:00 UTC,
    `ics_sequence` 1; the meeting moved; one new "moved" `mail.mail` to maria with an
    `.ics` attachment whose `SEQUENCE` is 1 and `UID` unchanged; no Community
    date-change email to María; the chatter has a "Booking moved by the customer"
    message.
43. (R51) On the reschedule page, D 10:00 (the current time) is marked and not offered;
    a POST with it redirects with `error=slot_taken`.
44. (R53, R60, R66) **Journey tour "cancel my booking"** (browser): open the cancel
    link; the GET alone leaves the booking active (checked in Python before clicking);
    click the button; the page says cancelled and links to `/booking/product-demo`.
    Then: booking inactive, state `canceled`, meeting deleted, `access_token` empty; one
    "cancelled" `mail.mail` to maria whose `.ics` has `METHOD:CANCEL`,
    `STATUS:CANCELLED`, the same `UID` and a `SEQUENCE` one higher than before; the
    chatter has a "Booking cancelled by the customer" message whose notified partners
    include Ana's partner.
45. (R54) At frozen time 2027-03-09 18:00 UTC, a booking for María on Product demo at
    2027-03-10 10:00 local (14:00 UTC, 20 hours ahead, created by Marta in the backend):
    the manage page shows no buttons and shows Ana's name and `ana@example.com`; POSTs
    to `reschedule` and `cancel` change nothing and show the same sentence.
46. (R83) A GET request to `/booking/manage/<id>/cancel` with any extra parameters never
    cancels; a POST without CSRF token is refused (400) and cancels nothing.

    (R53a) For a booking made on the website: a GET or HEAD of
    `/my/bookings/<id>/cancel?access_token=…`, with or without extra parameters, and the
    cancel link found on `/my/bookings/<id>?access_token=…`, leave the booking active
    with its meeting and token; the GET page has one form that POSTs `access_token` and
    `csrf_token` to `/my/bookings/<id>/cancel`. A POST without a CSRF token, or with a
    wrong one, answers 400 and cancels nothing. A POST with a valid CSRF token and the
    token of another booking, and a GET with a wrong token, redirect to `/my` and change
    nothing. A POST with a valid CSRF token and the right token redirects to `/my`; the
    booking is inactive, `canceled`, without meeting or token, and María has one new
    email. At the frozen time of test 45, for that test's booking, the GET page has no
    form and shows Ana's name and `ana@example.com`, and a POST changes nothing.

    (R53b) For a pending Product demo booking for María created by Marta in the backend
    (no start), with `W` = D 11:00 in ISO 8601 with offset: a GET or HEAD of
    `/my/bookings/<id>/confirm?access_token=…&when=W`, with or without extra parameters,
    leaves the booking pending without start or meeting; the GET page shows the date of
    D, 11:00 and `America/Santo_Domingo`, and has one form that POSTs `access_token`,
    `when` (W) and `csrf_token` to `/my/bookings/<id>/confirm`. For a booking made on
    the website (D 10:00), the same GET with `when` = W leaves the start at D 10:00. A
    GET without `when`, with `when=tomorrow` or with W without its offset, and a POST
    with a valid CSRF token and no `when` or `when=tomorrow`, redirect to
    `/my/bookings/<id>/schedule` and change nothing. A POST without a CSRF token, or
    with a wrong one, answers 400 and changes nothing. A POST with a valid CSRF token
    and the token of another booking, and a GET with a wrong token, redirect to `/my`
    and change nothing. A POST with a valid CSRF token, the right token and D 20:00
    (outside office hours) redirects to the schedule page of D's month with an `error`
    (what it keeps is U6). The form for W on that schedule page, posted with its fields,
    redirects to `/my/bookings/<id>`; the booking then starts at D 11:00 and is
    `confirmed`. At the frozen time of test 45, for that test's booking, a GET with
    `when` = 2027-03-12 10:00 local has no form and shows Ana's name and
    `ana@example.com`, and a POST changes nothing.

### E. Emails (`TransactionCase`, frozen time)

47. (R56, R57, R61, R64, R65) At T0, with language `es_DO` activated
    (`res.lang._activate_lang`), a Product demo booking for María (partner `lang` es_DO,
    `tz` America/Santo_Domingo) created with `_website_book` at 2027-03-10 10:00:
    exactly one `mail.mail` addressed to María, state `outgoing`, whose body has the
    date formatted with es_DO's `date_format`, the times 10:00 and 10:30, the zone name,
    and the manage, reschedule and cancel links each carrying the token; and one
    `text/calendar` attachment with `METHOD:REQUEST` and an `ATTENDEE` with María's
    email. No Community invitation `mail.mail` is addressed to María.
    `_should_notify_attendee` on Ana's attendee returns the same value as with
    `booking_emails` off.
48. (R56) With `booking_emails` off, María gets Community's invitation and no email of
    ours.
49. (R59) Marta moves that booking in the backend to 2027-03-11 11:00: one "moved" email
    to María with old time 10:00 (03-10) and new time 11:00 (03-11), `SEQUENCE:1`.
50. (R60) Marta clicks "unschedule": one "cancelled" email with `METHOD:CANCEL`; the
    booking is `pending`.
51. (R62, R63) Booking at 2027-03-10 10:00 local (14:00 UTC), reminder 24 h. Running the
    cron at 2027-03-09 13:59 UTC sends nothing; at 14:00 UTC sends one reminder; running
    again at 14:15 sends nothing more. Moving the booking to 2027-03-12 10:00 then
    running at 2027-03-11 14:00 UTC sends one reminder again.
52. (R63) A booking created at 2027-03-10 06:00 UTC for 14:00 UTC the same day gets no
    24-hour reminder. A cancelled booking gets none. A booking whose reminder rendering
    raises (patched) is skipped and logged, and the next booking's reminder is sent.
53. (R65) Making the outgoing mail server raise on send and running the mail queue
    leaves the booking confirmed and the `mail.mail` in state `exception`.

### F. CRM (`resource_booking_crm_lead`)

54. (R67, R68, R69, R71, R73) After test 30 (website and CRM modules installed): one
    opportunity "Product demo – María Rodríguez", type `opportunity`, partner María,
    `email_from` maria@example.com, phone "+1 809 555 0101", team Sales DO, tag Demo
    booking, salesperson Ana, company Servicios Ejemplo; description contains "Company
    name: Ejemplo Muebles SRL" and "Team size: 11-50"; booking `lead_id` = it; meeting
    `opportunity_id` = it; the lead's booking count is 1.
55. (R70) Product demo with `lead_type` `lead`: with `crm.group_use_lead` not implied by
    `base.group_user`, an opportunity is created; with it implied, a lead.
56. (R71) Product demo with `lead_user_id` Luis: salesperson Luis. Workshop with CRM on
    (no person resource, no `lead_user_id`): salesperson empty.
57. (R72) María's company "Ejemplo Muebles SRL" (company partner, María its contact) has
    an open opportunity created 2027-03-01 and a won one created 2027-03-05: a new
    booking links the open one, adds a note "New booking: Product demo, …", creates no
    lead. With only the won one, a new opportunity is created. With `lead_reuse` off,
    always new.
58. (R74) Rescheduling and then cancelling the booking of test 54 post two notes on the
    opportunity; the opportunity stays active with the same stage.
59. (R75) A public booking made with cookies `odoo_utm_campaign=Spring demo`,
    `odoo_utm_source=Newsletter`, `odoo_utm_medium=Email` gives booking and opportunity
    those UTM records. A booking created in Python as Ana (no request) gets none.
60. (R76) Patching `crm.lead.create` to raise `ValidationError("boom")`: the public
    booking succeeds (manage page 200, booking confirmed), no lead, a note on the
    booking containing "boom", and a warning in the log.
61. (R77) Ana sees `lead_id` on the booking form; a booking user who is not a
    salesperson does not (field absent from the view, `AccessError` on read).

### G. Access

62. (R78, R79) A portal user reading `resource.booking.answer` through RPC gets
    `AccessError`. Ana reads answers of bookings on C-Ana, not of a booking only on
    C-Luis. A booking manager of Otra Empresa SA only (no access to Servicios Ejemplo)
    sees no answer of Servicios Ejemplo's bookings.
63. (R80, R81, R48) `/booking` and `/booking/<slug of Otra's type>` on Ejemplo show
    nothing of Otra Empresa SA (404 for the slug). The manage page of a booking of Otra,
    opened on Ejemplo with that booking's token, answers 200 and shows only that booking
    (the token is the authority, R48).

### H. Time zone detection, input safety, screens

64. (R30) **Journey tour "time zone"** (browser): open `/booking/product-demo` without
    `tz`. The tour reads the browser's zone Z with
    `Intl.DateTimeFormat().resolvedOptions().timeZone`; when Z is not
    America/Santo_Domingo it checks that the page reloaded with `tz=<Z>` in the URL and
    names Z; otherwise that no reload happened. It then picks "Asia/Tokyo" in the
    selector and checks that the URL has `tz=Asia/Tokyo` and the page names Asia/Tokyo.
65. (R84) A public booking with name `<script>alert(1)</script>` and Q3 answer
    `<img src=x onerror=alert(1)>`: the manage page and the confirmation email contain
    those strings escaped (`&lt;script&gt;`, `&lt;img`) and no such tag. Marta saving
    `public_intro` = `<p>Hi</p><script>x()</script>` stores it without the `script`
    element.
66. (R85, R86) As Marta, `Form(env["resource.booking.type"])` can set minimum notice,
    horizon, both buffers, both seat numbers, add a `choice` question with two options,
    the website fields and the CRM fields, and save. The booking form view contains
    `seat_count`, `answer_ids`, `booking_channel`, `booker_email` and (for a
    salesperson) `lead_id`. The list filter "Booked online" returns the booking of test
    30 and not the backend booking of test 38.

## Integrations

No phase 1 feature calls an outside service directly. Each integration below is reached
through Community, and each is replaced in tests.

| Integration                     | Specification                                                                            | Used for          | Failure handling                                                                                       | In tests                                                                      |
| ------------------------------- | ---------------------------------------------------------------------------------------- | ----------------- | ------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------- |
| Captcha (optional)              | Community `google_recaptcha` (reCAPTCHA v3) or `website_cf_turnstile`; their public docs | R37               | Provider error or bad token → the module raises → our form shows "could not be verified"; no booking.  | No key configured (no call). Failure simulated by patching (test 32).         |
| Email                           | Community `mail` queue, SMTP (RFC 5321)                                                  | R56–R65           | Queued; SMTP failure leaves `mail.mail` in `exception`, booking unaffected (R65).                      | Mail queue not run; `mail.mail` records inspected; send failure patched (53). |
| iCalendar                       | RFC 5545 (format), RFC 5546 (`REQUEST`, `PUBLISH`, `CANCEL`, `SEQUENCE`, `UID`)          | R50, R58          | Missing `vobject` → email without file, warning (R58).                                                 | Files parsed back with `vobject` (41, 42, 44, 47).                            |
| Time zones                      | IANA tz database through `pytz` (Community dependency); browser `Intl.DateTimeFormat`    | R29–R32           | Unknown name ignored (R29); no JavaScript → server zone (R30).                                         | Fixed dates in zones with and without daylight saving (25, 26).               |
| UTM                             | Community `utm` cookies `odoo_utm_campaign`, `odoo_utm_source`, `odoo_utm_medium`        | R75               | Absent cookie → no UTM.                                                                                | Cookies set on the test request (59).                                         |
| Calendar sync (Google, Outlook) | Community `google_calendar`, `microsoft_calendar`                                        | Not used directly | Synced events are ordinary `calendar.event` records, so they count as busy through `resource_booking`. | Not tested in phase 1.                                                        |

## Out of scope

- Everything listed under "Later" in section 0.7.
- Payment or deposits, products and invoices for bookings.
- Changing `resource_booking` itself or opening the upstream issues of section 0.5 (Q8).
- Booking on behalf of several attendees in one form (guests).
- Showing staff photos or resource descriptions on the page.
- A JSON API for other front ends.

## Open questions

Each has a default so implementation can start now; they are also in the PR's questions
file.

1. **Q1. Public page: our module or OCA PR #248?** Default: our own
   `website_resource_booking` (reasons in 0.2), with `excludes` on
   `website_appointment_booking`. Alternative: pin #248 in
   `test-requirements-unreleased.txt` as for `automation_oca` #58 and build the extra
   features on it.
2. **Q2. CRM: our module or OCA PR #244?** Default: our own `resource_booking_crm_lead`,
   with `excludes` on `resource_booking_crm`.
3. **Q3. Pins.** Default: the implementer pins `odoo-addon-resource_booking==19.0.1.0.2`
   in `test-requirements.txt` (it brings `web_calendar_slot_duration`). Is there a
   `distribution/` list to update as well (the folder named in AGENTS.md does not exist
   yet)?
4. **Q4. AGPL on public pages.** `resource_booking` is AGPL-3, and the public pages let
   anonymous users interact with it over the network, which brings in AGPL section 13
   (offering those users the source of the AGPL code). Default: each module's README
   links to the OCA source of `resource_booking`; nothing is added to the public pages.
   The maintainer decides whether a source link on the pages is wanted.
5. **Q5. Group sessions: one meeting per booker or one shared meeting?** Default: one
   per booker (privacy: bookers never see each other; keeps `resource_booking`'s one
   meeting per booking). Cost: staff see one calendar entry per booker.
6. **Q6. Buffers per type or per resource?** Default: per type, before and after (R5).
   OCA PR #221 (18.0) proposes an after-buffer per resource; both could coexist later.
7. **Q7. Anonymous bookers and existing contacts.** Default: reuse the existing contact
   with the same email in the same company, never modify it (R41). Alternative: always
   create a new contact, or require a login when the email is known.
8. **Q8. Upstream reports.** Default: the defects U1–U6 are reported to OCA by the
   maintainer (they need a GitHub account); our modules work around U1, U3 and U5.
9. **Q9. Defaults.** Default limits: 3 future bookings per email (R25), reminder cron
   every 15 minutes (R63), 12 months of navigation without horizon (R31), `line` answers
   ≤ 255 and `text` ≤ 5,000 characters (R20).
10. **Q10. Address prefix.** Default: `/booking` (R27). Another word may suit the
    website's language.
