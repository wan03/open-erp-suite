# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestReceiverTranslations(TransactionCase):
    """Issue #145: the module ships Spanish (es.po), used by es_DO, with DGII's
    own terms ("Acuse de recibo", "Aprobación comercial")."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_ecf_receiver"], ["es_DO"], overwrite=True
        )
        cls.env_es = cls.env(context={"lang": "es_DO"})

    def test_field_labels(self):
        """ARECF and ACECF carry DGII's names."""
        fields = self.env_es["l10n_do_ecf.received"].fields_get(
            ["arecf_attachment_id", "acecf_attachment_id"]
        )
        self.assertEqual(
            fields["arecf_attachment_id"]["string"], "Acuse de recibo (ARECF)"
        )
        self.assertEqual(
            fields["acecf_attachment_id"]["string"], "Aprobación comercial (ACECF)"
        )

    def test_selection_labels(self):
        """The DGII states of a received e-CF are in Spanish."""
        states = dict(
            self.env_es["l10n_do_ecf.received"]
            ._fields["dgii_state"]
            ._description_selection(self.env_es)
        )
        self.assertEqual(states["accepted_conditional"], "Aceptado condicional")
        self.assertEqual(states["pending"], "En espera de la DGII")
        self.assertEqual(states["unconfirmed"], "No confirmado")

    def test_error_message(self):
        """A message raised by the module's code is shown in Spanish."""
        with self.assertRaisesRegex(
            ValidationError, "El motivo del rechazo debe tener de 1 a 250 caracteres."
        ):
            self.env_es["l10n_do_ecf.received.reject"].new(
                {"reason": " "}
            )._check_reason()

    def test_view(self):
        """The received e-CF form shows its buttons in Spanish."""
        arch = self.env_es.ref(
            "l10n_do_ecf_receiver.view_l10n_do_ecf_received_form"
        ).arch
        self.assertIn("Aprobar comercialmente", arch)
        self.assertNotIn("Approve commercially", arch)
