# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import calendar
import re
from datetime import datetime, time, timedelta
from urllib.parse import urlencode

import pytz
from babel.dates import format_date as babel_format_date
from babel.dates import get_day_names
from dateutil.relativedelta import relativedelta
from werkzeug.exceptions import NotFound

from odoo import fields, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from odoo.tools import consteq, email_normalize, single_email_re
from odoo.tools.misc import babel_locale_parse, get_lang

from odoo.addons.website_resource_booking.models.resource_booking import TIME_FORMAT

# R45: the only error codes a page shows.
ERROR_CODES = ("slot_taken", "rejected", "limit")
NAME_MAX = 128
PHONE_MAX = 32
PHONE_RE = re.compile(r"^[0-9 +().\-]+$")
# R31: months offered when the type has no horizon (spec Q9).
MONTHS_WITHOUT_HORIZON = 12


def _sitemap_booking(env, rule, qs):
    """R46: the index and the type pages shown on the current website."""
    website = env["website"].get_current_website()
    if not qs or qs.lower() in "/booking":
        yield {"loc": "/booking"}
    Type = env["resource.booking.type"]
    for booking_type in Type.sudo().search(Type._website_domain(website)):
        loc = booking_type.website_url
        if not qs or qs.lower() in loc:
            yield {"loc": loc}


def _parse_month(value):
    try:
        return datetime.strptime(value or "", "%Y-%m").date()
    except ValueError:
        return None


def _parse_day(value):
    try:
        return datetime.strptime(value or "", "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_start(value):
    """R39: an ISO 8601 date-time with an offset or `Z`, as naive UTC."""
    if not value or not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(pytz.utc).replace(tzinfo=None)


def _iso(start):
    """Aware or naive UTC datetime -> `start` parameter (R32)."""
    if start.tzinfo:
        start = start.astimezone(pytz.utc).replace(tzinfo=None)
    return start.strftime("%Y-%m-%dT%H:%M:%SZ")


class WebsiteResourceBooking(http.Controller):
    # Helpers

    def _not_found(self):
        raise NotFound()

    def _find_type(self, slug):
        """R28, R80: the type shown on this website, as superuser, or 404."""
        booking_type = request.env["resource.booking.type"]._website_find(
            request.website, slug
        )
        if not booking_type:
            self._not_found()
        return booking_type

    def _valid_tz(self, name):
        if not name or not isinstance(name, str):
            return None
        try:
            return pytz.timezone(name).zone
        except (pytz.UnknownTimeZoneError, ValueError, AttributeError):
            return None

    def _display_tz(self, booking_type, tz=None, fallback=None):
        """R29: the `tz` parameter, else the logged-in user's zone, else
        `fallback` or the type's zone."""
        zone = self._valid_tz(tz)
        if zone:
            return zone
        user = request.env.user
        if not user._is_public():
            zone = self._valid_tz(user.tz)
            if zone:
                return zone
        return self._valid_tz(fallback) or booking_type._website_tz().zone

    def _chosen_combination(self, booking_type, who):
        """R33: the combination chosen by the visitor, if allowed."""
        Combination = request.env["resource.booking.combination"].sudo()
        if not booking_type.public_combination_choice or not who:
            return Combination
        try:
            combination = Combination.browse(int(who)).exists()
        except (TypeError, ValueError):
            return Combination
        if combination in booking_type.combination_rel_ids.combination_id:
            return combination
        return Combination

    def _combination_choices(self, booking_type):
        if not booking_type.public_combination_choice:
            return []
        combinations = booking_type.combination_rel_ids.sorted(
            "sequence"
        ).combination_id
        if len(combinations) < 2:
            return []
        return combinations

    def _error_code(self, error):
        return error if error in ERROR_CODES else None

    def _type_url(self, booking_type, **params):
        params = {key: value for key, value in params.items() if value}
        url = booking_type.website_url
        return f"{url}?{urlencode(params)}" if params else url

    def _redirect_slot_taken(self, booking_type, start, tz, who=None, url=None):
        """R39, R43: back to the slot picker, on the month of `start`."""
        params = {"tz": tz, "error": "slot_taken"}
        if who:
            params["who"] = who.id
        if start:
            local = pytz.utc.localize(start).astimezone(pytz.timezone(tz))
            params["month"] = local.strftime("%Y-%m")
        base = url or booking_type.website_url
        separator = "&" if "?" in base else "?"
        return request.redirect(f"{base}{separator}{urlencode(params)}", code=303)

    def _tz_choices(self, zone):
        zones = list(pytz.common_timezones)
        if zone not in zones:
            zones.append(zone)
        return zones

    # Month and slots (R31-R34)

    def _calendar_values(
        self, booking_type, zone, month=None, day=None, combination=None, booking=None
    ):
        """What the slot picker shows: the month, its days with slots, the
        selected day and its slots, in the display zone."""
        tz = pytz.timezone(zone)
        now_local = pytz.utc.localize(fields.Datetime.now()).astimezone(tz)
        first_month = now_local.date().replace(day=1)
        horizon_end = booking_type._policy_horizon_end()
        if horizon_end:
            last_moment = pytz.utc.localize(horizon_end - timedelta(seconds=1))
            last_month = last_moment.astimezone(tz).date().replace(day=1)
        else:
            last_month = first_month + relativedelta(months=MONTHS_WITHOUT_HORIZON)
        last_month = max(last_month, first_month)

        def in_range(month_date):
            return month_date and first_month <= month_date <= last_month

        month_date = _parse_month(month)
        day_date = _parse_day(day)
        if not in_range(month_date):
            month_date = None
        if day_date and not in_range(day_date.replace(day=1)):
            day_date = None
        if month_date is None:
            month_date = day_date.replace(day=1) if day_date else None
        if month_date is None and booking and booking.start:
            current = pytz.utc.localize(booking.start).astimezone(tz).date()
            if in_range(current.replace(day=1)):
                month_date = current.replace(day=1)
                day_date = day_date or current
        month_date = month_date or first_month
        if day_date and day_date.replace(day=1) != month_date:
            day_date = None
        slots = self._month_slots(booking_type, tz, month_date, combination, booking)
        days = sorted({start.date() for start in slots})
        if day_date not in days:
            day_date = days[0] if days else None
        next_with_slot = None
        if not days:
            candidate = month_date + relativedelta(months=1)
            while candidate <= last_month:
                if self._month_slots(booking_type, tz, candidate, combination, booking):
                    next_with_slot = candidate
                    break
                candidate += relativedelta(months=1)
        lang = get_lang(request.env)
        current_start = None
        if booking and booking.start:
            current_start = pytz.utc.localize(booking.start).astimezone(tz)
        day_slots = [
            {
                "start": start,
                "iso": _iso(start),
                "label": start.strftime(TIME_FORMAT),
                "seats": seats,
            }
            for start, seats in sorted(slots.items())
            if start.date() == day_date
        ]
        current_slot = None
        if current_start and current_start.date() == day_date:
            current_slot = {
                "start": current_start,
                "label": current_start.strftime(TIME_FORMAT),
            }
        return {
            "zone": zone,
            "month": month_date,
            "month_key": month_date.strftime("%Y-%m"),
            "month_label": babel_format_date(
                month_date, "LLLL yyyy", locale=babel_locale_parse(lang.code)
            ),
            "prev_month": month_date - relativedelta(months=1)
            if month_date > first_month
            else None,
            "next_month": month_date + relativedelta(months=1)
            if month_date < last_month
            else None,
            "weeks": calendar.Calendar(int(lang.week_start) - 1).monthdatescalendar(
                month_date.year, month_date.month
            ),
            "weekday_names": self._weekday_names(lang),
            "days_with_slots": set(days),
            "selected_day": day_date,
            "selected_day_label": day_date.strftime(lang.date_format)
            if day_date
            else "",
            "day_slots": day_slots,
            "current_slot": current_slot,
            "next_with_slot": next_with_slot,
            "has_seats": booking_type.seats_per_slot > 1,
        }

    def _weekday_names(self, lang):
        locale = babel_locale_parse(lang.code)
        names = get_day_names("abbreviated", locale=locale)
        first = int(lang.week_start) - 1
        return [names[(first + offset) % 7] for offset in range(7)]

    def _month_slots(self, booking_type, tz, month_date, combination, booking):
        """R32: slots of a month in the display zone, computed on the month
        extended by one day on each side. Aware datetimes in `tz` -> seats
        left. The booking's current start is never offered (R51)."""
        start = tz.localize(datetime.combine(month_date, time())) - timedelta(days=1)
        next_month = month_date + relativedelta(months=1)
        end = tz.localize(datetime.combine(next_month, time())) + timedelta(days=1)
        slots = booking_type._website_slots(
            start, end, combination=combination, booking=booking
        )
        current = (
            pytz.utc.localize(booking.start) if booking and booking.start else None
        )
        result = {}
        for slot_start, seats in slots.items():
            if current and slot_start == current:
                continue
            local = slot_start.astimezone(tz)
            if local.date().replace(day=1) == month_date:
                result[local] = seats
        return result

    def _seats_left(self, booking_type, start, combination=None):
        tz = booking_type._website_tz()
        aware = pytz.utc.localize(start)
        day_start = tz.localize(datetime.combine(aware.astimezone(tz).date(), time()))
        slots = booking_type._website_slots(
            day_start,
            day_start + timedelta(days=1, hours=booking_type.duration),
            combination=combination,
        )
        return slots.get(aware, 0)

    # Index and type page (R27-R34)

    @http.route("/booking", type="http", auth="public", website=True, sitemap=False)
    def booking_index(self, **kwargs):
        Type = request.env["resource.booking.type"]
        booking_types = (
            Type.sudo()
            .search(Type._website_domain(request.website))
            .sorted(lambda booking_type: (booking_type.name or "").lower())
        )
        return request.render(
            "website_resource_booking.booking_index",
            {"booking_types": booking_types},
        )

    @http.route(
        "/booking/<string:slug>",
        type="http",
        auth="public",
        website=True,
        sitemap=_sitemap_booking,
    )
    def booking_type_page(
        self, slug, month=None, day=None, tz=None, who=None, error=None, **kwargs
    ):
        booking_type = self._find_type(slug)
        zone = self._display_tz(booking_type, tz)
        combination = self._chosen_combination(booking_type, who)
        values = self._calendar_values(
            booking_type, zone, month=month, day=day, combination=combination
        )
        values.update(
            {
                "booking_type": booking_type,
                "error": self._error_code(error),
                "tz_given": bool(self._valid_tz(tz)),
                "tz_choices": self._tz_choices(zone),
                "combinations": self._combination_choices(booking_type),
                "who": combination,
                "page_url": booking_type.website_url,
                "page_params": {"who": combination.id if combination else None},
                "slot_url": lambda slot: self._type_details_url(
                    booking_type, slot, zone, combination
                ),
                "month_url": lambda month_date: self._type_url(
                    booking_type,
                    month=month_date.strftime("%Y-%m"),
                    tz=zone,
                    who=combination.id if combination else None,
                ),
                "day_url": lambda day_date: self._type_url(
                    booking_type,
                    month=day_date.strftime("%Y-%m"),
                    day=day_date.isoformat(),
                    tz=zone,
                    who=combination.id if combination else None,
                ),
                "who_url": lambda choice: self._type_url(
                    booking_type,
                    month=values["month_key"],
                    tz=zone,
                    who=choice.id if choice else None,
                ),
            }
        )
        return request.render("website_resource_booking.booking_type_page", values)

    def _type_details_url(self, booking_type, slot, zone, combination):
        params = {"start": slot["iso"], "tz": zone}
        if combination:
            params["who"] = combination.id
        return f"{booking_type.website_url}/details?{urlencode(params)}"

    # Details form (R35-R44)

    def _booker_defaults(self):
        """R36: name and email of a logged-in booker."""
        user = request.env.user
        if user._is_public():
            return None
        return user.partner_id

    def _details_values(
        self, booking_type, start, zone, combination, form=None, errors=None
    ):
        Booking = request.env["resource.booking"]
        seats_left = self._seats_left(booking_type, start, combination)
        max_seats = min(booking_type.max_seats_per_booking, seats_left)
        partner = self._booker_defaults()
        form = dict(form or {})
        if partner:
            form.setdefault("booker_name", partner.name)
            form["booker_email"] = partner.email or ""
        when = Booking._booking_format_when(
            start,
            start + timedelta(hours=booking_type.duration),
            zone,
            get_lang(request.env).code,
        )
        return {
            "booking_type": booking_type,
            "start_iso": _iso(start),
            "zone": zone,
            "who": combination,
            "when": when,
            "duration": Booking.new(
                {"duration": booking_type.duration}
            )._booking_duration_text(),
            "seat_choices": list(range(1, max_seats + 1))
            if booking_type.seats_per_slot > 1
            else [],
            "questions": booking_type.question_ids.sorted(
                lambda question: (question.sequence, question.id)
            ),
            "form": form,
            "errors": errors or {},
            "form_error": (errors or {}).get("_form"),
            "logged_partner": partner,
            "back_url": self._type_url(
                booking_type,
                tz=zone,
                who=combination.id if combination else None,
                day=pytz.utc.localize(start)
                .astimezone(pytz.timezone(zone))
                .date()
                .isoformat(),
            ),
        }

    def _raw_answers(self, booking_type):
        """Submitted answers, by question id (R20)."""
        form = request.httprequest.form
        raw = {}
        for question in booking_type.question_ids:
            key = f"question_{question.id}"
            if question.answer_type == "choices":
                raw[question.id] = form.getlist(key)
            else:
                raw[question.id] = form.get(key, "")
        return raw

    def _form_values(self, booking_type):
        form = request.httprequest.form
        values = {
            key: form.get(key, "")
            for key in ("booker_name", "booker_email", "booker_phone", "seat_count")
        }
        for question in booking_type.question_ids:
            key = f"question_{question.id}"
            if question.answer_type == "choices":
                values[key] = form.getlist(key)
            else:
                values[key] = form.get(key, "")
        return values

    def _validate_form(self, booking_type, form, max_seats):
        """R20, R35: cleaned values and errors by field name."""
        errors = {}
        partner = self._booker_defaults()
        name = (form.get("booker_name") or "").strip()
        if partner and not name:
            name = partner.name
        if not name:
            errors["booker_name"] = request.env._("Please give your name.")
        elif len(name) > NAME_MAX or "\n" in name or "\r" in name:
            errors["booker_name"] = request.env._(
                "Please give a name of at most %(max)s characters.", max=NAME_MAX
            )
        if partner:
            email = partner.email or ""
        else:
            email = (form.get("booker_email") or "").strip()
        if not email or not single_email_re.match(email) or not email_normalize(email):
            errors["booker_email"] = request.env._("Please give a valid email address.")
        phone = (form.get("booker_phone") or "").strip()
        if booking_type.phone_requirement == "hidden":
            phone = ""
        elif phone and (len(phone) > PHONE_MAX or not PHONE_RE.match(phone)):
            errors["booker_phone"] = request.env._(
                "Please give a phone number of at most %(max)s characters: digits, "
                "spaces and + ( ) - . only.",
                max=PHONE_MAX,
            )
        elif not phone and booking_type.phone_requirement == "required":
            errors["booker_phone"] = request.env._("Please give a phone number.")
        seat_count = 1
        if booking_type.seats_per_slot > 1:
            try:
                seat_count = int(form.get("seat_count") or 1)
            except ValueError:
                seat_count = 0
            if not 1 <= seat_count <= max(max_seats, 1):
                errors["seat_count"] = request.env._(
                    "Please choose between 1 and %(max)s seats.", max=max(max_seats, 1)
                )
        answers, answer_errors = booking_type.question_ids._validate_answers(
            self._raw_answers(booking_type)
        )
        for question_id, message in answer_errors.items():
            errors[f"question_{question_id}"] = message
        values = {
            "name": name,
            "email": email,
            "phone": phone,
            "seat_count": seat_count,
            "answers": answers,
        }
        return values, errors

    @http.route(
        "/booking/<string:slug>/details",
        type="http",
        auth="public",
        website=True,
        methods=["GET", "POST"],
        sitemap=False,
    )
    def booking_details(self, slug, start=None, tz=None, who=None, **kwargs):
        booking_type = self._find_type(slug)
        zone = self._display_tz(booking_type, tz)
        combination = self._chosen_combination(booking_type, who)
        start_utc = _parse_start(start)
        if request.httprequest.method != "POST":
            if not start_utc or not booking_type._website_slot_offered(
                start_utc, combination=combination
            ):
                return self._redirect_slot_taken(
                    booking_type, start_utc, zone, combination
                )
            values = self._details_values(booking_type, start_utc, zone, combination)
            return request.render("website_resource_booking.booking_details", values)
        return self._booking_details_post(booking_type, start_utc, zone, combination)

    def _render_details(self, booking_type, start, zone, combination, form, errors):
        values = self._details_values(
            booking_type, start, zone, combination, form=form, errors=errors
        )
        return request.render("website_resource_booking.booking_details", values)

    def _booking_details_post(self, booking_type, start, zone, combination):
        """R37: the checks, in order."""
        form = self._form_values(booking_type)
        if not start:
            return self._redirect_slot_taken(booking_type, None, zone, combination)
        # 2. honeypot
        if (request.httprequest.form.get("website_hp") or "").strip():
            return self._render_details(
                booking_type, start, zone, combination, form, {"_form": "rejected"}
            )
        # 3. captcha
        try:
            request.env["ir.http"]._verify_request_recaptcha_token(
                "website_resource_booking"
            )
        except (UserError, ValidationError):
            return self._render_details(
                booking_type, start, zone, combination, form, {"_form": "rejected"}
            )
        # 4. fields and answers
        max_seats = min(
            booking_type.max_seats_per_booking,
            self._seats_left(booking_type, start, combination),
        )
        values, errors = self._validate_form(booking_type, form, max_seats)
        if errors:
            return self._render_details(
                booking_type, start, zone, combination, form, errors
            )
        # 5. the slot is still offered
        if not booking_type._website_slot_offered(
            start, combination=combination, seat_count=values["seat_count"]
        ):
            return self._redirect_slot_taken(booking_type, start, zone, combination)
        # 6. bookings per email
        partner = self._booker_defaults()
        if booking_type._website_limit_reached(values["email"]):
            return self._render_details(
                booking_type, start, zone, combination, form, {"_form": "limit"}
            )
        values.update(
            {
                "start": start,
                "tz": zone,
                "lang": request.lang.code,
                "combination_id": combination.id if combination else False,
                "partner_id": partner.id if partner else False,
            }
        )
        try:
            booking = booking_type._website_book(values)
        except ValidationError:
            return self._redirect_slot_taken(booking_type, start, zone, combination)
        # R44
        return request.redirect(
            f"/booking/manage/{booking.id}?"
            f"{urlencode({'token': booking.access_token, 'new': 1})}",
            code=303,
        )

    # Manage page (R48-R55)

    def _find_booking(self, booking_id, token):
        """R48, R80: the booking whose non-empty token matches, as superuser,
        or None."""
        if not token or not isinstance(token, str):
            return None
        booking = (
            request.env["resource.booking"]
            .sudo()
            .with_context(active_test=False)
            .browse(booking_id)
            .exists()
        )
        if not booking or not booking.access_token:
            return None
        if not consteq(booking.access_token, token):
            return None
        return booking.with_context(active_test=True)

    def _invalid_link(self):
        """R48: 404 with a page saying the link is not valid any more."""
        return request.render(
            "website_resource_booking.booking_invalid_link", {}, status=404
        )

    def _modifiable(self, booking):
        """R51, R53, R54: active, scheduled, and modifiable as the
        requester."""
        portal_booking = booking.with_context(using_portal=True)
        return bool(
            portal_booking.active
            and portal_booking.start
            and portal_booking.meeting_id
            and portal_booking.is_modifiable
        )

    def _manage_values(self, booking, zone, **extra):
        lang = get_lang(request.env).code
        when = None
        if booking.start:
            when = booking._booking_format_when(booking.start, booking.stop, zone, lang)
        # R49: who to contact when changes are closed: the person booked, else
        # the organiser.
        contact = booking.combination_id._website_person_users()[:1] or booking.user_id
        return {
            "booking": booking,
            "booking_type": booking.type_id,
            "zone": zone,
            "when": when,
            "duration": booking._booking_duration_text(),
            "answers": booking._booking_answer_lines(),
            "modifiable": self._modifiable(booking),
            "contact_name": contact.name or "",
            "contact_email": contact.email or "",
            "token": booking.access_token,
            "manage_url": booking._booking_manage_path(),
            "ics_url": booking._booking_manage_path("/booking.ics"),
            "reschedule_url": booking._booking_manage_path("/reschedule"),
            "cancel_url": booking._booking_manage_path("/cancel"),
            "show_seats": booking.type_id.seats_per_slot > 1,
            **extra,
        }

    def _manage_zone(self, booking, tz):
        return self._display_tz(booking.type_id, tz, fallback=booking.booker_tz)

    @http.route(
        "/booking/manage/<int:booking_id>",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def booking_manage(self, booking_id, token=None, tz=None, new=None, **kwargs):
        booking = self._find_booking(booking_id, token)
        if not booking:
            return self._invalid_link()
        zone = self._manage_zone(booking, tz)
        return request.render(
            "website_resource_booking.booking_manage",
            self._manage_values(booking, zone, is_new=new == "1"),
        )

    @http.route(
        "/booking/manage/<int:booking_id>/booking.ics",
        type="http",
        auth="public",
        website=True,
        sitemap=False,
    )
    def booking_manage_ics(self, booking_id, token=None, **kwargs):
        """R50: the calendar file, for a booking with a meeting."""
        booking = self._find_booking(booking_id, token)
        if not booking:
            return self._invalid_link()
        if not booking.meeting_id:
            self._not_found()
        content = booking._booking_ics("PUBLISH")
        if not content:
            self._not_found()
        return request.make_response(
            content,
            headers=[
                ("Content-Type", "text/calendar; charset=utf-8; method=PUBLISH"),
                ("Content-Disposition", 'attachment; filename="booking.ics"'),
            ],
        )

    @http.route(
        "/booking/manage/<int:booking_id>/reschedule",
        type="http",
        auth="public",
        website=True,
        methods=["GET", "POST"],
        sitemap=False,
    )
    def booking_manage_reschedule(
        self,
        booking_id,
        token=None,
        tz=None,
        month=None,
        day=None,
        start=None,
        error=None,
        **kwargs,
    ):
        """R51, R52: pick a new time (GET), confirm it (GET with `start`),
        move the booking (POST)."""
        booking = self._find_booking(booking_id, token)
        if not booking:
            return self._invalid_link()
        zone = self._manage_zone(booking, tz)
        if not self._modifiable(booking):
            return request.render(
                "website_resource_booking.booking_manage",
                self._manage_values(booking, zone, closed_action=True),
            )
        booking_type = booking.type_id
        page_url = booking._booking_manage_path("/reschedule")
        start_utc = _parse_start(start)
        offered = bool(
            start_utc
            and start_utc != booking.start
            and booking_type._website_slot_offered(
                start_utc, seat_count=booking.seat_count, booking=booking
            )
        )
        if request.httprequest.method == "POST":
            if not offered:
                return self._redirect_slot_taken(
                    booking_type, start_utc, zone, url=page_url
                )
            try:
                booking._website_reschedule(start_utc)
            except ValidationError:
                return self._redirect_slot_taken(
                    booking_type, start_utc, zone, url=page_url
                )
            return request.redirect(booking._booking_manage_path(), code=303)
        if start and not offered:
            return self._redirect_slot_taken(
                booking_type, start_utc, zone, url=page_url
            )
        values = self._manage_values(booking, zone)
        if offered:
            values["new_when"] = booking._booking_format_when(
                start_utc,
                start_utc + timedelta(hours=booking.duration),
                zone,
                get_lang(request.env).code,
            )
            values["new_start_iso"] = _iso(start_utc)
            return request.render(
                "website_resource_booking.booking_reschedule_confirm", values
            )
        values.update(
            self._calendar_values(
                booking_type, zone, month=month, day=day, booking=booking
            )
        )

        def page(**params):
            params = {"tz": zone, **params}
            return f"{page_url}&{urlencode(params)}"

        values.update(
            {
                "error": self._error_code(error),
                "tz_given": bool(self._valid_tz(tz)),
                "tz_choices": self._tz_choices(zone),
                "combinations": [],
                "who": request.env["resource.booking.combination"],
                "slot_url": lambda slot: page(start=slot["iso"]),
                "month_url": lambda month_date: page(
                    month=month_date.strftime("%Y-%m")
                ),
                "day_url": lambda day_date: page(
                    month=day_date.strftime("%Y-%m"), day=day_date.isoformat()
                ),
                "who_url": lambda choice: page(),
            }
        )
        return request.render("website_resource_booking.booking_reschedule", values)

    @http.route(
        "/booking/manage/<int:booking_id>/cancel",
        type="http",
        auth="public",
        website=True,
        methods=["GET", "POST"],
        sitemap=False,
    )
    def booking_manage_cancel(self, booking_id, token=None, tz=None, **kwargs):
        """R53: the GET shows a button; the POST cancels."""
        booking = self._find_booking(booking_id, token)
        if not booking:
            return self._invalid_link()
        zone = self._manage_zone(booking, tz)
        if not self._modifiable(booking):
            return request.render(
                "website_resource_booking.booking_manage",
                self._manage_values(booking, zone, closed_action=True),
            )
        values = self._manage_values(booking, zone)
        if request.httprequest.method != "POST":
            return request.render("website_resource_booking.booking_cancel", values)
        booking_type = booking.type_id
        try:
            booking._website_cancel()
        except ValidationError:
            values = self._manage_values(booking, zone, closed_action=True)
            return request.render("website_resource_booking.booking_manage", values)
        values["rebook_url"] = (
            booking_type.website_url
            if booking_type.active and booking_type.is_published
            else "/booking"
        )
        return request.render("website_resource_booking.booking_cancelled", values)
