# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Setup gate, sending, legal choices and retention (I1): tests 1-3, 54-57."""

import base64
from datetime import datetime
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import freeze_time, tagged

from .common import LANG, SEND_AT, SignWorkflowCommon


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestSetup(SignWorkflowCommon):
    def test_01_setup_gate(self):
        """R3 (test 1): no sending without the legal choices, an active Spanish
        consent text, an e-mail for every signer and no duplicate signer."""
        self.company.sudo().write({"sign_workflow_agreement_basis": False})
        q1 = self.make_q1()
        with self.assertRaises(UserError) as error:
            self.send(self.es(q1))
        self.assertEqual(
            str(error.exception),
            "Antes de enviar documentos a firmar, un administrador de firmas debe "
            "elegir los ajustes legales en Ajustes > Firma electrónica.",
        )
        self.assertEqual(q1.state, "1_draft")
        self.assertFalse(q1.evidence_event_ids)
        self.company.sudo().write({"sign_workflow_agreement_basis": "in_flow"})
        # No active Spanish consent text (written in SQL: nobody can retire it).
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE sign_oca_consent_text SET state = 'retired' WHERE company_id = %s "
            "AND state = 'active' RETURNING id",
            [self.company.id],
        )
        active_ids = [row[0] for row in self.env.cr.fetchall()]
        self.env.invalidate_all()
        with self.assertRaises(UserError) as error:
            self.send(self.es(q1))
        self.assertEqual(
            str(error.exception),
            "Active un texto de consentimiento en español antes de enviar documentos "
            "a firmar.",
        )
        self.env.cr.execute(
            "UPDATE sign_oca_consent_text SET state = 'active' WHERE id IN %s",
            [tuple(active_ids)],
        )
        self.env.invalidate_all()
        q1.signer_ids.filtered(lambda s: s.partner_id == self.p2).partner_id = self.p5
        with self.assertRaises(UserError) as error:
            self.send(self.es(q1))
        self.assertEqual(
            str(error.exception),
            "El firmante Sin Correo Ficticio no tiene correo electrónico.",
        )
        q1.signer_ids.filtered(lambda s: s.partner_id == self.p5).write(
            {"partner_id": self.p1.id, "role_id": self.role_cliente.id}
        )
        with self.assertRaises(UserError) as error:
            self.send(self.es(q1))
        self.assertEqual(
            str(error.exception),
            "Cliente Ficticio SRL aparece dos veces con el mismo rol.",
        )
        self.assertEqual(q1.state, "1_draft")

    def test_r50_channel_in_the_sentence(self):
        """R50 (#311): the refusal names the channel by its short name
        («correo electrónico»), not by its label («Por correo electrónico»), which
        stays as it is."""
        q1 = self.make_q1()
        Signer = type(self.env["sign.oca.request.signer"])
        with (
            patch.object(
                Signer,
                "_sign_workflow_channel_available_email",
                lambda signer: "motivo de prueba",
            ),
            self.assertRaises(UserError) as error,
        ):
            self.send(self.es(q1))
        self.assertEqual(
            str(error.exception),
            "No se puede enviar el código a Cliente Ficticio SRL por correo "
            "electrónico: motivo de prueba.",
        )
        self.assertEqual(q1.state, "1_draft")
        signer = self.es(self.signer(q1, self.p1))
        self.assertEqual(signer.otp_channel, "email")
        label = signer._sign_workflow_channel_label()
        self.assertEqual(label, "Por correo electrónico")

    def test_02_send_reference_original_fingerprints(self):
        """R1, R8, R16, R17, R52, R53 (test 2): the reference, the original and its
        fingerprint, the `sent` event and the invitation with its Message-Id."""
        q1 = self.make_q1()
        with self.mock_mail_gateway():
            self.send(q1)
            self.env["mail.mail"].sudo().process_email_queue()
        self.assertEqual(q1.state, "0_sent")
        self.assertTrue(q1.workflow_enabled)
        self.assertEqual(q1.workflow_ref, "FIRMA-2027-00001")
        self.assertEqual(q1.original_sha256, self.h0)
        self.assertEqual(q1.current_sha256, self.h0)
        self.assertEqual(base64.b64decode(q1.original_data), self.pdf0)
        self.assertEqual(q1.original_filename, "contrato.pdf")
        p1 = self.signer(q1, self.p1)
        self.assertEqual(p1.workflow_state, "invited")
        self.assertEqual(p1.workflow_key, "S1")
        self.assertEqual(self.signer(q1, self.p2).workflow_key, "S2")
        to_p1 = [m for m in self._mails if m["email_to"] == ["cliente@example.com"]]
        self.assertEqual(len(to_p1), 1)
        mail = to_p1[0]
        self.assertEqual(
            mail["subject"],
            "Documento para firmar: Contrato de servicios (FIRMA-2027-00001)",
        )
        self.assertIn(self.h0, mail["body"])
        self.assertIn("Revisar y firmar", mail["body"])
        self.assertIn(p1.access_url, mail["body"])
        events = self.events(q1)
        self.assertEqual(events[0].seq, 1)
        self.assertEqual(events[0].type, "sent")
        self.assertEqual(events[0].doc_sha256, self.h0)
        self.assertEqual(events[0].actor, "user:Ana Prueba")
        self.assertFalse(events[0].signer_key)
        invited = events.filtered(
            lambda e: e.type == "invited" and e.signer_key == "S1"
        )
        self.assertEqual(invited.seq, 2)
        data = self.event_data(invited)
        self.assertEqual(data["to"], "cliente@example.com")
        self.assertEqual(data["message_id"], mail["message_id"])
        # Not posted on the request's chatter.
        self.assertFalse(
            q1.message_ids.filtered(lambda m: "Revisar y firmar" in (m.body or ""))
        )

    def test_02b_reference_per_company_and_year(self):
        """R8: one sequence per company; the year is the sending date's."""
        q2 = self.make_q2()
        self.send(q2)
        self.assertEqual(q2.workflow_ref, "FIRMA-2027-00001")
        q1 = self.make_q1()
        self.send(q1)
        self.assertEqual(q1.workflow_ref, "FIRMA-2027-00002")
        c2 = self._make_company_c2()
        self._setup_legal_choices(c2)
        self.u1.sudo().write({"company_ids": [Command.link(c2.id)]})
        q3 = self.make_q2(company_id=c2.id)
        self.send(q3.with_company(c2))
        self.assertEqual(q3.workflow_ref, "FIRMA-2027-00001")

    def test_03_existing_requests(self):
        """R2 (test 3): a request sent before installation keeps sign_oca's
        behaviour: signed without consent or code, no evidence event."""
        q2 = self.make_q2()
        for signer in q2.signer_ids:
            signer._portal_ensure_token()
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE sign_oca_request SET workflow_enabled = FALSE, state = '0_sent' "
            "WHERE id = %s",
            [q2.id],
        )
        self.env.invalidate_all()
        p1 = self.signer(q2, self.p1)
        p1._sign_workflow_as_signer().action_sign(self.items_for(p1))
        self.assertTrue(p1.signed_on)
        self.assertFalse(q2.evidence_event_ids)
        self.assertFalse(p1.sha256_after)

    # Legal choices --------------------------------------------------------------
    def test_54_decisions(self):
        """R106, R107 (test 54): every change of a legal choice is recorded; custom
        retention needs years and a rule; only sign administrators choose."""
        decisions = self.env["sign.oca.workflow.legal.decision"].sudo()
        before = decisions.search([("setting", "=", "retention")])
        with freeze_time("2027-02-02 15:00:00"):
            self.company.with_user(self.u2).with_context(
                lang=LANG, sign_workflow_decision_note="Criterio del asesor"
            ).write(
                {
                    "sign_workflow_retention": "custom",
                    "sign_workflow_retention_years": 12,
                    "sign_workflow_retention_rule": "Norma de prueba",
                }
            )
        new = decisions.search([("setting", "=", "retention")]) - before
        self.assertEqual(len(new), 1)
        self.assertEqual(new.old_value, "10")
        self.assertEqual(new.new_value, "custom (12 años, «Norma de prueba»)")
        self.assertIn("Decreto 335-03 arts. 88.1 y 88.3", new.source_text)
        self.assertEqual(new.user_id, self.u2)
        self.assertEqual(new.at, datetime(2027, 2, 2, 15, 0, 0))
        self.assertEqual(new.note, "Criterio del asesor")
        self.assertEqual(self.company._sign_workflow_retention_years(), 12)
        with self.assertRaises(ValidationError):
            self.company.with_user(self.u2).write({"sign_workflow_retention_years": 0})
        with self.assertRaises(AccessError):
            self.company.with_user(self.u1).write({"sign_workflow_retention": "10"})
        # Decisions cannot be changed by anyone.
        with self.assertRaises(AccessError):
            new.with_user(self.u2).sudo(False).write({"note": "otra"})

    def test_54b_closed_request_keeps_retention(self):
        """R106, R113: a request closed before the change keeps retention_until."""
        q2 = self.make_q2()
        self.send(q2)
        self.sign_all(q2)
        self.assertEqual(q2.state, "2_signed")
        self.assertEqual(str(q2.retention_until), "2037-03-01")
        self.company.with_user(self.u2).write(
            {
                "sign_workflow_retention": "custom",
                "sign_workflow_retention_years": 12,
                "sign_workflow_retention_rule": "Norma de prueba",
            }
        )
        self.assertEqual(str(q2.retention_until), "2037-03-01")

    def test_55_prior_agreement(self):
        """R108 (test 55): with L1 prior_agreement, an external signer needs a
        recorded agreement; an internal user's partner does not."""
        self.company.with_user(self.u2).write(
            {"sign_workflow_agreement_basis": "prior_agreement"}
        )
        q1 = self.make_q1()
        with self.assertRaises(UserError) as error:
            self.send(self.es(q1))
        self.assertEqual(
            str(error.exception),
            "Cliente Ficticio SRL no tiene registrado un acuerdo previo para firmar "
            "electrónicamente.",
        )
        self.env["sign.oca.prior.agreement"].with_user(self.u1).create(
            {"partner_id": self.p1.id, "date": "2027-01-15", "note": "Firmado"}
        )
        self.assertEqual(len(self.p1.sign_agreement_ids), 1)
        self.send(q1)
        self.assertEqual(q1.state, "0_sent")

    def test_56_technical_data(self):
        """R109 (test 56): with L2 ip_browser, ask_location is forced off."""
        q1 = self.make_q1(ask_location=True)
        self.send(q1)
        self.assertFalse(q1.ask_location)
        self.company.with_user(self.u2).write(
            {"sign_workflow_technical_data": "ip_browser_location"}
        )
        q2 = self.make_q2(ask_location=True)
        self.send(q2)
        self.assertTrue(q2.ask_location)

    def test_57_retention_and_delete(self):
        """R113, R114 (test 57): a closed request is kept for 10 years; a draft can
        be deleted at once."""
        q2 = self.make_q2()
        self.send(q2)
        with self.assertRaises(UserError):
            q2.with_user(self.u2).unlink()
        with freeze_time("2027-03-05 15:00:00"):
            self.sign_all(q2)
        self.assertEqual(str(q2.retention_until), "2037-03-05")
        with self.assertRaises(UserError) as error:
            self.es(q2).with_user(self.u2).unlink()
        self.assertEqual(
            str(error.exception),
            "Esta solicitud debe conservarse hasta el 05/03/2037.",
        )
        with freeze_time("2037-03-06 12:00:00"):
            with self.assertRaises(AccessError):
                q2.with_user(self.u1).unlink()
            q2.with_user(self.u2).unlink()
        self.assertFalse(q2.exists())
        draft = self.make_q2()
        draft.with_user(self.u2).unlink()
        self.assertFalse(draft.exists())
