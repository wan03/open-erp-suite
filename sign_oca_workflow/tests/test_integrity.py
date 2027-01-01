# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Signing, fingerprints, integrity and write protection (I1): tests 27-30, 50."""

import base64
import hashlib

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import freeze_time, tagged

from .common import SEND_AT, SignWorkflowCommon, make_pdf, sha256


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestIntegrity(SignWorkflowCommon):
    def test_27_fingerprints_at_signature(self):
        """R54 (test 27): before and after fingerprints; the `signed` event keeps
        the field names and the SHA-256 of the values, not the values."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.sign_by_method(p1)
        new_data = base64.b64decode(q1.data)
        self.assertEqual(p1.sha256_before, self.h0)
        self.assertEqual(p1.sha256_after, sha256(new_data))
        self.assertEqual(q1.current_sha256, p1.sha256_after)
        self.assertEqual(p1.workflow_state, "signed")
        signed = self.events(q1, "signed")
        self.assertEqual(len(signed), 1)
        self.assertEqual(signed.signer_key, "S1")
        data = self.event_data(signed)
        self.assertEqual(data["sha256_before"], self.h0)
        self.assertEqual(data["sha256_after"], p1.sha256_after)
        self.assertEqual(signed.doc_sha256, p1.sha256_after)
        text_hash = hashlib.sha256(b"Cliente Ficticio SRL").hexdigest()
        self.assertIn(text_hash, [f["value_sha256"] for f in data["fields"]])
        self.assertIn("Text", [f["name"] for f in data["fields"]])
        self.assertNotIn("Cliente Ficticio SRL", signed.data)

    def test_28_sign_oca_fields_unchanged(self):
        """R55 (test 28): sign_oca's SHA-1 and inalterability hash still written."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.sign_by_method(p1)
        self.assertEqual(
            p1.signature_hash, hashlib.sha1(base64.b64decode(q1.data)).hexdigest()
        )
        self.assertEqual(len(p1.signature_hash), 40)
        self.assertTrue(p1.inalterable_hash)

    def test_29_document_changed_outside(self):
        """R56 (test 29): a PDF changed behind the process cannot be signed; the
        request is flagged and the responsible gets an activity."""
        q1 = self.make_q1()
        self.send(q1)
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .search(
                [
                    ("res_model", "=", "sign.oca.request"),
                    ("res_id", "=", q1.id),
                    ("res_field", "=", "data"),
                ]
            )
        )
        other = make_pdf("Otro contrato")
        attachment.write({"raw": other})
        q1.invalidate_recordset()
        p1 = self.prepare_signer(self.signer(q1, self.p1))
        message = self.acting(p1)._sign_workflow_sign_gate()
        self.assertEqual(
            message,
            "El documento cambió después de enviarse y no se puede firmar. Avisamos a "
            "Firmas de Prueba SRL.",
        )
        failure = self.events(q1, "integrity_failure")
        self.assertEqual(len(failure), 1)
        data = self.event_data(failure)
        self.assertEqual(data["expected_sha256"], self.h0)
        self.assertEqual(data["found_sha256"], sha256(other))
        self.assertTrue(q1.integrity_alert)
        self.assertEqual(q1.state, "0_sent")
        self.assertTrue(
            q1.activity_ids.filtered(lambda a: a.user_id == self.u1),
        )
        with self.assertRaises(ValidationError):
            self.sign_by_method(p1)
        self.assertFalse(p1.signed_on)

    def test_30_write_protection(self):
        """R57 (test 30): the sent document, its signers and their order are
        frozen."""
        q1 = self.make_q1()
        self.send(q1)
        message = "No se puede modificar un documento ya enviado a firmar."
        with self.assertRaises(UserError) as error:
            self.es(q1).with_user(self.u1).write({"data": base64.b64encode(b"%PDF")})
        self.assertEqual(str(error.exception), message)
        with self.assertRaises(UserError) as error:
            self.es(q1).with_user(self.u1).write(
                {
                    "signer_ids": [
                        Command.create(
                            {"partner_id": self.p3.id, "role_id": self.role_cliente.id}
                        )
                    ]
                }
            )
        self.assertEqual(str(error.exception), message)
        p1 = self.signer(q1, self.p1)
        with self.assertRaises(UserError) as error:
            self.es(p1).with_user(self.u1).write({"partner_id": self.p3.id})
        self.assertEqual(str(error.exception), message)
        with self.assertRaises(UserError):
            self.es(p1).with_user(self.u1).unlink()
        with self.assertRaises(UserError):
            self.es(q1).with_user(self.u1).write({"original_sha256": "0" * 64})
        # Draft requests stay editable.
        q2 = self.make_q2()
        q2.with_user(self.u1).write({"name": "Otro nombre"})
        self.signer(q2, self.p1).with_user(self.u1).write({"partner_id": self.p4.id})

    def test_50_only_the_signer_signs(self):
        """R51 step 1, R98 (test 50): a user who follows the request cannot sign in
        the customer's place by RPC."""
        q1 = self.make_q1()
        q1.message_subscribe(partner_ids=self.u3.partner_id.ids)
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        p1 = self.prepare_signer(p1)
        with self.assertRaises(ValidationError) as error:
            self.es(p1).with_user(self.u3).action_sign(self.items_for(p1))
        self.assertEqual(
            str(error.exception), "Solo el firmante puede firmar este documento."
        )
        self.assertFalse(p1.signed_on)
        # The signer's own user may (sign_oca's back-end signing).
        q2 = self.make_q2()
        self.send(q2)
        p2 = self.signer(q2, self.p1)
        p2 = self.prepare_signer(p2)
        p2.with_user(self.u4).sudo().action_sign(self.items_for(p2))
        self.assertTrue(p2.signed_on)

    def test_54_closed_requests_cannot_be_signed(self):
        """R7, R51 step 2: no signature on a closed request."""
        q2 = self.make_q2()
        self.send(q2)
        p1 = self.signer(q2, self.p1)
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE sign_oca_request SET state = '3_cancel' WHERE id = %s", [q2.id]
        )
        self.env.invalidate_all()
        with self.assertRaises(ValidationError) as error:
            self.sign_by_method(self.es(p1))
        self.assertEqual(str(error.exception), "Esta solicitud ya no se puede firmar.")
