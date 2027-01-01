# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""R74: every user-visible string has a Spanish translation, with the texts
of Appendix A of specs/payroll_payment_batch.md."""

import re

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import LANG, PayrollPortalData

MODULE = "payroll_portal"


@tagged("post_install", "-at_install")
class TestSpanish(PayrollPortalData, TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._spanish()
        cls.es = cls.env(context=dict(cls.env.context, lang=LANG))

    def _label(self, model, field):
        return self.es[model]._fields[field]._description_string(self.es)

    def _selection(self, model, field):
        return dict(self.es[model]._fields[field]._description_selection(self.es))

    def test_es_po_complete(self):
        """Every term of the module's own template has a Spanish translation,
        none fuzzy, and es.po has no term the template lacks."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertTrue(len(pot))
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def test_appendix_a_portal_labels(self):
        """Appendix A, "Portal" and "Settings (portal)"; R63's field."""
        self.assertEqual(
            self._label("hr.payslip", "payroll_portal_viewed_at"),
            "Visto por el empleado el",
        )
        for model, prefix in (
            ("res.company", "payroll_portal_"),
            ("payroll.portal.settings", ""),
        ):
            self.assertEqual(
                self._label(model, f"{prefix}publish"), "Publicar el volante"
            )
            self.assertEqual(
                self._selection(model, f"{prefix}publish"),
                {"confirm": "Al confirmarlo", "paid": "Al pagarlo"},
            )
            self.assertEqual(
                self._label(model, f"{prefix}report_id"),
                "Formato del volante en el portal",
            )
            self.assertEqual(self._label(model, f"{prefix}notify"), "Avisar por correo")
        menu = self.es.ref("payroll_portal.menu_portal_settings")
        self.assertEqual(menu.name, "Volantes en el portal")
        template = self.es.ref("payroll_portal.mail_template_payslip_published")
        self.assertEqual(template.subject, "Nuevo volante de pago disponible")

    def test_appendix_a_former_labels(self):
        """Appendix A, "Settings (portal)": the former-employee policy."""
        policy = "payroll.portal.former.policy"
        self.assertEqual(self._label(policy, "option_id"), "Acceso de ex empleados")
        self.assertEqual(self._label(policy, "days"), "Días después de la salida")
        self.assertEqual(self._label(policy, "date_from"), "Desde")
        self.assertEqual(self._label(policy, "adviser"), "Asesor (nombre y cargo)")
        self.assertEqual(self._label(policy, "note"), "Nota")
        self.assertEqual(self._label(policy, "attachment"), "Adjunto")
        settings = "payroll.portal.settings"
        self.assertEqual(
            self._label(settings, "policy_in_force"), "Acceso de ex empleados"
        )
        self.assertEqual(self._label(settings, "policy_ids"), "Historial")

    def test_340_usted(self):
        """Issue #340: the portal speaks to the employee as «usted», like the
        rest of the suite: no Spanish text of the module uses «tú»."""
        tu = re.compile(
            r"\b(tú|tu|tus|ti|contigo|tienes|puedes|quieres|debes|consulta|pide|"
            r"eres|estás)\b",
            re.IGNORECASE,
        )
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        self.assertFalse([entry.msgstr for entry in po if tu.search(entry.msgstr)])
