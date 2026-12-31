# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Refusing, replacing a signer and cancelling (I2): tests 42-47."""

from odoo.exceptions import UserError, ValidationError
from odoo.tests import freeze_time, tagged

from .common import LANG, SEND_AT
from .test_flow import FlowCommon, mails_to


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestRefuseReplaceCancel(FlowCommon):
    def refuse(self, signer, reason):
        prepared = self.prepare_signer(signer)
        return prepared._sign_workflow_as_signer().action_sign_workflow_refuse(reason)

    def replace(self, signer, partner, reason, channel=None, user=None):
        values = {"signer_id": signer.id, "partner_id": partner.id, "reason": reason}
        if channel:
            values["otp_channel"] = channel
        wizard = (
            self.env["sign.oca.workflow.replace"]
            .with_user(user or self.u1)
            .with_context(lang=LANG)
            .create(values)
        )
        return wizard.action_apply()

    def test_42_refuse(self):
        """R61 (test 42): refusing closes the request, keeps the reason, tells the
        responsible and nobody who was waiting."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        with self.assertRaises(ValidationError) as error:
            self.refuse(self.es(p1), " a ")
        self.assertEqual(
            str(error.exception),
            "El motivo debe tener entre 3 y 1000 caracteres.",
        )
        self.assertEqual(p1.workflow_state, "invited")
        with self.mock_mail_gateway():
            self.refuse(p1, "  Los montos no coinciden ")
            self.env["mail.mail"].sudo().process_email_queue()
        self.assertEqual(q1.state, "4_refused")
        self.assertEqual(p1.workflow_state, "refused")
        self.assertEqual(p1.refusal_reason, "Los montos no coinciden")
        self.assertEqual(str(p1.refused_on), SEND_AT)
        event = self.events(q1, "refused")
        self.assertEqual(event.signer_key, "S1")
        self.assertEqual(self.event_data(event)["reason"], "Los montos no coinciden")
        to_u1 = mails_to(self._mails, "ana@example.com")
        self.assertEqual(len(to_u1), 1)
        self.assertEqual(
            to_u1[0]["subject"],
            "Firma rechazada: Contrato de servicios (FIRMA-2027-00001)",
        )
        self.assertIn("Cliente Ficticio SRL", to_u1[0]["body"])
        self.assertIn("Los montos no coinciden", to_u1[0]["body"])
        self.assertTrue(q1.activity_ids.filtered(lambda a: a.user_id == self.u1))
        self.assertFalse(mails_to(self._mails, "gerente@example.com"))
        self.assertTrue(q1.closed_on)
        page = self.get(self.page_url(p1))
        self.assertIn("Esta solicitud fue rechazada y quedó cerrada.", page.text)
        self.assertEqual(
            p1._sign_workflow_refused_message(),
            "Rechazó la firma. Avisamos a Firmas de Prueba SRL.",
        )
        # A refused request cannot be signed, refused again or cancelled.
        with self.assertRaises(ValidationError):
            self.sign_by_method(self.signer(q1, self.p2))
        with self.assertRaises(UserError):
            q1.with_user(self.u1).cancel(reason="Tarde")

    def test_43_refusal_notice_to_signers(self):
        """R61 (test 43): who had signed learns that the request is closed, without
        the reason or the name of who refused."""
        q2 = self.make_q2()
        self.send(q2)
        self.sign_by_method(self.signer(q2, self.p1))
        with self.mock_mail_gateway():
            self.refuse(self.signer(q2, self.p3), "No estoy de acuerdo")
            self.env["mail.mail"].sudo().process_email_queue()
        to_p1 = mails_to(self._mails, "cliente@example.com")
        self.assertEqual(len(to_p1), 1)
        self.assertIn(
            "La solicitud de firma FIRMA-2027-00001 quedó cerrada porque uno de los "
            "firmantes la rechazó.",
            to_p1[0]["body"],
        )
        self.assertNotIn("No estoy de acuerdo", to_p1[0]["body"])
        self.assertNotIn("Testigo Ficticio", to_p1[0]["body"])
        self.assertFalse(mails_to(self._mails, "gerente@example.com"))

    def test_44_replace(self):
        """R62, R63, R64, R66 (test 44): the old link dies, the new signer is
        invited, the old one told; the request completes with the active signers."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        old_token = p1.access_token
        with self.mock_mail_gateway():
            self.replace(p1, self.p4, "Cambio de representante")
            self.env["mail.mail"].sudo().process_email_queue()
        self.assertEqual(p1.workflow_state, "replaced")
        self.assertEqual(p1.replace_reason, "Cambio de representante")
        self.assertNotEqual(p1.access_token, old_token)
        p4 = self.signer(q1, self.p4)
        self.assertEqual(p1.replaced_by_id, p4)
        self.assertEqual(p4.replaces_id, p1)
        self.assertEqual(p4.workflow_key, "S3")
        self.assertEqual(p4.role_id, self.role_cliente)
        self.assertEqual(p4.sign_step, 1)
        self.assertEqual(p4.otp_channel, "email")
        self.assertEqual(p4.workflow_state, "invited")
        self.assertEqual(len(mails_to(self._mails, "reemplazo@example.com")), 1)
        to_p1 = mails_to(self._mails, "cliente@example.com")
        self.assertEqual(len(to_p1), 1)
        self.assertIn(
            "Ya no se necesita su firma en Contrato de servicios (FIRMA-2027-00001).",
            to_p1[0]["body"],
        )
        event = self.events(q1, "replaced")
        data = self.event_data(event)
        self.assertEqual((data["old"], data["new"]), ("S1", "S3"))
        self.assertEqual(data["reason"], "Cambio de representante")
        self.assert_not_valid(self.get(self.page_url(p1, old_token)))
        self.assert_not_valid(self.get(self.page_url(p1)))
        self.sign_by_method(p4)
        self.sign_by_method(self.signer(q1, self.p2))
        self.assertEqual(q1.state, "2_signed")
        self.assertFalse(p1.signed_on)

    def test_45_replace_rules(self):
        """R63 (test 45): another role is allowed; a contact without e-mail or the
        same contact with the same role is not."""
        q1 = self.make_q1()
        self.send(q1)
        p2 = self.signer(q1, self.p2)
        self.replace(p2, self.p1, "Firma el cliente también")
        self.assertEqual(p2.workflow_state, "replaced")
        new = self.signer(q1, self.p1, role=self.role_empresa)
        self.assertEqual(new.workflow_state, "waiting")
        self.assertEqual(new.otp_channel, "none")
        with self.assertRaises(UserError) as error:
            self.replace(self.es(new), self.p5, "Sin correo")
        self.assertEqual(
            str(error.exception),
            "El firmante Sin Correo Ficticio no tiene correo electrónico.",
        )
        with self.assertRaises(UserError) as error:
            self.replace(
                self.es(self.signer(q1, self.p1, self.role_cliente)), self.p1, "Igual"
            )
        self.assertEqual(str(error.exception), "Este contacto ya firma con ese rol.")
        self.sign_by_method(self.signer(q1, self.p1, self.role_cliente))
        with self.assertRaises(UserError):
            self.replace(self.signer(q1, self.p1, self.role_cliente), self.p3, "Tarde")

    def test_46_cancel(self):
        """R68, R69, R70 (test 46): cancelling with the reason in the notice; who
        signed or was invited is told, who was waiting is not.

        The spec's test 46 cancels Q1 after P1 signed and expects P2 to be waiting,
        but R18 invites P2 as soon as P1 signs; Q2 shows the three cases of R69."""
        q2 = self.make_q2()
        self.send(q2)
        self.sign_by_method(self.signer(q2, self.p1))
        self.env["mail.mail"].sudo().process_email_queue()
        wizard = (
            self.env["sign.oca.workflow.cancel"]
            .with_user(self.u1)
            .create(
                {
                    "request_id": q2.id,
                    "reason": "Error en el anexo",
                    "include_reason": True,
                }
            )
        )
        with self.mock_mail_gateway():
            wizard.action_apply()
            self.env["mail.mail"].sudo().process_email_queue()
        self.assertEqual(q2.state, "3_cancel")
        event = self.events(q2, "cancelled")
        self.assertEqual(self.event_data(event)["reason"], "Error en el anexo")
        self.assertEqual(self.event_data(event)["user"], "Ana Prueba")
        for address in ("cliente@example.com", "testigo@example.com"):
            mails = mails_to(self._mails, address)
            self.assertEqual(len(mails), 1, address)
            self.assertIn(
                "La solicitud de firma FIRMA-2027-00001 fue cancelada por Firmas de "
                "Prueba SRL.",
                mails[0]["body"],
            )
            self.assertIn("Error en el anexo", mails[0]["body"])
        self.assertFalse(mails_to(self._mails, "gerente@example.com"))
        page = self.get(self.page_url(self.signer(q2, self.p1)))
        self.assertIn(
            "Esta solicitud fue cancelada por Firmas de Prueba SRL.", page.text
        )
        q1 = self.make_q1()
        self.send(q1)
        self.sign_all(q1)
        self.assertEqual(q1.state, "2_signed")
        with self.assertRaises(UserError) as error:
            self.es(q1).with_user(self.u1).cancel(reason="Tarde")
        self.assertEqual(
            str(error.exception), "Una solicitud cerrada no se puede cancelar."
        )
        q3 = self.make_q2()
        self.send(q3)
        with self.assertRaises(UserError) as error:
            self.es(q3).with_user(self.u1).cancel()
        self.assertEqual(str(error.exception), "Indique el motivo de la cancelación.")

    def test_46b_cancel_without_the_reason(self):
        """R69: without «Incluir el motivo» the notice has no reason."""
        q1 = self.make_q1()
        self.send(q1)
        with self.mock_mail_gateway():
            q1.with_user(self.u1).cancel(reason="Motivo interno")
            self.env["mail.mail"].sudo().process_email_queue()
        to_p1 = mails_to(self._mails, "cliente@example.com")
        self.assertEqual(len(to_p1), 1)
        self.assertNotIn("Motivo interno", to_p1[0]["body"])

    def test_47_no_certificate_after_cancel(self):
        """R71 (test 47): no certificate for a cancelled request; the evidence
        report still lists every event."""
        q1 = self.make_q1()
        self.send(q1)
        self.sign_by_method(self.signer(q1, self.p1))
        q1.with_user(self.u1).cancel(reason="Error en el anexo")
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", "sign.oca.request"), ("res_id", "=", q1.id)]
        )
        self.assertFalse(attachments.filtered(lambda a: "Certificado" in a.name))
        html, _kind = (
            self.env["ir.actions.report"]
            .with_user(self.u1)
            ._render_qweb_html("sign_oca_workflow.report_evidence", q1.ids)
        )
        html = html.decode()
        for event in self.events(q1):
            self.assertIn(event.hash, html)
