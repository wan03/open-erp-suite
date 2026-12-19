# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEcfTranslations(TransactionCase):
    """Issue #145: the module ships Spanish (es.po), used by es_DO, with DGII's
    own terms for fiscal concepts (spec: "Spanish terms are DGII's names")."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf"], ["es_DO"], overwrite=True
        )
        cls.env_es = cls.env(context={"lang": "es_DO"})

    def _selection(self, model, field):
        return dict(
            self.env_es[model]._fields[field]._description_selection(self.env_es)
        )

    def test_selection_labels(self):
        """The e-CF states use DGII's names (Aceptado, Aceptado condicional)."""
        states = self._selection("l10n_do_ecf.document", "state")
        self.assertEqual(states["accepted"], "Aceptado")
        self.assertEqual(states["accepted_conditional"], "Aceptado condicional")
        self.assertEqual(states["annulled"], "Anulado (ANECF)")
        self.assertEqual(states["to_send"], "Por enviar")

    def test_field_labels(self):
        """Field labels come out in Spanish; DGII field names stay as they are."""
        fields = self.env_es["l10n_do_ecf.range"].fields_get(["next_number"])
        self.assertEqual(fields["next_number"]["string"], "Próximo número")
        fields = self.env_es["l10n_do_ecf.document"].fields_get(["encf"])
        self.assertEqual(fields["encf"]["string"], "e-NCF")

    def test_error_message(self):
        """A message raised by the module's code is shown in Spanish."""
        uom = self.env_es.ref("uom.product_uom_unit")
        with self.assertRaisesRegex(
            ValidationError, "Los códigos de unidad de la DGII van del 1 al 62."
        ):
            uom.write({"l10n_do_ecf_unit_code": 99})

    def test_action_and_report(self):
        """Menu actions and the printed invoice are translated."""
        action = self.env_es.ref("l10n_do_ecf.action_l10n_do_ecf_range")
        self.assertEqual(action.name, "Rangos de e-NCF")
        arch = self.env_es.ref("l10n_do_ecf.report_invoice_document_l10n_do_ecf").arch
        self.assertIn("NO VÁLIDO PARA FINES FISCALES – AMBIENTE DE PRUEBAS", arch)
        # The labels DGII prescribes for the printed e-CF are already Spanish.
        self.assertIn("Código de Seguridad:", arch)
