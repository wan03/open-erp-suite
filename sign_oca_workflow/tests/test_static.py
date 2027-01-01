# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Checks on the module's files: no promises (R111), no copied front end (R6),
no WhatsApp code (R142), and complete Spanish translations (R146): tests 58, 59,
76."""

import hashlib
import os
import re
import sys
import unicodedata

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path

# R111: phrases no file of the module may contain (case and accents ignored).
NO_PROMISES = [
    "legalmente válid",
    "legalmente vinculante",
    "validez legal",
    "plena validez",
    "equivalente a la firma manuscrita",
    "equivale a una firma manuscrita",
    "firma calificada",
    "firma avanzada",
    "firma digital certificada",
    "legally binding",
    "legally valid",
    "court-admissible",
    "garantiza",
]


def fold(text):
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def module_files(module, extensions, skip_tests=True):
    root = file_path(module)
    for folder, dirnames, filenames in os.walk(root):
        if skip_tests and "tests" in dirnames:
            dirnames.remove("tests")
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for name in filenames:
            if name.endswith(extensions):
                yield os.path.join(folder, name)


@tagged("post_install", "-at_install")
class TestStatic(TransactionCase):
    def test_58_no_promises(self):
        """R111 (test 58): no promise of legal validity in any string."""
        phrases = [fold(p) for p in NO_PROMISES]
        found = []
        for path in module_files("sign_oca_workflow", (".py", ".xml", ".js", ".po")):
            with open(path, encoding="utf-8") as handle:
                content = fold(handle.read())
            found += [(path, p) for p in phrases if p in content]
        self.assertEqual(found, [])
        templates = self.env["mail.template"].search([("model", "like", "sign.oca%")])
        for template in templates:
            content = fold(f"{template.subject} {template.body_html}")
            self.assertFalse([p for p in phrases if p in content], template.name)

    def test_59_front_end_not_copied(self):
        """R6 (test 59): no file of sign_oca's static folder is copied."""
        ours_root = file_path("sign_oca_workflow/static")
        theirs_root = file_path("sign_oca/static")

        def index(root):
            result = {}
            for folder, _dirs, names in os.walk(root):
                for name in names:
                    path = os.path.join(folder, name)
                    with open(path, "rb") as handle:
                        digest = hashlib.sha256(handle.read()).hexdigest()
                    result[os.path.relpath(path, root)] = digest
            return result

        ours, theirs = index(ours_root), index(theirs_root)
        # Every OCA module has a description page generated from its own readme
        # by OCA's tools under the same name; its content is still compared.
        generated = {os.path.join("description", "index.html")}
        self.assertFalse((set(ours) & set(theirs)) - generated)
        self.assertFalse(set(ours.values()) & set(theirs.values()))

    def test_76_no_whatsapp_code(self):
        """R142 (test 76): the module alone imports no WhatsApp module."""
        if "sign_oca_workflow_whatsapp" in self.env.registry._init_modules:
            names = [m for m in sys.modules if m.startswith("odoo.addons.mail_gateway")]
            self.assertTrue(names)
            return
        names = [
            m for m in sys.modules if m.startswith("odoo.addons.mail_gateway_whatsapp")
        ]
        for path in module_files("sign_oca_workflow", (".py",)):
            with open(path, encoding="utf-8") as handle:
                self.assertNotIn("whatsapp", handle.read().lower(), path)
        if "mail_gateway_whatsapp" not in self.env.registry._init_modules:
            self.assertEqual(names, [])

    def test_r146_spanish_translation_complete(self):
        """R146: every term of the module has a Spanish translation in es.po."""
        path = file_path("sign_oca_workflow/i18n/es.po")
        with open(path, encoding="utf-8") as handle:
            content = handle.read()
        entries = re.split(r"\n\n", content)
        missing = []
        count = 0
        for entry in entries[1:]:
            msgid = re.search(r'^msgid "(.*)"', entry, re.M)
            if not msgid:
                continue
            count += 1
            msgstr = re.search(r'msgstr "(.*)"((?:\n".*")*)', entry)
            if not msgstr or not (msgstr.group(1) or msgstr.group(2).strip()):
                missing.append(entry.splitlines()[-2:])
        self.assertGreater(count, 100)
        self.assertEqual(missing, [])
        pot = file_path("sign_oca_workflow/i18n/sign_oca_workflow.pot")
        with open(pot, encoding="utf-8") as handle:
            pot_ids = set(re.findall(r'^msgid "(.+)"$', handle.read(), re.M))
        po_ids = set(re.findall(r'^msgid "(.+)"$', content, re.M))
        self.assertEqual(pot_ids - po_ids, set())
