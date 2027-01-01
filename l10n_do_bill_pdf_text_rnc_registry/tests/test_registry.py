from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_bill_pdf_text.tests.common import (
    UNKNOWN_RNC,
    WRONG_DIGIT_RNC,
)
from odoo.addons.l10n_do_bill_pdf_text.tests.test_bill import BillCommon
from odoo.addons.l10n_do_bill_pdf_text.tools import texts

LIST_DATE = "2027-01-15"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestRegistryBridge(BillCommon):
    """Test 33 of specs/l10n_do_bill_pdf_text.md (R30), with the spec's
    fictional numbers and names."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["l10n_do_bill_pdf_text_rnc_registry"], ["es_DO"], overwrite=True
        )
        cls.env["l10n_do_rnc.registry"]._set_param("list_date", LIST_DATE)

    def add_entry(self, number, name):
        # sudo: entries are written only by the registry's import (its R17).
        return (
            self.env["l10n_do_rnc.entry"]
            .sudo()
            .create(
                {
                    "number": number,
                    "legal_name": name,
                    "status": "ACTIVO",
                    "listed": True,
                }
            )
        )

    def supplier_names(self, reading):
        """[(value, source, confidence, detail)] of supplier_name: the
        current value first, then its alternatives."""
        record = self.values(reading)["supplier_name"]
        found = [(record.value, record.source, record.confidence, record.detail)]
        env = self.env(context={"lang": "es_DO"})
        for other in record.alternatives or []:
            detail = texts.source_detail(
                env, other.get("detail_code"), other.get("detail_params") or {}
            )
            found.append((other["value"], other["source"], other["confidence"], detail))
        return found

    def test_33_supplier_name_and_create_from_registry(self):
        """R30.1, R30.3: the registry's legal name with the list date; "Crear
        proveedor desde el registro" creates the supplier and closes the
        check."""
        self.add_entry(UNKNOWN_RNC, "Proveedora Listada SRL")
        reading, bill = self.upload("B01-LISTED")
        self.assertIn(
            (
                "Proveedora Listada SRL",
                "registry",
                "medium",
                "Registro de contribuyentes de la DGII del 15/01/2027",
            ),
            self.supplier_names(reading),
        )
        self.assertIn("supplier_not_found", self.open_checks(reading))
        self.assertTrue(bill.l10n_do_bill_in_registry)
        self.as_user(bill).action_l10n_do_bill_create_supplier_registry()
        partner = bill.partner_id
        self.assertEqual(partner.name, "Proveedora Listada SRL")
        self.assertEqual(partner.vat, UNKNOWN_RNC)
        self.assertTrue(partner.is_company)
        self.assertEqual(partner.country_id, self.env.ref("base.do"))
        self.assertNotIn("supplier_not_found", self.open_checks(reading))
        self.assertFalse(bill.l10n_do_bill_in_registry)

    def test_33_registry_name_differs_from_the_printed_one(self):
        """R30.3: the supplier takes the registry's legal name, not the name
        printed on the document."""
        self.add_entry(UNKNOWN_RNC, "Proveedora Listada del Registro SRL")
        reading, bill = self.upload("B01-LISTED")
        names = self.supplier_names(reading)
        self.assertIn(
            ("Proveedora Listada del Registro SRL", "registry", "medium"),
            [name[:3] for name in names],
        )
        self.as_user(bill).action_l10n_do_bill_create_supplier_registry()
        self.assertEqual(bill.partner_id.name, "Proveedora Listada del Registro SRL")

    def test_33_not_listed(self):
        """R30: no entry, or an entry no longer listed → no registry value and
        no registry action; R40's action is still there."""
        entry = self.add_entry(UNKNOWN_RNC, "Proveedora Listada SRL")
        entry.sudo().listed = False
        reading, bill = self.upload("B01-LISTED")
        self.assertNotIn("registry", [name[1] for name in self.supplier_names(reading)])
        self.assertFalse(bill.l10n_do_bill_in_registry)
        with self.assertRaises(UserError) as caught:
            self.as_user(bill).action_l10n_do_bill_create_supplier_registry()
        self.assertEqual(
            caught.exception.args[0],
            "La lista de contribuyentes de la DGII no incluye el RNC del proveedor.",
        )

    def test_33_listed_number_passes_the_check_digit(self):
        """R30.2: a registry entry for 199009020 makes B01-DIGIT pass the
        check digit (no rnc_check_digit)."""
        reading, _bill = self.upload("B01-DIGIT")
        self.assertIn("rnc_check_digit", self.open_checks(reading))
        self.add_entry(WRONG_DIGIT_RNC, "Proveedora del Dígito SRL")
        reading, _bill = self.upload_lines(
            [
                line.replace("B0100000123", "B0100000124")
                for line in self.fixture_lines("B01-DIGIT")
            ]
        )
        self.assertNotIn("rnc_check_digit", self.open_checks(reading))
        self.assertIn("supplier_not_found", self.open_checks(reading))
