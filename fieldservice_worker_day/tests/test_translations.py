# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import LANG, setup_spanish


@tagged("post_install", "-at_install")
class TestTranslations(TransactionCase):
    """Section 1 and R3: every user-visible string has a Spanish
    translation."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        setup_spanish(cls.env)

    def test_r3_es_po_complete(self):
        """Every term of the module's own POT is translated in es.po, none
        fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("fieldservice_worker_day/i18n/es.po")).pofile
        pot = PoFileReader(
            file_path("fieldservice_worker_day/i18n/fieldservice_worker_day.pot")
        ).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})
        self.assertTrue(len(pot) > 50)

    def test_r3_labels_in_spanish(self):
        """R36, R104, R106, R87 and the office's tabs, in Spanish."""
        env = self.env(context=dict(self.env.context, lang=LANG))

        def selection(model, field):
            return dict(env[model]._fields[field]._description_selection(env))

        self.assertEqual(
            selection("res.company", "fsm_day_location_mode"),
            {
                "none": "No guardar la ubicación del técnico",
                "events": "Guardar la ubicación al iniciar y al completar cada "
                "orden, si el teléfono la da",
            },
        )
        self.assertEqual(
            selection("res.company", "fsm_day_signer_id_mode"),
            {
                "name": "Solo el nombre",
                "name_id": "Nombre y número de cédula o pasaporte",
            },
        )
        self.assertEqual(
            selection("fsm.day.interval", "state"),
            {
                "running": "En curso",
                "logged": "Registrado",
                "to_review": "Por revisar",
                "too_short": "Muy corto",
            },
        )
        self.assertEqual(
            selection("fsm.day.signature", "state"),
            {"valid": "Válida", "superseded": "Sustituida"},
        )
        fields = env["res.company"].fields_get(
            [
                "fsm_day_location_mode",
                "fsm_day_signer_id_mode",
                "fsm_day_directions_app",
            ]
        )
        self.assertEqual(
            fields["fsm_day_location_mode"]["string"], "Ubicación del técnico"
        )
        self.assertEqual(
            fields["fsm_day_signer_id_mode"]["string"], "Datos de quien firma en sitio"
        )
        self.assertEqual(
            fields["fsm_day_directions_app"]["string"], "Aplicación para cómo llegar"
        )
        self.assertEqual(
            env["product.template"].fields_get(["fsm_day_material_ok"])[
                "fsm_day_material_ok"
            ]["string"],
            "Se usa en servicio de campo",
        )
        self.assertEqual(
            env.ref("fieldservice_worker_day.group_fsm_day_technician").name,
            "Técnico de campo",
        )
        arch = env["fsm.order"].get_view(view_type="form")["arch"]
        for tab in (
            "Tiempo del técnico",
            "Materiales usados",
            "Firmas en sitio",
            "Cambios del teléfono no aplicados",
            "Ubicación al iniciar y completar",
        ):
            self.assertIn(tab, arch)
        search = env["fsm.order"].get_view(view_type="search")["arch"]
        self.assertIn("Con cambios no aplicados", search)
        self.assertIn("Con tiempo por revisar", search)
