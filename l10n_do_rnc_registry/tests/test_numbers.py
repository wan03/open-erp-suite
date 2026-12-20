from odoo.exceptions import ValidationError
from odoo.tests import tagged

from ..tools.numbers import cedula_check_digit, check_digit_passes, rnc_check_digit
from .common import RncCommon


@tagged("post_install", "-at_install")
class TestNumbers(RncCommon):
    def test_r9_rnc_check_digit_table(self):
        """R9: the spec's table, including r = 0, 1 and 10."""
        self.assertEqual(rnc_check_digit("199000005"), 5)
        self.assertEqual(rnc_check_digit("199000082"), 2)
        self.assertEqual(rnc_check_digit("199000031"), 1)
        self.assertEqual(rnc_check_digit("199000021"), 1)
        self.assertTrue(check_digit_passes("199000005"))
        self.assertFalse(check_digit_passes("199000006"))

    def test_r10_cedula_check_digit(self):
        """R10: Luhn on the first ten digits."""
        self.assertEqual(cedula_check_digit("99900000011"), 1)
        self.assertTrue(check_digit_passes("99900000011"))
        self.assertFalse(check_digit_passes("99900000012"))

    def test_at01_registry_check_on_empty_registry(self):
        """AT-1 (R6, R8, R9, R10, R12): registry check on an empty registry."""
        check = self.Registry.check("1-99-00000-5")
        self.assertEqual(check["number"], "199000005")
        self.assertEqual(check["kind"], "rnc")
        self.assertEqual(check["check_digit"], "pass")
        self.assertFalse(check["entry"])
        self.assertFalse(check["loaded"])
        self.assertFalse(check["list_date"])
        self.assertEqual(self.Registry.check("199000006")["check_digit"], "fail")
        for number in ("199000082", "199000031", "199000021"):
            self.assertEqual(self.Registry.check(number)["check_digit"], "pass")
        check = self.Registry.check("999-0000001-1")
        self.assertEqual(
            (check["number"], check["kind"], check["check_digit"]),
            ("99900000011", "cedula", "pass"),
        )
        check = self.Registry.check("99900000012")
        self.assertEqual((check["kind"], check["check_digit"]), ("cedula", "fail"))
        check = self.Registry.check("12345")
        self.assertEqual((check["kind"], check["check_digit"]), ("wrong_length", "na"))
        check = self.Registry.check("")
        self.assertEqual((check["kind"], check["check_digit"]), ("none", "na"))
        self.assertEqual(self.Registry.check(False)["kind"], "none")
        # R6: dots, spaces and a DO prefix are removed; leading zeros kept.
        self.assertEqual(
            self.Registry.check("DO 001.0000001 1")["number"], "00100000011"
        )

    def test_at02_listed_numbers_pass(self):
        """AT-2 (R11, R12, R13): a listed number passes whatever its check
        digit, also for Community's base_vat check."""
        Partner = self.env["res.partner"]
        do = self.env.ref("base.do")
        with self.assertRaises(ValidationError):
            Partner.create({"name": "Luisa", "country_id": do.id, "vat": "99900000010"})
        self.load()
        check = self.Registry.check("99900000010")
        self.assertTrue(check["entry"])
        self.assertTrue(check["listed"])
        self.assertEqual(check["check_digit"], "pass")
        self.assertTrue(check["loaded"])
        luisa = Partner.create(
            {"name": "Luisa", "country_id": do.id, "vat": "99900000010"}
        )
        self.assertEqual(luisa.vat, "99900000010")
        with self.assertRaises(ValidationError):
            Partner.create({"name": "X", "country_id": do.id, "vat": "99900000012"})
        # R13: nothing that Community accepts is refused.
        self.assertTrue(Partner.check_vat_do("199000064"))

    def test_r12_one_query(self):
        """R12: a lookup is one indexed query."""
        self.load()
        self.Registry.check("199000005")  # warm the parameters cache
        self.env.invalidate_all()
        self.Registry._get_state()
        with self.assertQueryCount(1):
            self.Registry.check("199000013")
