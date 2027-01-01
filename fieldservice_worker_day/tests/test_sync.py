# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import json
import random

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import DEVICE, DayCase, jpeg_bytes, pdf_bytes, sha256


@tagged("post_install", "-at_install")
class TestSync(DayCase):
    """Section P, server side: sending, once only, results, rejected
    changes kept for the office (tests 26-28, 36-38, 43-45)."""

    def kept(self, result):
        return self.env["fsm.day.change"].search(
            [("user_id", "=", self.user_ana.id), ("client_id", "=", result["id"])]
        )

    def test_26_once_only(self):
        """Test 26 (R85): a change received again has no new effect."""
        changes = [
            self.answer(self.o1, self.q(1), "yes", id="c1", seq=1),
            self.answer(self.o1, self.q(2), 245.5, id="c2", seq=2),
        ]
        first = self.results(self.sync(changes))
        self.assertEqual(
            [first["c1"]["state"], first["c2"]["state"]], ["applied", "applied"]
        )
        self.assertEqual(self.q(1).value_yes_no, "yes")
        self.assertEqual(self.q(1).answer_origin, "phone")
        self.assertEqual(self.q(1).answered_by, self.user_ana)
        again = self.results(self.sync(changes))
        self.assertEqual(
            [again["c1"]["state"], again["c2"]["state"]], ["duplicate", "duplicate"]
        )
        self.assertEqual(again["c1"]["data"], first["c1"]["data"])
        self.assertEqual(self.q(2).value_number, 245.5)
        self.assertEqual(self.q(2).version, 1)
        self.assertEqual(len(self.o1.worksheet_log_ids), 2)
        # The same id with another value is still the same change.
        changed = [self.answer(self.o1, self.q(1), "no", id="c1", seq=3)]
        self.assertEqual(self.results(self.sync(changed))["c1"]["state"], "duplicate")
        self.assertEqual(self.q(1).value_yes_no, "yes")

    def test_27_rejected_does_not_stop_the_batch(self):
        """Test 27 (R86, R87): each change in its own savepoint."""
        q3 = self.q(3)
        results = self.results(
            self.sync(
                [
                    self.answer(self.o1, self.q(2), 700, id="c3"),
                    self.answer(self.o1, q3, self.option(q3, "Limpio").id, id="c4"),
                ]
            )
        )
        self.assertEqual(results["c3"]["state"], "rejected")
        self.assertEqual(results["c3"]["code"], "invalid_value")
        self.assertEqual(
            results["c3"]["message"], "El valor debe estar entre 0 y 600 psi."
        )
        self.assertEqual(results["c4"]["state"], "applied")
        self.assertFalse(self.q(2).value_number_set)
        self.assertEqual(q3.value_option_id.label, "Limpio")

    def test_27_values_of_the_wrong_type(self):
        """R19, R87: a value that is not of the question's kind is
        rejected with a message, never stored."""
        q3 = self.q(3)
        other_option = self.line(self.o4, "¿Tiene conexión a tierra?")
        results = self.results(
            self.sync(
                [
                    self.answer(self.o1, self.q(1), "quizás", id="w1"),
                    self.answer(self.o1, self.q(2), "245.5", id="w2"),
                    self.answer(self.o1, self.q(2), True, id="w3"),
                    self.answer(self.o1, q3, "Limpio", id="w4"),
                    self.answer(self.o1, q3, 999999, id="w5"),
                    self.answer(self.o1, self.q(5), 12, id="w6"),
                    self.answer(self.o1, self.q(5), "x" * 501, id="w7"),
                    self.answer(
                        self.o1, self.line(self.o1, "Inspección"), "yes", id="w8"
                    ),
                    self.change("answer", self.o1, {"value": "yes"}, id="w9"),
                    self.answer(self.o1, other_option, "yes", id="w10"),
                ]
            )
        )
        states = {
            key: (value["state"], value["code"]) for key, value in results.items()
        }
        self.assertEqual(
            states,
            {
                "w1": ("rejected", "invalid_value"),
                "w2": ("rejected", "invalid_value"),
                "w3": ("rejected", "invalid_value"),
                "w4": ("rejected", "invalid_value"),
                "w5": ("rejected", "invalid_value"),
                "w6": ("rejected", "invalid_value"),
                "w7": ("rejected", "invalid_value"),
                "w8": ("rejected", "invalid_value"),
                "w9": ("rejected", "unknown_line"),
                "w10": ("rejected", "unknown_line"),
            },
        )
        self.assertEqual(
            results["w5"]["message"], "La opción elegida no pertenece a esta pregunta."
        )
        self.assertEqual(
            results["w7"]["message"], "El texto tiene 501 caracteres; el máximo es 500."
        )
        self.assertFalse(self.o1.worksheet_log_ids)
        self.assertEqual(len(self.o1.fsm_day_unapplied_change_ids), 10)

    def test_27_malformed_changes(self):
        """R86: changes without an id or of an unknown kind do not break
        the sending."""
        answer = self.sync(
            [
                "not a change",
                {"seq": 1, "kind": "answer"},
                self.change("teleport", self.o1, id="k1"),
                self.change("photo", self.o1, id="k2"),
                self.answer(self.o1, self.q(1), "yes", id="k3"),
            ]
        )
        results = answer["results"]
        self.assertEqual(len(results), 5)
        self.assertEqual(
            [r["state"] for r in results],
            ["rejected", "rejected", "rejected", "rejected", "applied"],
        )
        self.assertEqual(self.kept(results[2]).state, "rejected")

    def test_28_photo_blob(self):
        """Test 28 (R85, R19): a file whose hash does not match is not kept;
        the same id with the right hash is applied once."""
        self.answer_all(q3="Dañado")
        raw = jpeg_bytes(400, 300) + b"\0" * (200 * 1024)
        fields = self.photo_fields(self.o1, self.q(4), raw, id="p1")
        wrong = dict(fields, sha256="0" * 64)
        result = self.blob(wrong, raw)
        self.assertEqual(
            (result["state"], result["code"], result["message"]),
            ("rejected", "corrupt", "El archivo llegó dañado; se enviará de nuevo."),
        )
        self.assertFalse(self.q(4).photo_ids)
        self.assertFalse(self.kept(result))
        result = self.blob(fields, raw)
        self.assertEqual(result["state"], "applied", result)
        self.assertEqual(len(self.q(4).photo_ids), 1)
        self.assertEqual(result["data"]["attachment_id"], self.q(4).photo_ids.id)
        self.assertEqual(self.q(4).answer_origin, "phone")
        result = self.blob(fields, raw)
        self.assertEqual(result["state"], "duplicate")
        self.assertEqual(len(self.q(4).photo_ids), 1)

    def test_28_photo_that_is_not_one(self):
        """R19, R88: a PDF named like a photo is refused; the file is kept
        on the rejected change for the office."""
        self.answer_all(q3="Dañado")
        raw = pdf_bytes()
        result = self.blob(
            self.photo_fields(self.o1, self.q(4), raw, id="p-pdf"),
            raw,
            filename="filtro.jpg",
        )
        self.assertEqual(result["code"], "invalid_value")
        self.assertEqual(result["message"], "Solo se aceptan fotos JPEG, PNG o WebP.")
        self.assertFalse(self.q(4).photo_ids)
        kept = self.kept(result)
        self.assertEqual(kept.order_id, self.o1)
        self.assertEqual(kept.attachment_ids.raw, raw)
        self.assertEqual(kept.attachment_ids.mimetype, "application/pdf")
        self.assertIn(kept, self.o1.fsm_day_unapplied_change_ids)
        # A page posing as a photo is kept as plain text, never served as a
        # page.
        page = b"<html><body><script>alert(1)</script></body></html>"
        result = self.blob(
            self.photo_fields(self.o1, self.q(4), page, id="p-html"),
            page,
            filename="filtro.jpg",
        )
        self.assertEqual(result["code"], "invalid_value")
        self.assertEqual(self.kept(result).attachment_ids.mimetype, "text/plain")

    def test_28_photo_removed(self):
        """R52, section R: a photo is removed by attachment id or by the id
        of the change that sent it."""
        self.answer_all(q3="Dañado")
        raw = jpeg_bytes()
        first = self.blob(self.photo_fields(self.o1, self.q(4), raw, id="p1"), raw)
        second = self.blob(self.photo_fields(self.o1, self.q(4), raw, id="p2"), raw)
        self.assertEqual(len(self.q(4).photo_ids), 2)
        results = self.results(
            self.sync(
                [
                    self.change(
                        "photo_remove",
                        self.o1,
                        {"line_id": self.q(4).id, "photo": "p1"},
                        id="r1",
                    ),
                    self.change(
                        "photo_remove",
                        self.o1,
                        {
                            "line_id": self.q(4).id,
                            "photo": second["data"]["attachment_id"],
                        },
                        id="r2",
                    ),
                ]
            )
        )
        self.assertTrue(results["r1"]["data"]["removed"])
        self.assertTrue(results["r2"]["data"]["removed"])
        self.assertFalse(self.q(4).photo_ids)
        self.assertFalse(
            self.env["ir.attachment"].search(
                [("id", "=", first["data"]["attachment_id"])]
            )
        )

    def test_36_office_changed_first(self):
        """Test 36 (R56, R101): the phone's answer wins and the office's
        value is posted; notes become escaped paragraphs."""
        self.q(2).with_user(self.user_marta).write(
            {"value_number": 250, "value_number_set": True}
        )
        self.assertEqual(self.q(2).version, 1)
        result = self.sync_one(self.answer(self.o1, self.q(2), 245.5, base_version=0))
        self.assertEqual(result["state"], "applied")
        self.assertEqual(self.q(2).value_number, 245.5)
        bodies = self.o1.message_ids.mapped("body")
        self.assertTrue(
            any(
                "La respuesta de Presión de refrigerante se cambió desde el "
                "teléfono; antes la oficina había puesto: 250.0 psi." in str(body)
                for body in bodies
            ),
            bodies,
        )
        self.assertEqual(
            self.o1.worksheet_log_ids.mapped("new_value"), ["245.5 psi", "250.0 psi"]
        )
        result = self.sync_one(
            self.change(
                "notes", self.o1, {"text": "Se limpió el filtro.\nTodo <b>bien</b>."}
            )
        )
        self.assertEqual(result["state"], "applied")
        self.assertEqual(
            str(self.o1.resolution),
            "<p>Se limpió el filtro.</p><p>Todo &lt;b&gt;bien&lt;/b&gt;.</p>",
        )

    def test_36_office_notes_kept(self):
        """R101: notes the office wrote are posted before the phone's
        replace them."""
        self.o1.with_user(self.user_marta).resolution = "<p>Nota de la oficina</p>"
        self.sync_one(self.change("notes", self.o1, {"text": "Nota del técnico"}))
        self.assertEqual(str(self.o1.resolution), "<p>Nota del técnico</p>")
        self.assertTrue(
            any(
                "Nota de la oficina" in str(body)
                for body in self.o1.message_ids.mapped("body")
            )
        )
        result = self.sync_one(self.change("notes", self.o1, {"text": "x" * 5001}))
        self.assertEqual(result["code"], "invalid_value")

    def test_37_reassigned_while_offline(self):
        """Test 37 (R87, R88, R101-R103): a change on an order that was
        given to someone else is kept for the office, who resolves it with
        a note."""
        self.o2.person_id = self.p_luis
        result = self.sync_one(self.answer(self.o2, self.q(1, self.o2), "yes"))
        self.assertEqual(
            (result["state"], result["code"], result["message"]),
            ("rejected", "not_own_order", "Esta orden no está asignada a usted."),
        )
        kept = self.kept(result)
        self.assertEqual(kept.state, "rejected")
        self.assertEqual(json.loads(kept.payload)["value"], "yes")
        self.assertEqual(kept.order_id, self.o2)
        self.assertIn("¿El equipo enciende?", kept.value_text)
        self.assertFalse(self.q(1, self.o2).value_yes_no)
        office = self.o2.with_user(self.user_marta)
        self.assertEqual(office.fsm_day_unapplied_change_ids, kept)
        self.assertEqual(
            self.env["fsm.order"]
            .with_user(self.user_marta)
            .search([("fsm_day_has_unapplied", "=", True)]),
            self.o2,
        )
        Wizard = self.env["fsm.day.change.resolve"].with_user(self.user_marta)
        with self.assertRaises(ValidationError):
            kept.with_user(self.user_marta)._fsm_day_resolve("  ")
        with self.assertRaises(ValidationError):
            Wizard.create(
                {"change_ids": [(6, 0, kept.ids)], "note": " "}
            ).action_resolve()
        Wizard.create(
            {"change_ids": [(6, 0, kept.ids)], "note": "Se pasó a Luis"}
        ).action_resolve()
        self.assertTrue(kept.resolved)
        self.assertEqual(kept.resolved_by, self.user_marta)
        self.assertEqual(kept.resolution_note, "Se pasó a Luis")
        self.assertFalse(office.fsm_day_unapplied_change_ids)
        self.assertFalse(
            self.env["fsm.order"].search([("fsm_day_has_unapplied", "=", True)])
            & self.all_orders
        )

    def test_37_technician_cannot_resolve(self):
        """R88: only the office marks a change as resolved."""
        self.o2.person_id = self.p_luis
        result = self.sync_one(self.answer(self.o2, self.q(1, self.o2), "yes"))
        kept = self.kept(result)
        with self.assertRaises(Exception):  # noqa: B017 - access or rule error
            kept.with_user(self.user_ana)._fsm_day_resolve("Listo")
        self.assertFalse(kept.resolved)

    def test_38_closed_and_replaced(self):
        """Test 38 (R87): a cancelled order and a line of another
        worksheet."""
        o8_line = self.q(1, self.o8)
        result = self.sync_one(self.answer(self.o8, o8_line, "yes"))
        self.assertEqual(
            (result["code"], result["message"]),
            ("order_closed", "La orden ya está cerrada o cancelada."),
        )
        wt2_line = self.line(self.o4, "¿Tiene conexión a tierra?")
        result = self.sync_one(self.answer(self.o1, wt2_line, "yes"))
        self.assertEqual(
            (result["code"], result["message"]),
            (
                "unknown_line",
                "La hoja de trabajo de esta orden cambió; esta respuesta ya no "
                "tiene pregunta.",
            ),
        )
        self.assertFalse(wt2_line.value_yes_no)

    def test_38_other_technicians_order_by_id(self):
        """R39: guessing another technician's order id gets nothing done,
        and the office sees the attempt; an id that does not exist too."""
        result = self.sync_one(self.answer(self.o3, self.q(1, self.o3), "yes"))
        self.assertEqual(result["code"], "not_own_order")
        self.assertFalse(self.q(1, self.o3).value_yes_no)
        self.assertEqual(self.kept(result).order_id, self.o3)
        missing = self.sync_one(self.change("notes", 987654321, {"text": "x"}))
        self.assertEqual(missing["code"], "not_own_order")
        self.assertEqual(self.kept(missing).order_ref, 987654321)
        self.assertFalse(self.kept(missing).order_id)
        for kind in ("timer_start", "complete", "material_add"):
            result = self.sync_one(self.change(kind, self.o3))
            self.assertEqual(result["code"], "not_own_order", kind)
        self.assertFalse(self.o3.fsm_day_interval_ids)
        self.assertFalse(self.o3.is_closed)

    def test_43_session_expired(self):
        """Test 43 (R89): without a session, Community's session-expired
        error, and nothing is stored."""
        self.login(self.user_ana)
        self.logout()
        self._login = None
        response = self.url_open(
            "/mi-dia/api/sync",
            json={
                "jsonrpc": "2.0",
                "method": "call",
                "id": 1,
                "params": {
                    "device_id": DEVICE,
                    "device_time": "2027-03-15T12:00:00Z",
                    "changes": [self.answer(self.o1, self.q(1), "yes", id="late")],
                },
            },
        )
        body = response.json()
        self.assertEqual(body["error"]["code"], 100)
        self.assertEqual(
            body["error"]["data"]["name"], "odoo.http.SessionExpiredException"
        )
        self.assertFalse(self.q(1).value_yes_no)
        self.assertFalse(
            self.env["fsm.day.change"].search([("client_id", "=", "late")])
        )

    def test_44_blob_for_another_order(self):
        """Test 44 (R39): a photo for someone else's order is kept as
        rejected, with no photo on that order."""
        raw = jpeg_bytes()
        line = self.q(4, self.o3)
        result = self.blob(self.photo_fields(self.o3, line, raw), raw)
        self.assertEqual(result["code"], "not_own_order")
        self.assertFalse(line.photo_ids)
        kept = self.kept(result)
        self.assertEqual(kept.state, "rejected")
        self.assertEqual(kept.kind, "photo")
        self.assertEqual(kept.order_id, self.o3)

    def test_45_too_large(self):
        """Test 45 (R87): a blob over 10 MB is refused and its file is not
        kept; the office still sees that it came."""
        self.answer_all(q3="Dañado")
        # Photo-like bytes (werkzeug 2.0 keeps a run without line breaks
        # in memory and refuses it with its own 413 before our code runs).
        raw = jpeg_bytes() + random.Random(45).randbytes(11 * 1024 * 1024)
        result = self.blob(
            self.photo_fields(self.o1, self.q(4), raw, sha256=sha256(raw)), raw
        )
        self.assertEqual(
            (result["state"], result["code"], result["message"]),
            ("rejected", "too_large", "El archivo es demasiado grande."),
        )
        self.assertFalse(self.q(4).photo_ids)
        kept = self.kept(result)
        self.assertEqual(kept.code, "too_large")
        self.assertFalse(kept.attachment_ids)

    def test_95_pending_reported(self):
        """R95: the phone's report is kept per device and order."""
        self.sync(
            [],
            pending={
                "total": 3,
                "orders": [
                    {
                        "order_id": self.o1.id,
                        "count": 3,
                        "oldest": "2027-03-15T11:42:00Z",
                    },
                    {"order_id": "nada", "count": 1},
                    {"order_id": 987654321, "count": 2},
                ],
            },
        )
        device = self.env["fsm.day.device"].search([("user_id", "=", self.user_ana.id)])
        self.assertEqual(device.device_id, DEVICE)
        self.assertEqual(device.pending_count, 3)
        self.assertEqual(device.app_version, "19.0.1.0.0")
        self.assertEqual(device.pending_order_ids.order_id, self.o1)
        self.sync([])
        self.assertEqual(device.pending_order_ids.pending_count, 0)
