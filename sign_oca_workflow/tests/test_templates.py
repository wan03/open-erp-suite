# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Mail templates render on records whose optional fields are empty (Odoo renders
each template on the first record of its model when the module is installed or
updated, issue #242), and the Spanish labels of the module (R146)."""

from odoo import Command
from odoo.tests import freeze_time, tagged

from .common import LANG, SEND_AT, SignWorkflowCommon


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestTemplates(SignWorkflowCommon):
    def _templates(self):
        return self.env["mail.template"].search(
            [("model_id.model", "like", "sign.oca%")]
        )

    def test_templates_render_on_bare_records(self):
        """#242: every template of the module renders on a draft request and a
        signer with no reference, expiry, token, date or message."""
        bare = self.env["sign.oca.request"].create(
            {
                "name": "Borrador",
                "data": self.t1.data,
                "signer_ids": [
                    Command.create(
                        {"partner_id": self.p5.id, "role_id": self.role_cliente.id}
                    )
                ],
            }
        )
        templates = self._templates()
        self.assertTrue(templates)
        for template in templates:
            record = bare if template.model == "sign.oca.request" else bare.signer_ids
            for lang in ("en_US", LANG):
                for field in ("subject", "body_html", "email_to", "lang"):
                    rendered = template.with_context(lang=lang)._render_field(
                        field, record.ids
                    )
                    self.assertIn(record.id, rendered, f"{template.name} {field}")
        # The same on the first record of each model, as module updates do.
        for template in templates:
            first = self.env[template.model].search([], limit=1)
            template._render_field("body_html", first.ids)
            template._render_field("subject", first.ids)

    def test_r146_labels_in_spanish(self):
        """R7, R9, R106, R146: states and legal choices read in Spanish."""
        env = self.env(context=dict(self.env.context, lang=LANG))
        states = dict(
            env["sign.oca.request"]._fields["state"]._description_selection(env)
        )
        self.assertEqual(states["4_refused"], "Rechazada")
        self.assertEqual(states["5_expired"], "Vencida")
        signer_states = dict(
            env["sign.oca.request.signer"]
            ._fields["workflow_state"]
            ._description_selection(env)
        )
        self.assertEqual(signer_states["waiting"], "En espera")
        self.assertEqual(signer_states["invited"], "Invitado")
        self.assertEqual(signer_states["signed"], "Firmó")
        Company = env["res.company"]
        basis = dict(
            Company._fields["sign_workflow_agreement_basis"]._description_selection(env)
        )
        self.assertEqual(
            basis["in_flow"], "La aceptación del firmante en la página de firma"
        )
        retention = dict(
            Company._fields["sign_workflow_retention"]._description_selection(env)
        )
        self.assertEqual(retention["10"], "10 años")
        self.assertEqual(
            Company._fields["sign_workflow_retention"]._description_string(env),
            "Plazo mínimo de conservación",
        )
        menu = env.ref("sign_oca_workflow.menu_sign_workflow_settings")
        self.assertEqual(menu.name, "Firma electrónica")
