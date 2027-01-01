# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Quotations (I6): acceptance tests 63 to 68 of specs/sign_oca_workflow.md."""

import base64
import io
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged
from odoo.tools.pdf import PdfReader

from odoo.addons.sign_oca_workflow.tests.common import SEND_AT
from odoo.addons.sign_oca_workflow.tests.test_completion import pdf_texts

from .common import SaleSignCommon

CHANGED = "El documento de origen cambió después de enviarse a firmar."
LATE = "La firma se completó después de la validez del presupuesto"


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestSaleSign(SaleSignCommon):
    def test_63_send_a_quotation(self):
        """R116, R117, R122, R125 (test 63): the wizard proposes the customer at
        step 1 with a code by e-mail and the quotation's validity as deadline;
        sending makes «Presupuesto <name>» from the quotation's report and one
        signature page, and marks the quotation sent."""
        so1 = self.make_so1()
        self.assertEqual(so1.state, "draft")
        self.assertTrue(so1.sign_workflow_can_send)
        wizard = self.wizard_for(so1)
        self.assertEqual(wizard.document, "record")
        self.assertEqual(len(wizard.line_ids), 1)
        line = wizard.line_ids
        self.assertEqual(line.role_id.name, "Cliente")
        self.assertEqual(line.partner_id, self.p1)
        self.assertEqual(line.step, 1)
        self.assertEqual(line.otp_channel, "email")
        self.assertEqual(wizard.expiry_date, date(2027, 3, 31))
        request = self.send_order(so1)
        self.assertEqual(request.state, "0_sent")
        self.assertEqual(request.name, f"Presupuesto {so1.name}")
        self.assertEqual(request.record_ref, so1)
        self.assertEqual(request.user_id, self.u3)
        self.assertEqual(request.expiry_date, date(2027, 3, 31))
        report_pdf, _type = (
            self.env["ir.actions.report"]
            .with_context(force_report_rendering=True)
            ._render_qweb_pdf("sale.action_report_saleorder", so1.ids)
        )
        report_pages = len(PdfReader(io.BytesIO(report_pdf)).pages)
        original = base64.b64decode(request.original_data)
        texts = pdf_texts(original)
        self.assertEqual(len(texts), report_pages + 1)
        self.assertIn(f"Página de firmas de Presupuesto {so1.name}", texts[-1])
        self.assertIn("Cliente Ficticio SRL", texts[-1])
        self.assertEqual(so1.state, "sent")
        so1.invalidate_recordset()
        self.assertEqual(so1.sign_workflow_request_count, 1)
        self.assertEqual(
            self.es(so1).sign_workflow_status, f"{request.workflow_ref} (Enviado)"
        )
        self.assertFalse(so1.sign_workflow_can_send)
        self.assertEqual(
            [m["email_to"] for m in self.sent_mails], [["cliente@example.com"]]
        )

    def test_63b_company_signs_too(self):
        """R122, Q6: with «La empresa también firma los presupuestos» the
        salesperson signs for the company at step 2, without code; without a
        validity date the deadline is the company's default (R20)."""
        self.company.sign_workflow_sale_company_signs = True
        so1 = self.make_so1(validity_date=False)
        wizard = self.wizard_for(so1)
        lines = wizard.line_ids.sorted("step")
        self.assertEqual(lines.mapped("role_id.name"), ["Cliente", "Empresa"])
        self.assertEqual(lines[1].partner_id, self.u3.partner_id)
        self.assertEqual(lines[1].step, 2)
        self.assertEqual(lines[1].otp_channel, "none")
        self.assertEqual(wizard.expiry_date, date(2027, 3, 31))

    def test_64_no_community_signature_while_sent(self):
        """R124 (test 64): while the request is sent, the portal does not ask for
        Community's signature; it does again once the request is closed."""
        so1 = self.make_so1()
        so1.require_signature = True
        self.assertTrue(so1._has_to_be_signed())
        request = self.send_order(so1)
        self.assertFalse(so1._has_to_be_signed())
        request.with_user(self.u3).cancel(reason="Prueba")
        self.assertTrue(so1._has_to_be_signed())

    def test_65_changed_quotation_cancels(self):
        """R119, R123 (test 65): changing the quantity while the request is sent
        cancels it with the reason; P1 is told with the reason."""
        so1 = self.make_so1()
        request = self.send_order(so1)
        line = so1.order_line
        with self.mock_mail_gateway():
            so1.with_user(self.u3).write(
                {"order_line": [Command.update(line.id, {"product_uom_qty": 2})]}
            )
            self.env["mail.mail"].sudo().process_email_queue()
            mails = list(self._mails)
        self.assertEqual(request.state, "3_cancel")
        self.assertEqual(request.cancel_reason, CHANGED)
        notices = [m for m in mails if m["email_to"] == ["cliente@example.com"]]
        self.assertEqual(len(notices), 1)
        self.assertIn(CHANGED, notices[0]["body"])
        self.assertIn(
            f"La solicitud de firma {request.workflow_ref} fue cancelada",
            notices[0]["body"],
        )
        # The quotation can be sent again, as it is now.
        self.assertTrue(so1.sign_workflow_can_send)
        again = self.send_order(so1)
        self.assertEqual(again.state, "0_sent")

    def test_66_signed_and_confirmed(self):
        """R126, R127 (test 66): P1 signs; the order gets the signer's name, time
        and image, a note with the final document and the certificate, and is
        confirmed."""
        so1 = self.make_so1()
        request = self.send_order(so1)
        self.sign_request(request)
        self.assertEqual(request.state, "2_signed")
        p1 = self.signer(request, self.p1)
        self.assertEqual(so1.signed_by, "Cliente Ficticio SRL")
        self.assertEqual(so1.signed_on, p1.signed_on)
        self.assertTrue(so1.signature)
        self.assertEqual(self.image_size(so1.signature), (40, 16))
        self.assertEqual(so1.state, "sale")
        note = self.signed_notes(so1)
        self.assertEqual(len(note), 1)
        self.assertIn(
            f"Presupuesto firmado electrónicamente ({request.workflow_ref}).",
            note.body,
        )
        self.assertEqual(
            sorted(note.attachment_ids.mapped("name")),
            sorted(
                [
                    f"Certificado {request.workflow_ref}.pdf",
                    request._sign_workflow_final_filename(),
                ]
            ),
        )
        final = note.attachment_ids.filtered(lambda a: "Certificado" not in a.name)
        self.assertEqual(final.raw, base64.b64decode(request.data))
        self.assertEqual(
            self.source_data(request), {"model": "sale.order", "confirmed": True}
        )
        so1.invalidate_recordset()
        self.assertEqual(
            self.es(so1).sign_workflow_status, f"{request.workflow_ref} (Firmado)"
        )

    def test_67_signed_after_validity(self):
        """R127 (test 67): signing completes on 2027-04-02, after the validity of
        2027-03-31 (no request deadline): the order is not confirmed and U3 gets
        an activity."""
        so1 = self.make_so1()
        request = self.send_order(so1, expiry_date=False)
        self.assertFalse(request.expiry_date)
        with freeze_time("2027-04-02 15:00:00"):
            self.sign_request(request)
        self.assertEqual(request.state, "2_signed")
        self.assertEqual(so1.signed_by, "Cliente Ficticio SRL")
        self.assertEqual(so1.state, "sent")
        activity = so1.activity_ids.filtered(lambda a: a.summary == LATE)
        self.assertEqual(activity.user_id, self.u3)
        data = self.source_data(request)
        self.assertFalse(data["confirmed"])
        self.assertEqual(data["not_confirmed_because"], "validity")

    def test_68_not_on_invoices(self):
        """R112, R120 (test 68): no «Enviar a firmar» on invoices, and a request
        whose source is an invoice cannot be sent."""
        arch = self.env["account.move"].get_view(view_type="form")["arch"]
        self.assertNotIn("action_sign_workflow_send", arch)
        self.assertNotIn(
            "sign.oca.workflow.source.mixin", self.env["account.move"]._inherit
        )
        journal = self.env["account.journal"].search(
            [("type", "=", "sale"), ("company_id", "=", self.company.id)], limit=1
        )
        if not journal:
            journal = self.env["account.journal"].create(
                {"name": "Ventas de prueba", "type": "sale", "code": "VPRB"}
            )
        invoice = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.p1.id,
                "journal_id": journal.id,
            }
        )
        q2 = self.make_q2(record_ref=f"account.move,{invoice.id}")
        with self.assertRaisesRegex(
            UserError,
            "Los comprobantes fiscales electrónicos se firman con el certificado "
            "digital de la empresa, no con este proceso.",
        ):
            q2.with_user(self.u1).sudo(False).with_context(lang="es_DO").action_send()
