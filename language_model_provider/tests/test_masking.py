# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo.tests import BaseCase, tagged

from ..tools.masking import Masker


@tagged("post_install", "-at_install")
class TestMasking(BaseCase):
    def _masker(self):
        masker = Masker()
        masker.add_person("Carla Ficticia")
        masker.add_person("Ana Prueba")
        masker.add_company("Constructora Ficticia SRL")
        masker.add_email("carla@ejemplo.test")
        masker.add_phone("+1 809 555 0101")
        masker.add_identifier("1-99-99999-9")
        return masker

    def test_15_mask_and_unmask(self):
        """Test 15 (R40): the example text, masked and unmasked."""
        masker = self._masker()
        text = (
            "Hola Carla, soy Ana Prueba. Escriba a carla@ejemplo.test o "
            "ventas@otra.test, llame al (809) 555-0101 o al 829.555.0199. "
            "Constructora Ficticia SRL, RNC 1-99-99999-9, cédula 999-9999999-9, "
            "pedido 123456789, reunión el 2026-12-05 a las 10. Total RD$ 1,500,000."
        )
        expected = (
            "Hola [NOMBRE_1], soy [NOMBRE_2]. Escriba a [CORREO_1] o [CORREO_2], "
            "llame al [TELEFONO_1] o al [TELEFONO_2]. [EMPRESA_1], RNC [ID_1], "
            "cédula [ID_2], pedido [ID_3], reunión el 2026-12-05 a las 10. "
            "Total RD$ 1,500,000."
        )
        self.assertEqual(masker.mask(text), expected)
        self.assertEqual(
            masker.unmask("Hola [NOMBRE_1], llame al [TELEFONO_2]. [OTRO_1]"),
            "Hola Carla Ficticia, llame al 829.555.0199. [OTRO_1]",
        )

    def test_15_name_parts(self):
        """Test 15 (R40 rules 1 and 2): name parts are case-sensitive whole
        words; names shorter than three letters are ignored."""
        masker = self._masker()
        self.assertEqual(masker.mask("carla vino"), "carla vino")
        self.assertEqual(masker.mask("CARLA FICTICIA vino"), "[NOMBRE_1] vino")
        self.assertEqual(masker.mask("Carlana y Ficticia"), "Carlana y [NOMBRE_1]")
        self.assertIsNone(masker.add_person("Al"))
        self.assertEqual(masker.mask("llame al Al"), "llame al Al")

    def test_40_numbering_and_same_values(self):
        """R40 rules 1, 4 and 5: numbering per kind, same value same
        placeholder; phones by their last ten digits, identifiers by digits."""
        masker = Masker()
        self.assertEqual(masker.add_phone("809-555-0101"), "[TELEFONO_1]")
        self.assertEqual(masker.add_phone("+1 (809) 555 0101"), "[TELEFONO_1]")
        self.assertEqual(masker.add_identifier("199999999"), "[ID_1]")
        self.assertIsNone(masker.add_email(""))
        self.assertIsNone(masker.add_company("AB"))
        self.assertEqual(
            masker.mask("Tel 8095550101, RNC 1-99-99999-9, otro 849 555 0123"),
            "Tel [TELEFONO_1], RNC [ID_1], otro [TELEFONO_2]",
        )
        self.assertEqual(masker.unmask("[TELEFONO_1] [ID_1]"), "809-555-0101 199999999")
        self.assertEqual(
            masker.mask("Ventas@Otra.test y ventas@otra.test"),
            "[CORREO_1] y [CORREO_1]",
        )
        self.assertEqual(masker.unmask("[CORREO_1]"), "Ventas@Otra.test")

    def test_40_dates_and_short_numbers(self):
        """R40 rules 3 and 7: dates inside a phone-like match are left alone;
        local 7-digit numbers are not masked."""
        masker = Masker()
        self.assertEqual(
            masker.mask("el 2026-12-05 10 20 30 y 555-0101"),
            "el 2026-12-05 10 20 30 y 555-0101",
        )
        self.assertEqual(
            masker.mask("reunión el 2026-12-05 a las 10, llame al 5550101"),
            "reunión el 2026-12-05 a las 10, llame al 5550101",
        )

    def test_40_placeholders_are_not_masked_again(self):
        """R40: text that already contains placeholders or brackets is kept."""
        masker = Masker()
        masker.add_person("Nombre Ficticio")
        self.assertEqual(
            masker.mask("[NOMBRE_1] y Nombre Ficticio"), "[NOMBRE_1] y [NOMBRE_1]"
        )
        self.assertEqual(masker.mask(""), "")
        self.assertEqual(masker.unmask(""), "")
