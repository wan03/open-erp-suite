# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The module's Spanish translation (issue #148), as loaded for es_DO."""

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import freeze_time, tagged

from .common import T0, PolicyCase, local

LANG = "es_DO"


@freeze_time(T0)
@tagged("post_install", "-at_install")
class TestTranslations(PolicyCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["resource_booking_policy"], [LANG], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang=LANG))

    def test_labels(self):
        """R1, R4, R9: the policy fields of a booking type and the seats of a
        booking are labelled in Spanish."""
        booking_type = self.env_es["resource.booking.type"]
        fields = booking_type._fields
        self.assertEqual(
            fields["booking_notice"]._description_string(self.env_es),
            "Antelación mínima",
        )
        self.assertEqual(
            fields["seats_per_slot"]._description_string(self.env_es),
            "Cupos por turno",
        )
        self.assertIn(
            "0 significa sin límite",
            fields["booking_horizon_days"]._description_help(self.env_es),
        )
        seat_count = self.env_es["resource.booking"]._fields["seat_count"]
        self.assertEqual(seat_count._description_string(self.env_es), "Cupos")
        arch = self.env_es.ref(
            "resource_booking_policy.resource_booking_type_view_form"
        ).arch
        self.assertIn('string="Política"', arch)

    def test_errors(self):
        """R8, R10: the seat errors reach a Spanish-speaking user in Spanish."""
        with self.assertRaises(ValidationError) as error:
            self.workshop.with_context(lang=LANG).max_seats_per_booking = 9
        self.assertIn("no pueden superar los cupos por turno (8)", str(error.exception))
        Booking = self.env_es["resource.booking"].with_user(self.luis).sudo()
        values = {
            "type_id": self.workshop.id,
            "start": local(2027, 3, 9, 14),
            "seat_count": 3,
        }
        for partner in (self.alice, self.bob):
            Booking.create({**values, "partner_ids": [Command.set(partner.ids)]})
        with self.assertRaises(ValidationError) as error:
            Booking.create({**values, "partner_ids": [Command.set(self.carla.ids)]})
        self.assertIn("pero a esta hora solo quedan 2 cupos", str(error.exception))
