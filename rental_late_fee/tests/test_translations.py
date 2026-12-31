# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged
from odoo.tools.misc import file_path, formatLang
from odoo.tools.translate import PoFileReader

from .common import RentalLateFeeCommon

LANG = "es_419"


@tagged("post_install", "-at_install")
class TestTranslations(RentalLateFeeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["rental_return", "rental_late_fee"], [LANG], overwrite=True
        )

    def test_t27_es_po_complete(self):
        """T27 (R6): every term of the module's POT has a Spanish translation
        in es.po, none fuzzy, and both files have the same terms."""
        po = PoFileReader(file_path("rental_late_fee/i18n/es.po")).pofile
        pot = PoFileReader(file_path("rental_late_fee/i18n/rental_late_fee.pot")).pofile
        self.assertFalse([entry.msgid for entry in po.untranslated_entries()])
        self.assertFalse([entry.msgid for entry in po.fuzzy_entries()])
        self.assertEqual({entry.msgid for entry in po}, {entry.msgid for entry in pot})

    def test_t4_description_in_spanish(self):
        """T4, R74, R6: for a Spanish-speaking customer, the charge's
        description (the invoice line's label) is the spec's text, to the
        character; the origin of the policy reads "de la categoría"."""
        self.customer.lang = LANG
        order, _rental = self._rental_ra()
        charge = self._return(order, "2027-03-04 10:00")
        self.assertEqual(
            charge.description,
            "Cargo por devolución tardía — Generador eléctrico 5 kW: 2 "
            "unidad(es), 1 día(s) de retraso (vencía 03/03/2027 18:00, devuelto "
            "04/03/2027 10:00)",
        )
        es = charge.with_context(lang=LANG)
        self.assertEqual(
            es.late_policy_origin_label, "de la categoría Equipos de energía"
        )
        self.assertEqual(es.late_duration, "16 h 0 min")

    def test_r6_labels(self):
        """R6, section G: the policy's model, fields and choices, the
        rental's estimate and the wizard's checkbox are in Spanish."""
        Policy = self.env["rental.late.fee.policy"].with_context(lang=LANG)
        fields = Policy.fields_get(
            [
                "period",
                "rate",
                "grace_hours",
                "grace_mode",
                "rounding",
                "cap_type",
                "cap_value",
                "product_id",
            ]
        )
        self.assertEqual(fields["period"]["string"], "Periodo")
        self.assertEqual(fields["rate"]["string"], "Tarifa")
        self.assertEqual(fields["grace_hours"]["string"], "Tolerancia (horas)")
        self.assertEqual(fields["grace_mode"]["string"], "Uso de la tolerancia")
        self.assertEqual(fields["rounding"]["string"], "Redondeo")
        self.assertEqual(fields["cap_type"]["string"], "Tope")
        self.assertEqual(fields["cap_value"]["string"], "Valor del tope")
        self.assertEqual(fields["product_id"]["string"], "Producto del cargo")
        self.assertEqual(
            dict(fields["period"]["selection"]),
            {"hour": "Por hora", "day": "Por día", "month": "Por mes"},
        )
        model = self.env["ir.model"]._get("rental.late.fee.policy")
        self.assertEqual(
            model.with_context(lang=LANG).name, "Política de cargos por retraso"
        )
        rental_fields = (
            self.env["sale.rental"]
            .with_context(lang=LANG)
            .fields_get(["late_fee_estimate", "late_fee_policy_id"])
        )
        self.assertEqual(
            rental_fields["late_fee_estimate"]["string"], "Cargo estimado a la fecha"
        )
        self.assertEqual(
            rental_fields["late_fee_policy_id"]["string"],
            "Política de cargos por retraso",
        )
        wizard_fields = (
            self.env["rental.return.wizard"]
            .with_context(lang=LANG)
            .fields_get(["late_fee_waive"])
        )
        self.assertEqual(
            wizard_fields["late_fee_waive"]["string"],
            "No cobrar retraso en esta devolución",
        )
        company_fields = (
            self.env["res.company"]
            .with_context(lang=LANG)
            .fields_get(["rental_late_fee_policy_id", "rental_reminder_show_estimate"])
        )
        self.assertEqual(
            company_fields["rental_late_fee_policy_id"]["string"],
            "Política de cargos por retraso por defecto",
        )
        self.assertEqual(
            company_fields["rental_reminder_show_estimate"]["string"],
            "Mostrar el cargo estimado en los avisos",
        )

    def test_r78_terms_in_spanish(self):
        """R78, R6: the terms of the order in Spanish."""
        order = self._rental_order().with_context(lang=LANG)
        currency = self.company.currency_id
        env = order.env

        def money(amount, other=None):
            return formatLang(env, amount, currency_obj=other or currency)

        self.assertEqual(
            order._rental_terms_placeholders()["late_fees"],
            f"Generador eléctrico 5 kW: {money(800)} por día y unidad a partir "
            f"de 18:00 del día de fin, con 2 hora(s) de tolerancia, hasta un "
            f"máximo de {money(2250, order.currency_id)} por unidad",
        )
