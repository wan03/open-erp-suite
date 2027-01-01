# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""specs/payment_btcpay_coins.md section 1: every user-visible string of the
module has a Spanish translation, and the texts the spec quotes are shipped
as written."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import LANG_ES, LINK_TEXT_EN, LINK_TEXT_ES, ShopContractLinkCommon

MODULE = "website_sale_contract_payment_link"


@tagged("post_install", "-at_install")
class TestTranslations(ShopContractLinkCommon):
    def test_es_po_complete(self):
        """Every term of the POT has a Spanish translation in es.po, none
        fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_r134_spec_text(self):
        """R134: the Spanish sentence of the spec, as written."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        self.assertEqual(po.find(LINK_TEXT_EN).msgstr, LINK_TEXT_ES)
        lines = (
            self.plan_enlace.product_tmpl_id.with_company(self.company)
            .with_context(lang=LANG_ES)
            ._website_contract_recurrence_lines()
        )
        self.assertIn(LINK_TEXT_ES, lines)
