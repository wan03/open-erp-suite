# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section 10.8 (tests 29 and 30): opening hours, R50-R52."""

from datetime import datetime

from odoo.exceptions import ValidationError
from odoo.tests import freeze_time, tagged

from .common import WhatsAppHelpdeskCommon

REPLY = (
    "Gracias por escribirnos. Estamos fuera de horario y le responderemos a partir "
    "del {apertura}."
)
SATURDAY = "1798898400"  # 2027-01-02 14:00 UTC, Saturday 10:00 local


@tagged("post_install", "-at_install")
class TestHours(WhatsAppHelpdeskCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.calendar = cls.env["resource.calendar"].create(
            {
                "name": "Horario de soporte",
                "tz": "America/Santo_Domingo",
                "company_id": cls.c1.id,
                "attendance_ids": [(5, 0, 0)]
                + [
                    (
                        0,
                        0,
                        {
                            "name": f"Día {day}",
                            "dayofweek": str(day),
                            "hour_from": 8,
                            "hour_to": 17,
                            "day_period": "full_day",
                        },
                    )
                    for day in range(5)
                ],
            }
        )

    def texts(self):
        return [
            body["text"]["body"]
            for body in self.meta.bodies()
            if body.get("type") == "text"
        ]

    def hours_on(self):
        self.g1.write(
            {
                "whatsapp_support_calendar_id": self.calendar.id,
                "whatsapp_closed_hours_text": REPLY,
            }
        )

    def test_29_out_of_hours(self):
        """Test 29 (R50, R51, R52): a Saturday message opens a ticket and is
        answered once with the next opening time; a message in hours is not
        answered."""
        self.hours_on()
        with freeze_time("2027-01-02 14:10:00"):
            self.post_webhook(self.M(ts=SATURDAY))
            self.assertTrue(self.tickets_of(self.p1))
            self.assertEqual(
                self.texts(),
                [
                    "Gracias por escribirnos. Estamos fuera de horario y le "
                    "responderemos a partir del 04/01/2027 08:00."
                ],
            )
            self.assertEqual(
                self.conversation().whatsapp_closed_reply_until,
                datetime(2027, 1, 4, 12),
            )
            self.post_webhook(self.M(id_="wamid.IN2", ts="1798899000"))
            self.assertEqual(len(self.meta.message_calls()), 1)
        with freeze_time("2027-01-04 14:00:00"):
            self.post_webhook(self.M(id_="wamid.IN3", ts="1799070900"))
        self.assertEqual(len(self.meta.message_calls()), 1)
        self.assertEqual(len(self.tickets_of(self.p1)), 1)

    def test_29_after_the_next_opening(self):
        """R52: once the next opening time has passed, the next closed period
        gets its reply again."""
        self.hours_on()
        with freeze_time("2027-01-02 14:10:00"):
            self.post_webhook(self.M(ts=SATURDAY))
        # Monday 18:00 local (22:00 UTC), after closing
        with freeze_time("2027-01-04 22:05:00"):
            self.post_webhook(self.M(id_="wamid.IN2", ts="1799100000"))
        self.assertEqual(len(self.texts()), 2)
        self.assertTrue(self.texts()[1].endswith("a partir del 05/01/2027 08:00."))

    def test_51_joined_ticket(self):
        """R51, R52: a message that joins an open ticket out of hours gets the
        reply too; one ticket only."""
        self.hours_on()
        # Friday 11:00 local, in hours: a ticket, no reply
        with freeze_time("2027-01-01 15:05:00"):
            self.post_webhook(self.M(ts="1798815600"))
        self.assertEqual(self.meta.calls, [])
        with freeze_time("2027-01-02 14:10:00"):
            self.post_webhook(self.M(id_="wamid.IN2", ts=SATURDAY))
        self.assertEqual(len(self.tickets_of(self.p1)), 1)
        self.assertEqual(len(self.texts()), 1)
        self.assertTrue(self.texts()[0].endswith("a partir del 04/01/2027 08:00."))

    def test_30_holiday(self):
        """Test 30 (R50): a global leave of the calendar is closed time; no
        calendar is always open."""
        self.hours_on()
        self.env["resource.calendar.leaves"].create(
            {
                "name": "Feriado",
                "calendar_id": self.calendar.id,
                "date_from": datetime(2027, 1, 6, 4),  # 00:00 local
                "date_to": datetime(2027, 1, 7, 3, 59, 59),
                "resource_id": False,
            }
        )
        with freeze_time("2027-01-06 15:00:00"):
            self.post_webhook(self.M(id_="wamid.IN4", ts="1799247600"))
        self.assertEqual(len(self.texts()), 1)
        self.assertTrue(self.texts()[0].endswith("a partir del 07/01/2027 08:00."))

    def test_30_no_calendar(self):
        """R50: without calendar the number is always open."""
        self.g1.whatsapp_closed_hours_text = REPLY
        with freeze_time("2027-01-02 14:10:00"):
            self.post_webhook(self.M(ts=SATURDAY))
        self.assertTrue(self.tickets_of(self.p1))
        self.assertEqual(self.meta.calls, [])

    def test_52_after_the_acknowledgement(self):
        """R52, issue #286: the acknowledgement first, then the out-of-hours
        reply, in one message; {apertura} works in both."""
        self.hours_on()
        self.g1.whatsapp_ack_text = "Caso {numero}; abrimos el {apertura}."
        with freeze_time("2027-01-02 14:10:00"):
            self.post_webhook(self.M(ts=SATURDAY))
        ticket = self.tickets_of(self.p1)
        self.assertEqual(
            self.texts(),
            [
                f"Caso {ticket.number}; abrimos el 04/01/2027 08:00.\n\n"
                "Gracias por escribirnos. Estamos fuera de horario y le "
                "responderemos a partir del 04/01/2027 08:00."
            ],
        )

    def test_52_no_reply_after_opt_out(self):
        """Issue #286: no out-of-hours reply after an opt-out, nor to the
        opt-out keyword."""
        self.hours_on()
        with freeze_time("2027-01-02 14:10:00"):
            self.post_webhook(self.M(ts=SATURDAY, text="BAJA"))
            self.assertEqual(self.k1.state, "opt_out")
            self.post_webhook(self.M(id_="wamid.IN2", ts="1798898460", text="Hola"))
        self.assertEqual(self.meta.calls, [])

    def test_50_calendar_of_the_company(self):
        """R50: the calendar is of the gateway's company or of none."""
        other = self.env["resource.calendar"].create(
            {"name": "Otra empresa", "company_id": self.c2.id}
        )
        with self.assertRaises(ValidationError):
            self.g1.whatsapp_support_calendar_id = other
        other.company_id = False
        self.g1.whatsapp_support_calendar_id = other

    def test_52_default_text(self):
        """R52, R74: the default out-of-hours reply is Spanish."""
        gateway = self.env["mail.gateway"].create(
            {"name": "Nuevo", "gateway_type": "whatsapp", "token": "NEW"}
        )
        self.assertEqual(gateway.whatsapp_closed_hours_text, REPLY)
