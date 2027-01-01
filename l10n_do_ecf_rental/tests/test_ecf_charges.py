# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""T28 (a) to (c): charge invoices are ordinary e-CF (R120)."""

from odoo.tests import tagged

from .common import ID_DOC, ITEM, TOTALS, EcfRentalCommon

ITEM_TAGS = (
    "NombreItem",
    "IndicadorBienoServicio",
    "IndicadorFacturacion",
    "CantidadItem",
    "PrecioUnitarioItem",
    "MontoItem",
)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestEcfCharges(EcfRentalCommon):
    def _late_fee_invoice(self):
        """Test 4 on C-DO: 2 GEN back at 2027-03-04 10:00, one late-fee charge
        of 1,600.00, invoiced and posted the same day."""
        order, _rental = self._ra_do()
        charges = self._return(order, "2027-03-04 10:00")
        self.assertEqual(len(charges), 1)
        self.assertEqual(charges.amount, 1600.0)
        invoice = self._invoice_charges(charges, "2027-03-04 11:00")
        return order, charges, invoice

    def test_t28_a_additional_rent(self):
        """T28 (a), R120, R75: L2 "additional rent": the charge invoice is an
        e-CF 31 for the customer with an RNC; one service item with the
        ITBIS of the rental service."""
        _order, charge, invoice = self._late_fee_invoice()
        self.assertEqual(invoice.invoice_line_ids.tax_ids, self.tax_18)
        self.assertEqual(invoice.amount_total, 1888.0)
        self.assertEqual(invoice.l10n_do_ecf_type_code, "31")
        self.assertTrue(invoice.l10n_do_ecf_encf.startswith("E31"))
        self.assertEqual(charge.state, "invoiced")
        tree = self._ecf(invoice)
        self.assertEqual(len(tree.findall(ITEM)), 1)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "31",
                "Encabezado/Comprador/RNCComprador": "199009002",
                f"{ITEM}/IndicadorBienoServicio": "2",
                f"{ITEM}/IndicadorFacturacion": "1",
                f"{ITEM}/MontoItem": "1600.00",
                f"{TOTALS}/MontoGravadoI1": "1600.00",
                f"{TOTALS}/TotalITBIS1": "288.00",
                f"{TOTALS}/MontoTotal": "1888.00",
                f"{TOTALS}/MontoAvancePago": None,
            },
        )

    def test_t28_b_compensation(self):
        """T28 (b), R120, R75: L2 "compensation" with L5 "none": the line has
        no tax and is written as exempt (l10n_do_ecf R30)."""
        self._choose_legal_settings(self.company, late="compensation")
        _order, _charge, invoice = self._late_fee_invoice()
        self.assertFalse(invoice.invoice_line_ids.tax_ids)
        self.assertEqual(invoice.amount_total, 1600.0)
        tree = self._ecf(invoice)
        self.assertXmlValues(
            tree,
            {
                f"{ID_DOC}/TipoeCF": "31",
                f"{ITEM}/IndicadorBienoServicio": "2",
                f"{ITEM}/IndicadorFacturacion": "4",
                f"{TOTALS}/MontoExento": "1600.00",
                f"{TOTALS}/MontoGravadoI1": None,
                f"{TOTALS}/TotalITBIS1": None,
                f"{TOTALS}/MontoTotal": "1600.00",
            },
        )

    def test_t28_c_loss_sale_of_goods(self):
        """T28 (c), R120, R26, R31: L4 "sale of goods": a loss of 1 GEN for
        60,000.00 is invoiced on GEN itself, a good, with GEN's ITBIS."""
        self._choose_legal_settings(self.company, loss="sale_of_goods")
        order, _rental = self._ra_do()
        wizard = self._return_wizard(order, "2027-03-03 17:00", user=self.user_sal)
        wizard.line_ids.write({"qty_good": 1.0, "qty_lost": 1.0})
        self.assertEqual(wizard.line_ids.loss_amount, 60000.0)
        self._confirm_wizard(wizard, "2027-03-03 17:00")
        charges = order.rental_charge_ids
        self.assertEqual(charges.mapped("kind"), ["loss"])
        invoice = self._invoice_charges(charges, "2027-03-04 11:00")
        line = invoice.invoice_line_ids
        self.assertEqual(line.product_id, self.gen)
        self.assertEqual(line.tax_ids, self.tax_18)
        tree = self._ecf(invoice)
        self.assertEqual(
            self._items(tree, *ITEM_TAGS),
            [
                (
                    "Generador eléctrico 5 kW",
                    "1",
                    "1",
                    "1.00",
                    "60000.00",
                    "60000.00",
                )
            ],
        )
        self.assertXmlValues(
            tree,
            {
                f"{TOTALS}/MontoGravadoI1": "60000.00",
                f"{TOTALS}/TotalITBIS1": "10800.00",
                f"{TOTALS}/MontoTotal": "70800.00",
            },
        )

    def test_t28_consumer_gets_type_32(self):
        """R120: a customer without an RNC gets an e-CF 32, chosen by
        l10n_do_ecf, as any other invoice."""
        consumer = self.env["res.partner"].create(
            {"name": "Consumidora Ficticia", "company_id": self.company.id}
        )
        order, _rental = self._ra_do(partner=consumer)
        charges = self._return(order, "2027-03-04 10:00")
        invoice = self._invoice_charges(charges, "2027-03-04 11:00")
        self.assertEqual(invoice.l10n_do_ecf_type_code, "32")
        self.assertXmlValues(
            self._ecf(invoice),
            {f"{ID_DOC}/TipoeCF": "32", f"{TOTALS}/MontoTotal": "1888.00"},
        )
