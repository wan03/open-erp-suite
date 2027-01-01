# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R74: every user-visible string of the module reads in Spanish, with the texts
of Appendix A."""

from odoo.tests import tagged
from odoo.tools.misc import file_path
from odoo.tools.translate import PoFileReader

from .common import MODULE, PayrollPaymentCommon


@tagged("post_install", "-at_install")
class TestSpanish(PayrollPaymentCommon):
    def test_es_po_complete(self):
        """Every term of the module's template has a Spanish translation, none
        fuzzy, and the translation has no term the template lacks."""
        po = PoFileReader(file_path(f"{MODULE}/i18n/es.po")).pofile
        pot = PoFileReader(file_path(f"{MODULE}/i18n/{MODULE}.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual(
            {entry.msgid for entry in po if not entry.obsolete},
            {entry.msgid for entry in pot},
        )

    def label(self, model, field):
        return self.env[model]._fields[field]._description_string(self.env)

    def test_appendix_a_labels(self):
        """The labels Appendix A names read as it says."""
        self.assertEqual(
            self.label("hr.salary.rule", "is_net_pay"), "Neto a pagar al empleado"
        )
        self.assertEqual(
            self.label("hr.payslip", "net_pay_pending"), "Pendiente de pago"
        )
        self.assertEqual(self.label("hr.payslip", "net_pay_held"), "Retenido")
        run = "hr.payslip.run"
        self.assertEqual(self.label(run, "payment_paid_count"), "Pagadas")
        self.assertEqual(self.label(run, "payment_partial_count"), "Pagadas en parte")
        self.assertEqual(self.label(run, "payment_in_order_count"), "En órdenes")
        self.assertEqual(self.label(run, "payment_held_count"), "Retenidas")
        self.assertEqual(self.label(run, "payment_unpaid_count"), "Sin pagar")
        self.assertEqual(
            self.env.ref(f"{MODULE}.menu_payroll_payment_root").name, "Pagos de nómina"
        )
        self.assertEqual(
            self.env.ref(f"{MODULE}.action_payroll_pay_bank_run").name,
            "Pagar por banco",
        )

    def test_views_in_spanish(self):
        """The payslip's "Paid" and the buttons of the run and the wizard."""
        arch = self.env["hr.payslip"].get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        self.assertIn('string="Pagado"', arch)
        arch = self.env["hr.payslip.run"].get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        self.assertIn("Pagar por banco", arch)
        self.assertIn('string="Pago"', arch)
