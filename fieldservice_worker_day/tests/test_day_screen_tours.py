# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser tours 50-58 of specs/fieldservice_worksheet.md (I3), on a phone
sized screen with touch (spec "Browser tours", C6).

The journeys need the server API of the day screen (spec section R), which
is built in step I2. Until I2 is in the module, TestDayScreenTours is skipped
with that reason; TestDayScreenOffline needs only the page and runs now.
"""

import io
import unittest
from datetime import datetime

from PIL import Image

from odoo.tests import HttpCase, freeze_time, new_test_user, tagged

from odoo.addons.fieldservice_worksheet.tests.common import (
    FROZEN,
    LANG,
    TZ,
    build_common_data,
)

# I2 creates the group «Técnico de campo» (R36). The spec does not name its
# xml id; this is the one asked for in the pull request of I3.
TECHNICIAN_GROUP = "fieldservice_worker_day.group_fsm_day_technician"
# Models of I2 (spec "Data") the tours read back.
I2_MODELS = ("fsm.day.change", "fsm.day.signature", "fsm.day.material", "fsm.day.interval")


def setup_spanish(env):
    """R3: the back office texts the tours read are the Spanish ones."""
    env["res.lang"]._activate_lang(LANG)
    env["ir.module.module"]._load_module_terms(
        ["fieldservice_worksheet", "fieldservice_worker_day"], [LANG], overwrite=True
    )


class PhoneTourCase(HttpCase):
    browser_size = "390x844"
    touch_enabled = True


@tagged("post_install", "-at_install")
class TestDayScreenOffline(PhoneTourCase):
    """The first opening on a phone without signal (R93). Needs no server API:
    the page is served, then every request of the screen fails."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        new_test_user(
            cls.env,
            login="tecnica.sinsenal",
            name="Técnica sin señal",
            groups="base.group_user",
            tz=TZ,
        )

    def test_first_open_without_signal(self):
        self.start_tour(
            "/mi-dia", "fsm_day_first_open_offline", login="tecnica.sinsenal"
        )


@tagged("post_install", "-at_install")
@freeze_time(FROZEN, tick=True)
class TestDayScreenTours(PhoneTourCase):
    """Tours 50-58: ANA's day on her phone, against the real server."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        missing = [name for name in I2_MODELS if name not in cls.env]
        if missing or not cls.env.ref(TECHNICIAN_GROUP, raise_if_not_found=False):
            raise unittest.SkipTest(
                "needs the day screen server of step I2 (spec section R): "
                f"missing {', '.join(missing) or TECHNICIAN_GROUP}"
            )
        setup_spanish(cls.env)
        build_day_data(cls)

    # --- 50 -----------------------------------------------------------------

    def test_50_normal_day(self):
        self.start_tour("/mi-dia", "fsm_day_50_normal_day", login="ana.tecnico")
        o1 = self.o1
        self.assertEqual(o1.stage_id, self.stage_completed)
        answered = o1.worksheet_id.line_ids.filtered(
            lambda line: line.value_yes_no
            or line.value_number_set
            or line.value_option_id
            or line.value_text
        )
        self.assertEqual(len(answered), 3)
        materials = self.env["fsm.day.material"].search([("order_id", "=", o1.id)])
        self.assertEqual(materials.product_id, self.m1)
        self.assertEqual(materials.quantity, 1)
        signatures = self.env["fsm.day.signature"].search([("order_id", "=", o1.id)])
        self.assertEqual(signatures.mapped("state"), ["valid"])
        self.assertEqual(signatures.signer_name, "Pedro Almonte")
        intervals = self.env["fsm.day.interval"].search([("order_id", "=", o1.id)])
        self.assertEqual(len(intervals.timesheet_id), 1)

    # --- 51 -----------------------------------------------------------------

    def test_51_signal_lost(self):
        self.start_tour("/mi-dia", "fsm_day_51_signal_lost", login="ana.tecnico")
        q1 = self.line(self.o2, "¿El equipo enciende?")
        q5 = self.line(self.o2, "Observaciones")
        self.assertEqual(q1.value_yes_no, "yes")
        self.assertEqual(q5.value_text, "Compresor con ruido")
        Log = self.env["fsm.worksheet.answer.log"]
        self.assertEqual(Log.search_count([("line_id", "=", q1.id)]), 1)
        self.assertEqual(Log.search_count([("line_id", "=", q5.id)]), 1)
        q2 = self.line(self.o2, "Presión de refrigerante")
        self.assertFalse(q2.value_number_set)

    # --- 52 -----------------------------------------------------------------

    def test_52_photo_cut_off(self):
        self.start_tour("/mi-dia", "fsm_day_52_photo_cut_off", login="ana.tecnico")
        q4 = self.line(self.o1, "Foto del filtro dañado")
        photos = self.env["ir.attachment"].search(
            [("res_model", "=", q4._name), ("res_id", "=", q4.id)]
        )
        self.assertEqual(len(photos), 1)
        image = Image.open(io.BytesIO(photos.raw))
        self.assertLessEqual(max(image.size), 1600)

    # --- 53 -----------------------------------------------------------------

    def test_53_signature_offline(self):
        self.start_tour(
            "/mi-dia", "fsm_day_53_signature_offline", login="ana.tecnico"
        )
        self.assertEqual(self.o1.stage_id, self.stage_completed)
        signatures = self.env["fsm.day.signature"].search([("order_id", "=", self.o1.id)])
        self.assertEqual(signatures.mapped("state"), ["valid"])

    # --- 54 -----------------------------------------------------------------

    def test_54_change_after_signing(self):
        self.start_tour(
            "/mi-dia", "fsm_day_54_change_after_signing", login="ana.tecnico"
        )
        self.assertNotEqual(self.o1.stage_id, self.stage_completed)

    # --- 55 -----------------------------------------------------------------

    def test_55_order_taken_away(self):
        self.start_tour(
            "/mi-dia", "fsm_day_55_order_taken_away", login="ana.tecnico"
        )
        self.assertEqual(self.o2.person_id, self.p_luis)
        rejected = self.env["fsm.day.change"].search(
            [("order_id", "=", self.o2.id), ("state", "=", "rejected")]
        )
        self.assertEqual(rejected.mapped("code"), ["not_own_order"])
        self.assertFalse(self.line(self.o2, "¿El equipo enciende?").value_yes_no)

    # --- 56 -----------------------------------------------------------------

    def test_56_only_mine(self):
        self.start_tour(
            f"/mi-dia?o1={self.o1.id}", "fsm_day_56_only_mine", login="luis.tecnico"
        )

    # --- 57 -----------------------------------------------------------------

    def test_57_session_ended(self):
        self.start_tour(
            "/mi-dia", "fsm_day_57_session_ended", login="ana.tecnico"
        )
        self.assertEqual(self.line(self.o2, "¿El equipo enciende?").value_yes_no, "yes")
        q3 = self.line(self.o2, "Estado del filtro")
        self.assertEqual(q3.value_option_id.label, "Sucio")

    # --- 58 -----------------------------------------------------------------

    def test_58_gates(self):
        self.start_tour("/mi-dia", "fsm_day_58_not_linked", login="pedro.sinvinculo")
        self.company.fsm_day_location_mode = False
        self.start_tour("/mi-dia", "fsm_day_58_setup_incomplete", login="ana.tecnico")

    # --- helpers ------------------------------------------------------------

    def line(self, order, label):
        return order.worksheet_id.line_ids.filtered(lambda line: line.label == label)


def build_day_data(cls):
    """The common data of the spec ("Common data") that the tours need, on top
    of the part I1 builds."""
    build_common_data(cls)
    env = cls.env
    technician = env.ref(TECHNICIAN_GROUP)
    user_values = {"company_id": cls.company.id, "tz": TZ, "lang": LANG}
    cls.user_ana.group_ids = [(4, technician.id)]
    cls.user_luis = new_test_user(
        env, login="luis.tecnico", name="Luis Batista", **user_values
    )
    cls.user_sinp = new_test_user(
        env, login="pedro.sinvinculo", name="Pedro Ozuna", **user_values
    )
    (cls.user_luis | cls.user_sinp).group_ids = [(4, technician.id)]
    cls.e_ana = env["hr.employee"].create(
        {
            "name": "Ana Rosario",
            "user_id": cls.user_ana.id,
            "company_id": cls.company.id,
        }
    )
    cls.p_luis = env["fsm.person"].create(
        {"name": "Luis Batista", "partner_id": cls.user_luis.partner_id.id}
    )
    cls.company.write(
        {
            "fsm_day_location_mode": "events",
            "fsm_day_signer_id_mode": "name",
            "fsm_day_directions_app": "google",
            "fsm_signature_capture": True,
            "fsm_require_signature_to_complete": True,
        }
    )
    cls.project = env["project.project"].create(
        {
            "name": "Servicio de campo",
            "allow_timesheets": True,
            "company_id": cls.company.id,
        }
    )
    Product = env["product.product"]
    cls.m1 = Product.create(
        {
            "name": "Filtro de aire 20x25",
            "default_code": "FIL-2025",
            "type": "consu",
            "fsm_day_material_ok": True,
        }
    )
    cls.m2 = Product.create(
        {
            "name": "Gas refrigerante R-410A",
            "default_code": "GAS-410",
            "type": "consu",
            "uom_id": env.ref("uom.product_uom_kgm").id,
            "fsm_day_material_ok": True,
        }
    )
    cls.m3 = Product.create({"name": "Servicio de instalación", "type": "service"})
    Order = env["fsm.order"]

    def order(name, location, person, start, **extra):
        return Order.create(
            {
                "name": name,
                "type": cls.type_mant.id,
                "location_id": location.id,
                "person_id": person.id,
                "scheduled_date_start": start,
                **extra,
            }
        )

    cls.o3 = order("OS-0103", cls.loc_pinos, cls.p_luis, datetime(2027, 3, 15, 14, 0))
    cls.o5 = order(
        "OS-0105",
        cls.loc_pinos,
        cls.p_luis,
        datetime(2027, 3, 15, 17, 0),
        person_ids=[(6, 0, cls.p_ana.ids)],
    )
    cls.o6 = order("OS-0106", cls.loc_pinos, cls.p_ana, datetime(2027, 3, 16, 13, 0))
    cls.o7 = order("OS-0107", cls.loc_pinos, cls.p_ana, False)
    cls.o8 = order("OS-0108", cls.loc_pinos, cls.p_ana, datetime(2027, 3, 15, 19, 0))
    cls.o8.stage_id = cls.stage_cancelled
    orders = cls.o1 | cls.o2 | cls.o3 | cls.o4 | cls.o5 | cls.o6 | cls.o7 | cls.o8
    orders.write({"project_id": cls.project.id})
