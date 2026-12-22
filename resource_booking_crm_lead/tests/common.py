# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixture F of specs/website_resource_booking.md, the parts that section F
uses.

All names, emails and companies are fictional. Fields of
`resource_booking_policy` and `website_resource_booking` are only set when
those modules are installed in the database.
"""

from datetime import datetime

from pytz import timezone, utc

from odoo import Command
from odoo.tests import TransactionCase

SANTO_DOMINGO = timezone("America/Santo_Domingo")
# T0: Monday 2027-03-08, 08:00 in Santo Domingo.
T0 = "2027-03-08 12:00:00"
SALESMAN = "sales_team.group_sale_salesman"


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


class CrmBookingMixin:
    """Fixture F: users, calendars, resources, Product demo (with questions
    and CRM), Workshop and Room hire, team Sales DO, tag Demo booking."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, no_mail_to_attendees=True))
        env = cls.env
        cls.company = env["res.company"].create(
            {"name": "Servicios Ejemplo SRL", "country_id": env.ref("base.do").id}
        )
        cls.other_company = env["res.company"].create({"name": "Otra Empresa SA"})
        booking_user = ["base.group_user", "resource_booking.group_user"]
        cls.ana = cls._user("ana", "Ana Pérez", booking_user + [SALESMAN])
        cls.luis = cls._user("luis", "Luis Gómez", booking_user + [SALESMAN])
        cls.marta = cls._user(
            "marta", "Marta Díaz", ["base.group_user", "resource_booking.group_manager"]
        )
        # A booking user who is not a salesperson, and a salesperson who is
        # not a booking user (R77).
        cls.bruno = cls._user("bruno", "Bruno Ruiz", booking_user)
        cls.sara = cls._user("sara", "Sara Vidal", ["base.group_user", SALESMAN])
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
        Resource = env["resource.resource"]
        cls.res_ana, cls.res_luis = Resource.create(
            [
                {
                    "name": user.name,
                    "resource_type": "user",
                    "user_id": user.id,
                    "calendar_id": cls.office_hours.id,
                    "tz": SANTO_DOMINGO.zone,
                    "company_id": cls.company.id,
                }
                for user in (cls.ana, cls.luis)
            ]
        )
        cls.res_room1 = Resource.create(
            {
                "name": "Room 1",
                "resource_type": "material",
                "calendar_id": cls.office_hours.id,
                "tz": SANTO_DOMINGO.zone,
                "company_id": cls.company.id,
            }
        )
        Combination = env["resource.booking.combination"]
        cls.c_ana, cls.c_luis, cls.c_room = Combination.create(
            [
                {"resource_ids": [Command.set(res.ids)]}
                for res in (cls.res_ana, cls.res_luis, cls.res_room1)
            ]
        )
        cls.team = env["crm.team"].create(
            {"name": "Sales DO", "company_id": cls.company.id}
        )
        cls.tag = env["crm.tag"].create({"name": "Demo booking"})
        cls.demo = cls._booking_type(
            "Product demo",
            cls.c_ana + cls.c_luis,
            duration=0.5,
            slot_duration=0.5,
            resource_calendar_id=cls.office_hours.id,
            combination_assignment="sorted",
            modifications_deadline=24.0,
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
                            for seq, name in enumerate(
                                ("1-10", "11-50", "51+"), start=1
                            )
                        ],
                    }
                ),
                Command.create(
                    {"sequence": 3, "name": "Anything else?", "answer_type": "text"}
                ),
            ],
            create_lead=True,
            lead_type="opportunity",
            lead_team_id=cls.team.id,
            lead_tag_ids=[Command.set(cls.tag.ids)],
            lead_reuse=True,
            policy={
                "booking_notice": 2.0,
                "booking_horizon_days": 14,
            },
        )
        cls.q1, cls.q2, cls.q3 = cls.demo.question_ids
        cls.opt_1_10, cls.opt_11_50, cls.opt_51 = cls.q2.option_ids
        cls.workshop = cls._booking_type(
            "Workshop",
            cls.c_room,
            duration=2.0,
            slot_duration=2.0,
            resource_calendar_id=cls.workshop_hours.id,
            policy={
                "seats_per_slot": 8,
                "max_seats_per_booking": 3,
                "booking_notice": 0.0,
            },
        )
        cls.room_hire = cls._booking_type(
            "Room hire",
            cls.c_room,
            duration=1.0,
            slot_duration=1.0,
            resource_calendar_id=cls.office_hours.id,
        )
        Partner = env["res.partner"]
        cls.muebles = Partner.create(
            {"name": "Ejemplo Muebles SRL", "is_company": True}
        )
        cls.maria = Partner.create(
            {
                "name": "María Rodríguez",
                "email": "maria@example.com",
                "phone": "+1 809 555 0101",
                "tz": SANTO_DOMINGO.zone,
                "parent_id": cls.muebles.id,
            }
        )

    @classmethod
    def _user(cls, login, name, groups, company=None):
        company = company or cls.company
        return (
            cls.env["res.users"]
            .with_context(no_reset_password=True)
            .create(
                {
                    "login": login,
                    "name": name,
                    "email": f"{login}@example.com",
                    "tz": SANTO_DOMINGO.zone,
                    "lang": "en_US",
                    "company_id": company.id,
                    "company_ids": [Command.set(company.ids)],
                    "group_ids": [
                        Command.set([cls.env.ref(group).id for group in groups])
                    ],
                }
            )
        )

    @classmethod
    def _booking_type(cls, name, combinations, policy=None, **vals):
        Type = cls.env["resource.booking.type"]
        vals.update(
            {key: value for key, value in (policy or {}).items() if key in Type._fields}
        )
        return Type.create(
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

    def _answer_commands(self, company="Ejemplo Muebles SRL"):
        """Q1 and Q2 answered, as the back office form saves them."""
        return [
            Command.create({"question_id": self.q1.id, "value_text": company}),
            Command.create(
                {
                    "question_id": self.q2.id,
                    "option_ids": [Command.set(self.opt_11_50.ids)],
                }
            ),
        ]

    def _book(self, start=None, partner=None, booking_type=None, user=None, **vals):
        """A booking made in the back office (default: Product demo for María,
        2027-03-10 10:00 Santo Domingo, with Q1 and Q2 answered)."""
        booking_type = booking_type or self.demo
        if booking_type == self.demo and "answer_ids" not in vals:
            vals["answer_ids"] = self._answer_commands()
        Booking = self.env["resource.booking"]
        if user:
            Booking = Booking.with_user(user)
        return Booking.create(
            {
                "type_id": booking_type.id,
                "partner_ids": [Command.set((partner or self.maria).ids)],
                "start": local(2027, 3, 10, 10) if start is None else start,
                **vals,
            }
        )

    def _leads(self, partner=None):
        """Leads and opportunities, archived too, of a customer (default:
        Ejemplo Muebles SRL and its contacts)."""
        commercial = (partner or self.maria).commercial_partner_id
        return (
            self.env["crm.lead"]
            .with_context(active_test=False)
            .search([("partner_id", "child_of", commercial.id)])
        )

    def _notes(self, record):
        return record.message_ids.filtered(
            lambda message: message.subtype_id == self.env.ref("mail.mt_note")
        )


class CrmBookingCase(CrmBookingMixin, TransactionCase):
    pass
