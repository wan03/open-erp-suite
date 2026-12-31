# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #92 item 2 (survey P14, oca-replacements R13): no Python file of the
module outside `tests/` imports Odoo's test framework."""

import ast
from pathlib import Path

from odoo.tests import BaseCase, tagged

MODULE_DIR = Path(__file__).resolve().parents[1]


def find_test_imports(source):
    """Imports of `odoo.tests` (or of any `tests` package) in `source`."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            names = [module] + [f"{module}.{alias.name}" for alias in node.names]
        else:
            continue
        for name in names:
            parts = name.split(".")
            if name == "odoo.tests" or name.startswith("odoo.tests."):
                found.append(name)
            elif "tests" in parts and not name.startswith("odoo.tools"):
                found.append(name)
    return sorted(set(found))


@tagged("post_install", "-at_install")
class TestNoTestImports(BaseCase):
    def test_detector(self):
        """The check finds each way of importing the test framework."""
        for source in (
            "from odoo.tests import Form",
            "from odoo.tests.form import Form",
            "import odoo.tests",
            "import odoo.tests.common as c",
            "from odoo import tests",
            "from ...resource_booking.tests.common import x",
        ):
            with self.subTest(source=source):
                self.assertTrue(find_test_imports(source))
        self.assertFalse(find_test_imports("from odoo import api, fields, models"))

    def test_no_test_framework_outside_tests(self):
        """No Python file outside `tests/` imports `odoo.tests`."""
        offenders = {}
        files = [
            path
            for path in MODULE_DIR.rglob("*.py")
            if "tests" not in path.relative_to(MODULE_DIR).parts
        ]
        self.assertIn(MODULE_DIR / "models" / "resource_booking.py", files)
        self.assertIn(MODULE_DIR / "controllers" / "main.py", files)
        for path in files:
            found = find_test_imports(path.read_text(encoding="utf-8"))
            if found:
                offenders[str(path.relative_to(MODULE_DIR))] = found
        self.assertEqual(offenders, {})
