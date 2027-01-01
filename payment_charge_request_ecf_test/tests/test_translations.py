# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Spanish for every user-visible string (spec "User-visible texts"): this
test-only module shows users nothing of its own, so it needs no `es.po`. The
texts its tests read (the task of test 82, the e-CF item of test 80) are
checked in Spanish there."""

from odoo.tests import TransactionCase, tagged
from odoo.tools.translate import TranslationModuleReader

MODULE = "payment_charge_request_ecf_test"


@tagged("post_install", "-at_install")
class TestEcfTestTranslations(TransactionCase):
    def test_no_user_visible_text(self):
        """The module adds no term to translate: no model, field, view, data
        or message."""
        exported = [
            source
            for module, _type, _name, _res_id, source, _value, _comments in (
                TranslationModuleReader(self.env.cr, [MODULE])
            )
            if module == MODULE and source
        ]
        self.assertEqual(exported, [])
