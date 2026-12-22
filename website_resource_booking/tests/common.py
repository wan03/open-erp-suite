# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixture F of specs/website_resource_booking.md, the parts that sections C-H
use for website_resource_booking.

All names, emails and companies are fictional.
"""

import re
from datetime import date, datetime, timedelta

from lxml import html as lxml_html
from pytz import timezone, utc

from odoo import Command, fields
from odoo.tests import HttpCase, TransactionCase

SANTO_DOMINGO = timezone("America/Santo_Domingo")
# T0: Monday 2027-03-08, 08:00 in Santo Domingo.
T0 = "2027-03-08 12:00:00"


def local(day, hour, minute=0):
    """Naive UTC datetime of a Santo Domingo wall-clock time on a date."""
    return (
        SANTO_DOMINGO.localize(datetime.combine(day, datetime.min.time()))
        .replace(hour=hour, minute=minute)
        .astimezone(utc)
        .replace(tzinfo=None)
    )


def iso_utc(value):
    """Naive UTC datetime -> the `start` parameter of the pages (R32)."""
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def today_sd():
    return utc.localize(fields.Datetime.now()).astimezone(SANTO_DOMINGO).date()


def first_weekday_after(days, weekday):
    """First date with `weekday` (0 = Monday) at least `days` days after
    today in Santo Domingo."""
    day = today_sd() + timedelta(days=days)
    return day + timedelta(days=(weekday - day.weekday()) % 7)


def attendances(days, periods):
    return [
        Command.create(
            {
                "name": f"Day {day} {hour_from}-{hour_to}",
                "dayofweek": str(day),
                "hour_from": hour_from,
                "hour_to": hour_to,
                "day_period": "morning" if hour_from < 12 else "afternoon",
            }
        )
        for day in days
        for hour_from, hour_to in periods
    ]


def create_fixture(cls):
    env = cls.env
    cls.company = env["res.company"].create(
        {"name": "Servicios Ejemplo SRL", "country_id": env.ref("base.do").id}
    )
    cls.other_company = env["res.company"].create({"name": "Otra Empresa SA"})
    Website = env["website"]
    cls.website = Website.create(
        {
            "name": "Ejemplo",
            "domain": "http://ejemplo.test",
            "company_id": cls.company.id,
        }
    )
    cls.other_website = Website.create(
        {
            "name": "Otra",
            "domain": "http://otra.test",
            "company_id": cls.other_company.id,
        }
    )

    def user(login, name, groups, company=cls.company):
        return (
            env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "login": login,
                    "name": name,
                    "password": f"{login}-Passw0rd",
                    "email": f"{login}@example.com",
                    "tz": SANTO_DOMINGO.zone,
                    "lang": "en_US",
                    "company_id": company.id,
                    "company_ids": [Command.set(company.ids)],
                    "group_ids": [Command.set([env.ref(group).id for group in groups])],
                }
            )
        )

    cls.user_factory = staticmethod(user)
    booking_user = ["base.group_user", "resource_booking.group_user"]
    cls.ana = user("ana", "Ana Pérez", booking_user)
    cls.luis = user("luis", "Luis Gómez", booking_user)
    cls.marta = user(
        "marta", "Marta Díaz", ["base.group_user", "resource_booking.group_manager"]
    )
    cls.pedro = user("pedro", "Pedro Portal", ["base.group_portal"])
    Calendar = env["resource.calendar"]
    cls.office_hours = Calendar.create(
        {
            "name": "Office hours",
            "tz": SANTO_DOMINGO.zone,
            "company_id": cls.company.id,
            "attendance_ids": attendances(range(5), [(9, 12), (13, 17)]),
        }
    )
    cls.workshop_hours = Calendar.create(
        {
            "name": "Workshop hours",
            "tz": SANTO_DOMINGO.zone,
            "company_id": cls.company.id,
            "attendance_ids": attendances([1], [(14, 16)]),
        }
    )

    def resource(name, user=None, company=cls.company, calendar=cls.office_hours):
        return env["resource.resource"].create(
            {
                "name": name,
                "resource_type": "user" if user else "material",
                "user_id": user.id if user else False,
                "calendar_id": calendar.id,
                "tz": SANTO_DOMINGO.zone,
                "company_id": company.id,
            }
        )

    cls.res_ana = resource("Ana Pérez", cls.ana)
    cls.res_luis = resource("Luis Gómez", cls.luis)
    cls.res_room1 = resource("Room 1")
    Combination = env["resource.booking.combination"]
    cls.c_ana, cls.c_luis, cls.c_room = Combination.create(
        [
            {"resource_ids": [Command.set(res.ids)]}
            for res in (cls.res_ana, cls.res_luis, cls.res_room1)
        ]
    )

    def booking_type(name, combinations, **vals):
        return env["resource.booking.type"].create(
            {
                "name": name,
                "company_id": cls.company.id,
                "combination_rel_ids": [
                    Command.create({"sequence": seq, "combination_id": comb.id})
                    for seq, comb in enumerate(combinations, start=1)
                ],
                **vals,
            }
        )

    cls.booking_type_factory = staticmethod(booking_type)
    cls.demo = booking_type(
        "Product demo",
        cls.c_ana + cls.c_luis,
        duration=0.5,
        slot_duration=0.5,
        resource_calendar_id=cls.office_hours.id,
        combination_assignment="sorted",
        booking_notice=2.0,
        modifications_deadline=24.0,
        booking_horizon_days=14,
        website_id=cls.website.id,
        is_published=True,
        public_slug="product-demo",
        phone_requirement="optional",
        max_future_bookings_per_email=2,
        booking_emails=True,
        reminder_ids=[Command.create({"hours_before": 24.0})],
        question_ids=[
            Command.create(
                {
                    "sequence": 1,
                    "name": "Company name",
                    "answer_type": "line",
                    "required": True,
                }
            ),
            Command.create(
                {
                    "sequence": 2,
                    "name": "Team size",
                    "answer_type": "choice",
                    "required": True,
                    "option_ids": [
                        Command.create({"sequence": seq, "name": name})
                        for seq, name in enumerate(("1-10", "11-50", "51+"), start=1)
                    ],
                }
            ),
            Command.create(
                {"sequence": 3, "name": "Anything else?", "answer_type": "text"}
            ),
        ],
    )
    cls.q1, cls.q2, cls.q3 = cls.demo.question_ids
    cls.opt_1_10, cls.opt_11_50, cls.opt_51 = cls.q2.option_ids
    cls.workshop = booking_type(
        "Workshop",
        cls.c_room,
        duration=2.0,
        slot_duration=2.0,
        resource_calendar_id=cls.workshop_hours.id,
        seats_per_slot=8,
        max_seats_per_booking=3,
        booking_notice=0.0,
        website_id=cls.website.id,
        public_organizer_id=cls.marta.id,
        public_slug="workshop",
        is_published=True,
    )
    cls.room_hire = booking_type(
        "Room hire",
        cls.c_room,
        duration=1.0,
        slot_duration=1.0,
        resource_calendar_id=cls.office_hours.id,
    )
    Partner = env["res.partner"]
    cls.alice = Partner.create({"name": "Alice Test", "email": "alice@example.com"})


class BookingMixin:
    """Fixture F with helpers."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        create_fixture(cls)

    @classmethod
    def _maria(cls, **vals):
        return cls.env["res.partner"].create(
            {
                "name": "María Rodríguez",
                "email": "maria@example.com",
                "tz": SANTO_DOMINGO.zone,
                **vals,
            }
        )

    def _answers(self, company="Ejemplo Muebles SRL"):
        return {self.q1.id: company, self.q2.id: [self.opt_11_50.id]}

    def _website_book(self, start, booking_type=None, **vals):
        """Book as the public page does, with validated values (R42)."""
        booking_type = booking_type or self.demo
        values = {
            "start": start,
            "name": "María Rodríguez",
            "email": "maria@example.com",
            "phone": "+1 809 555 0101",
            "tz": SANTO_DOMINGO.zone,
            "lang": "en_US",
            "seat_count": 1,
            "answers": self._answers() if booking_type == self.demo else {},
            **vals,
        }
        return booking_type._website_book(values)

    def _backend_book(self, start, partner, booking_type=None, user=None, **vals):
        Booking = self.env["resource.booking"]
        if user:
            Booking = Booking.with_user(user)
        return Booking.create(
            {
                "type_id": (booking_type or self.demo).id,
                "partner_ids": [Command.set(partner.ids)],
                "start": start,
                **vals,
            }
        )

    def _mails_to(self, partner):
        return self.env["mail.mail"].search(
            [("recipient_ids", "in", partner.ids)], order="id"
        )


class BookingCase(BookingMixin, TransactionCase):
    pass


class BookingHttpCase(BookingMixin, HttpCase):
    """Page tests run at real time (section C of the acceptance tests)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Every slot of D is offered (tests C).
        cls.demo.booking_notice = 0.0
        # D: the first Wednesday at least 7 days after today.
        cls.day_d = first_weekday_after(7, 2)

    def setUp(self):
        super().setUp()
        self._use_website(self.website)

    def _use_website(self, website):
        """Requests of this test reach `website` (it gets the test server's
        domain; the other website keeps a domain of its own)."""
        others = self.env["website"].search([("id", "!=", website.id)])
        for other in others:
            if other.domain == self.base_url():
                other.domain = f"http://website{other.id}.test"
        self.env.flush_all()
        website.domain = self.base_url()
        self.env.flush_all()
        self.env.registry.clear_cache()

    def _get(self, url, **kwargs):
        return self.url_open(url, allow_redirects=False, **kwargs)

    @staticmethod
    def _tree(response):
        return lxml_html.fromstring(response.content)

    def _csrf(self, url):
        response = self.url_open(url)
        tokens = self._tree(response).xpath("//input[@name='csrf_token']/@value")
        if not tokens:
            # Pages without a form still give the token to the page's scripts.
            tokens = re.findall(r'csrf_token: "([^"]+)"', response.text)
        self.assertTrue(tokens, f"no CSRF token in {url}")
        return tokens[0]

    def _details_url(self, start, slug="product-demo", tz=None, who=None):
        url = f"/booking/{slug}/details?start={iso_utc(start)}"
        url += f"&tz={tz or SANTO_DOMINGO.zone}"
        if who:
            url += f"&who={who}"
        return url

    def _form_data(self, start, **vals):
        data = {
            "start": iso_utc(start),
            "tz": SANTO_DOMINGO.zone,
            "booker_name": "María Rodríguez",
            "booker_email": "maria@example.com",
            "booker_phone": "+1 809 555 0101",
            f"question_{self.q1.id}": "Ejemplo Muebles SRL",
            f"question_{self.q2.id}": str(self.opt_11_50.id),
            f"question_{self.q3.id}": "",
            "website_hp": "",
        }
        data.update(vals)
        return data

    def _post_details(self, start, slug="product-demo", **vals):
        raw_start = vals.pop("raw_start", None)
        url = self._details_url(start, slug=slug, tz=vals.get("tz"))
        data = self._form_data(start, **vals)
        if raw_start:
            data["start"] = raw_start
        data["csrf_token"] = self._csrf(url)
        return self.url_open(
            f"/booking/{slug}/details", data=data, allow_redirects=False
        )

    def _slot_times(self, response, day=None):
        """ "HH:MM" texts of the slots listed on a type page."""
        tree = self._tree(response)
        xpath = "//a[contains(@class, 'o_wrb_slot')]"
        if day:
            xpath = (
                f"//*[@data-day='{day.isoformat()}']//a[contains(@class, 'o_wrb_slot')]"
            )
        return [node.text_content().strip() for node in tree.xpath(xpath)]

    def _slot_starts(self, response):
        """`start` values (UTC ISO strings) of the slots listed on a page."""
        return self._tree(response).xpath(
            "//a[contains(@class, 'o_wrb_slot')]/@data-start"
        )

    @staticmethod
    def _day(year, month, day):
        return date(year, month, day)
