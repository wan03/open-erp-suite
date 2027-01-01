# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R1 (dependencies) and the issue's rule that every user-visible string has its
Spanish translation."""

import ast
import importlib
import sys
from unittest import mock

import polib

from odoo.modules.module import get_manifest
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import TranslationModuleReader

from ..tools import qr
from .common import NoNetworkCase

MODULE = "l10n_do_bill_qr"


@tagged("post_install", "-at_install")
class TestDependencies(NoNetworkCase):
    def test_r1_external_dependencies(self):
        """R1, Q2: zxing-cpp (and pypdf, whose image extraction R31.1 uses) are
        declared; pypdfium2 is not, because it is optional."""
        python = get_manifest(MODULE)["external_dependencies"]["python"]
        self.assertIn("zxing-cpp", python)
        self.assertIn("pypdf<7", python)
        self.assertNotIn("pypdfium2", [name.split("=")[0].strip() for name in python])

    def test_r14_finder_imports_no_odoo(self):
        """R14: the reading's child process runs the finder and never imports
        Odoo, so tools/qr.py imports nothing from it."""
        with open(qr.__file__, encoding="utf-8") as source:
            tree = ast.parse(source.read())
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add("." * node.level + (node.module or ""))
        self.assertEqual(
            sorted(name for name in imported if name.split(".")[0] in ("odoo", "")),
            [],
        )
        self.assertIn("zxingcpp", imported)

    def test_r1_optional_renderer(self):
        """R1, R31.3: the finder imports pypdfium2 only when it is present; the
        module loads without it."""
        with mock.patch.dict(sys.modules, {"pypdfium2": None}):
            reloaded = importlib.reload(qr)
            self.assertIsNone(reloaded._renderer())
        importlib.reload(qr)


@tagged("post_install", "-at_install")
class TestSpanish(TransactionCase):
    def test_every_term_has_spanish(self):
        """Every term of the module's own template (i18n/*.pot) is translated in
        es.po, and the template lists every term the module exports. The export
        is compared with the template, not with everything Odoo exports: other
        installed modules add fields to the models this module inherits."""
        po = polib.pofile(file_path(f"{MODULE}/i18n/es.po"))
        spanish = {entry.msgid: entry.msgstr for entry in po}
        template = polib.pofile(file_path(f"{MODULE}/i18n/{MODULE}.pot"))
        ours = {entry.msgid for entry in template}
        missing = sorted(source for source in ours if not spanish.get(source))
        self.assertEqual(missing, [], "template terms without a Spanish translation")
        foreign = {
            field.string
            for model in self.env.registry.values()
            for field in model._fields.values()
            if field._modules and MODULE not in field._modules
        }
        exported = {
            source
            for module, _type, _name, _res_id, source, _value, _comments in (
                TranslationModuleReader(self.env.cr, modules=[MODULE])
            )
            if module == MODULE and source.strip()
        }
        unlisted = sorted(exported - ours - foreign)
        self.assertEqual(unlisted, [], "terms missing from the template")

    def test_switch_in_spanish(self):
        """Texts, switch 2 (R2)."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.env["ir.module.module"]._load_module_terms(
            [MODULE], ["es_DO"], overwrite=True
        )
        env = self.env(context={"lang": "es_DO"})
        field = env["res.company"]._fields["l10n_do_bill_qr_enabled"]
        self.assertEqual(
            field._description_string(env), "Leer el código QR de los e-CF impresos"
        )
