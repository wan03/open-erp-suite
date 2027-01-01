# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Consent texts and the certificate statement (I1): test 14, R28-R30, R110."""

import hashlib

from odoo.exceptions import AccessError, UserError
from odoo.tests import freeze_time, tagged

from .common import SEND_AT, SignWorkflowCommon


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestConsentText(SignWorkflowCommon):
    @classmethod
    def _setup_legal_choices(cls, company=None):
        """Leave the shipped draft as installed."""
        return False

    def test_14_life_cycle(self):
        """R29, R30, R36 (test 14): the shipped draft, its activation, no edits
        after it, new versions."""
        Text = self.env["sign.oca.consent.text"]
        texts = Text.search([("company_id", "=", self.company.id)])
        self.assertEqual(len(texts), 1)
        v1 = texts
        self.assertEqual(v1.state, "draft")
        self.assertEqual(v1.version, 1)
        self.assertTrue(v1.lang.startswith("es"))
        body = v1.body
        for words in (
            "Responsable de los datos",
            "acceso",
            "corrección",
            "eliminación",
        ):
            self.assertIn(words, body)
        self.assertIn("{empresa}", body)
        self.assertFalse(v1.body_sha256)
        v1.with_user(self.u2).action_activate()
        self.assertEqual(v1.state, "active")
        self.assertEqual(v1.body_sha256, hashlib.sha256(body.encode()).hexdigest())
        self.assertEqual(v1.activated_by, self.u2)
        self.assertEqual(str(v1.activated_on), SEND_AT)
        with self.assertRaises(UserError) as error:
            self.es(v1).with_user(self.u2).write({"body": "<p>Otro</p>"})
        self.assertEqual(
            str(error.exception),
            "Un texto de consentimiento usado o vigente no se puede modificar; cree "
            "una nueva versión.",
        )
        with self.assertRaises(UserError):
            v1.with_user(self.u2).unlink()
        action = v1.with_user(self.u2).action_new_version()
        v2 = Text.browse(action["res_id"])
        self.assertEqual(v2.version, 2)
        self.assertEqual(v2.state, "draft")
        self.assertEqual(v2.body, v1.body)
        v2.with_user(self.u2).write({"body": "<p>Versión dos {empresa}</p>"})
        v2.with_user(self.u2).action_activate()
        self.assertEqual(v1.state, "retired")
        self.assertEqual(v2.state, "active")
        # Only sign administrators manage texts.
        with self.assertRaises(AccessError):
            Text.with_user(self.u1).create(
                {"company_id": self.company.id, "lang": "es_DO", "body": "<p>x</p>"}
            )

    def test_r30_new_company_gets_a_draft(self):
        """R30, R110: a company created later gets the draft text and the active
        statement."""
        c2 = self._make_company_c2()
        text = self.env["sign.oca.consent.text"].search([("company_id", "=", c2.id)])
        self.assertEqual(text.state, "draft")
        statement = self.env["sign.oca.certificate.statement"].search(
            [("company_id", "=", c2.id)]
        )
        self.assertEqual(statement.state, "active")
        self.assertIn("Este certificado no es una opinión legal.", statement.body)
        self.assertEqual(c2.sign_workflow_statement_id, statement)

    def test_r32_placeholders(self):
        """R32: placeholders become escaped plain text; unknown ones stay."""
        v1 = self.env["sign.oca.consent.text"].search(
            [("company_id", "=", self.company.id)]
        )
        v1.write(
            {
                "body": "<p>{empresa} &lt;{correo_empresa}&gt; {direccion_empresa} "
                "{firmante} {documento} {referencia} {conservacion} "
                "{datos_tecnicos} {otro}</p>"
            }
        )
        self.company.with_user(self.u2).write(
            {
                "sign_workflow_agreement_basis": "in_flow",
                "sign_workflow_technical_data": "ip_browser",
                "sign_workflow_certificate_party_data": "masked",
                "sign_workflow_retention": "10",
                "name": "Firmas <de> Prueba SRL",
            }
        )
        v1.with_user(self.u2).action_activate()
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        # The country's Spanish name comes from base's translations.
        self.env["ir.module.module"]._load_module_terms(["base"], ["es_DO"])
        html = self.es(v1)._sign_workflow_render(p1)
        self.assertIn("Firmas &lt;de&gt; Prueba SRL", html)
        self.assertIn("firmas@example.com", html)
        self.assertIn("Calle Ficticia 1, Santo Domingo, República Dominicana", html)
        self.assertIn("Cliente Ficticio SRL", html)
        self.assertIn("Contrato de servicios", html)
        self.assertIn("FIRMA-2027-00001", html)
        self.assertIn(
            "al menos 10 años desde que se complete o cierre la solicitud", html
        )
        self.assertIn("la dirección IP y el navegador desde los que actúa", html)
        self.assertIn("{otro}", html)

    def test_r110_statement_versions(self):
        """R107, R110: activating a statement version is recorded as a decision."""
        Statement = self.env["sign.oca.certificate.statement"]
        v1 = self.company.sign_workflow_statement_id
        self.assertEqual(v1.version, 1)
        decisions = self.env["sign.oca.workflow.legal.decision"].sudo()
        before = decisions.search([("setting", "=", "statement")])
        action = v1.with_user(self.u2).action_new_version()
        v2 = Statement.browse(action["res_id"])
        v2.with_user(self.u2).write({"body": "<p>Declaración dos</p>"})
        v2.with_user(self.u2).action_activate()
        self.assertEqual(v1.state, "retired")
        self.assertEqual(self.company.sign_workflow_statement_id, v2)
        new = decisions.search([("setting", "=", "statement")]) - before
        self.assertEqual(len(new), 1)
        self.assertEqual(new.user_id, self.u2)
        self.assertEqual(new.old_value, "1")
        self.assertEqual(new.new_value, "2")
        with self.assertRaises(UserError):
            v2.with_user(self.u2).write({"body": "<p>Cambio</p>"})
