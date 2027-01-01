"""The values of a reading (R17-R19, R27) and the checks the text rules give
(R21.2, R27.2)."""

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import COMPANY_RNC, SUPPLIER_RNC, BillReadingCommon

ALL_KEYS = [
    "supplier_rnc",
    "supplier_name",
    "buyer_rnc",
    "fiscal_number",
    "modified_fiscal_number",
    "invoice_date",
    "ncf_expiry",
    "due_date",
    "currency",
    "taxable_18",
    "itbis_18",
    "taxable_16",
    "itbis_16",
    "exempt",
    "tip",
    "other_taxes",
    "total",
    "purchase_kind",
    "security_code",
    "signature_time",
]


@tagged("post_install_l10n", "post_install", "-at_install")
class TestValues(BillReadingCommon):
    # The made-up documents are dated January 2027: the clock is set after
    # them, so that no "date in the future" check opens (R44).
    frozen_now = "2027-01-20 15:00:00"

    def test_01_values_of_b01(self):
        """Test 1, the values: each with its source, confidence and state, and
        the source detail in the reader's language."""
        reading, _bill = self.upload("B01")
        values = self.values(reading)
        self.assertEqual(list(values), ALL_KEYS)
        self.assertEqual(
            self.current(reading),
            {
                "supplier_rnc": (SUPPLIER_RNC, "text", "high"),
                "supplier_name": ("Suministros Ficticios SRL", "text", "low"),
                "buyer_rnc": (COMPANY_RNC, "text", "high"),
                "fiscal_number": ("B0100000123", "text", "high"),
                "ncf_expiry": ("2027-12-31", "text", "high"),
                "invoice_date": ("2027-01-15", "text", "high"),
                "taxable_18": ("2500.00", "text", "high"),
                "itbis_18": ("450.00", "text", "high"),
                "exempt": ("1000.00", "text", "high"),
                "total": ("3950.00", "text", "high"),
                "currency": ("DOP", "default", "low"),
                "purchase_kind": ("services", "default", "low"),
            },
        )
        self.assertEqual(
            set(values[key].state for key in ALL_KEYS if values[key].value),
            {"suggested"},
        )
        self.assertEqual(
            values["supplier_rnc"].detail, "Página 1, línea 2: «RNC: 1-99-00902-9»"
        )
        self.assertEqual(values["currency"].detail, "Configuración de la empresa")
        self.assertEqual(values["taxable_18"].label, "Gravado al 18 %")
        self.assertEqual(values["supplier_rnc"].label, "RNC del proveedor")
        self.assertEqual(values["total"].display_value, "3,950.00")
        self.assertEqual(values["invoice_date"].display_value, "15/01/2027")
        self.assertEqual(values["purchase_kind"].display_value, "Servicios")
        self.assertFalse(values["tip"].source)
        self.assertFalse(self.open_checks(reading))

    def test_r17_company_default_kind(self):
        """R17, R41: the company's default kind of purchase is the default."""
        self.company.l10n_do_bill_purchase_kind = "goods"
        reading, _bill = self.upload("B01")
        self.assertEqual(
            self.current(reading)["purchase_kind"], ("goods", "default", "low")
        )

    def test_r17_currency_from_the_text(self):
        """R24: a currency named in the text is a text value."""
        reading, _bill = self.upload_lines(
            ["Proveedor Extranjero", "RNC: 199009029", "Total: US$ 100.00"]
        )
        self.assertEqual(self.current(reading)["currency"][:2], ("USD", "text"))

    def test_r27_computed_values(self):
        """R27.2 on B01-16: the split values show their formula."""
        reading, _bill = self.upload("B01-16")
        current = self.current(reading)
        self.assertEqual(current["taxable_16"], ("1000.00", "computed", "medium"))
        self.assertEqual(current["itbis_16"], ("160.00", "computed", "medium"))
        self.assertNotIn("taxable_18", current)
        self.assertEqual(
            self.values(reading)["itbis_16"].detail,
            "Calculado: 160.00 = 16 % de 1,000.00",
        )
        self.assertFalse(self.open_checks(reading))

    def test_r21_several_fiscal_numbers(self):
        """R21.2: the check names the numbers; severity warning."""
        reading, _bill = self.upload_lines(
            [
                "Suministros Ficticios SRL",
                "RNC: 199009029",
                "NCF: B0100000123",
                "Pedido ligado a B0100000124",
                "Total a pagar: 118.00",
            ]
        )
        self.assertEqual(
            self.current(reading)["fiscal_number"], ("B0100000123", "text", "medium")
        )
        check = self.open_checks(reading)["several_fiscal_numbers"]
        self.assertEqual(check.severity, "warning")
        self.assertEqual(
            check.message,
            "El documento muestra varios comprobantes: B0100000123, B0100000124. "
            "Verifique el elegido.",
        )

    def test_10_itbis_rate_unknown(self):
        """Test 10, last case, on a reading: no rate fits → the check, and no
        amount per rate."""
        reading, _bill = self.upload_lines(
            [
                "Suministros Ficticios SRL",
                "RNC: 199009029",
                "Subtotal: 3,500.00",
                "ITBIS: 450.00",
                "Total: 3,950.00",
            ]
        )
        current = self.current(reading)
        self.assertEqual(current["total"], ("3950.00", "text", "high"))
        self.assertFalse([key for key in current if key.startswith("taxable")])
        check = self.open_checks(reading)["itbis_rate_unknown"]
        self.assertEqual(check.severity, "error")
        self.assertEqual(
            check.message,
            "El ITBIS 450.00 no corresponde a ninguna tasa sobre 3,500.00; ingrese "
            "los montos por tasa.",
        )

    def test_r18_rate_keys_follow_the_company(self):
        """R18: one taxable and one ITBIS key per rate of R43.1."""
        self.company.l10n_do_bill_itbis_rate_ids.filtered(
            lambda rate: rate.rate == 16
        ).with_user(self.marta).unlink()
        reading, _bill = self.upload("B01")
        self.assertNotIn("taxable_16", self.values(reading))
        self.assertIn("taxable_18", self.values(reading))

    def test_r17_read_again_replaces_the_values(self):
        """R17: reading the file again gives fresh values, one per key."""
        reading, _bill = self.upload("B01")
        reading.with_user(self.luis).action_read_again()
        self.assertEqual(list(self.values(reading)), ALL_KEYS)
        self.assertEqual(
            self.current(reading)["fiscal_number"], ("B0100000123", "text", "high")
        )

    def test_r4_values_rights(self):
        """R4: invoicing users read the values; users without accounting
        rights do not."""
        reading, _bill = self.upload("B01")
        self.assertTrue(reading.with_user(self.luis).value_ids)
        outsider = self.make_user(
            "Pedro Ventas", "pedro_ventas", self.groups("base.group_user")
        )
        with self.assertRaises(AccessError):
            reading.with_user(outsider).value_ids.mapped("value")
