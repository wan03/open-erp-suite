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

MODULE = "contract_sign_oca_workflow"


@tagged("post_install", "-at_install")
class TestContractStatic(TransactionCase):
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
        """R129, R131, R132, R146: the button, the smart button, the signing date
        and the filters read in Spanish."""
        user = new_test_user(
            self.env,
            "contratos_firma",
            groups="base.group_user,account.group_account_manager,"
            "sign_oca.sign_oca_group_user",
            lang=LANG,
        )
        env = self.env(user=user, context=dict(self.env.context, lang=LANG))
        Contract = env["contract.contract"]
        arch = Contract.get_view(
            env.ref("contract.contract_contract_form_view").id, view_type="form"
        )["arch"]
        self.assertIn('string="Enviar a firmar"', arch)
        self.assertIn('string="Firmas"', arch)
        self.assertEqual(
            Contract._fields["signed_on"]._description_string(env), "Firmado el"
        )
        self.assertEqual(
            Contract._fields["sign_request_id"]._description_string(env),
            "Solicitud de firma",
        )
        search = Contract.get_view(view_type="search")["arch"]
        self.assertIn('string="Firmados"', search)
        self.assertIn('string="Sin firmar"', search)
        contract = self.env["contract.contract"].new({"name": "Soporte anual"})
        self.assertEqual(
            contract.with_context(lang="en_US")._sign_workflow_document_name(),
            "Contrato Soporte anual",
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
