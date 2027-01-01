# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser tours 50-58 of specs/fieldservice_worksheet.md on a phone sized
screen with touch (spec "Browser tours", C6), against the real server, and
the journey through both halves of the module (issue #335)."""

import io
from datetime import timedelta

from PIL import Image

from odoo.tests import HttpCase, freeze_time, new_test_user, tagged

from .common import FROZEN, TZ, build_day_data, setup_spanish


class PhoneTourCase(HttpCase):
    browser_size = "390x844"
    touch_enabled = True
    #: Where the phone is (R105). Headless Chrome never answers its own
    #: permission prompt, so the test answers it and gives this position.
    position = {"latitude": 19.4517, "longitude": -70.697, "accuracy": 25}

    def authenticate(self, user, password, *, browser=None, session_extra=None):
        session = super().authenticate(
            user, password, browser=browser, session_extra=session_extra
        )
        if browser is not None:
            browser._websocket_request(
                "Browser.grantPermissions",
                params={"origin": self.base_url(), "permissions": ["geolocation"]},
            )
            browser._websocket_request(
                "Emulation.setGeolocationOverride", params=self.position
            )
        return session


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
        setup_spanish(cls.env)
        build_day_data(cls)

    def setUp(self):
        super().setUp()
        # The clock ticks; tour 50 works a real minute (R62). Each tour
        # starts again at the same moment, as its texts expect.
        freezer = freeze_time(FROZEN, tick=True)
        freezer.start()
        self.addCleanup(freezer.stop)

    # --- 50 -----------------------------------------------------------------

    def test_50_normal_day(self):
        # The work lasts a minute of real time (R62), hence the longer limit.
        self.start_tour(
            "/mi-dia", "fsm_day_50_normal_day", login="ana.tecnico", timeout=300
        )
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
        self.start_tour("/mi-dia", "fsm_day_53_signature_offline", login="ana.tecnico")
        self.assertEqual(self.o1.stage_id, self.stage_completed)
        signatures = self.env["fsm.day.signature"].search(
            [("order_id", "=", self.o1.id)]
        )
        self.assertEqual(signatures.mapped("state"), ["valid"])

    # --- 54 -----------------------------------------------------------------

    def test_54_change_after_signing(self):
        self.start_tour(
            "/mi-dia", "fsm_day_54_change_after_signing", login="ana.tecnico"
        )
        self.assertNotEqual(self.o1.stage_id, self.stage_completed)

    # --- 55 -----------------------------------------------------------------

    def test_55_order_taken_away(self):
        self.start_tour("/mi-dia", "fsm_day_55_order_taken_away", login="ana.tecnico")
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
        self.start_tour("/mi-dia", "fsm_day_57_session_ended", login="ana.tecnico")
        self.assertEqual(
            self.line(self.o2, "¿El equipo enciende?").value_yes_no, "yes"
        )
        q3 = self.line(self.o2, "Estado del filtro")
        self.assertEqual(q3.value_option_id.label, "Sucio")

    # --- 58 -----------------------------------------------------------------

    def test_58_gates(self):
        self.start_tour("/mi-dia", "fsm_day_58_not_linked", login="pedro.sinvinculo")
        self.company.fsm_day_location_mode = False
        self.start_tour("/mi-dia", "fsm_day_58_setup_incomplete", login="ana.tecnico")

    # --- both halves (issue #335) ----------------------------------------------

    def test_joined_journey(self):
        """Issue #335, nothing faked (R57-R62, R72, R77, R84, R85, R93,
        R102): ANA starts OS-0101, loses the connection in the middle of an
        answer and of a photo, reloads without signal, comes back, the
        customer signs and the order is completed; the office then sees the
        time, the materials, the answers and the signature."""
        self.start_tour(
            "/mi-dia", "fsm_day_joined_journey", login="ana.tecnico", timeout=300
        )
        o1 = self.o1
        self.assertEqual(o1.stage_id, self.stage_completed)
        self.assertTrue(o1.date_end)
        q1 = self.line(o1, "¿El equipo enciende?")
        q2 = self.line(o1, "Presión de refrigerante")
        q3 = self.line(o1, "Estado del filtro")
        q4 = self.line(o1, "Foto del filtro dañado")
        self.assertEqual(q1.value_yes_no, "yes")
        self.assertEqual(q2.value_number, 245.5)
        self.assertEqual(q3.value_option_id.label, "Dañado")
        # R85: the answer and the photo whose replies were lost are applied
        # once each.
        Log = self.env["fsm.worksheet.answer.log"]
        self.assertEqual(Log.search_count([("line_id", "=", q2.id)]), 1)
        self.assertEqual(len(q4.photo_ids), 1)
        image = Image.open(io.BytesIO(q4.photo_ids.raw))
        self.assertLessEqual(max(image.size), 1600)
        Change = self.env["fsm.day.change"]
        self.assertFalse(
            Change.search([("order_id", "=", o1.id), ("state", "=", "rejected")])
        )
        interval = self.env["fsm.day.interval"].search([("order_id", "=", o1.id)])
        self.assertEqual(interval.state, "logged")
        self.assertGreaterEqual(interval.stop - interval.start, timedelta(minutes=1))
        self.assertEqual(interval.timesheet_id.employee_id, self.e_ana)
        material = self.env["fsm.day.material"].search([("order_id", "=", o1.id)])
        self.assertEqual((material.product_id, material.quantity), (self.m1, 1))
        signature = self.env["fsm.day.signature"].search([("order_id", "=", o1.id)])
        self.assertEqual(signature.mapped("state"), ["valid"])
        self.assertEqual(o1.signed_by, "Pedro Almonte")
        # R105: the phone's position at the start and at the completion.
        checkpoints = self.env["fsm.day.checkpoint"].search([("order_id", "=", o1.id)])
        self.assertEqual(sorted(checkpoints.mapped("event")), ["complete", "start"])
        self.assertEqual(checkpoints.mapped("available"), [True, True])
        self.assertEqual(checkpoints.mapped("latitude"), [19.4517, 19.4517])
        # The office, at a desk.
        self.browser_size = "1366x768"
        self.touch_enabled = False
        self.start_tour(
            f"/odoo/action-fieldservice.action_fsm_operation_order/{o1.id}",
            "fieldservice_worker_day_office_sees_the_day",
            login="marta.despacho",
        )

    # --- helpers ------------------------------------------------------------

    def line(self, order, label):
        return order.worksheet_id.line_ids.filtered(lambda line: line.label == label)

