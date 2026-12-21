# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).
from odoo.tests import TransactionCase, tagged

from odoo.addons.l10n_do_bank_payment_file.file_text import (
    amount_to_cents,
    normalize_email,
    normalize_identification,
    normalize_phone,
    normalize_text,
)


@tagged("post_install", "-at_install")
class TestNormalize(TransactionCase):
    def test_at13_names_and_descriptions(self):
        """AT-13 (R41, R42): one function normalises every name and description:
        accents dropped (NFKD), upper case, - / _ as spaces, other characters
        removed, spaces collapsed, cut to the field, trimmed."""
        cases = [
            ("Suplidora Ñame & Hijos, S.R.L.", "SUPLIDORA NAME HIJOS SRL"),
            ("Construcciones Ávila & Peña S.A.S. #2", "CONSTRUCCIONES AVILA PENA SAS"),
            (
                "Distribuidora Internacional de Productos Agrícolas del Cibao SRL",
                "DISTRIBUIDORA INTERNACIONAL DE",
            ),
            ("  Pago -- nómina / 1ª quincena  ", "PAGO NOMINA 1A QUINCENA"),
            ("%#&", ""),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(normalize_text(value, 30), expected)

    def test_r42_details(self):
        """R42: ü becomes U, digits are kept (Q10), underscores and slashes are
        spaces; empty input gives an empty field."""
        self.assertEqual(normalize_text("Pingüino_3/b", 30), "PINGUINO 3 B")
        self.assertEqual(normalize_text(False, 30), "")
        self.assertEqual(
            normalize_text("FACT-1001 - FACT-1002", 30), "FACT 1001 FACT 1002"
        )
        self.assertEqual(normalize_text("abcdef", 3), "ABC")
        # The result is plain ASCII (R34).
        self.assertTrue(normalize_text("Ça coûte 5€ — ½", 30).isascii())

    def test_r43_identification(self):
        """R43: tax ID keeps only letters and digits, in upper case."""
        self.assertEqual(normalize_identification("1-99-00008-2"), "199000082")
        self.assertEqual(normalize_identification("001-0000000-9"), "00100000009")
        self.assertEqual(normalize_identification("do 199.000.021"), "DO199000021")
        self.assertEqual(normalize_identification(False), "")

    def test_r45_email(self):
        """R45: an email is written only when it has the expected shape and at
        most 50 characters; otherwise the field is empty."""
        self.assertEqual(
            normalize_email("pagos@suplidora.example"), "pagos@suplidora.example"
        )
        self.assertEqual(normalize_email("cobros@ste"), "")
        self.assertEqual(normalize_email("Pagos <pagos@suplidora.example>"), "")
        self.assertEqual(normalize_email("a+b@suplidora.example"), "")
        self.assertEqual(normalize_email(False), "")
        long_email = "a" * 40 + "@x.example"  # 50 characters
        self.assertEqual(normalize_email(long_email), long_email)
        self.assertEqual(normalize_email("a" + long_email), "")

    def test_r46_phone(self):
        """R46: digits only, a leading 1 of an 11-digit number dropped, written
        only with exactly 10 digits."""
        self.assertEqual(normalize_phone("+1 809-555-0101"), "8095550101")
        self.assertEqual(normalize_phone("809-555-0102"), "8095550102")
        self.assertEqual(normalize_phone("(809) 555 0103"), "8095550103")
        self.assertEqual(normalize_phone("555-0103"), "")
        self.assertEqual(normalize_phone("+34 809 555 0103"), "")
        self.assertEqual(normalize_phone(False), "")

    def test_r38_cents(self):
        """AT-15 (R38): amounts become whole cents with the currency's rounding;
        0.29 and 0.57 are not truncated to 28 and 56."""
        dop = self.env.ref("base.DOP")
        self.assertEqual(int(0.29 * 100), 28)  # the naive conversion this avoids
        self.assertEqual(amount_to_cents(0.29, dop), 29)
        self.assertEqual(amount_to_cents(0.57, dop), 57)
        self.assertEqual(amount_to_cents(1234.56, dop), 123456)
        self.assertEqual(amount_to_cents(17500.50, dop), 1750050)
        self.assertEqual(amount_to_cents(9999999999.99, dop), 999999999999)
        self.assertEqual(amount_to_cents(10000000000.00, dop), 1000000000000)
