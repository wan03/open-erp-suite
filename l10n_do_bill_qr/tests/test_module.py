# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R1 (dependencies) and the issue's rule that every user-visible string has its
Spanish translation."""

import ast
import importlib
import os
import sys
from unittest import mock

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
        self.assertIn("pypdf", python)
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
        """Every user-visible term of the module (code messages, fields, views)
        has a Spanish translation in i18n/es.po. Step I5 adds pure functions that
        return codes only, so today the module exports no term; this test holds
        the rule for the terms step I6 adds."""
        terms = sorted(
            {
                source
                for module, _type, _name, _res_id, source, _value, _comments in (
                    TranslationModuleReader(self.env.cr, modules=[MODULE])
                )
                if module == MODULE and source.strip()
            }
        )
        spanish = {}
        try:
            path = file_path(f"{MODULE}/i18n/es.po")
        except FileNotFoundError:
            path = None
        if path and os.path.exists(path):
            import polib

            spanish = {entry.msgid: entry.msgstr for entry in polib.pofile(path)}
        missing = [term for term in terms if not spanish.get(term)]
        self.assertEqual(missing, [], "terms without a Spanish translation")
