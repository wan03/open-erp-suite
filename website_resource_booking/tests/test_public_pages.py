# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 24-29, 31-37 and 63 of specs/website_resource_booking.md
(public pages, direct HTTP requests)."""

from datetime import datetime, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from pytz import timezone

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged
from odoo.tools import mute_logger

from odoo.addons.base.models.ir_http import IrHttp

from .common import SANTO_DOMINGO, T0, BookingHttpCase, first_weekday_after, local


@tagged("post_install", "-at_install")
class TestPublicPages(BookingHttpCase):
    def _otra_type(self):
        calendar = self.office_hours.copy({"company_id": self.other_company.id})
        room = self.env["resource.resource"].create(
            {
                "name": "Sala Otra",
                "resource_type": "material",
                "calendar_id": calendar.id,
                "company_id": self.other_company.id,
            }
        )
        combination = self.env["resource.booking.combination"].create(
            {"resource_ids": [Command.set(room.ids)]}
        )
        return self.env["resource.booking.type"].create(
            {
                "name": "Asesoría Otra",
                "company_id": self.other_company.id,
                "resource_calendar_id": calendar.id,
                "combination_rel_ids": [
                    Command.create({"combination_id": combination.id})
                ],
                "website_id": self.other_website.id,
                "public_slug": "asesoria-otra",
                "public_organizer_id": self.marta.id,
                "is_published": True,
                "booking_notice": 0.0,
            }
        )

    def test_24_index(self):
        """R27, R28, R82 (test 24): the index lists the types this website
        shows; other websites' and unpublished types answer 404."""
        otra = self._otra_type()
        response = self._get("/booking")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Product demo", response.text)
        self.assertIn("Workshop", response.text)
        self.assertNotIn("Room hire", response.text)
        self.assertNotIn("Asesoría Otra", response.text)
        self.assertEqual(self._get("/booking/asesoria-otra").status_code, 404)
        self._use_website(self.other_website)
        response = self._get("/booking")
        self.assertIn("Asesoría Otra", response.text)
        self.assertNotIn("Product demo", response.text)
        self.assertEqual(self._get(otra.website_url).status_code, 200)
        self._use_website(self.website)
        self.demo.is_published = False
        self.assertEqual(self._get("/booking/product-demo").status_code, 404)
        start = local(self.day_d, 10)
        self.assertEqual(self._get(self._details_url(start)).status_code, 404)
        self.workshop.is_published = False
        response = self._get("/booking")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            len(self._tree(response).xpath("//*[contains(@class, 'o_wrb_no_type')]")),
            1,
        )

    def test_25_display_zone(self):
        """R29 (test 25): the `tz` parameter sets the zone; an invalid zone is
        ignored and never echoed."""
        day = self.day_d
        response = self._get(f"/booking/product-demo?tz=Europe/Madrid&day={day}")
        self.assertEqual(response.status_code, 200)
        tree = self._tree(response)
        self.assertEqual(
            tree.xpath("string(//*[contains(@class, 'o_wrb_tz_name')])").strip(),
            "Europe/Madrid",
        )
        nine = SANTO_DOMINGO.localize(datetime.combine(day, datetime.min.time()))
        nine = nine.replace(hour=9).astimezone(timezone("Europe/Madrid"))
        self.assertIn(nine.strftime("%H:%M"), self._slot_times(response, day=day))
        response = self._get(f"/booking/product-demo?tz=Mars/Base&day={day}")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Mars/Base", response.text)
        tree = self._tree(response)
        self.assertEqual(
            tree.xpath("string(//*[contains(@class, 'o_wrb_tz_name')])").strip(),
            SANTO_DOMINGO.zone,
        )
        self.assertEqual(self._slot_times(response, day=day)[0], "09:00")

    def test_26_slots_across_zones(self):
        """R32 (test 26): slots are grouped by their date in the display
        zone, across the type zone's days and daylight saving changes."""
        self.demo.write({"booking_notice": 0.0, "booking_horizon_days": 0})
        tokyo_times = [
            "00:00",
            "00:30",
            "02:00",
            "02:30",
            "03:00",
            "03:30",
            "04:00",
            "04:30",
            "05:00",
            "05:30",
        ]
        with freeze_time(T0):
            response = self._get(
                "/booking/product-demo?tz=Asia/Tokyo&month=2027-03&day=2027-03-13"
            )
            self.assertEqual(self._slot_times(response), tokyo_times)
            response = self._get(
                "/booking/product-demo?tz=Asia/Tokyo&month=2027-03&day=2027-03-12"
            )
            self.assertEqual(
                self._slot_times(response),
                tokyo_times + ["22:00", "22:30", "23:00", "23:30"],
            )
            starts = self._slot_starts(response)
            self.assertEqual(starts[0], "2027-03-11T15:00:00Z")
            response = self._get(
                "/booking/product-demo?tz=America/New_York&day=2027-03-12"
            )
            self.assertEqual(self._slot_times(response)[0], "08:00")
            response = self._get(
                "/booking/product-demo?tz=America/New_York&day=2027-03-15"
            )
            self.assertEqual(self._slot_times(response)[0], "09:00")

    def _month_links(self, response):
        tree = self._tree(response)
        return (
            tree.xpath("//a[contains(@class, 'o_wrb_month_prev')]/@href"),
            tree.xpath("//a[contains(@class, 'o_wrb_month_next')]/@href"),
        )

    def _month_shown(self, response):
        return self._tree(response).xpath(
            "string(//*[contains(@class, 'o_wrb_calendar')]/@data-month)"
        )

    def _days_with_slots(self, response):
        return self._tree(response).xpath(
            "//a[contains(@class, 'o_wrb_day')]/@data-day"
        )

    def test_27_month_navigation(self):
        """R31 (test 27): navigation stays between the current month and the
        month of the last bookable date; bad values fall back."""
        self.demo.write({"booking_notice": 0.0, "booking_horizon_days": 14})
        with freeze_time(T0):
            for month in ("2027-02", "2027-13", "garbage"):
                response = self._get(f"/booking/product-demo?month={month}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(self._month_shown(response), "2027-03")
            response = self._get("/booking/product-demo?month=2027-03")
            self.assertEqual(self._month_links(response), ([], []))
            self.assertEqual(max(self._days_with_slots(response)), "2027-03-22")
            self.assertEqual(min(self._days_with_slots(response)), "2027-03-08")
            # Without `day`, the first day with a slot is selected.
            selected = self._tree(response).xpath(
                "//*[contains(@class, 'o_wrb_day_selected')]/@data-day"
            )
            self.assertEqual(selected, ["2027-03-08"])
            response = self._get("/booking/product-demo?day=2027-03-40")
            self.assertEqual(self._month_shown(response), "2027-03")
            self.demo.booking_horizon_days = 30
            response = self._get("/booking/product-demo?month=2027-03")
            prev, next_ = self._month_links(response)
            self.assertFalse(prev)
            self.assertEqual(len(next_), 1)
            self.assertIn("month=2027-04", next_[0])
            response = self._get(next_[0])
            self.assertEqual(self._month_shown(response), "2027-04")
            self.assertEqual(max(self._days_with_slots(response)), "2027-04-07")
            prev, next_ = self._month_links(response)
            self.assertEqual(len(prev), 1)
            self.assertFalse(next_)
            # A month without a slot says so and links to the next one.
            self.demo.booking_horizon_days = 0
            self.env["resource.calendar.leaves"].create(
                {
                    "name": "Closed in May",
                    "calendar_id": self.office_hours.id,
                    "date_from": "2027-05-01 00:00:00",
                    "date_to": "2027-06-01 04:00:00",
                }
            )
            response = self._get("/booking/product-demo?month=2027-05")
            tree = self._tree(response)
            self.assertTrue(tree.xpath("//*[contains(@class, 'o_wrb_no_slot')]"))
            link = tree.xpath("//a[contains(@class, 'o_wrb_next_with_slot')]/@href")
            self.assertEqual(len(link), 1)
            self.assertIn("month=2027-06", link[0])

    def test_28_visitor_chooses_who(self):
        """R33, R45 (test 28): with the choice on, the page lists the
        combinations; `who` restricts the slots and the booking."""
        day = self.day_d
        self._backend_book(
            local(day, 10),
            self.alice,
            combination_id=self.c_luis.id,
            combination_auto_assign=False,
        )
        response = self._get(f"/booking/product-demo?day={day}")
        self.assertNotIn("Ana Pérez", response.text)
        self.assertNotIn("Luis Gómez", response.text)
        self.assertNotIn(f"who={self.c_ana.id}", response.text)
        self.demo.public_combination_choice = True
        response = self._get(f"/booking/product-demo?day={day}")
        for name in ("Ana Pérez", "Luis Gómez", "Any available"):
            self.assertIn(name, response.text)
        self.assertIn("10:00", self._slot_times(response, day=day))
        response = self._get(f"/booking/product-demo?day={day}&who={self.c_luis.id}")
        self.assertNotIn("10:00", self._slot_times(response, day=day))
        self.assertIn("10:30", self._slot_times(response, day=day))
        self.assertIn(f"who={self.c_luis.id}", response.text)
        response = self._get(f"/booking/product-demo?day={day}&who={self.c_room.id}")
        self.assertIn("10:00", self._slot_times(response, day=day))
        response = self._post_details(local(day, 10, 30), who=str(self.c_luis.id))
        self.assertEqual(response.status_code, 303)
        booking = self.env["resource.booking"].search(
            [("booker_email", "=", "maria@example.com")]
        )
        self.assertEqual(booking.combination_id, self.c_luis)
        self.assertFalse(booking.combination_auto_assign)
        self.assertEqual(booking.user_id, self.luis)

    def test_29_seats_left(self):
        """R34, R45 (test 29): a workshop slot shows the seats left and
        nothing of the other bookers."""
        tuesday = first_weekday_after(7, 1)
        booker = self.env["res.partner"].create(
            {"name": "Hidden Booker", "email": "hidden@example.com"}
        )
        self._backend_book(
            local(tuesday, 14), booker, booking_type=self.workshop, seat_count=3
        )
        response = self._get(f"/booking/workshop?day={tuesday}")
        self.assertEqual(response.status_code, 200)
        seats = self._tree(response).xpath(
            "//a[contains(@class, 'o_wrb_slot')]//*[contains(@class, 'o_wrb_seats')]"
        )
        self.assertEqual([node.text_content().strip() for node in seats], ["5"])
        self.assertNotIn("Hidden Booker", response.text)
        self.assertNotIn("hidden@example.com", response.text)

    def test_31_logged_in_booker(self):
        """R36 (test 31): a portal user books for their own partner."""
        self.authenticate("pedro", "pedro-Passw0rd")
        start = local(self.day_d, 10)
        response = self._get(self._details_url(start))
        email = self._tree(response).xpath("//input[@name='booker_email']")[0]
        self.assertEqual(email.get("value"), "pedro@example.com")
        self.assertIsNotNone(email.get("readonly"))
        partners = self.env["res.partner"].search_count([])
        response = self._post_details(start, booker_email="other@example.com")
        self.assertEqual(response.status_code, 303)
        booking = self.env["resource.booking"].search(
            [("partner_ids", "in", self.pedro.partner_id.ids)]
        )
        self.assertEqual(len(booking), 1)
        self.assertEqual(booking.partner_ids, self.pedro.partner_id)
        self.assertEqual(booking.booker_email, "pedro@example.com")
        self.assertEqual(self.env["res.partner"].search_count([]), partners)

    def _count(self):
        return (
            self.env["resource.booking"].search_count([]),
            self.env["res.partner"].search_count([]),
        )

    def test_32_spam_checks(self):
        """R37, R38 (test 32): the honeypot and a failed captcha refuse the
        post; without a captcha key a valid post books."""
        start = local(self.day_d, 10)
        before = self._count()
        response = self._post_details(start, website_hp="x")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._count(), before)
        error = self._tree(response).xpath(
            "//*[contains(@class, 'o_wrb_form_error')]/@data-error"
        )
        self.assertEqual(error, ["rejected"])
        with patch.object(
            IrHttp,
            "_verify_request_recaptcha_token",
            side_effect=UserError("The captcha failed"),
        ):
            response = self._post_details(start)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._count(), before)
        error = self._tree(response).xpath(
            "//*[contains(@class, 'o_wrb_form_error')]/@data-error"
        )
        self.assertEqual(error, ["rejected"])
        response = self._post_details(start)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(self._count()[0], before[0] + 1)

    def test_33_field_errors(self):
        """R37 (test 33): a missing answer re-renders the form with the
        message at the field and the values kept."""
        start = local(self.day_d, 10)
        before = self._count()
        response = self._post_details(start, **{f"question_{self.q1.id}": ""})
        self.assertEqual(response.status_code, 200)
        tree = self._tree(response)
        self.assertTrue(
            tree.xpath(
                "//*[contains(@class, 'o_wrb_field_error')]"
                f"[@data-field='question_{self.q1.id}']"
            )
        )
        self.assertEqual(
            tree.xpath("//input[@name='booker_email']/@value"), ["maria@example.com"]
        )
        self.assertEqual(self._count(), before)
        for field, value in (
            ("booker_name", "x" * 129),
            ("booker_email", "not an email"),
            ("booker_phone", "call me"),
        ):
            response = self._post_details(start, **{field: value})
            self.assertEqual(response.status_code, 200)
            self.assertTrue(
                self._tree(response).xpath(
                    f"//*[contains(@class, 'o_wrb_field_error')][@data-field='{field}']"
                ),
                field,
            )
        self.demo.phone_requirement = "required"
        response = self._post_details(start, booker_phone="")
        self.assertTrue(
            self._tree(response).xpath(
                "//*[contains(@class, 'o_wrb_field_error')][@data-field='booker_phone']"
            )
        )
        self.demo.phone_requirement = "hidden"
        response = self._get(self._details_url(start))
        self.assertFalse(self._tree(response).xpath("//input[@name='booker_phone']"))
        self.assertEqual(self._count(), before)

    def _assert_slot_taken(self, response, day):
        self.assertEqual(response.status_code, 303)
        location = urlsplit(response.headers["Location"])
        self.assertEqual(location.path, "/booking/product-demo")
        query = parse_qs(location.query)
        self.assertEqual(query["error"], ["slot_taken"])
        self.assertEqual(query["month"], [day.strftime("%Y-%m")])

    def test_34_slot_recheck(self):
        """R39, R43 (test 34): a start off the grid, taken, or without an
        offset sends the visitor back to the type page."""
        day = self.day_d
        before = self._count()
        response = self._post_details(local(day, 10, 15))
        self._assert_slot_taken(response, day)
        response = self._get(self._details_url(local(day, 10, 15)))
        self._assert_slot_taken(response, day)
        for combination in (self.c_ana, self.c_luis):
            self._backend_book(
                local(day, 10),
                self.alice,
                combination_id=combination.id,
                combination_auto_assign=False,
            )
        before = self._count()
        response = self._post_details(local(day, 10))
        self._assert_slot_taken(response, day)
        naive = local(day, 14).strftime("%Y-%m-%dT%H:%M:%S")
        response = self._post_details(local(day, 11), raw_start=naive)
        self.assertEqual(response.status_code, 303)
        self.assertIn("error=slot_taken", response.headers["Location"])
        self.assertEqual(self._count(), before)

    def test_35_limit_per_email(self):
        """R40 (test 35): two future bookings per email; emails compare
        normalised; a cancelled booking frees the place."""
        day = self.day_d
        maria = self._maria()
        first = self._website_book(local(day, 10))
        self._website_book(local(day, 11))
        self.assertEqual(first.partner_id, maria)
        before = self._count()
        response = self._post_details(local(day, 13), booker_email="MARIA@Example.COM")
        self.assertEqual(response.status_code, 200)
        error = self._tree(response).xpath(
            "//*[contains(@class, 'o_wrb_form_error')]/@data-error"
        )
        self.assertEqual(error, ["limit"])
        self.assertEqual(self._count(), before)
        first.action_cancel()
        response = self._post_details(local(day, 13), booker_email="MARIA@Example.COM")
        self.assertEqual(response.status_code, 303)

    def test_36_partner_matching(self):
        """R41 (test 36): a partner of another company is not reused; one
        without a company is, and is never changed."""
        Partner = self.env["res.partner"]
        other = Partner.create(
            {
                "name": "M. Rodríguez",
                "email": "maria@example.com",
                "company_id": self.other_company.id,
            }
        )
        response = self._post_details(local(self.day_d, 10))
        self.assertEqual(response.status_code, 303)
        booking = self.env["resource.booking"].search(
            [("booker_email", "=", "maria@example.com")]
        )
        self.assertNotEqual(booking.partner_id, other)
        self.assertEqual(booking.partner_id.name, "María Rodríguez")
        self.assertEqual(booking.partner_id.company_id, self.company)
        booking.action_cancel()
        booking.partner_id.active = False
        shared = Partner.create({"name": "M. Rodríguez", "email": "maria@example.com"})
        response = self._post_details(local(self.day_d, 11))
        self.assertEqual(response.status_code, 303)
        booking = self.env["resource.booking"].search(
            [("booker_email", "=", "maria@example.com")]
        )
        self.assertEqual(booking.partner_id, shared)
        self.assertEqual(shared.name, "M. Rodríguez")
        self.assertEqual(booking.booker_name, "María Rodríguez")

    def test_37_sitemap(self):
        """R46 (test 37): the index and the type pages are in the sitemap;
        details and manage pages are not."""
        response = self._get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        self.assertIn("/booking</loc>", response.text)
        self.assertIn("/booking/product-demo</loc>", response.text)
        self.assertIn("/booking/workshop</loc>", response.text)
        self.assertNotIn("/booking/manage", response.text)
        self.assertNotIn("/details", response.text)
        self.assertNotIn("/booking/room-hire", response.text)

    def test_44_redirect_after_booking(self):
        """R44, R35: a valid post redirects to the manage page with the token
        and `new=1`; the details form shows what the spec lists."""
        start = local(self.day_d, 10)
        response = self._get(self._details_url(start))
        self.assertEqual(response.status_code, 200)
        tree = self._tree(response)
        for name in (
            "booker_name",
            "booker_email",
            "booker_phone",
            "website_hp",
            "csrf_token",
            f"question_{self.q1.id}",
        ):
            self.assertTrue(tree.xpath(f"//*[@name='{name}']"), name)
        self.assertEqual(
            len(tree.xpath(f"//input[@type='radio'][@name='question_{self.q2.id}']")),
            3,
        )
        self.assertTrue(tree.xpath(f"//textarea[@name='question_{self.q3.id}']"))
        self.assertFalse(tree.xpath("//*[@name='seat_count']"))
        self.assertIn(SANTO_DOMINGO.zone, response.text)
        response = self._post_details(start)
        self.assertEqual(response.status_code, 303)
        booking = self.env["resource.booking"].search(
            [("booker_email", "=", "maria@example.com")]
        )
        location = urlsplit(response.headers["Location"])
        self.assertEqual(location.path, f"/booking/manage/{booking.id}")
        self.assertEqual(
            parse_qs(location.query),
            {"token": [booking.access_token], "new": ["1"]},
        )

    def test_35_seats_field(self):
        """R35: a type with seats asks for them, up to the smaller of the
        seats per booking and the seats left."""
        tuesday = first_weekday_after(7, 1)
        self._backend_book(
            local(tuesday, 14), self.alice, booking_type=self.workshop, seat_count=3
        )
        self._backend_book(
            local(tuesday, 14),
            self._maria(),
            booking_type=self.workshop,
            seat_count=3,
        )
        url = self._details_url(local(tuesday, 14), slug="workshop")
        response = self._get(url)
        options = self._tree(response).xpath(
            "//select[@name='seat_count']/option/@value"
        )
        self.assertEqual(options, ["1", "2"])

    def test_63_other_company(self):
        """R80, R81, R48 (test 63): nothing of another company's type shows on
        this website; a booking's own token opens its manage page anywhere."""
        otra = self._otra_type()
        self.assertEqual(self._get(otra.website_url).status_code, 404)
        self.assertNotIn("Asesoría Otra", self._get("/booking").text)
        booking = self._website_book(
            local(self.day_d, 10),
            booking_type=otra,
            email="cliente@otra.test",
            name="Cliente Otra",
        )
        response = self._get(
            f"/booking/manage/{booking.id}?token={booking.access_token}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("Asesoría Otra", response.text)
        self.assertNotIn("Product demo", response.text)

    @mute_logger("odoo.http")
    def test_83_details_needs_csrf(self):
        """R83: the details form refuses a post without CSRF token."""
        start = local(self.day_d, 10)
        before = self._count()
        response = self.url_open(
            "/booking/product-demo/details",
            data=self._form_data(start),
            allow_redirects=False,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self._count(), before)

    def test_horizon_and_notice_on_details(self):
        """R39: the details page refuses a start beyond the horizon."""
        late = local(self.day_d + timedelta(days=30), 10)
        response = self._get(self._details_url(late))
        self.assertEqual(response.status_code, 303)
        self.assertIn("error=slot_taken", response.headers["Location"])
