# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R146: every string of the module in Spanish, checked against the module's
own template (.pot), not against what other installed modules export."""

import re

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path

from odoo.addons.sign_oca_workflow.tests.common import LANG

MODULE = "sign_oca_workflow_whatsapp"


def entries(path):
    """{msgid: msgstr} of a .po or .pot file, with multi-line strings joined."""
    with open(path, encoding="utf-8") as handle:
        content = handle.read()
    result = {}
    for block in content.split("\n\n"):
        msgid = re.search(r'^msgid ((?:".*"\n?)+)', block, re.M)
        msgstr = re.search(r'^msgstr ((?:".*"\n?)+)', block, re.M)
        if not msgid:
            continue
        key = "".join(re.findall(r'"(.*)"', msgid.group(1)))
        if key:
            value = "".join(re.findall(r'"(.*)"', msgstr.group(1))) if msgstr else ""
            result[key] = value
    return result


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    def test_r146_every_string_translated(self):
        """R146: es.po has a Spanish text for every msgid of the module's .pot."""
        pot = entries(file_path(f"{MODULE}/i18n/{MODULE}.pot"))
        po = entries(file_path(f"{MODULE}/i18n/es.po"))
        self.assertGreater(len(pot), 20)
        self.assertEqual(sorted(set(pot) - set(po)), [])
        self.assertEqual(sorted(k for k in pot if not po.get(k)), [])

    def test_r146_labels_in_spanish(self):
        """R133, R134, R141, R146: labels the users see, in Spanish."""
        self.env["res.lang"]._activate_lang(LANG)
        self.env["ir.module.module"]._load_module_terms(
            [MODULE], [LANG], overwrite=True
        )
        env = self.env(context=dict(self.env.context, lang=LANG))
        Company = env["res.company"]
        fallback = Company._fields["sign_workflow_whatsapp_email_fallback"]
        self.assertEqual(
            fallback._description_string(env),
            "Permitir pedir el código por correo si WhatsApp falla",
        )
        self.assertEqual(
            Company._fields["sign_workflow_whatsapp_gateway_id"]._description_string(
                env
            ),
            "Cuenta de WhatsApp para los códigos",
        )
        Signer = env["sign.oca.request.signer"]
        self.assertEqual(
            Signer._fields["otp_delivery_status"]._description_string(env),
            "Entrega del último código",
        )
        labels = dict(Signer._fields["otp_channel"]._description_selection(env))
        self.assertEqual(labels["whatsapp"], "Por WhatsApp")
        view = env.ref("sign_oca_workflow_whatsapp.res_config_settings_view_form")
        self.assertIn("Código por WhatsApp", view.with_env(env).arch_db)
