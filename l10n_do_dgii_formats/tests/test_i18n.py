from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import DgiiCommon

LANG = "es_DO"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSpanish(DgiiCommon):
    """R95: the module's user-visible text has a Spanish translation, loaded for
    Spanish as used in the Dominican Republic (es_DO falls back to es.po)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_dgii_formats"], [LANG], overwrite=True
        )
        cls.env_es = cls.env(context=dict(cls.env.context, lang=LANG))

    def test_r95_field_labels_and_selections(self):
        """R95: field labels and selection values come out in Spanish; DGII's
        own field names stay as DGII writes them."""
        Tax = self.env_es["account.tax"]
        fields_tax = Tax.fields_get(["l10n_do_dgii_isr_type"], ["string"])
        self.assertEqual(
            fields_tax["l10n_do_dgii_isr_type"]["string"], "Tipo de retención de ISR"
        )
        Report = self.env_es["l10n_do_dgii.report"]
        info = Report.fields_get(["format"], ["selection"])
        self.assertIn(("606", "606 - Compras"), info["format"]["selection"])
        self.assertIn(
            ("608", "608 - Comprobantes fiscales anulados"),
            info["format"]["selection"],
        )
        field = (
            self.env["ir.model.fields"]
            ._get("l10n_do_dgii.report.line", "f606_15")
            .with_context(lang=LANG)
        )
        # DGII's own column name is not translated; the English tooltip is.
        self.assertEqual(field.field_description, "ITBIS por Adelantar (606)")
        self.assertEqual(field.help, "ITBIS por adelantar")

    def test_r95_menu_and_view(self):
        """R95: the menu and the check view are in Spanish."""
        menu = self.env.ref("l10n_do_dgii_formats.menu_report").with_context(lang=LANG)
        self.assertEqual(menu.name, "Formatos DGII")
        arch = self.env_es["l10n_do_dgii.report"].get_views([(False, "form")])["views"][
            "form"
        ]["arch"]
        self.assertIn("Marcar como enviado", arch)
        self.assertNotIn("Mark as sent", arch)

    def test_r95_messages(self):
        """R95: an error raised to the user and a finding of a generated report
        are in Spanish when the user works in Spanish."""
        with self.assertRaisesRegex(
            ValidationError, "El período debe escribirse como AAAAMM"
        ):
            self.env_es["l10n_do_dgii.report"].create(
                {"company_id": self.company.id, "format": "606", "period": "2026-3"}
            )
        move = self.bill(
            self.suplidor,
            "B0100000802",
            "2026-04-02",
            [(self.paper, 100.0, False)],
            accounting_date="2026-03-31",
        )
        report = self.env_es["l10n_do_dgii.report"].create(
            {"company_id": self.company.id, "format": "606", "period": "202603"}
        )
        report.action_generate()
        self.assertIn(
            "la fecha del documento 20260402 es posterior al cierre del período",
            self.messages(report, move, "error"),
        )
