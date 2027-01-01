# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Sending from a record (I1 generic part): roles, the signature page, the
change watch and the completion hook (R115-R121). The quotation and contract
modules (I6, I7) test them on their own models."""

import base64
import io
import json
from unittest.mock import patch

from odoo import Command
from odoo.tests import freeze_time, tagged
from odoo.tools.pdf import PdfReader

from .common import SEND_AT, SignWorkflowCommon, make_pdf


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestSource(SignWorkflowCommon):
    def test_r118_roles(self):
        """R118: the roles «Cliente» and «Empresa» ship with an empty policy."""
        self.assertEqual(self.role_cliente.name, "Cliente")
        self.assertEqual(self.role_empresa.name, "Empresa")
        self.assertEqual(self.role_cliente.partner_selection_policy, "empty")

    def test_r117_signature_pages(self):
        """R117: the record's PDF followed by «Página de firmas» pages, four blocks
        per page, a required signature and an optional «Nombre y cargo» field per
        signer, in step order."""
        base = make_pdf("Documento base", pages=2)
        Role = self.env["sign.oca.role"]
        roles = [self.role_cliente, self.role_empresa] + [
            Role.create({"name": f"Testigo {n}"}) for n in (1, 2, 3)
        ]
        people = [(self.p1, 1), (self.p3, 1), (self.p4, 2), (self.p2, 3), (self.p5, 2)]
        lines = [
            {"role": role, "partner": partner, "step": step}
            for role, (partner, step) in zip(roles, people, strict=True)
        ]
        Request = self.env["sign.oca.request"]
        pdf, items = self.es(Request)._sign_workflow_signature_pages(
            base, lines, "Presupuesto S00001", "S00001", "01/03/2027"
        )
        reader = PdfReader(io.BytesIO(pdf))
        self.assertEqual(len(reader.pages), 4)
        page = reader.pages[2]
        # PyPDF2 or pypdf, whichever Odoo uses
        text = (getattr(page, "extract_text", None) or page.extractText)()
        self.assertIn("Página de firmas de Presupuesto S00001", text)
        self.assertIn("S00001", text)
        self.assertIn("01/03/2027", text)
        self.assertIn("Cliente Ficticio SRL", text)
        signatures = [i for i in items.values() if i["field_type"] == "signature"]
        texts = [i for i in items.values() if i["field_type"] == "text"]
        self.assertEqual(len(signatures), 5)
        self.assertEqual(len(texts), 5)
        self.assertTrue(all(i["required"] for i in signatures))
        self.assertFalse(any(i["required"] for i in texts))
        self.assertTrue(all(i["default_value"] == "name" for i in texts))
        self.assertEqual({i["page"] for i in signatures}, {3, 4})
        # Step order: the step-3 signer (P2, fourth role) has the last block.
        last = max(signatures, key=lambda i: (i["page"], i["position_y"]))
        self.assertEqual(last["role_id"], roles[3].id)
        # A signature field is 60 mm x 20 mm on a Letter page.
        width_mm = last["width"] / 100 * 612 / 72 * 25.4
        height_mm = last["height"] / 100 * 792 / 72 * 25.4
        self.assertAlmostEqual(width_mm, 60, delta=0.5)
        self.assertAlmostEqual(height_mm, 20, delta=0.5)

    def test_r119_source_changed_cancels(self):
        """R119: a watched change of the source record cancels its sent request
        with the reason, and tells the user."""
        q2 = self.make_q2(record_ref=f"res.partner,{self.p4.id}")
        self.send(q2)
        Request = self.env["sign.oca.request"]
        cancelled = Request.with_user(self.u1)._sign_workflow_source_changed(self.p4)
        self.assertEqual(cancelled, q2)
        self.assertEqual(q2.state, "3_cancel")
        event = self.events(q2, "cancelled")
        self.assertEqual(
            json.loads(event.data)["reason"],
            "El documento de origen cambió después de enviarse a firmar.",
        )

    def test_r121_completion_hook(self):
        """R121: the source record's hook runs after completion and is recorded; a
        failing hook does not undo the completion and gives an activity."""
        Partner = self.env.registry["res.partner"]
        with patch.object(
            Partner,
            "_sign_workflow_on_completed",
            create=True,
            return_value={"confirmed": True},
        ):
            q2 = self.make_q2(record_ref=f"res.partner,{self.p4.id}")
            self.send(q2)
            self.sign_all(q2)
        self.assertEqual(q2.state, "2_signed")
        data = json.loads(self.events(q2, "source_updated").data)
        self.assertEqual(data, {"model": "res.partner", "confirmed": True})
        with patch.object(
            Partner,
            "_sign_workflow_on_completed",
            create=True,
            side_effect=ValueError("Fallo de prueba"),
        ):
            q3 = self.make_q2(record_ref=f"res.partner,{self.p4.id}")
            self.send(q3)
            self.sign_all(q3)
        self.assertEqual(q3.state, "2_signed")
        data = json.loads(self.events(q3, "source_updated").data)
        self.assertEqual(data["model"], "res.partner")
        self.assertIn("Fallo de prueba", data["error"])
        activity = q3.activity_ids.filtered(lambda a: a.user_id == self.u1)
        self.assertEqual(
            activity.summary,
            "No se pudo actualizar Acuerdo de grupo después de la firma",
        )

    def test_r116_send_wizard_from_template(self):
        """R116: the wizard sends a request from a template of the record's model,
        with the record as source."""
        self.t1.model_id = self.env["ir.model"]._get("res.partner")
        wizard = (
            self.env["sign.oca.workflow.send"]
            .with_user(self.u1)
            .with_context(active_model="res.partner", active_id=self.p4.id)
            .create(
                {
                    "document": "template",
                    "template_id": self.t1.id,
                    "line_ids": [
                        Command.create(
                            {
                                "role_id": self.role_cliente.id,
                                "partner_id": self.p1.id,
                                "step": 1,
                                "otp_channel": "none",
                            }
                        ),
                        Command.create(
                            {
                                "role_id": self.role_empresa.id,
                                "partner_id": self.p2.id,
                                "step": 2,
                                "otp_channel": "none",
                            }
                        ),
                    ],
                }
            )
        )
        action = wizard.action_send()
        request = self.env["sign.oca.request"].browse(action["res_id"])
        self.assertEqual(request.state, "0_sent")
        self.assertEqual(request.record_ref, self.p4)
        self.assertEqual(base64.b64decode(request.original_data), self.pdf0)
