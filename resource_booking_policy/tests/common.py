# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Fixture F of specs/website_resource_booking.md, the parts that section A uses.

All names, emails and companies are fictional.
"""

from datetime import datetime, timedelta

from pytz import timezone, utc

from odoo import Command

from odoo.tests import TransactionCase

SANTO_DOMINGO = timezone("America/Santo_Domingo")
# T0: Monday 2027-03-08, 08:00 in Santo Domingo.
T0 = "2027-03-08 12:00:00"


def local(year, month, day, hour, minute=0):
    """Naive UTC datetime of a Santo Domingo wall-clock time."""
    return (
        SANTO_DOMINGO.localize(datetime(year, month, day, hour, minute))
        .astimezone(utc)
        .replace(tzinfo=None)
    )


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
    """Create fixture F (section A parts) on a test class."""
    env = cls.env
    cls.company = env["res.company"].create(
        {"name": "Servicios Ejemplo SRL", "country_id": env.ref("base.do").id}
    )

    def user(login, name, groups):
        return (
            env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "login": login,
                    "name": name,
                    "email": f"{login}@example.com",
                    "tz": SANTO_DOMINGO.zone,
                    "lang": "en_US",
                    "company_id": cls.company.id,
                    "company_ids": [Command.set(cls.company.ids)],
                    "group_ids": [
                        Command.set([env.ref(group).id for group in groups])
                    ],
                }
            )
        )

    booking_user = ["base.group_user", "resource_booking.group_user"]
    cls.ana = user("ana", "Ana Pérez", booking_user)
    cls.luis = user("luis", "Luis Gómez", booking_user)
    cls.marta = user(
        "marta", "Marta Díaz", ["base.group_user", "resource_booking.group_manager"]
    )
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

    def resource(name, user=None):
        return env["resource.resource"].create(
            {
                "name": name,
                "resource_type": "user" if user else "material",
                "user_id": user.id if user else False,
                "calendar_id": cls.office_hours.id,
                "tz": SANTO_DOMINGO.zone,
                "company_id": cls.company.id,
            }
        )

    cls.res_ana = resource("Ana", cls.ana)
    cls.res_luis = resource("Luis", cls.luis)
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
    )
    cls.consultation = booking_type(
        "Consultation",
        cls.c_luis,
        duration=1.0,
        slot_duration=0.5,
        resource_calendar_id=cls.office_hours.id,
        buffer_after=0.25,
        booking_notice=0.0,
        modifications_deadline=24.0,
    )
    cls.workshop = booking_type(
        "Workshop",
        cls.c_room,
        duration=2.0,
        slot_duration=2.0,
        resource_calendar_id=cls.workshop_hours.id,
        seats_per_slot=8,
        max_seats_per_booking=3,
        booking_notice=0.0,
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
    cls.bob = Partner.create({"name": "Bob Test", "email": "bob@example.com"})
    cls.carla = Partner.create({"name": "Carla Test", "email": "carla@example.com"})
    cls.diego = Partner.create({"name": "Diego Test", "email": "diego@example.com"})


class PolicyMixin:
    """Fixture F, with helpers to list slots and create bookings."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, no_mail_to_attendees=True))
        create_fixture(cls)

    def _pending(self, booking_type, partner=None, **vals):
        """A booking without a time, as the portal schedules it."""
        return self.env["resource.booking"].create(
            {
                "type_id": booking_type.id,
                "partner_ids": [Command.set((partner or self.diego).ids)],
                **vals,
            }
        )

    def _book(self, booking_type, start, partner=None, user=None, **vals):
        """Create a booking at a naive UTC start, as `user` (default superuser)."""
        Booking = self.env["resource.booking"]
        if user:
            Booking = Booking.with_user(user)
        return Booking.create(
            {
                "type_id": booking_type.id,
                "partner_ids": [Command.set((partner or self.diego).ids)],
                "start": start,
                **vals,
            }
        )

    @staticmethod
    def _day_window(day):
        start = SANTO_DOMINGO.localize(datetime.combine(day, datetime.min.time()))
        return start, start + timedelta(days=1)

    def _slot_times(self, booking_type, day, **vals):
        """Local "HH:MM" starts offered on a Santo Domingo date."""
        booking = self._pending(booking_type, **vals)
        slots = booking._get_available_slots(*self._day_window(day))
        return [
            slot.astimezone(SANTO_DOMINGO).strftime("%H:%M")
            for slot in sorted(s for slots_of_day in slots.values() for s in slots_of_day)
            if slot.astimezone(SANTO_DOMINGO).date() == day
        ]

    def _seats(self, booking_type, day, **vals):
        """Local "HH:MM" start -> seats left, on a Santo Domingo date."""
        booking = self._pending(booking_type, **vals)
        seats = booking._get_available_slot_seats(*self._day_window(day))
        return {
            slot.astimezone(SANTO_DOMINGO).strftime("%H:%M"): left
            for slot, left in seats.items()
            if slot.astimezone(SANTO_DOMINGO).date() == day
        }

    def _busy_event(self, user, start, stop, name="Personal appointment"):
        return self.env["calendar.event"].create(
            {
                "name": name,
                "start": start,
                "stop": stop,
                "user_id": user.id,
                "partner_ids": [Command.set(user.partner_id.ids)],
                "show_as": "busy",
            }
        )


class PolicyCase(PolicyMixin, TransactionCase):
    pass
