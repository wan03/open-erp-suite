import polib

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import TranslationModuleReader

from .common import BillReadingCommon
from .test_bill import BillCommon

MODULE = "l10n_do_bill_pdf_text"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSpanish(BillReadingCommon):
    """The issue's rule and the spec's texts tables: every user-visible string
    has its Spanish translation."""

    def test_every_term_has_spanish(self):
        """Every term of the module's own template (i18n/*.pot) is translated in
        es.po, and the template lists every term the module exports. The
        export is compared with the template, not with everything Odoo exports:
        other installed modules add fields to the models we inherit."""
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

    def test_states_in_spanish(self):
        """Texts, states: a reading is «Confirmada», a value «Confirmado»."""
        env = self.env(context={"lang": "es_DO"})
        reading_states = dict(
            env["l10n_do_bill.reading"]._fields["state"]._description_selection(env)
        )
        value_states = dict(
            env["l10n_do_bill.reading.value"]
            ._fields["state"]
            ._description_selection(env)
        )
        self.assertEqual(reading_states["confirmed"], "Confirmada")
        self.assertEqual(value_states["confirmed"], "Confirmado")
        self.assertEqual(value_states["suggested"], "Sugerido")


@tagged("post_install_l10n", "post_install", "-at_install")
class TestSpanishScreens(BillCommon):
    """Test 34 (texts): with Luis's language es_DO, the tab, the banner and the
    checks of tests 4 and 8 are in Spanish. Test 21's check is in
    l10n_do_bill_qr's tests."""

    def test_34_spanish(self):
        reading, bill = self.upload("B01-ITBIS")
        arch = self.as_user(bill).get_view(view_type="form")["arch"]
        self.assertIn('string="Lectura del documento"', arch)
        self.assertIn(
            "Leída de un documento: verifique los valores antes de contabilizar",
            self.as_user(bill).l10n_do_bill_banner,
        )
        checks = self.open_checks(reading)
        self.assertEqual(
            checks["itbis_mismatch"].message,
            "ITBIS al 18 %: el documento dice 460.00; el 18 % de 2,500.00 es 450.00.",
        )
        self.assertTrue(
            checks["bill_differs"].message.startswith(
                "La factura no coincide con el documento:"
            )
        )
        bill.unlink()
        reading, _bill = self.upload("B01-EXPIRED")
        self.assertEqual(
            self.open_checks(reading)["ncf_expired"].message,
            "El NCF se emitió el 15/01/2027, después del vencimiento de su secuencia "
            "el 31/12/2026.",
        )
