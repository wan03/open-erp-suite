# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Spanish for every string of the module (R146) and no promise of legal
validity (R111, test 58)."""

import re

from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.misc import file_path

from odoo.addons.sign_oca_workflow.tests.common import LANG
from odoo.addons.sign_oca_workflow.tests.test_static import (
    NO_PROMISES,
    fold,
    module_files,
)

MODULE = "sale_sign_oca_workflow"


@tagged("post_install", "-at_install")
class TestSaleStatic(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms([MODULE], [LANG], overwrite=True)

    def test_r146_spanish_translation_complete(self):
        """R146: every term of the module's own .pot has a Spanish translation."""
        with open(file_path(f"{MODULE}/i18n/es.po"), encoding="utf-8") as handle:
            content = handle.read()
        missing = []
        for entry in content.split("\n\n")[1:]:
            if not re.search(r'^msgid "', entry, re.M):
                continue
            msgstr = re.search(r'msgstr "(.*)"((?:\n".*")*)', entry)
            if not msgstr or not (msgstr.group(1) or msgstr.group(2).strip()):
                missing.append(entry)
        self.assertEqual(missing, [])
        with open(file_path(f"{MODULE}/i18n/{MODULE}.pot"), encoding="utf-8") as pot:
            pot_ids = set(re.findall(r'^msgid "(.+)"$', pot.read(), re.M))
        po_ids = set(re.findall(r'^msgid "(.+)"$', content, re.M))
        self.assertGreater(len(pot_ids), 10)
        self.assertEqual(pot_ids - po_ids, set())

    def test_r146_labels_in_spanish(self):
        """R122, R127, R128, R146: the button, the smart button, the status field
        and the settings read in Spanish."""
        user = new_test_user(
            self.env,
            "vendedor_firma",
            groups="base.group_user,sales_team.group_sale_salesman,"
            "sign_oca.sign_oca_group_user",
            lang=LANG,
        )
        env = self.env(user=user, context=dict(self.env.context, lang=LANG))
        arch = env["sale.order"].get_view(
            env.ref("sale.view_order_form").id, view_type="form"
        )["arch"]
        self.assertIn('string="Enviar a firmar"', arch)
        self.assertIn('string="Firmas"', arch)
        Order = env["sale.order"]
        self.assertEqual(
            Order._fields["sign_workflow_status"]._description_string(env),
            "Firma electrónica",
        )
        Company = env["res.company"]
        self.assertEqual(
            Company._fields["sign_workflow_sale_company_signs"]._description_string(
                env
            ),
            "La empresa también firma los presupuestos",
        )
        self.assertEqual(
            Company._fields["sign_workflow_sale_confirm"]._description_string(env),
            "Confirmar el pedido al completarse la firma",
        )
        admin = new_test_user(
            self.env,
            "admin_firma",
            groups="base.group_user,base.group_system,sign_oca.sign_oca_group_admin",
            lang=LANG,
        )
        settings = self.env(user=admin, context=dict(self.env.context, lang=LANG))[
            "res.config.settings"
        ].get_view(view_type="form")["arch"]
        self.assertIn("Firma electrónica: presupuestos", settings)
        order = self.env["sale.order"].new({"name": "S00099"})
        self.assertEqual(
            order.with_context(lang="en_US")._sign_workflow_document_name(),
            "Presupuesto S00099",
        )

    def test_58_no_promises(self):
        """R111 (test 58): no promise of legal validity in the module's files."""
        phrases = [fold(p) for p in NO_PROMISES]
        found = []
        for path in module_files(MODULE, (".py", ".xml", ".js", ".po", ".md")):
            with open(path, encoding="utf-8") as handle:
                content = fold(handle.read())
            found += [(path, p) for p in phrases if p in content]
        self.assertEqual(found, [])
