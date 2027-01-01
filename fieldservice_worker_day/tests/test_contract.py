# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Section R as the server and the phone screen agree on it (issue #335):
the shapes the phone reads for materials, intervals, the signature, rejected
changes and upload results, and the two times of a photo or a signature."""

from datetime import datetime

from odoo.tests import TransactionCase, freeze_time, new_test_user, tagged

from .common import DEVICE, TECHNICIAN, DayCase, jpeg_bytes, sha256


@tagged("post_install", "-at_install")
class TestContract(DayCase):
    def test_r_materials(self):
        """R66, R67, section R: a material is listed by the reference the
        phone gave it (the one ``material_remove`` names), with the
        product's name and unit, and whether the user added it."""
        self.results(
            self.sync(
                [
                    self.change(
                        "material_add",
                        self.o5,
                        {
                            "material": "ref-ana",
                            "product_id": self.m2.id,
                            "quantity": 1.5,
                        },
                    ),
                    self.change(
                        "material_add",
                        self.o5,
                        {
                            "material": "ref-otro",
                            "description": "Cinta aislante",
                            "quantity": 2,
                        },
                    ),
                ]
            )
        )
        ana = self.order_of(self.day(), self.o5)["materials"]
        self.assertEqual(
            ana,
            [
                {
                    "id": "ref-ana",
                    "product_id": self.m2.id,
                    "name": "Gas refrigerante R-410A",
                    "code": "GAS-410",
                    "quantity": 1.5,
                    "uom": self.m2.uom_id.name,
                    "mine": True,
                },
                {
                    "id": "ref-otro",
                    "product_id": None,
                    "name": "Cinta aislante",
                    "code": "",
                    "quantity": 2.0,
                    "uom": self.env.ref("uom.product_uom_unit").name,
                    "mine": True,
                },
            ],
        )
        luis = self.order_of(self.day(user=self.user_luis), self.o5)["materials"]
        self.assertEqual([m["mine"] for m in luis], [False, False])
        # Removed by its reference, it leaves the list.
        removed = self.sync_one(
            self.change("material_remove", self.o5, {"material": "ref-ana"})
        )
        self.assertTrue(removed["data"]["removed"])
        self.assertEqual(
            [m["id"] for m in self.order_of(self.day(), self.o5)["materials"]],
            ["ref-otro"],
        )

    def test_r_intervals_are_the_users_own(self):
        """R58, R59, section R: the phone gets only the user's own intervals
        of an order, so that another technician's running time is not taken
        for the user's own."""
        self.sync_one(self.change("timer_start", self.o5, {}), user=self.user_luis)
        self.assertEqual(self.order_of(self.day(), self.o5)["intervals"], [])
        interval = self.o5.fsm_day_interval_ids
        luis = self.order_of(self.day(user=self.user_luis), self.o5)["intervals"]
        self.assertEqual(
            luis,
            [
                {
                    "id": interval.id,
                    "start": "2027-03-15T12:00:00Z",
                    "stop": None,
                    "state": "running",
                }
            ],
        )

    def test_r_signature_and_rejected(self):
        """R72, R88, section R: the signature and the rejected changes as the
        phone reads them."""
        summary = '{"order":"OS-0101"}'
        self.sign(self.o1, summary=summary)
        o1 = self.order_of(self.day(), self.o1)
        self.assertEqual(
            o1["signature"],
            {
                "id": self.o1.fsm_day_signature_ids.id,
                "state": "valid",
                "signer_name": "Pedro Almonte",
                "captured_at": "2027-03-15T12:00:00Z",
                "summary_sha256": sha256(summary),
                "superseded_reason": None,
            },
        )
        self.sync_one(
            self.answer(
                self.o2, self.line(self.o2, "Presión de refrigerante"), 700, id="bad-1"
            )
        )
        o2 = self.order_of(self.day(), self.o2)
        self.assertEqual(
            o2["rejected"],
            [
                {
                    "id": "bad-1",
                    "kind": "answer",
                    "code": "invalid_value",
                    "message": "El valor debe estar entre 0 y 600 psi.",
                    "received_at": "2027-03-15T12:00:00Z",
                }
            ],
        )

    def test_r_results(self):
        """R85, R86, section R: a result is ``{id, state, code, message,
        data}``; ``code`` and ``message`` are null when the change applied;
        an upload's ``data`` names what was created."""
        applied = self.sync_one(self.answer(self.o1, self.q(1), "yes", id="ok-1"))
        self.assertEqual(
            applied,
            {
                "id": "ok-1",
                "state": "applied",
                "code": None,
                "message": None,
                "data": {"line_id": self.q(1).id, "version": 1},
            },
        )
        self.sync_one(
            self.answer(self.o1, self.q(3), self.option(self.q(3), "Dañado").id)
        )
        raw = jpeg_bytes(64, 48)
        photo = self.blob(self.photo_fields(self.o1, self.q(4), raw, id="foto-ok"), raw)
        attachment = self.q(4).photo_ids
        self.assertEqual(
            photo,
            {
                "id": "foto-ok",
                "state": "applied",
                "code": None,
                "message": None,
                "data": {
                    "line_id": self.q(4).id,
                    "attachment_id": attachment.id,
                    "url": f"/web/image/{attachment.id}",
                    "version": self.q(4).version,
                },
            },
        )
        signature = self.sign(self.o1, id="firma-ok")
        self.assertEqual(
            signature["data"],
            {"signature_id": self.o1.fsm_day_signature_ids.id},
        )

    def test_r60_photo_and_signature_times(self):
        """R60, R72 (issue #335): ``device_time`` is when the photo or the
        signature was made; ``sent_time`` is the phone's clock when it is
        sent, and gives the offset that corrects the first."""
        self.sync_one(
            self.answer(self.o1, self.q(3), self.option(self.q(3), "Dañado").id)
        )
        with freeze_time(datetime(2027, 3, 15, 12, 30)):
            # Made at 11:45 by a phone 10 minutes behind, sent at 12:20 by
            # its clock (12:30 on the server).
            self.sign(
                self.o1,
                id="firma-hora",
                device_time="2027-03-15T11:45:00Z",
                sent_time="2027-03-15T12:20:00Z",
            )
        signature = self.o1.fsm_day_signature_ids
        self.assertEqual(signature.captured_device_time, datetime(2027, 3, 15, 11, 45))
        self.assertEqual(signature.captured_at, datetime(2027, 3, 15, 11, 55))
        self.assertEqual(self.o1.signed_on, datetime(2027, 3, 15, 11, 55))
        change = self.env["fsm.day.change"].search([("client_id", "=", "firma-hora")])
        self.assertEqual(change.offset_seconds, 600)
        # Within two minutes, the times are used as sent.
        raw = jpeg_bytes(64, 48)
        with freeze_time(datetime(2027, 3, 15, 12, 31)):
            self.blob(
                self.photo_fields(
                    self.o1,
                    self.q(4),
                    raw,
                    id="foto-hora",
                    device_time="2027-03-15T12:29:00Z",
                    sent_time="2027-03-15T12:30:00Z",
                ),
                raw,
            )
        photo = self.env["fsm.day.change"].search([("client_id", "=", "foto-hora")])
        self.assertEqual(photo.device_time, datetime(2027, 3, 15, 12, 29))
        self.assertEqual(photo.offset_seconds, 60)
        self.assertEqual(photo.device_id, DEVICE)


@tagged("post_install", "-at_install")
class TestWithoutSpanish(TransactionCase):
    """Section 1: the screen is in Spanish whatever the user's language. A
    database where no Spanish is active still serves the day: the API does
    not stop on a language it cannot use."""

    def test_no_spanish_active(self):
        Lang = self.env["res.lang"].with_context(active_test=False)
        Lang.search([("code", "=like", "es_%"), ("active", "=", True)]).write(
            {"active": False}
        )
        user = new_test_user(
            self.env, login="tec.sin.espanol", groups=TECHNICIAN, lang="en_US"
        )
        api = self.env["fsm.day.api"].with_user(user)._fsm_day_env()
        self.assertEqual(api.env.lang, "en_US")
        self.assertEqual(api._fsm_day_message("too_large"), "The file is too large.")
