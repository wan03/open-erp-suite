# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Acceptance test 13 of specs/website_resource_booking.md: two real database
connections book the same slot at the same time (R14)."""

import logging
from datetime import date, datetime, time

import psycopg2

from odoo import SUPERUSER_ID, Command, api
from odoo.exceptions import ValidationError
from odoo.sql_db import db_connect
from odoo.tests import TransactionCase, freeze_time, tagged
from odoo.tools import mute_logger

from .common import SANTO_DOMINGO, T0, attendances, local

_logger = logging.getLogger(__name__)

RACE_CONTEXT = {"no_mail_to_attendees": True, "tz": SANTO_DOMINGO.zone}
RACE_START = local(2027, 3, 10, 10)  # Wednesday 10:00 in Santo Domingo


def _create_race_data(env):
    calendar = env["resource.calendar"].create(
        {
            "name": "Office hours (race test)",
            "tz": SANTO_DOMINGO.zone,
            "attendance_ids": attendances(range(5), [(9, 12), (13, 17)]),
        }
    )
    resource = env["resource.resource"].create(
        {
            "name": "Race resource",
            "resource_type": "material",
            "calendar_id": calendar.id,
            "tz": SANTO_DOMINGO.zone,
        }
    )
    combination = env["resource.booking.combination"].create(
        {"resource_ids": [Command.set(resource.ids)]}
    )
    booking_type = env["resource.booking.type"].create(
        {
            "name": "Race test",
            "duration": 0.5,
            "slot_duration": 0.5,
            "resource_calendar_id": calendar.id,
            "combination_rel_ids": [Command.create({"combination_id": combination.id})],
        }
    )
    partner = env["res.partner"].create({"name": "Race requester (test)"})
    return {
        "calendar": calendar.id,
        "resource": resource.id,
        "combination": combination.id,
        "type": booking_type.id,
        "partner": partner.id,
    }


def _delete_race_data(dbname, ids):
    with db_connect(dbname).cursor() as cr:
        env = api.Environment(cr, SUPERUSER_ID, dict(RACE_CONTEXT))
        bookings = (
            env["resource.booking"]
            .with_context(active_test=False)
            .search([("type_id", "=", ids["type"])])
        )
        bookings.unlink()
        env["resource.booking.type"].browse(ids["type"]).unlink()
        env["resource.booking.combination"].browse(ids["combination"]).unlink()
        env["resource.resource"].browse(ids["resource"]).unlink()
        env["resource.calendar"].browse(ids["calendar"]).unlink()
        partner = env["res.partner"].browse(ids["partner"])
        try:
            with cr.savepoint():
                partner.unlink()
        except Exception:  # pylint: disable=broad-except
            _logger.info("Race test partner kept archived", exc_info=True)
            partner.active = False


@tagged("post_install", "-at_install")
class TestSimultaneousBookings(TransactionCase):
    def _booking_vals(self, ids):
        return {
            "type_id": ids["type"],
            "partner_ids": [Command.set([ids["partner"]])],
            "start": RACE_START,
        }

    def _slot_starts(self, env, ids):
        """Read the type's slots, which also takes the transaction's snapshot."""
        booking = env["resource.booking"].new(
            {"type_id": ids["type"], "partner_ids": [Command.set([ids["partner"]])]}
        )
        start = SANTO_DOMINGO.localize(datetime.combine(date(2027, 3, 10), time()))
        slots = booking._get_available_slots(start, start.replace(day=11))
        return [
            slot.astimezone(SANTO_DOMINGO).strftime("%H:%M")
            for day_slots in slots.values()
            for slot in day_slots
        ]

    def test_13_simultaneous_bookings(self):
        """R14 (test 13): of two transactions booking the same free slot, the
        second fails with a serialisation error, and its retry sees the slot
        taken."""
        dbname = self.env.cr.dbname
        cr1 = db_connect(dbname).cursor()
        cr2 = db_connect(dbname).cursor()
        env1 = api.Environment(cr1, SUPERUSER_ID, dict(RACE_CONTEXT))
        ids = _create_race_data(env1)
        cr1.commit()

        def cleanup():
            for cr in (cr1, cr2):
                cr.rollback()
                cr.close()
            _delete_race_data(dbname, ids)

        self.addCleanup(cleanup)
        with freeze_time(T0):
            env1 = api.Environment(cr1, SUPERUSER_ID, dict(RACE_CONTEXT))
            env2 = api.Environment(cr2, SUPERUSER_ID, dict(RACE_CONTEXT))
            self.assertIn("10:00", self._slot_starts(env1, ids))
            self.assertIn("10:00", self._slot_starts(env2, ids))
            first = env1["resource.booking"].create(self._booking_vals(ids))
            self.assertTrue(first.meeting_id)
            cr1.commit()
            with (
                mute_logger("odoo.sql_db"),
                self.assertRaises(psycopg2.errors.SerializationFailure),
            ):
                env2["resource.booking"].create(self._booking_vals(ids))
                cr2.flush()
                cr2.commit()
            cr2.rollback()
            # The retry runs in a new transaction, which sees the first booking.
            env2 = api.Environment(cr2, SUPERUSER_ID, dict(RACE_CONTEXT))
            self.assertNotIn("10:00", self._slot_starts(env2, ids))
            with self.assertRaises(ValidationError):
                env2["resource.booking"].create(self._booking_vals(ids))
                cr2.flush()
            cr2.rollback()
