import base64
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import tagged

from ..tools import xmldsig, xmltools
from . import xmlsec_tools
from .certificates import make_certificate
from .common import EcfCommon

DS = "{http://www.w3.org/2000/09/xmldsig#}"
SUB_DISCOUNT = "DetallesItems/Item/TablaSubDescuento/SubDescuento"
LINE_TAXES = "DetallesItems/Item/TablaImpuestoAdicional/ImpuestoAdicional"
HEADER_TAXES = "Encabezado/Totales/ImpuestosAdicionales/ImpuestoAdicional"


@tagged("post_install_l10n", "post_install", "-at_install")
@freeze_time("2026-06-15 12:00:00")
class TestEcfXml(EcfCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for code in ("31", "32", "33", "34", "41", "43", "44", "45", "46", "47"):
            cls.create_range(
                code, 1, 1000, None if code in ("32", "34") else "2026-12-31"
            )

    def _simple_31(self):
        return self.make_invoice(
            lines=[
                {"price_unit": 100.0, "quantity": 10, "tax_ids": self.tax_18},
                {"price_unit": 50.0, "quantity": 2, "tax_ids": self.tax_exempt},
            ]
        )

    def assertValidates(self, tree, key):
        self.assertEqual(xmltools.validate(tree, key), [])

    # ------------------------------------------------------------------
    # Acceptance 4: a simple type 31
    # ------------------------------------------------------------------

    def test_r22_r31_simple_31(self):
        """R22-R31, acceptance 4: content, order and XSD validity of a type 31."""
        move = self._simple_31()
        tree = self.xml_tree(move)
        self.assertEqual(tree.tag, "ECF")
        self.assertIsNone(etree.QName(tree).namespace)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Version": "1.0",
                "Encabezado/IdDoc/TipoeCF": "31",
                "Encabezado/IdDoc/eNCF": "E310000000001",
                "Encabezado/IdDoc/FechaVencimientoSecuencia": "31-12-2026",
                "Encabezado/IdDoc/IndicadorMontoGravado": "0",
                "Encabezado/IdDoc/TipoIngresos": "01",
                "Encabezado/IdDoc/TipoPago": "1",
                "Encabezado/IdDoc/IndicadorServicioTodoIncluido": None,
                "Encabezado/Emisor/RNCEmisor": "199009001",
                "Encabezado/Emisor/RazonSocialEmisor": "Prueba Ficticia SRL",
                "Encabezado/Emisor/Provincia": "010000",
                "Encabezado/Emisor/TablaTelefonoEmisor/TelefonoEmisor": "809-555-0100",
                "Encabezado/Emisor/FechaEmision": "15-06-2026",
                "Encabezado/Comprador/RNCComprador": "199009002",
                "Encabezado/Comprador/RazonSocialComprador": "Comprador Ficticio SRL",
                "Encabezado/Totales/MontoGravadoTotal": "1000.00",
                "Encabezado/Totales/MontoGravadoI1": "1000.00",
                "Encabezado/Totales/MontoExento": "100.00",
                "Encabezado/Totales/ITBIS1": "18",
                "Encabezado/Totales/TotalITBIS1": "180.00",
                "Encabezado/Totales/TotalITBIS": "180.00",
                "Encabezado/Totales/MontoTotal": "1280.00",
                "Encabezado/OtraMoneda": None,
                "InformacionReferencia": None,
                "Paginacion": None,
            },
        )
        items = tree.findall("DetallesItems/Item")
        self.assertEqual(
            [i.findtext("IndicadorFacturacion") for i in items], ["1", "4"]
        )
        self.assertEqual([i.findtext("NumeroLinea") for i in items], ["1", "2"])
        self.assertEqual(items[0].findtext("UnidadMedida"), "43")
        self.assertEqual(
            [child.tag for child in tree][:3],
            ["Encabezado", "DetallesItems", "FechaHoraFirma"],
        )
        self.assertRegex(
            tree.findtext("FechaHoraFirma"), r"^\d{2}-\d{2}-\d{4} \d{2}:\d{2}:\d{2}$"
        )
        self.assertEqual(tree.findtext("FechaHoraFirma"), "15-06-2026 08:00:00")
        self.assertNoEmptyElements(tree)
        self.assertValidates(tree, "31")
        document = move.l10n_do_ecf_document_ids
        self.assertEqual(document.filename, "199009001E310000000001.xml")
        self.assertEqual(document.xml_attachment_id.name, "199009001E310000000001.xml")
        self.assertEqual(move.l10n_do_ecf_state, "to_send")

    def test_r26_r32_rounding(self):
        """R26, R32, acceptance 5: four-decimal prices, half-up amounts."""
        self.env.ref("product.decimal_price").digits = 4
        move = self.make_invoice(
            lines=[{"price_unit": 33.3333, "quantity": 3, "tax_ids": self.tax_18}]
        )
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "DetallesItems/Item/PrecioUnitarioItem": "33.3333",
                "DetallesItems/Item/CantidadItem": "3.00",
                "DetallesItems/Item/MontoItem": "100.00",
                "Encabezado/Totales/TotalITBIS1": "18.00",
                "Encabezado/Totales/MontoTotal": "118.00",
            },
        )
        self.assertEqual(xmltools.fmt_amount(750.5212), "750.52")
        self.assertEqual(xmltools.fmt_amount(750.5276), "750.53")
        self.assertEqual(xmltools.fmt_amount(0.125), "0.13")

    def test_r25_escaping_and_length(self):
        """R25, acceptance 6: special characters escaped; long text cut to 80."""
        partner = self.partner_a.copy({"name": 'Ferretería "El Martillo" & Hijos'})
        long_product = self.env["product.product"].create({"name": "P" * 60 + "Q" * 40})
        move = self.make_invoice(
            partner=partner,
            lines=[
                {
                    "product_id": long_product.id,
                    "price_unit": 10,
                    "tax_ids": self.tax_18,
                }
            ],
        )
        data = self.signed_xml(move)
        self.assertIn("Ferretería &quot;El Martillo&quot; &amp; Hijos".encode(), data)
        tree = etree.fromstring(data)
        self.assertEqual(
            tree.findtext("Encabezado/Comprador/RazonSocialComprador"),
            'Ferretería "El Martillo" & Hijos',
        )
        self.assertEqual(
            tree.findtext("DetallesItems/Item/NombreItem"), "P" * 60 + "Q" * 20
        )
        for text in (t for t in tree.itertext()):
            self.assertNotIn("\n", text)

    def test_r25_patterns_dropped(self):
        """R25: values that cannot match DGII's patterns are left out."""
        self.company.phone = "12-34"
        self.company.email = "not an e-mail"
        tree = self.xml_tree(self._simple_31())
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Emisor/TablaTelefonoEmisor": None,
                "Encabezado/Emisor/CorreoEmisor": None,
            },
        )

    def test_r25_email_pattern_is_dgii_xsd_pattern(self):
        """R25 (issue #159): e-mails are checked with XML Schema's `\\w`, which,
        unlike Python's, leaves out `_`; the 80-character limit still applies."""
        for value, expected in (
            ("juan.perez@example.com", "juan.perez@example.com"),
            ("  juan.perez@example.com ", "juan.perez@example.com"),
            ("josé+ventas@ejemplo-ficticio.do", "josé+ventas@ejemplo-ficticio.do"),
            ("a" * 75 + "@x.do", "a" * 75 + "@x.do"),
            ("juan_perez@example.com", None),
            ("ventas@mi_dominio.example", None),
            ("a" * 76 + "@x.do", None),
            ("not an e-mail", None),
            ("bad\x01@example.com", None),
            ("", None),
            (False, None),
        ):
            with self.subTest(value=value):
                self.assertEqual(xmltools.clean_email(value), expected)

    def test_r25_buyer_email_with_underscore(self):
        """R25 (issue #159): a buyer e-mail with `_` does not stop the posting:
        CorreoComprador is left out, the e-CF validates against DGII's XSD and
        the invoice's chatter says why."""
        self.partner_a.email = "juan_perez@example.com"
        move = self.make_invoice()
        self.assertEqual(move.state, "posted")
        tree = self.xml_tree(move)
        self.assertValidates(tree, "31")
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Comprador/RNCComprador": "199009002",
                "Encabezado/Comprador/CorreoComprador": None,
            },
        )
        notes = move.message_ids.filtered(
            lambda m: "juan_perez@example.com" in (m.body or "")
        )
        self.assertEqual(len(notes), 1)
        self.assertIn("CorreoComprador", notes.body)

    def test_r25_buyer_email_kept(self):
        """R25: a buyer e-mail that fits DGII's pattern is written, with no note."""
        self.partner_a.email = "juan.perez@example.com"
        move = self.make_invoice()
        tree = self.xml_tree(move)
        self.assertValidates(tree, "31")
        self.assertXmlValues(
            tree, {"Encabezado/Comprador/CorreoComprador": "juan.perez@example.com"}
        )
        self.assertFalse(
            move.message_ids.filtered(lambda m: "CorreoComprador" in (m.body or ""))
        )

    # ------------------------------------------------------------------
    # Acceptance 7: signature
    # ------------------------------------------------------------------

    def test_r39_r43_signature(self):
        """R39-R43, acceptance 7: enveloped signature verifies independently."""
        move = self._simple_31()
        data = self.signed_xml(move)
        self.assertTrue(data.startswith(b'<?xml version="1.0" encoding="utf-8"?><ECF>'))
        tree = etree.fromstring(data)
        signatures = tree.findall(f"{DS}Signature")
        self.assertEqual(len(signatures), 1)
        self.assertIs(tree[-1], signatures[0])
        self.assertIsNone(signatures[0].prefix)
        self.assertEqual(
            tree.find(f"{DS}Signature/{DS}SignedInfo/{DS}CanonicalizationMethod").get(
                "Algorithm"
            ),
            "http://www.w3.org/TR/2001/REC-xml-c14n-20010315",
        )
        self.assertEqual(
            tree.find(f"{DS}Signature/{DS}SignedInfo/{DS}SignatureMethod").get(
                "Algorithm"
            ),
            "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256",
        )
        reference = tree.find(f"{DS}Signature/{DS}SignedInfo/{DS}Reference")
        self.assertEqual(reference.get("URI"), "")
        self.assertEqual(
            [t.get("Algorithm") for t in reference.iter(f"{DS}Transform")],
            ["http://www.w3.org/2000/09/xmldsig#enveloped-signature"],
        )
        self.assertEqual(
            reference.find(f"{DS}DigestMethod").get("Algorithm"),
            "http://www.w3.org/2001/04/xmlenc#sha256",
        )
        self.assertIsNone(tree.find(f"{DS}Signature/{DS}KeyInfo/{DS}KeyValue"))
        for tag in ("SignatureValue", "KeyInfo/{ds}X509Data/{ds}X509Certificate"):
            value = tree.findtext(f"{DS}Signature/{DS}" + tag.format(ds=DS))
            self.assertNotIn("\n", value)
        self.assertNotIn(b"\n", data)
        self.assertSignatureValid(data)
        signature_value = tree.findtext(f"{DS}Signature/{DS}SignatureValue")
        self.assertEqual(move.l10n_do_ecf_security_code, signature_value[:6])
        tampered = data.replace(b"<MontoTotal>1280.00", b"<MontoTotal>1280.01")
        self.assertNotEqual(tampered, data)
        self.assertFalse(self._verify(tampered))

    def _verify(self, data, certificate=None):
        return xmlsec_tools.verify(data, certificate or self.company_x509())

    def test_r43_xmlsec_uses_the_test_key(self):
        """R43, issue #11: the verifier takes the key from the test certificate,
        not from KeyInfo: another certificate's key does not verify the e-CF."""
        data = self.signed_xml(self._simple_31())
        self.assertTrue(self._verify(data))
        _data, _key, other = make_certificate()
        self.assertFalse(self._verify(data, other))

    def test_r43_r44_every_type_verifies_with_xmlsec(self):
        """R43, R44, issue #11: the e-CF of every type verifies with libxmlsec1
        (the RFCE, ANECF and seed are checked in test_dgii and below)."""
        foreign = self.env["res.partner"].create(
            {
                "name": "Foreign Buyer Inc",
                "vat": "US123456",
                "country_id": self.env.ref("base.us").id,
            }
        )
        zero = self.tax_18.copy(
            {"name": "ITBIS 0%", "amount": 0.0, "l10n_do_ecf_billing_indicator": "3"}
        )
        invoice = self._simple_31()
        service_line = {
            "product_id": self.service.id,
            "price_unit": 300,
            "tax_ids": self.tax_0_purchase,
        }
        purchase = {"move_type": "in_invoice", "journal": self.purchase_journal}
        moves = [
            invoice,
            self.make_invoice(partner=self.partner_b),
            self.make_invoice(
                type_code="44", lines=[{"price_unit": 50, "tax_ids": self.tax_exempt}]
            ),
            self.make_invoice(type_code="45"),
            self.make_invoice(
                partner=foreign,
                type_code="46",
                lines=[{"price_unit": 500, "quantity": 2, "tax_ids": zero}],
            ),
            self._informal_bill(),
            self.make_invoice(type_code="43", lines=[service_line], **purchase),
            self.make_invoice(
                partner=foreign, type_code="47", lines=[service_line], **purchase
            ),
        ]
        note = self._reverse(invoice, "2026-06-15")
        note.with_context(l10n_do_ecf_no_send=True).action_post()
        moves.append(note)
        wizard = (
            self.env["account.debit.note"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"reason": "Intereses", "copy_lines": True})
        )
        debit = self.env["account.move"].browse(wizard.create_debit()["res_id"])
        debit.with_context(l10n_do_ecf_no_send=True).action_post()
        moves.append(debit)
        types = set()
        for move in moves:
            data = self.signed_xml(move)
            self.assertTrue(self._verify(data), move.l10n_do_ecf_encf)
            types.add(move.l10n_do_ecf_type_code)
        self.assertEqual(
            types, {"31", "32", "33", "34", "41", "43", "44", "45", "46", "47"}
        )

    def _informal_bill(self):
        supplier = (
            self.env["res.partner"]
            .with_context(no_vat_validation=True)
            .create(
                {
                    "name": "Suplidor Informal Ficticio",
                    "vat": "99920000002",
                    "country_id": self.env.ref("base.do").id,
                }
            )
        )
        return self.make_invoice(
            partner=supplier,
            move_type="in_invoice",
            journal=self.purchase_journal,
            type_code="41",
            lines=[
                {
                    "product_id": self.service.id,
                    "price_unit": 300,
                    "tax_ids": self.tax_0_purchase,
                }
            ],
        )

    def test_r43_valid_digest_wrong_signature_value(self):
        """R43, R65, issue #11: a correct DigestValue with a wrong SignatureValue
        is refused by the module's verifier and by libxmlsec1."""
        data = self.signed_xml(self._simple_31())
        tree = etree.fromstring(data)
        signature = tree.find(f"{DS}Signature")
        digest = signature.findtext(f"{DS}SignedInfo/{DS}Reference/{DS}DigestValue")
        self.assertEqual(digest, xmldsig._document_digest(tree), "digest is valid")
        key = self.test_certificates[self.company.l10n_do_ecf_certificate_id.id][0]
        wrong = base64.b64encode(
            key.sign(b"something else", padding.PKCS1v15(), hashes.SHA256())
        ).decode()
        signature.find(f"{DS}SignatureValue").text = wrong
        forged = xmltools.serialize(tree)
        with self.assertRaisesRegex(xmldsig.SignatureError, "signature value"):
            xmldsig.verify(forged)
        self.assertFalse(self._verify(forged))

    def test_r65_r69_r70_module_verifies_xmlsec_signatures(self):
        """R65, R69, R70, issue #11: the module's verifier accepts what libxmlsec1
        signs with its own template (default namespace or `ds:` prefix, with
        xmlsec's line breaks), so signatures interoperate both ways."""
        _data, key, certificate = make_certificate(serial_number="199009002")
        sources = (
            b"<ARECF><DetalleAcusedeRecibo><Version>1.0</Version>"
            b"<eNCF>E310000000001</eNCF></DetalleAcusedeRecibo></ARECF>",
            b'<SemillaModel xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            b'xmlns:xsd="http://www.w3.org/2001/XMLSchema">\n  <valor>abc</valor>\n'
            b"  <fecha>2026-06-15T08:00:00-04:00</fecha>\n</SemillaModel>",
        )
        for source in sources:
            for prefix in (None, "ds"):
                signed = xmlsec_tools.sign(
                    etree.fromstring(source), key, certificate, prefix=prefix
                )
                self.assertTrue(xmlsec_tools.verify(signed, certificate))
                _root, signer = xmldsig.verify(signed)
                self.assertEqual(xmldsig.certificate_serial(signer), "199009002")
                tampered = signed.replace(b"1.0</Version>", b"1.1</Version>").replace(
                    b"<valor>abc", b"<valor>abd"
                )
                with self.assertRaises(xmldsig.SignatureError):
                    xmldsig.verify(tampered)

    def test_r40_signing_keeps_seed_namespaces(self):
        """R40, R44, R45: the same routine signs a seed, which keeps its namespace
        declarations and verifies."""
        seed = (
            b'<?xml version="1.0" encoding="utf-8"?>\n<SemillaModel '
            b'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
            b'xmlns:xsd="http://www.w3.org/2001/XMLSchema">\n  <valor>abc</valor>\n'
            b"  <!-- comment -->\n  <fecha>2026-06-15T08:00:00-04:00</fecha>\n"
            b"</SemillaModel>"
        )
        signed, _value = self.env["l10n_do_ecf.client"]._sign_xml(
            self.company, xmltools.parse(seed)
        )
        self.assertIn(b'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"', signed)
        self.assertNotIn(b"comment", signed)
        self.assertNotIn(b"\n", signed)
        self.assertSignatureValid(signed)
        self.assertEqual(xmltools.validate(etree.fromstring(signed), "SEMILLA"), [])

    # ------------------------------------------------------------------
    # Acceptance 3: types and buyers
    # ------------------------------------------------------------------

    def test_r7_r9_default_types_and_buyer_checks(self):
        """R7, R9, acceptance 3."""
        draft_a = self.make_invoice(post=False)
        self.assertEqual(draft_a.l10n_latam_document_type_id.code, "31")
        draft_b = self.make_invoice(partner=self.partner_b, post=False)
        self.assertEqual(draft_b.l10n_latam_document_type_id.code, "32")
        draft_b.l10n_latam_document_type_id = self.doc_types["31"]
        with self.assertRaisesRegex(UserError, "RNC or cédula"):
            draft_b.with_context(l10n_do_ecf_no_send=True).action_post()
        gov = (
            self.env["account.chart.template"]
            .with_company(self.company)
            .ref("position_gov")
        )
        draft_gov = self.make_invoice(post=False, fiscal_position_id=gov.id)
        self.assertEqual(draft_gov.l10n_latam_document_type_id.code, "45")
        foreign = self.env["res.partner"].create(
            {
                "name": "Foreign Buyer Inc",
                "vat": "US123456",
                "country_id": self.env.ref("base.us").id,
            }
        )
        self.assertEqual(foreign.l10n_do_ecf_fiscal_category, "foreign")
        self.assertEqual(
            self.make_invoice(
                partner=foreign, post=False
            ).l10n_latam_document_type_id.code,
            "46",
        )

    def test_r8_allowed_types(self):
        """R8: a type outside the move kind's row is refused."""
        refund = self.make_invoice(move_type="out_refund", post=False)
        self.assertEqual(refund.l10n_latam_document_type_id.code, "34")
        self.assertNotIn(
            self.doc_types["31"], refund.l10n_latam_available_document_type_ids
        )
        invoice = self.make_invoice(post=False)
        self.assertNotIn(
            self.doc_types["41"], invoice.l10n_latam_available_document_type_ids
        )
        self.assertNotIn(
            self.doc_types["34"], invoice.l10n_latam_available_document_type_ids
        )
        # R8, R116 (spec revision of issue #50): a vendor credit note without
        # origin is a received document unless the user sets type 34.
        bill_refund = self.make_invoice(
            move_type="in_refund", journal=self.purchase_journal, post=False
        )
        self.assertFalse(bill_refund.l10n_latam_document_type_id)
        self.assertEqual(
            bill_refund.l10n_latam_available_document_type_ids, self.doc_types["34"]
        )

    def test_r32_r29_refusals(self):
        """R29: negative lines are refused."""
        with self.assertRaisesRegex(UserError, "negative"):
            self.make_invoice(
                lines=[
                    {"price_unit": 100.0, "quantity": 1, "tax_ids": self.tax_18},
                    {"price_unit": -10.0, "quantity": 1, "tax_ids": self.tax_18},
                ]
            )

    def test_r30_two_itbis_refused(self):
        """R30: a line with two ITBIS taxes is refused."""
        other = self.tax_18.copy({"name": "ITBIS 18 bis"})
        with self.assertRaisesRegex(UserError, "two ITBIS"):
            self.make_invoice(
                lines=[{"price_unit": 10, "tax_ids": self.tax_18 | other}]
            )

    def test_r29_discount(self):
        """R29: a line discount gives DescuentoMonto and one % SubDescuento."""
        move = self.make_invoice(
            lines=[
                {
                    "price_unit": 200.0,
                    "quantity": 2,
                    "discount": 10,
                    "tax_ids": self.tax_18,
                }
            ]
        )
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "DetallesItems/Item/DescuentoMonto": "40.00",
                f"{SUB_DISCOUNT}/TipoSubDescuento": "%",
                f"{SUB_DISCOUNT}/SubDescuentoPorcentaje": "10",
                f"{SUB_DISCOUNT}/MontoSubDescuento": "40.00",
                "DetallesItems/Item/MontoItem": "360.00",
            },
        )
        self.assertValidates(tree, "31")

    def test_r33_price_included(self):
        """R33: tax-included prices are written without ITBIS."""
        included = self.tax_18.copy(
            {"name": "ITBIS 18 incl", "price_include_override": "tax_included"}
        )
        move = self.make_invoice(
            lines=[{"price_unit": 118.0, "quantity": 2, "tax_ids": included}]
        )
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/IdDoc/IndicadorMontoGravado": "0",
                "DetallesItems/Item/PrecioUnitarioItem": "100.00",
                "DetallesItems/Item/MontoItem": "200.00",
                "Encabezado/Totales/TotalITBIS1": "36.00",
                "Encabezado/Totales/MontoTotal": "236.00",
            },
        )

    def test_r35_credit_payment(self):
        """R35: a due date after the issue date means credit (TipoPago 2)."""
        move = self.make_invoice(invoice_date_due="2026-07-15")
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/IdDoc/TipoPago": "2",
                "Encabezado/IdDoc/FechaLimitePago": "15-07-2026",
            },
        )

    # ------------------------------------------------------------------
    # Acceptance 16: credit notes
    # ------------------------------------------------------------------

    def _reverse(self, move, date):
        wizard = (
            self.env["account.move.reversal"]
            .with_context(active_model="account.move", active_ids=move.ids)
            .create(
                {"date": date, "reason": "Devolución", "journal_id": move.journal_id.id}
            )
        )
        action = wizard.refund_moves()
        return self.env["account.move"].browse(action["res_id"])

    @freeze_time("2026-06-20 12:00:00")
    def test_r11_r12_r36_credit_note(self):
        """R11, R12, R36, acceptance 16."""
        invoice = self._simple_31()
        note = self._reverse(invoice, "2026-06-20")
        self.assertEqual(note.l10n_latam_document_type_id.code, "34")
        self.assertEqual(note.l10n_do_ecf_modification_code, "1")
        note.with_context(l10n_do_ecf_no_send=True).action_post()
        self.assertEqual(note.name, "E340000000001")
        tree = self.xml_tree(note)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/IdDoc/IndicadorNotaCredito": "0",
                "Encabezado/IdDoc/FechaVencimientoSecuencia": None,
                "InformacionReferencia/NCFModificado": "E310000000001",
                "InformacionReferencia/FechaNCFModificado": "15-06-2026",
                "InformacionReferencia/CodigoModificacion": "1",
                "InformacionReferencia/RazonModificacion": "Devolución",
            },
        )
        self.assertValidates(tree, "34")
        # A second note would credit more than the original's 1280.00.
        second = self._reverse(invoice, "2026-06-20")
        with self.assertRaisesRegex(UserError, "more than the credited document"):
            second.with_context(l10n_do_ecf_no_send=True).action_post()

    def test_r36_credit_note_after_30_days(self):
        """R36, acceptance 16: more than 30 days after -> IndicadorNotaCredito 1."""
        invoice = self._simple_31()
        with freeze_time("2026-07-30 12:00:00"):
            note = self._reverse(invoice, "2026-07-30")
            note.with_context(l10n_do_ecf_no_send=True).action_post()
            self.assertXmlValues(
                self.xml_tree(note), {"Encabezado/IdDoc/IndicadorNotaCredito": "1"}
            )

    def test_r11_manual_credit_note_needs_reference(self):
        """R11, acceptance 16: a credit note without a referenced NCF is refused."""
        note = self.make_invoice(move_type="out_refund", post=False)
        with self.assertRaisesRegex(UserError, "modified document"):
            note.with_context(l10n_do_ecf_no_send=True).action_post()
        # Within 30 days, so that the note may keep its ITBIS (R123).
        note.write(
            {
                "l10n_do_ecf_modified_ncf": "B0100000123",
                "l10n_do_ecf_modified_date": "2026-06-01",
                "l10n_do_ecf_modification_code": "3",
            }
        )
        note.with_context(l10n_do_ecf_no_send=True).action_post()
        self.assertXmlValues(
            self.xml_tree(note), {"InformacionReferencia/NCFModificado": "B0100000123"}
        )

    def test_r12_text_correction_has_zero_amounts(self):
        """R12: a credit note with code 2 has every MontoItem at 0.00."""
        invoice = self._simple_31()
        note = self._reverse(invoice, "2026-06-15")
        note.l10n_do_ecf_modification_code = "2"
        with self.assertRaisesRegex(UserError, "code 2"):
            note.with_context(l10n_do_ecf_no_send=True).action_post()
        note.invoice_line_ids.price_unit = 0.0
        note.l10n_do_ecf_modification_code = "2"
        note.with_context(l10n_do_ecf_no_send=True).action_post()
        tree = self.xml_tree(note)
        self.assertEqual(
            {item.findtext("MontoItem") for item in tree.iter("Item")}, {"0.00"}
        )
        self.assertXmlValues(
            tree,
            {
                "InformacionReferencia/CodigoModificacion": "2",
                "Encabezado/Totales/MontoTotal": "0.00",
            },
        )
        self.assertValidates(tree, "34")

    def test_r11_debit_note(self):
        """R8, R11, R12: a debit note from the wizard is a type 33 with code 3."""
        invoice = self._simple_31()
        wizard = (
            self.env["account.debit.note"]
            .with_context(active_model="account.move", active_ids=invoice.ids)
            .create({"reason": "Intereses", "copy_lines": True})
        )
        debit = self.env["account.move"].browse(wizard.create_debit()["res_id"])
        self.assertEqual(debit.l10n_latam_document_type_id.code, "33")
        debit.with_context(l10n_do_ecf_no_send=True).action_post()
        tree = self.xml_tree(debit)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/IdDoc/TipoeCF": "33",
                "InformacionReferencia/NCFModificado": "E310000000001",
                "InformacionReferencia/CodigoModificacion": "3",
                "InformacionReferencia/RazonModificacion": "Intereses",
            },
        )
        self.assertValidates(tree, "33")

    # ------------------------------------------------------------------
    # Acceptance 24, 27, 28 and other types
    # ------------------------------------------------------------------

    def test_r34_foreign_currency(self):
        """R34, acceptance 24: amounts in DOP plus OtraMoneda."""
        usd = self.setup_other_currency("USD", rates=[("2026-01-01", 1 / 60.5)])
        move = self.make_invoice(
            currency=usd,
            lines=[{"price_unit": 100.0, "quantity": 1, "tax_ids": self.tax_18}],
        )
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Totales/MontoGravadoTotal": "6050.00",
                "Encabezado/Totales/TotalITBIS": "1089.00",
                "Encabezado/Totales/MontoTotal": "7139.00",
                "Encabezado/OtraMoneda/TipoMoneda": "USD",
                "Encabezado/OtraMoneda/TipoCambio": "60.5000",
                "Encabezado/OtraMoneda/MontoTotalOtraMoneda": "118.00",
                "DetallesItems/Item/OtraMonedaDetalle/PrecioOtraMoneda": "100.00",
                "DetallesItems/Item/OtraMonedaDetalle/MontoItemOtraMoneda": "100.00",
                "DetallesItems/Item/PrecioUnitarioItem": "6050.00",
                "DetallesItems/Item/MontoItem": "6050.00",
            },
        )
        self.assertValidates(tree, "31")

    # ------------------------------------------------------------------
    # Issue #11 §5: MontoTotal is the move's own total
    # ------------------------------------------------------------------

    def _cash_rounding(self, strategy):
        account = self.company_data["default_account_revenue"]
        return self.env["account.cash.rounding"].create(
            {
                "name": f"Redondeo a 1 peso ({strategy})",
                "rounding": 1.0,
                "strategy": strategy,
                "rounding_method": "HALF-UP",
                "profit_account_id": account.id,
                "loss_account_id": account.id,
            }
        )

    def test_r31_r32_cash_rounding_line(self):
        """R31, R32, issue #11 §5: a cash-rounding line (add_invoice_line) is in
        MontoTotal, which equals the move's total; it is not an Item."""
        move = self.make_invoice(
            lines=[{"price_unit": 33.33, "quantity": 10, "tax_ids": self.tax_18}],
            invoice_cash_rounding_id=self._cash_rounding("add_invoice_line").id,
        )
        self.assertTrue(
            move.line_ids.filtered(lambda line: line.display_type == "rounding")
        )
        self.assertEqual(move.amount_total, 393.0)
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Totales/MontoGravadoTotal": "333.30",
                "Encabezado/Totales/TotalITBIS": "59.99",
                "Encabezado/Totales/MontoTotal": "393.00",
            },
        )
        self.assertEqual(len(tree.findall("DetallesItems/Item")), 1)
        self.assertEqual(move.l10n_do_ecf_document_id.total_text, "393.00")
        self.assertValidates(tree, "31")

    def test_r31_r32_cash_rounding_biggest_tax(self):
        """R31, R32, issue #11 §5: with the biggest_tax strategy the rounding is
        in TotalITBIS1, as in Odoo's books, and MontoTotal is the move's total."""
        move = self.make_invoice(
            lines=[
                {"price_unit": 33.33, "quantity": 10, "tax_ids": self.tax_18},
                {"price_unit": 10.20, "quantity": 1, "tax_ids": self.tax_exempt},
            ],
            invoice_cash_rounding_id=self._cash_rounding("biggest_tax").id,
        )
        self.assertEqual(move.amount_total, 403.0)
        tree = self.xml_tree(move)
        # Odoo books the rounding (-0.49) on the ITBIS; so does the XML.
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Totales/MontoGravadoI1": "333.30",
                "Encabezado/Totales/TotalITBIS1": "59.50",
                "Encabezado/Totales/MontoExento": "10.20",
                "Encabezado/Totales/MontoTotal": "403.00",
            },
        )
        self.assertValidates(tree, "31")

    def test_r31_r34_foreign_currency_total_matches_move(self):
        """R31, R34, issue #11 §5: with a rate whose conversion rounds on every
        line, MontoTotal is still the move's total in DOP."""
        usd = self.setup_other_currency("USD", rates=[("2026-01-01", 1 / 58.7313)])
        move = self.make_invoice(
            currency=usd,
            lines=[
                {"price_unit": 19.99, "quantity": 3, "tax_ids": self.tax_18},
                {"price_unit": 7.77, "quantity": 7, "tax_ids": self.tax_18},
                {"price_unit": 0.33, "quantity": 1, "tax_ids": self.tax_exempt},
            ],
        )
        tree = self.xml_tree(move)
        self.assertEqual(
            tree.findtext("Encabezado/Totales/MontoTotal"),
            xmltools.fmt_amount(abs(move.amount_total_signed)),
        )
        self.assertEqual(
            tree.findtext("Encabezado/OtraMoneda/MontoTotalOtraMoneda"),
            xmltools.fmt_amount(move.amount_total),
        )
        self.assertValidates(tree, "31")

    def test_r32_total_must_match_the_move(self):
        """R32, issue #11 §5: when the XML total and the move's total in DOP differ
        by more than DGII's tolerance, posting is refused and no number is used."""
        from ..tools.ecf_builder import EcfBuilder

        number_range = self.env["l10n_do_ecf.range"].search(
            [("ecf_type", "=", "31"), ("company_id", "=", self.company.id)]
        )
        next_number = number_range.next_number
        original = EcfBuilder._expected_total
        with (
            patch.object(
                EcfBuilder,
                "_expected_total",
                lambda builder: original(builder) + 1.01,
            ),
            self.assertRaises(UserError) as caught,
        ):
            self.make_invoice()
        self.assertIn("move's total in DOP", str(caught.exception))
        self.assertEqual(number_range.next_number, next_number)
        # Within the tolerance (one peso for one item) it is accepted.
        with patch.object(
            EcfBuilder, "_expected_total", lambda builder: original(builder) + 0.99
        ):
            self.assertTrue(self.make_invoice().l10n_do_ecf_document_id)

    def test_r34_currency_outside_list_refused(self):
        """R34, acceptance 24: a currency outside DGII's list is refused."""
        ars = self.setup_other_currency("ARS", rates=[("2026-01-01", 50.0)])
        with self.assertRaisesRegex(UserError, "DGII's currency list"):
            self.make_invoice(currency=ars)

    def test_r30_type_46_needs_itbis_0(self):
        """R30, acceptance 27: type 46 with an 18 % line is refused."""
        foreign = self.env["res.partner"].create(
            {
                "name": "Foreign Buyer Inc",
                "vat": "US123456",
                "country_id": self.env.ref("base.us").id,
            }
        )
        with self.assertRaisesRegex(UserError, "billing indicator 3"):
            self.make_invoice(partner=foreign, type_code="46")
        zero = self.tax_18.copy(
            {"name": "ITBIS 0%", "amount": 0.0, "l10n_do_ecf_billing_indicator": "3"}
        )
        move = self.make_invoice(
            partner=foreign,
            type_code="46",
            lines=[{"price_unit": 500, "quantity": 2, "tax_ids": zero}],
        )
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Comprador/IdentificadorExtranjero": "US123456",
                "Encabezado/Comprador/RNCComprador": None,
                "Encabezado/Totales/MontoGravadoI3": "1000.00",
                "Encabezado/Totales/ITBIS3": "0",
                "Encabezado/Totales/MontoExento": None,
                "Encabezado/IdDoc/IndicadorMontoGravado": None,
            },
        )
        self.assertValidates(tree, "46")

    def test_r37_legal_tip(self):
        """R37, acceptance 27: the legal tip as additional tax 001."""
        move = self.make_invoice(
            partner=self.partner_b,
            lines=[
                {
                    "price_unit": 1000.0,
                    "quantity": 1,
                    "tax_ids": self.tax_18 | self.tax_tip,
                }
            ],
        )
        self.assertEqual(move.l10n_latam_document_type_id.code, "32")
        tree = self.xml_tree(move)
        self.assertXmlValues(
            tree,
            {
                f"{LINE_TAXES}/TipoImpuesto": "001",
                f"{HEADER_TAXES}/TipoImpuesto": "001",
                "Encabezado/Totales/ImpuestosAdicionales/ImpuestoAdicional/"
                "TasaImpuestoAdicional": "10",
                "Encabezado/Totales/ImpuestosAdicionales/ImpuestoAdicional/"
                "OtrosImpuestosAdicionales": "100.00",
                "Encabezado/Totales/MontoImpuestoAdicional": "100.00",
                "Encabezado/Totales/MontoTotal": "1280.00",
                "Encabezado/IdDoc/FechaVencimientoSecuencia": None,
            },
        )
        self.assertValidates(tree, "32")

    def test_r37_alcohol_isc_refused(self):
        """R37, Q7: taxes mapped to codes 006-039 are refused."""
        isc = self.tax_tip.copy(
            {"name": "ISC ron", "l10n_do_ecf_additional_tax_code": "014"}
        )
        with self.assertRaisesRegex(UserError, "not supported"):
            self.make_invoice(lines=[{"price_unit": 10, "tax_ids": self.tax_18 | isc}])

    def test_r10_r38_informal_supplier(self):
        """R10, R38, acceptance 28: type 41 with ISR withheld."""
        supplier = (
            self.env["res.partner"]
            .with_context(no_vat_validation=True)
            .create(
                {
                    "name": "Juan Pérez Ficticio",
                    "vat": "99920000002",
                    "country_id": self.env.ref("base.do").id,
                }
            )
        )
        ref = self.env["account.chart.template"].with_company(self.company).ref
        isr = ref("ret_10_income_dividend")
        bill = self.make_invoice(
            partner=supplier,
            move_type="in_invoice",
            journal=self.purchase_journal,
            type_code="41",
            lines=[
                {
                    "product_id": self.service.id,
                    "price_unit": 10000.0,
                    "quantity": 1,
                    "tax_ids": self.tax_0_purchase | isr,
                }
            ],
        )
        self.assertEqual(bill.name, "E410000000001")
        tree = self.xml_tree(bill)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Comprador/RNCComprador": "99920000002",
                "Encabezado/IdDoc/TipoPago": "1",
                "Encabezado/IdDoc/TipoIngresos": None,
                "DetallesItems/Item/Retencion/IndicadorAgenteRetencionoPercepcion": "1",
                "DetallesItems/Item/Retencion/MontoISRRetenido": "1000.00",
                "DetallesItems/Item/Retencion/MontoITBISRetenido": "0.00",
                "Encabezado/Totales/TotalISRRetencion": "1000.00",
                "Encabezado/Totales/MontoImpuestoAdicional": None,
                "Encabezado/Totales/MontoTotal": "10000.00",
            },
        )
        self.assertValidates(tree, "41")

    def test_r7_purchase_types_from_fiscal_position(self):
        """R7: informal-supplier position -> 41; foreign payments -> 47."""
        ref = self.env["account.chart.template"].with_company(self.company).ref
        bill = self.make_invoice(
            move_type="in_invoice",
            journal=self.purchase_journal,
            post=False,
            fiscal_position_id=ref("position_nonformal").id,
        )
        self.assertEqual(bill.l10n_latam_document_type_id.code, "41")
        bill = self.make_invoice(
            move_type="in_invoice",
            journal=self.purchase_journal,
            post=False,
            fiscal_position_id=ref("position_exterior").id,
        )
        self.assertEqual(bill.l10n_latam_document_type_id.code, "47")

    def test_r23_types_43_47_44_45(self):
        """R23, R30: other types validate against their XSDs."""
        foreign = self.env["res.partner"].create(
            {
                "name": "Beneficiario Exterior",
                "vat": "US999",
                "country_id": self.env.ref("base.us").id,
            }
        )
        expense = self.make_invoice(
            move_type="in_invoice",
            journal=self.purchase_journal,
            type_code="43",
            lines=[{"price_unit": 300, "tax_ids": self.tax_0_purchase}],
        )
        tree = self.xml_tree(expense)
        self.assertXmlValues(tree, {"Encabezado/Comprador": None})
        self.assertValidates(tree, "43")
        payment = self.make_invoice(
            partner=foreign,
            move_type="in_invoice",
            journal=self.purchase_journal,
            type_code="47",
            lines=[
                {
                    "product_id": self.service.id,
                    "price_unit": 300,
                    "tax_ids": self.tax_0_purchase,
                }
            ],
        )
        tree = self.xml_tree(payment)
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Comprador/IdentificadorExtranjero": "US999",
                "DetallesItems/Item/IndicadorBienoServicio": "2",
                "DetallesItems/Item/Retencion/MontoISRRetenido": "0.00",
            },
        )
        self.assertValidates(tree, "47")
        special = self.make_invoice(
            type_code="44", lines=[{"price_unit": 50, "tax_ids": self.tax_exempt}]
        )
        self.assertValidates(self.xml_tree(special), "44")
        gov = self.make_invoice(type_code="45")
        self.assertValidates(self.xml_tree(gov), "45")

    def test_r3_r28_issue_date_before_issuer_start(self):
        """R3, R28: no e-CF may carry an issue date before the issuer start date."""
        self.company.l10n_do_ecf_start_date = "2026-06-01"
        with self.assertRaisesRegex(UserError, "electronic issuer"):
            self.make_invoice(date="2026-05-31")
        self.company.l10n_do_ecf_trade_name = "Ficticia"
        self.company.l10n_do_ecf_branch = "Principal"
        self.company.l10n_do_ecf_municipality_code = "010100"
        tree = self.xml_tree(self.make_invoice())
        self.assertXmlValues(
            tree,
            {
                "Encabezado/Emisor/NombreComercial": "Ficticia",
                "Encabezado/Emisor/Sucursal": "Principal",
                "Encabezado/Emisor/Municipio": "010100",
            },
        )
        self.assertValidates(tree, "31")

    def test_r55_r76_posted_ecf_locked(self):
        """R55, R76: a signed e-CF cannot be reset to draft or deleted."""
        move = self._simple_31()
        with self.assertRaisesRegex(UserError, "cannot be reset to draft"):
            move.button_draft()
        with self.assertRaises(UserError):
            move.l10n_do_ecf_document_ids.unlink()

    def test_r1_other_company_unchanged(self):
        """R1: companies without e-CF post as without the module."""
        self.company.l10n_do_ecf_enabled = False
        move = self.make_invoice(
            journal=self.company_data["default_journal_misc"].copy(
                {"type": "sale", "name": "Plain sales", "code": "PLN"}
            )
        )
        self.assertFalse(move.l10n_do_ecf_document_ids)
        self.assertFalse(move.l10n_do_ecf_state)
        self.assertNotEqual(move.name[:1], "E")
