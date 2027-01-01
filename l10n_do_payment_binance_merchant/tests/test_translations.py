# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from lxml import html

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import DominicanBinanceCommon

MODULE = "l10n_do_payment_binance_merchant"


@tagged("post_install", "-at_install")
class TestSpanish(DominicanBinanceCommon):
    """R120 and test 37 for step S5: every user-visible string in Spanish."""

    spanish = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, lang="es_DO"))
        cls.provider_do = cls.provider_do.with_env(cls.env)

    def test_po_complete(self):
        """R120: every term of the POT has a Spanish translation, none fuzzy."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_37_m21_m22(self):
        """Test 37 (test 35 in es_DO): M21 and M22 with the strings table's
        Spanish texts, and the options with the spec's Spanish labels."""
        provider = self.provider_do.with_user(self.admin)
        with self.assertRaises(UserError) as caught:
            provider.state = "enabled"
        self.assertEqual(
            str(caught.exception),
            "Elija cómo se informa este diario a la DGII antes de activar Binance Pay.",
        )
        wizard = self.open_form(self.provider_do)
        self.assertEqual(wizard.topic_title, "Cómo se informa este diario a la DGII")
        self.assertEqual(
            wizard.line_ids.mapped("label"),
            ["Otras formas de venta", "Permuta", "Cheque/transferencia/depósito"],
        )
        self.assertIn("campo 23", wizard.line_ids[0].sources)
        self.assertIn("campo 22", wizard.line_ids[1].sources)
        self.assertIn("campo 18", wizard.line_ids[2].sources)
        self.choose(self.provider_do, "other")
        decision = self.dgii_decisions(self.provider_do)
        self.assertEqual(decision.option_label, "Otras formas de venta")
        result = self.choose(self.provider_do, "barter")
        self.assertEqual(
            result["params"]["message"],
            "La nueva elección se aplica desde ahora. Los reportes ya presentados no "
            "cambian.",
        )

    def test_37_no_journal_message(self):
        """R120: the refusal without a journal is in Spanish."""
        provider = self.provider_do.with_user(self.admin)
        provider.state = "disabled"
        provider.journal_id = False
        with self.assertRaises(UserError) as caught:
            self.choose(self.provider_do, "other")
        self.assertEqual(
            str(caught.exception),
            "Indique el diario de pago del proveedor antes de elegir cómo se informa "
            "a la DGII.",
        )

    def test_37_notice(self):
        """Test 37 (test 36 in es_DO): the notice in Spanish, with its six
        sources."""
        notice = self.provider_do.with_context(lang="es_DO").l10n_do_binance_notice
        text = html.fromstring(str(notice)).text_content()
        for words in (
            "El peso dominicano es la única moneda de curso legal",
            "Constitución de la República Dominicana",
            "Ley 183-02",
            "Banco Central",
            "Junta Monetaria",
            "Código Tributario",
            "sigue siendo responsable",
        ):
            self.assertIn(words, text)
        self.assertNotIn("legal tender", text)

    def test_120_labels_and_view(self):
        """R120: field labels, the button and the form texts in Spanish."""
        labels = self.env["payment.provider"].fields_get(
            [
                "l10n_do_binance_notice",
                "l10n_do_binance_dgii_choice",
                "l10n_do_binance_dgii_decided",
            ],
            ["string"],
        )
        self.assertEqual(
            labels["l10n_do_binance_notice"]["string"],
            "Aviso para la República Dominicana",
        )
        self.assertEqual(
            labels["l10n_do_binance_dgii_choice"]["string"],
            "Se informa a la DGII como",
        )
        self.assertEqual(
            labels["l10n_do_binance_dgii_decided"]["string"],
            "Columna de la DGII elegida",
        )
        label = self.env["payment.provider.decision"].fields_get(
            ["journal_id"], ["string"]
        )["journal_id"]["string"]
        self.assertEqual(label, "Diario")
        arch = self.env["payment.provider"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        for text in (
            "Elegir cómo se informa el diario a la DGII",
            "Elija cómo se informa este diario a la DGII antes de activar Binance Pay.",
            "Reportes a la DGII",
        ):
            self.assertIn(text, arch)
