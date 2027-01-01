# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
from datetime import datetime

from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged

from .common import DayCase, sha256


@tagged("post_install", "-at_install")
class TestSignatureAndMaterials(DayCase):
    """Sections M, N, O and H2 on the server (tests 32-35, 39-42)."""

    def report_html(self, order):
        html, _format = self.env["ir.actions.report"]._render_qweb_html(
            "fieldservice.report_fsm_order", order.ids
        )
        return html.decode()

    def valid_signatures(self, order):
        return order.fsm_day_signature_ids.filtered(lambda s: s.state == "valid")

    def test_32_materials(self):
        """Test 32 (R28, R65-R67): materials from the phone, checked,
        printed, with no stock move."""
        results = self.results(
            self.sync(
                [
                    self.change(
                        "material_add",
                        self.o1,
                        {"material": "mat-1", "product_id": self.m1.id, "quantity": 2},
                        id="m1",
                    ),
                    self.change(
                        "material_add",
                        self.o1,
                        {"material": "mat-3", "product_id": self.m3.id, "quantity": 1},
                        id="m3",
                    ),
                    self.change(
                        "material_add",
                        self.o1,
                        {"material": "mat-2", "product_id": self.m2.id, "quantity": 0},
                        id="m2",
                    ),
                    self.change(
                        "material_add",
                        self.o1,
                        {
                            "material": "mat-4",
                            "description": "Cinta aislante",
                            "quantity": 1,
                        },
                        id="m4",
                    ),
                ]
            )
        )
        self.assertEqual(results["m1"]["state"], "applied")
        self.assertEqual(
            (results["m3"]["code"], results["m3"]["message"]),
            (
                "invalid_value",
                "Este producto no está disponible para servicio de campo.",
            ),
        )
        self.assertEqual(
            results["m2"]["message"], "La cantidad debe ser mayor que cero."
        )
        self.assertEqual(results["m4"]["state"], "applied")
        materials = self.o1.fsm_day_material_ids
        self.assertEqual(
            [(m.name, m.quantity, m.uom_id) for m in materials],
            [
                ("Filtro de aire 20x25", 2.0, self.m1.uom_id),
                ("Cinta aislante", 1.0, self.env.ref("uom.product_uom_unit")),
            ],
        )
        html = self.report_html(self.o1)
        section = html[html.index("fsm_day_materials_report") :]
        self.assertIn("Materiales usados", section)
        self.assertIn("Filtro de aire 20x25", section)
        self.assertIn(">2<", section.replace(" ", "").replace("\n", ""))
        self.assertIn("Cinta aislante", section)
        if "stock.move" in self.env:
            self.assertFalse(
                self.env["stock.move"].search([("product_id", "=", self.m1.id)])
            )
        # R66: the technician removes a line they added; the office keeps
        # seeing that it existed.
        result = self.sync_one(
            self.change("material_remove", self.o1, {"material": "mat-4"})
        )
        self.assertTrue(result["data"]["removed"])
        self.assertEqual(
            self.o1.fsm_day_material_ids.mapped("name"), ["Filtro de aire 20x25"]
        )
        self.assertTrue(
            self.env["fsm.day.material"]
            .with_context(active_test=False)
            .search([("client_id", "=", "mat-4"), ("active", "=", False)])
        )
        # The same material reference sent again adds nothing.
        again = self.sync_one(
            self.change(
                "material_add",
                self.o1,
                {"material": "mat-1", "product_id": self.m1.id, "quantity": 2},
            )
        )
        self.assertFalse(again["data"]["added"])
        self.assertEqual(len(self.o1.fsm_day_material_ids), 1)

    def test_32_material_rounding(self):
        """R66: the quantity is rounded to the unit's rounding before the
        check."""
        result = self.sync_one(
            self.change(
                "material_add",
                self.o1,
                {"material": "mat-r", "product_id": self.m1.id, "quantity": 0.0001},
            )
        )
        self.assertEqual(result["code"], "invalid_value")
        result = self.sync_one(
            self.change(
                "material_add",
                self.o1,
                {"material": "mat-s", "description": "x" * 201, "quantity": 1},
            )
        )
        self.assertEqual(result["code"], "invalid_value")

    def test_33_signature(self):
        """Test 33 (R28, R72): the signature is kept with the summary's
        hash, written on the order, posted and printed."""
        summary = json.dumps(
            {"order": "OS-0101", "lines": [["¿El equipo enciende?", "Sí"]]},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        result = self.sign(self.o1, summary=summary)
        self.assertEqual(result["state"], "applied", result)
        self.assertEqual(self.o1.signed_by, "Pedro Almonte")
        self.assertTrue(self.o1.signature)
        self.assertEqual(self.o1.signed_on, datetime(2027, 3, 15, 12, 0))
        signature = self.valid_signatures(self.o1)
        self.assertEqual(len(signature), 1)
        self.assertEqual(signature.summary_sha256, sha256(summary))
        self.assertEqual(signature.summary_json, summary)
        self.assertFalse(signature.signer_id_number)
        self.assertTrue(
            any(
                "Firmado en sitio por Pedro Almonte." in str(body)
                for body in self.o1.message_ids.mapped("body")
            )
        )
        html = self.report_html(self.o1)
        self.assertIn("Huella del resumen firmado (SHA-256):", html)
        self.assertIn(sha256(summary), html)
        self.assertIn("15/03/2027 08:00", html)
        self.assertNotIn(
            "Falta la firma del cliente.",
            [message for _code, message in self.o1._fsm_completion_blockers()],
        )

    def test_33_signature_checks(self):
        """R70, R85: a damaged summary is not kept; a name too short, a
        drawing that is not a PNG and a company without signatures are
        refused."""
        fields, raw = self.signature_fields(self.o1)
        result = self.blob(dict(fields, summary_sha256="0" * 64), raw, "firma.png")
        self.assertEqual(result["code"], "corrupt")
        self.assertFalse(self.o1.fsm_day_signature_ids)
        result = self.sign(self.o1, name="P")
        self.assertEqual(result["code"], "invalid_value")
        fields, raw = self.signature_fields(self.o1, raw=b"GIF89a" + b"\0" * 20)
        result = self.blob(fields, raw, "firma.gif")
        self.assertEqual(result["message"], "La firma debe ser una imagen PNG.")
        self.company.fsm_signature_capture = False
        result = self.sign(self.o1)
        self.assertEqual(result["code"], "invalid_value")
        self.assertFalse(self.o1.fsm_day_signature_ids)
        self.assertFalse(self.o1.signature)

    def test_34_changes_after_signing(self):
        """Test 34 (R73, R74): a change made on the phone after the
        signature voids it; one queued before does not; the office's too."""
        result = self.sign(self.o1, seq=10)
        self.assertEqual(result["state"], "applied")
        first = self.valid_signatures(self.o1)
        early = self.sync_one(
            self.answer(self.o1, self.q(5), "Limpieza general", seq=9)
        )
        self.assertEqual(early["state"], "applied")
        self.assertEqual(first.state, "valid")
        late = self.sync_one(self.answer(self.o1, self.q(5), "Cambio", seq=11))
        self.assertEqual(late["state"], "applied")
        self.assertEqual(first.state, "superseded")
        self.assertEqual(first.superseded_reason, "Cambios después de la firma")
        self.assertFalse(self.o1.signed_by)
        self.assertFalse(self.o1.signature)
        self.assertIn(
            "Falta la firma del cliente.",
            [message for _code, message in self.o1._fsm_completion_blockers()],
        )
        second_result = self.sign(self.o1, seq=12)
        self.assertEqual(second_result["state"], "applied")
        second = self.valid_signatures(self.o1)
        self.q(5).with_user(self.user_marta).write({"value_text": "Desde la oficina"})
        self.assertEqual(second.state, "superseded")
        self.sign(self.o1, seq=13)
        self.assertEqual(len(self.o1.fsm_day_signature_ids), 3)
        self.assertEqual(len(self.valid_signatures(self.o1)), 1)
        # Notes from the office void it too.
        self.o1.with_user(self.user_marta).resolution = "<p>Nota</p>"
        self.assertFalse(self.valid_signatures(self.o1))

    def test_34_other_changes_after_signing(self):
        """R73 (as settled in issue #335): materials, notes and time changed
        after the signature void it, whoever changes them: the same phone
        (with a later device sequence number) or another phone, whatever its
        numbers. What the customer signed is no longer what the order says."""
        other_phone = "22222222-2222-4222-8222-222222222222"
        for kind, payload in (
            (
                "material_add",
                {"material": "x1", "product_id": self.m1.id, "quantity": 1},
            ),
            ("notes", {"text": "Todo bien"}),
            ("timer_start", {}),
        ):
            self.sign(self.o1, seq=self.next_seq())
            signature = self.valid_signatures(self.o1)
            # Another phone numbers its changes on its own: a low number
            # still comes after the signature.
            other = self.sync_one(
                self.change(kind, self.o1, payload, seq=1, id=f"other-{kind}"),
                device_id=other_phone,
            )
            self.assertEqual(other["state"], "applied", kind)
            self.assertEqual(signature.state, "superseded", kind)
            self.assertEqual(
                signature.superseded_reason, "Cambios después de la firma"
            )
        for kind, payload in (
            (
                "material_add",
                {"material": "y1", "product_id": self.m1.id, "quantity": 1},
            ),
            ("notes", {"text": "Todo muy bien"}),
            ("timer_stop", {}),
        ):
            self.sign(self.o1, seq=self.next_seq())
            signature = self.valid_signatures(self.o1)
            same = self.sync_one(
                self.change(kind, self.o1, payload, seq=self.next_seq())
            )
            self.assertEqual(same["state"], "applied", kind)
            self.assertEqual(signature.state, "superseded", kind)

    def test_34_another_technicians_phone(self):
        """R73 (issue #335): on an order two technicians share, an answer
        from the other technician's phone after ANA's signature voids it,
        even with a device sequence number below the signature's."""
        result = self.sign(self.o5, seq=50)
        self.assertEqual(result["state"], "applied")
        signature = self.valid_signatures(self.o5)
        self.assertEqual(signature.user_id, self.user_ana)
        luis = self.sync_one(
            self.answer(self.o5, self.q(1, self.o5), "yes", seq=3, id="luis-1"),
            user=self.user_luis,
            device_id="33333333-3333-4333-8333-333333333333",
        )
        self.assertEqual(luis["state"], "applied")
        self.assertEqual(signature.state, "superseded")
        self.assertFalse(self.o5.signed_by)
        day = self.order_of(self.day(), self.o5)
        self.assertEqual(day["signature"]["state"], "superseded")
        self.assertIn(
            "Falta la firma del cliente.", [b["message"] for b in day["blockers"]]
        )

    def test_35_complete(self):
        """Test 35 (R64, R75, R77): completion is refused with the combined
        message until the signature; then the order is completed at the
        corrected time and the running interval stops."""
        self.answer_all()
        self.sync_one(
            self.change("timer_start", self.o1, device_time="2027-03-15T11:00:00Z")
        )
        result = self.sync_one(self.change("complete", self.o1))
        self.assertEqual(
            (result["state"], result["code"], result["message"]),
            (
                "rejected",
                "blocked",
                "No se puede completar OS-0101:\n- Falta la firma del cliente.",
            ),
        )
        self.assertFalse(self.o1.is_closed)
        interval = self.o1.fsm_day_interval_ids
        self.assertEqual(interval.state, "running")
        self.sign(self.o1)
        with freeze_time("2027-03-15 12:30:00"):
            result = self.sync_one(
                self.change("complete", self.o1, device_time="2027-03-15T12:20:00Z"),
                device_time="2027-03-15T12:20:00Z",
            )
        self.assertEqual(result["state"], "applied", result)
        self.assertEqual(self.o1.stage_id, self.stage_completed)
        self.assertEqual(self.o1.date_end, datetime(2027, 3, 15, 12, 30))
        self.assertEqual(interval.stop, datetime(2027, 3, 15, 12, 30))
        self.assertEqual(interval.state, "logged")
        self.assertTrue(self.o1.worksheet_id.retention_until)
        after = self.sync_one(self.answer(self.o1, self.q(5), "Tarde"))
        self.assertEqual(after["code"], "order_closed")

    def test_35_office_completion_uses_combined_message(self):
        """R24, R75: the office's «Completar» lists worksheet and
        signature blockers in one message."""
        with self.assertRaisesText(
            UserError,
            r"^No se puede completar OS-0101:\n- Falta responder: ¿El equipo "
            r"enciende\?\n- Falta responder: Presión de refrigerante\n- Falta "
            r"responder: Estado del filtro\n- Falta la firma del cliente\.$",
        ):
            self.o1.with_user(self.user_marta).action_complete()

    def test_39_office_sees_unsent(self):
        """Test 39 (R95): the box says what ANA's phone has not sent; it is
        not a blocker."""
        with freeze_time("2027-03-15 12:45:00"):
            self.sync(
                [],
                device_time="2027-03-15T12:45:00Z",
                pending={
                    "total": 3,
                    "orders": [
                        {
                            "order_id": self.o1.id,
                            "count": 3,
                            "oldest": "2027-03-15T12:42:00Z",
                        }
                    ],
                },
            )
            office = self.o1.with_user(self.user_marta).with_context(
                tz="America/Santo_Domingo"
            )
            self.assertIn(
                "Teléfono de Ana Rosario: 3 cambios sin enviar desde las 08:42 "
                "(última conexión 08:45).",
                office._fsm_completion_info_lines(),
            )
            office.invalidate_recordset(["fsm_pending_html"])
            self.assertIn("Teléfono de Ana Rosario", str(office.fsm_pending_html))
        self.answer_all()
        self.sign(self.o1)
        self.assertEqual(self.o1.fsm_blocker_count, 0)
        self.o1.with_user(self.user_marta).action_complete()
        self.assertEqual(self.o1.stage_id, self.stage_completed)

    def test_39_one_unsent(self):
        """R3: the singular when the count is 1."""
        self.sync(
            [],
            pending={"total": 1, "orders": [{"order_id": self.o1.id, "count": 1}]},
        )
        lines = self.o1.with_context(
            tz="America/Santo_Domingo"
        )._fsm_completion_info_lines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(
            lines[0].startswith("Teléfono de Ana Rosario: 1 cambio sin enviar")
        )

    def test_40_location(self):
        """Test 40 (R104, R105): positions at start and completion only
        with L2 = events; none kept otherwise, not even in the change."""
        self.sync_one(
            self.change(
                "timer_start",
                self.o1,
                {
                    "location": {
                        "latitude": 19.4517,
                        "longitude": -70.697,
                        "accuracy": 25,
                    }
                },
            )
        )
        checkpoint = self.o1.fsm_day_checkpoint_ids
        self.assertEqual(
            (
                checkpoint.event,
                checkpoint.available,
                checkpoint.latitude,
                checkpoint.longitude,
                checkpoint.accuracy_m,
            ),
            ("start", True, 19.4517, -70.697, 25.0),
        )
        self.answer_all()
        self.sign(self.o1)
        result = self.sync_one(
            self.change("complete", self.o1, {"location": {"available": False}})
        )
        self.assertEqual(result["state"], "applied", result)
        done = self.o1.fsm_day_checkpoint_ids.filtered(lambda c: c.event == "complete")
        self.assertFalse(done.available)
        self.company.fsm_day_location_mode = "none"
        result = self.sync_one(
            self.change(
                "timer_start",
                self.o2,
                {"location": {"latitude": 19.45, "longitude": -70.69, "accuracy": 5}},
            )
        )
        self.assertFalse(self.o2.fsm_day_checkpoint_ids)
        kept = self.env["fsm.day.change"].search([("client_id", "=", result["id"])])
        self.assertNotIn("location", json.loads(kept.payload))
        self.assertNotIn("19.45", kept.payload)

    def test_41_signer_number(self):
        """Test 41 (R106): the number only with L3 = name_id."""
        self.company.fsm_day_signer_id_mode = "name_id"
        result = self.sign(self.o1)
        self.assertEqual(
            (result["code"], result["message"]),
            (
                "invalid_value",
                "Falta el número de cédula o pasaporte de quien firma.",
            ),
        )
        result = self.sign(self.o1, signer_id_number="999 0000001 1")
        self.assertEqual(result["code"], "invalid_value")
        result = self.sign(self.o1, signer_id_number="999-0000001-1")
        self.assertEqual(result["state"], "applied")
        self.assertEqual(
            self.valid_signatures(self.o1).signer_id_number, "999-0000001-1"
        )
        self.company.fsm_day_signer_id_mode = "name"
        result = self.sign(self.o1, signer_id_number="999-0000001-1")
        self.assertEqual(result["state"], "applied")
        self.assertFalse(self.valid_signatures(self.o1).signer_id_number)
        kept = self.env["fsm.day.change"].search([("client_id", "=", result["id"])])
        self.assertNotIn("999-0000001-1", kept.payload)

    def test_42_retention(self):
        """Test 42 (R30): a completed order's signatures and materials are
        kept until the retention date."""
        self.answer_all()
        self.sync_one(
            self.change(
                "material_add",
                self.o1,
                {"material": "mat-1", "product_id": self.m1.id, "quantity": 1},
            )
        )
        self.sign(self.o1)
        self.assertEqual(
            self.sync_one(self.change("complete", self.o1))["state"], "applied"
        )
        self.assertEqual(str(self.o1.worksheet_id.retention_until), "2037-03-15")
        message = "Esta hoja de trabajo se conserva hasta el 15/03/2037."
        with self.assertRaisesText(UserError, message):
            self.o1.fsm_day_signature_ids.with_user(self.user_jefe).unlink()
        with self.assertRaisesText(UserError, message):
            self.o1.fsm_day_material_ids.with_user(self.user_jefe).unlink()
        self.assertTrue(self.o1.fsm_day_signature_ids.exists())
