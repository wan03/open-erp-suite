"""Unit tests of the built-in Dominican text rules (spec section D, R16,
R20-R27) on normalised lines. No database is used."""

from odoo.tests import BaseCase, tagged

from ..tools import normalise, textrules
from .fixtures import make_fixtures

COMPANY_RNC = "199009012"
RATES = (18, 16)


def read(*lines, pages=None, company_rnc=COMPANY_RNC, rates=RATES):
    """read_text on one page of lines; returns ({key: candidate}, result)."""
    result = textrules.read_text(pages or [list(lines)], company_rnc, rates)
    return {item["key"]: item for item in result["values"]}, result


def value(found, key):
    return found[key]["value"] if key in found else None


def computed(*lines, **options):
    found, _result = read(*lines, **options)
    current, notes = textrules.compute_amounts(found, RATES)
    return current, notes


@tagged("post_install_l10n", "post_install", "-at_install")
class TestNormalisation(BaseCase):
    def test_r16_normalised_lines(self):
        """R16: NFKC, odd spaces and tabs to one space, no trailing spaces,
        no empty lines."""
        page = "Total\u00a0a\tpagar:  RD$ 3,950.00   \n\n   \nＮＣＦ: B0100000123\n"
        self.assertEqual(
            normalise.normalise_page(page),
            ["Total a pagar: RD$ 3,950.00", "NCF: B0100000123"],
        )

    def test_r16_text_layer_threshold(self):
        """R16: fewer than 20 characters other than spaces is no text layer."""
        self.assertEqual(normalise.meaningful_chars([["a b c"], ["d"]]), 4)
        self.assertEqual(normalise.meaningful_chars([["x" * 20]]), 20)

    def test_fold_keeps_positions(self):
        """Section D: labels match after folding case and accents; ñ is kept,
        and the folded text keeps the positions of the original."""
        text = "Válido HASTA Año"
        folded = normalise.fold(text)
        self.assertEqual(folded, "valido hasta año")
        self.assertEqual(len(folded), len(text))


@tagged("post_install_l10n", "post_install", "-at_install")
class TestRncRule(BaseCase):
    def test_r20_b01(self):
        """R20.1, R20.2: the company's RNC is the buyer, the only other
        labelled RNC is the issuer, both high."""
        found, result = read(
            "Suministros Ficticios SRL",
            "RNC: 1-99-00902-9",
            "Cliente: Compradora Ficticia SRL",
            "RNC Cliente: 199009012",
        )
        self.assertEqual(value(found, "supplier_rnc"), "199009029")
        self.assertEqual(found["supplier_rnc"]["confidence"], "high")
        self.assertEqual(
            found["supplier_rnc"]["detail_params"],
            {"page": 1, "line": 2, "text": "RNC: 1-99-00902-9"},
        )
        self.assertEqual(value(found, "buyer_rnc"), COMPANY_RNC)
        self.assertEqual(found["buyer_rnc"]["confidence"], "high")
        self.assertEqual(result["labelled_rncs"], ["199009029", COMPANY_RNC])

    def test_r20_written_forms(self):
        """R20: 9 digits written with or without dashes, and 11 digits."""
        for written in ("1-99-00902-9", "199-00902-9", "19900902-9", "199009029"):
            with self.subTest(written):
                found, _result = read(f"R.N.C.: {written}")
                self.assertEqual(value(found, "supplier_rnc"), "199009029")
        found, _result = read("RNC/Cédula: 001-0000000-9")
        self.assertEqual(value(found, "supplier_rnc"), "00100000009")

    def test_r20_within_25_characters(self):
        """R20: the number must follow the label within 25 characters."""
        found, _result = read("RNC del emisor, según el registro oficial: 199009029")
        self.assertNotEqual(found.get("supplier_rnc", {}).get("confidence"), "high")

    def test_r20_several_issuers(self):
        """R20.2: with two other labelled RNCs, the first is the issuer, medium."""
        found, _result = read("RNC: 199009029", "RNC: 199009053")
        self.assertEqual(value(found, "supplier_rnc"), "199009029")
        self.assertEqual(found["supplier_rnc"]["confidence"], "medium")
        self.assertNotIn("buyer_rnc", found)

    def test_r20_buyer_label(self):
        """R20.3: another RNC after a buyer label is the buyer when the
        company's RNC was not found."""
        found, _result = read("RNC: 1-99-00902-9", "RNC Cliente: 199009037")
        self.assertEqual(value(found, "supplier_rnc"), "199009029")
        self.assertEqual(found["supplier_rnc"]["confidence"], "high")
        self.assertEqual(value(found, "buyer_rnc"), "199009037")
        self.assertEqual(found["buyer_rnc"]["confidence"], "high")

    def test_r20_unlabelled(self):
        """R20.4: with no label, the first number of page 1 with a right
        check digit that is not the company's is the issuer, low."""
        found, _result = read(
            "Cliente 199009012",
            "Código 199009020",
            "Emisor 199009029",
        )
        self.assertEqual(value(found, "supplier_rnc"), "199009029")
        self.assertEqual(found["supplier_rnc"]["confidence"], "low")
        found, _result = read("Hoja 1", pages=[["Hoja 1"], ["Emisor 199009029"]])
        self.assertNotIn("supplier_rnc", found)

    def test_r20_wrong_check_digit_labelled(self):
        """R20: a labelled RNC is taken even with a wrong check digit (check
        rnc_check_digit reports it later)."""
        found, _result = read("RNC: 1-99-00902-0")
        self.assertEqual(value(found, "supplier_rnc"), "199009020")


@tagged("post_install_l10n", "post_install", "-at_install")
class TestFiscalNumberRule(BaseCase):
    def test_r21_labelled(self):
        """R21.2: the first candidate after a fiscal-number label, high."""
        found, result = read("NCF: B0100000123", "Comprobante Fiscal: B0100000123")
        self.assertEqual(value(found, "fiscal_number"), "B0100000123")
        self.assertEqual(found["fiscal_number"]["confidence"], "high")
        self.assertFalse(result["several_fiscal_numbers"])

    def test_r21_label_on_previous_line(self):
        found, _result = read("e-NCF:", "E310000000101")
        self.assertEqual(value(found, "fiscal_number"), "E310000000101")
        self.assertEqual(found["fiscal_number"]["confidence"], "high")

    def test_r21_spaces_and_dashes(self):
        """R21: spaces and dashes inside the token are removed."""
        found, _result = read("NCF: B01-00000123")
        self.assertEqual(value(found, "fiscal_number"), "B0100000123")

    def test_r21_several_numbers(self):
        """R21.2: other candidates that differ make the value medium and give
        several_fiscal_numbers."""
        found, result = read("NCF: B0100000123", "Pedido ligado a B0100000124")
        self.assertEqual(value(found, "fiscal_number"), "B0100000123")
        self.assertEqual(found["fiscal_number"]["confidence"], "medium")
        self.assertEqual(
            result["several_fiscal_numbers"], ["B0100000123", "B0100000124"]
        )

    def test_r21_modified(self):
        """R21.1: after a modified-number label, same or next line."""
        found, _result = read(
            "NCF: B0400000007", "NCF modificado: B0100000123", "Total: 590.00"
        )
        self.assertEqual(value(found, "fiscal_number"), "B0400000007")
        self.assertEqual(value(found, "modified_fiscal_number"), "B0100000123")
        found, _result = read("Modifica al NCF", "B0100000123", "NCF: B0400000007")
        self.assertEqual(value(found, "modified_fiscal_number"), "B0100000123")
        self.assertEqual(value(found, "fiscal_number"), "B0400000007")

    def test_r21_unlabelled(self):
        """R21.3: no label (ODD: "Comprobante No." is not a label) → the first
        candidate, low."""
        found, _result = read("Servicios Raros SRL", "Comprobante No. B0100000999")
        self.assertEqual(value(found, "fiscal_number"), "B0100000999")
        self.assertEqual(found["fiscal_number"]["confidence"], "low")

    def test_r21_type_16_kept(self):
        """R21: B16 is kept so that fiscal_number_invalid can name it; other
        shapes are not candidates."""
        found, _result = read("NCF: B1600000001")
        self.assertEqual(value(found, "fiscal_number"), "B1600000001")
        found, _result = read("NCF: B0500000001", "Pedido B0100001")
        self.assertNotIn("fiscal_number", found)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestDateRule(BaseCase):
    def test_09_dates(self):
        """Test 9 (R22)."""
        cases = [
            ("Fecha: 15/01/2027", "invoice_date", "2027-01-15"),
            ("Fecha de emisión: 2027-01-15", "invoice_date", "2027-01-15"),
            ("Fecha: 15 de enero de 2027", "invoice_date", "2027-01-15"),
            ("Fecha: 15-ene-2027", "invoice_date", None),
            ("Fecha de vencimiento: 31/12/2027", "ncf_expiry", "2027-12-31"),
            ("Fecha de vencimiento: 14/02/2027", "due_date", "2027-02-14"),
            ("Fecha: 31/02/2027", "invoice_date", None),
            ("Fecha: 15/01/27", "invoice_date", None),
        ]
        for line, key, expected in cases:
            with self.subTest(line):
                found, _result = read(line)
                self.assertEqual(value(found, key), expected)
                if expected:
                    self.assertEqual(found[key]["confidence"], "high")
        found, _result = read("Fecha de vencimiento: 31/12/2027")
        self.assertNotIn("invoice_date", found)
        found, _result = read("Fecha: 31/02/2027")
        self.assertEqual(found, {})

    def test_r22_other_forms(self):
        found, _result = read("Fecha: 15.01.2027")
        self.assertEqual(value(found, "invoice_date"), "2027-01-15")
        found, _result = read("Fecha: 5 de sep de 2027")
        self.assertEqual(value(found, "invoice_date"), "2027-09-05")
        found, _result = read("Fecha: 15-01-2027")
        self.assertEqual(value(found, "invoice_date"), "2027-01-15")

    def test_r22_labels(self):
        """R22.1-R22.3 on B01's lines and with a due date."""
        found, _result = read(
            "Válido hasta: 31/12/2027",
            "Fecha: 15/01/2027",
            "Fecha límite de pago: 14/02/2027",
        )
        self.assertEqual(value(found, "ncf_expiry"), "2027-12-31")
        self.assertEqual(value(found, "invoice_date"), "2027-01-15")
        self.assertEqual(value(found, "due_date"), "2027-02-14")

    def test_r22_unlabelled_first_date_of_page_1(self):
        """R22.3: no issue label → the first date of page 1 not used by the
        expiry or due date, low; the digital signature time is not a date of
        issue."""
        found, _result = read(
            "Válido hasta: 31/12/2027", "Emitida el 15/01/2027 en Santo Domingo"
        )
        self.assertEqual(value(found, "invoice_date"), "2027-01-15")
        self.assertEqual(found["invoice_date"]["confidence"], "low")
        found, _result = read("Fecha de Firma Digital: 10-11-2026 09:15:00")
        self.assertNotIn("invoice_date", found)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestAmountRule(BaseCase):
    def test_10_amounts(self):
        """Test 10 (R23)."""
        cases = [
            ("Total a pagar: RD$ 3,950.00", "total", "3950.00"),
            ("Total: 3.950,00", "total", "3950.00"),
            ("Total: 3950", "total", "3950.00"),
            ("ITBIS 18%: 450.00", "itbis_18", "450.00"),
        ]
        for line, key, expected in cases:
            with self.subTest(line):
                found, _result = read(line)
                self.assertEqual(value(found, key), expected)
                self.assertEqual(found[key]["confidence"], "high")
        found, _result = read("ITBIS 18%: 450.00")
        self.assertNotIn("itbis_any", found)

        found, _result = read("Total gravado: 2,500.00", "Total: 3,950.00")
        self.assertEqual(value(found, "taxable_any"), "2500.00")
        self.assertEqual(value(found, "total"), "3950.00")

        lines = ("Subtotal: 3,500.00", "ITBIS: 450.00", "Total: 3,950.00")
        found, _result = read(*lines)
        self.assertEqual(value(found, "taxable_any"), "3500.00")
        self.assertEqual(found["taxable_any"]["confidence"], "low")
        current, notes = computed(*lines)
        self.assertEqual(
            notes, {"itbis_rate_unknown": {"itbis": 450.0, "base": 3500.0}}
        )
        self.assertFalse(
            [key for key in current if key.startswith(("taxable", "itbis"))]
        )

    def test_r23_forms(self):
        """R23: currency marks, the minus sign, the value on the next line, a
        rate that is not one of the company's, and the search from the end."""
        found, _result = read("Total: US$ -1,234.56")
        self.assertEqual(value(found, "total"), "-1234.56")
        found, _result = read("Total a pagar:", "€ 100")
        self.assertEqual(value(found, "total"), "100.00")
        self.assertEqual(found["total"]["detail_params"]["line"], 2)
        found, _result = read("ITBIS 8%: 8.00")
        self.assertNotIn("itbis_8", found)
        found, _result = read("Gravado 16 %: 500.00", "ITBIS (16%): 80.00")
        self.assertEqual(value(found, "taxable_16"), "500.00")
        self.assertEqual(value(found, "itbis_16"), "80.00")
        found, _result = read("Total a pagar: 10.00", "Total a pagar: 20.00")
        self.assertEqual(value(found, "total"), "20.00")
        self.assertEqual(found["total"]["confidence"], "medium")
        found, _result = read(
            "Propina legal: 100.00", "ISC: 20.00", "Exento: 5.00", "Total: 125.00"
        )
        self.assertEqual(value(found, "tip"), "100.00")
        self.assertEqual(value(found, "other_taxes"), "20.00")
        self.assertEqual(value(found, "exempt"), "5.00")

    def test_r23_subtotal_only_without_taxable_or_exempt(self):
        """Appendix A.4 row 10: Subtotal only when rows 5 and 6 found nothing."""
        found, _result = read("Subtotal: 3,500.00", "Exento: 100.00")
        self.assertNotIn("taxable_any", found)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestOtherRules(BaseCase):
    def test_r24_currency(self):
        for line, expected in (
            ("Total: US$ 100.00", "USD"),
            ("Moneda: dólares", "USD"),
            ("Total: € 100", "EUR"),
            ("Total: RD$ 100.00", None),
        ):
            with self.subTest(line):
                found, _result = read(line)
                self.assertEqual(value(found, "currency"), expected)

    def test_r25_name_code_time(self):
        found, _result = read(
            "FACTURA",
            "Suministros Ficticios SRL",
            "RNC: 199009029",
            "Código de Seguridad: Xy7+pQ",
            "Fecha de Firma Digital: 10-11-2026 09:15:00",
        )
        self.assertEqual(value(found, "supplier_name"), "FACTURA")
        self.assertEqual(found["supplier_name"]["confidence"], "low")
        self.assertEqual(value(found, "security_code"), "Xy7+pQ")
        self.assertEqual(found["security_code"]["confidence"], "high")
        self.assertEqual(value(found, "signature_time"), "10-11-2026 09:15:00")
        found, _result = read("RNC: 199009029", "12", "Proveedora Listada SRL")
        self.assertEqual(value(found, "supplier_name"), "Proveedora Listada SRL")

    def test_r26_document_kind(self):
        cases = {
            "B0300000001": "debit",
            "E330000000001": "debit",
            "B0400000007": "credit",
            "E340000000001": "credit",
            "B0200000456": "consumer",
            "E320000000201": "consumer",
            "B1100000001": "buyer_issued",
            "B1300000001": "buyer_issued",
            "B1700000001": "buyer_issued",
            "E410000000001": "buyer_issued",
            "E430000000001": "buyer_issued",
            "E470000000001": "buyer_issued",
            "B0100000123": "invoice",
            "B1500000001": "invoice",
            "E310000000101": "invoice",
            "": "invoice",
        }
        for number, kind in cases.items():
            with self.subTest(number):
                self.assertEqual(textrules.document_kind(number), kind)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestComputedAmounts(BaseCase):
    def test_r27_step_1_rate_from_the_other_side(self):
        current, notes = computed("Gravado: 2,500.00", "ITBIS 18%: 450.00")
        self.assertEqual(current["taxable_18"]["value"], "2500.00")
        self.assertEqual(current["taxable_18"]["source"], "text")
        self.assertEqual(current["taxable_18"]["confidence"], "high")
        self.assertNotIn("taxable_any", current)
        self.assertEqual(notes, {})
        current, _notes = computed("Gravado 16%: 500.00", "ITBIS: 80.00")
        self.assertEqual(current["itbis_16"]["value"], "80.00")
        self.assertEqual(current["itbis_16"]["source"], "text")

    def test_r27_step_2_split(self):
        """B01-16: 160.00 is 16 % of 1,000.00 and not 18 %."""
        lines = make_fixtures.TEXT_FIXTURES["B01-16"][1]
        current, notes = computed(*lines)
        self.assertEqual(notes, {})
        self.assertEqual(current["taxable_16"]["value"], "1000.00")
        self.assertEqual(current["itbis_16"]["value"], "160.00")
        for key in ("taxable_16", "itbis_16"):
            self.assertEqual(current[key]["source"], "computed")
            self.assertEqual(current[key]["confidence"], "medium")
            self.assertEqual(
                current[key]["detail_params"],
                {"formula": "split", "itbis": 160.0, "rate": 16, "base": 1000.0},
            )
        self.assertNotIn("taxable_18", current)

    def test_r27_step_3_taxable_from_total(self):
        """B02: only ITBIS and the total with a taxable label found nothing."""
        current, notes = computed("ITBIS: 180.00", "Total: 1,180.00")
        self.assertEqual(notes, {})
        self.assertEqual(current["taxable_18"]["value"], "1000.00")
        self.assertEqual(current["taxable_18"]["source"], "computed")
        self.assertEqual(
            current["taxable_18"]["detail_params"]["formula"], "difference"
        )
        self.assertEqual(current["itbis_18"]["value"], "180.00")

    def test_r27_step_4_missing_part(self):
        current, _notes = computed(
            "Gravado 18%: 2,500.00", "ITBIS 18%: 450.00", "Total: 3,950.00"
        )
        self.assertEqual(current["exempt"]["value"], "1000.00")
        self.assertEqual(current["exempt"]["source"], "computed")
        self.assertEqual(current["exempt"]["confidence"], "medium")
        current, _notes = computed(
            "Exento: 1,000.00", "ITBIS 18%: 450.00", "Total: 3,950.00"
        )
        self.assertEqual(current["taxable_18"]["value"], "2500.00")
        self.assertEqual(current["taxable_18"]["source"], "computed")

    def test_r27_step_5_total(self):
        current, _notes = computed("Gravado 18%: 1,000.00", "ITBIS 18%: 180.00")
        self.assertEqual(current["total"]["value"], "1180.00")
        self.assertEqual(current["total"]["detail_params"], {"formula": "sum"})

    def test_r27_never_replaces_a_read_value(self):
        """B01: everything was read; nothing is computed."""
        lines = make_fixtures.TEXT_FIXTURES["B01"][1]
        found, _result = read(*lines)
        current, notes = textrules.compute_amounts(found, RATES)
        self.assertEqual(notes, {})
        for key, item in found.items():
            if key != "taxable_any":
                self.assertEqual(current[key], item)
        self.assertEqual(current["taxable_18"]["value"], "2500.00")
        computed_values = [
            item for item in current.values() if item["source"] == "computed"
        ]
        self.assertFalse(computed_values)

    def test_23_only_a_total(self):
        """Test 23, rule part: with only a total, nothing is computed (the
        person enters the breakdown)."""
        current, notes = computed("Total: 1,180.00")
        self.assertEqual(list(current), ["total"])
        self.assertEqual(notes, {})


@tagged("post_install_l10n", "post_install", "-at_install")
class TestFixtures(BaseCase):
    def test_01_b01_values(self):
        """Test 1, rule part: the values B01's text gives."""
        lines = make_fixtures.TEXT_FIXTURES["B01"][1]
        found, _result = read(*lines)
        current, _notes = textrules.compute_amounts(found, RATES)
        self.assertEqual(
            {key: (item["value"], item["confidence"]) for key, item in current.items()},
            {
                "supplier_name": ("Suministros Ficticios SRL", "low"),
                "supplier_rnc": ("199009029", "high"),
                "buyer_rnc": ("199009012", "high"),
                "fiscal_number": ("B0100000123", "high"),
                "ncf_expiry": ("2027-12-31", "high"),
                "invoice_date": ("2027-01-15", "high"),
                "taxable_18": ("2500.00", "high"),
                "itbis_18": ("450.00", "high"),
                "exempt": ("1000.00", "high"),
                "total": ("3950.00", "high"),
            },
        )
