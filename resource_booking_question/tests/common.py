# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixture F of specs/website_resource_booking.md, the parts that section B uses.

All names, emails and companies are fictional.
"""

from datetime import datetime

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


class QuestionCase(TransactionCase):
    """Fixture F: users, Office hours, C-Ana and C-Luis, and Product demo with
    its questions Q1-Q3."""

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
        cls.ana = cls._user("ana", "Ana Pérez", booking_user)
        cls.luis = cls._user("luis", "Luis Gómez", booking_user)
        cls.marta = cls._user(
            "marta", "Marta Díaz", ["base.group_user", "resource_booking.group_manager"]
        )
        cls.office_hours = env["resource.calendar"].create(
            {
                "name": "Office hours",
                "tz": SANTO_DOMINGO.zone,
                "company_id": cls.company.id,
                "attendance_ids": [
                    Command.create(
                        {
                            "name": f"Day {day} {hour_from}-{hour_to}",
                            "dayofweek": str(day),
                            "hour_from": hour_from,
                            "hour_to": hour_to,
                            "day_period": "morning" if hour_from < 12 else "afternoon",
                        }
                    )
                    for day in range(5)
                    for hour_from, hour_to in ((9, 12), (13, 17))
                ],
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
        Combination = env["resource.booking.combination"]
        cls.c_ana, cls.c_luis = Combination.create(
            [
                {"resource_ids": [Command.set(res.ids)]}
                for res in (cls.res_ana, cls.res_luis)
            ]
        )
        cls.demo = env["resource.booking.type"].create(
            {
                "name": "Product demo",
                "company_id": cls.company.id,
                "duration": 0.5,
                "slot_duration": 0.5,
                "resource_calendar_id": cls.office_hours.id,
                "combination_assignment": "sorted",
                "modifications_deadline": 24.0,
                "combination_rel_ids": [
                    Command.create({"sequence": seq, "combination_id": comb.id})
                    for seq, comb in enumerate(cls.c_ana + cls.c_luis, start=1)
                ],
                "question_ids": [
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
                        {
                            "sequence": 3,
                            "name": "Anything else?",
                            "answer_type": "text",
                        }
                    ),
                ],
            }
        )
        cls.q1, cls.q2, cls.q3 = cls.demo.question_ids
        cls.opt_1_10, cls.opt_11_50, cls.opt_51 = cls.q2.option_ids
        cls.maria = env["res.partner"].create(
            {"name": "María Rodríguez", "email": "maria@example.com"}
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

    def _book(self, start=None, combination=None, partner=None, booking_type=None):
        """A Product demo booking (default 2027-03-10 10:00 Santo Domingo)."""
        vals = {
            "type_id": (booking_type or self.demo).id,
            "partner_ids": [Command.set((partner or self.maria).ids)],
            "start": start or local(2027, 3, 10, 10),
        }
        if combination:
            vals.update(combination_auto_assign=False, combination_id=combination.id)
        return self.env["resource.booking"].create(vals)

    def _book_with_answers(self, **kwargs):
        """The booking of acceptance test 18: Q1 and Q2 answered."""
        booking = self._book(**kwargs)
        booking._set_answers(
            {self.q1.id: "Ejemplo Muebles SRL", self.q2.id: [self.opt_11_50.id]}
        )
        return booking
