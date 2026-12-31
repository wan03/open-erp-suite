import time
from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.account.models import account_document_import_mixin
from odoo.addons.l10n_do_ecf_receiver.tests import fixtures
from odoo.addons.l10n_do_ecf_receiver.tools import xmlcheck

from ..tools import files
from . import import_fixtures as imp
from .common import F31_NAME, ImportCommon

MIB = imp.MIB


@tagged("post_install_l10n", "post_install", "-at_install")
class TestRefusals(ImportCommon):
    """Acceptance tests 10, 11 and 12: refusals of files from strangers."""

    def assertRefused(self, batch, reason, count=1):
        lines = self.lines(batch)
        self.assertEqual(len(lines), count)
        line = lines[-1]
        self.assertEqual((line.state, line.reason_code), ("refused", reason))
        self.assertTrue(line.reason_message)
        return line

    def assertNothingCreated(self):
        self.assertFalse(self.env["l10n_do_ecf.received"].sudo().search([]))
        self.assertFalse(
            self.env["account.move"].sudo().search([("move_type", "=", "in_invoice")])
        )

    # ------------------------------------------------------------------
    # 10: buyer
    # ------------------------------------------------------------------

    def test_10a_buyer_unknown(self):
        """R18.1"""
        values = imp.with_values(
            imp.f31(), Encabezado__Comprador__RNCComprador=fixtures.UNKNOWN_RNC
        )
        _action, batch = self.upload([(F31_NAME, self.ecf(values))])
        line = self.assertRefused(batch, "buyer_unknown")
        self.assertEqual(
            self.es(line).reason_message,
            "El comprador (RNC 199009045) no es esta empresa.",
        )
        self.assertNothingCreated()

    def test_10b_buyer_other_company(self):
        """R18.3: the other company's name only for a reader with access."""
        other = self.setup_second_company()["company"]
        self.marta.company_ids |= other
        values = imp.with_values(
            imp.f31(), Encabezado__Comprador__RNCComprador=fixtures.OTHER_COMPANY_RNC
        )
        data = self.ecf(values)
        _action, batch = self.upload([(F31_NAME, data)])
        line = self.assertRefused(batch, "buyer_other_company")
        message = self.es(line.with_user(self.luis)).reason_message
        self.assertIn("199009037", message)
        self.assertNotIn("Otra Ficticia", message)
        _action, batch = self.upload([(F31_NAME, data)], user=self.marta)
        line = self.assertRefused(batch, "buyer_other_company")
        message = self.es(line.with_user(self.marta)).reason_message
        self.assertIn("Súbalo desde un diario de Otra Ficticia SRL.", message)
        self.assertFalse(self.received_record())
        self.assertFalse(self.received_record(company=other))
        self.assertNothingCreated()

    def test_10c_buyer_missing(self):
        """R18.2"""
        values = imp.with_values(imp.f31(), Encabezado__Comprador=None)
        _action, batch = self.upload(
            [(F31_NAME, self.ecf(values, check_xsd=False))]
        )
        self.assertRefused(batch, "buyer_missing")
        self.assertNothingCreated()

    # ------------------------------------------------------------------
    # 11: other refusals
    # ------------------------------------------------------------------

    def test_11a_type_not_received(self):
        """R17 step 4: type 41 is issued by the buyer."""
        values = imp.with_values(
            imp.f31(),
            Encabezado__IdDoc__TipoeCF="41",
            Encabezado__IdDoc__eNCF="E410000000101",
        )
        _action, batch = self.upload(
            [("compra.xml", self.ecf(values, check_xsd=False))]
        )
        self.assertRefused(batch, "type_not_received")
        self.assertNothingCreated()

    def test_11b_own_document(self):
        """R17 step 5: the company's own e-CF."""
        values = imp.with_values(
            imp.f31(), Encabezado__Emisor__RNCEmisor=fixtures.COMPANY_RNC
        )
        _action, batch = self.upload([("propio.xml", self.ecf(values))])
        self.assertRefused(batch, "own_document")
        self.assertNothingCreated()

    def test_11c_specification(self):
        """R17 step 10: the XSD message is in the line's message."""
        values = imp.f31()
        values["Encabezado"]["Totales"]["MontoTotal"] = "abc"
        _action, batch = self.upload(
            [(F31_NAME, self.ecf(values, check_xsd=False))]
        )
        line = self.assertRefused(batch, "specification")
        self.assertIn("MontoTotal", line.reason_message)
        self.assertNothingCreated()

    def test_11d_altered_after_signing(self):
        """R17 step 11, R45: a value changed under a valid signature."""
        data = self.f31().replace(b"3950.00</MontoTotal>", b"3951.00</MontoTotal>")
        _action, batch = self.upload([(F31_NAME, data)])
        self.assertRefused(batch, "signature")
        self.assertNothingCreated()

    def test_11d_element_added_after_signing(self):
        """R45: an element added after signing breaks the digest too."""
        data = self.f31().replace(
            b"</Comprador>",
            b"<CorreoComprador>x@receptora.example</CorreoComprador></Comprador>",
        )
        _action, batch = self.upload([(F31_NAME, data)])
        self.assertRefused(batch, "signature")
        self.assertNothingCreated()

    def test_11e_reindented(self):
        """R45, receiver R13: indentation only: imported and flagged."""
        data = fixtures.reindent(self.f31())
        _action, batch = self.upload([(F31_NAME, data)])
        self.assertEqual(self.states(batch), ["imported"])
        record = self.received_record()
        self.assertTrue(record.indentation_removed)
        self.assertEqual(self.attachment_bytes(record.xml_attachment_id), data)

    # ------------------------------------------------------------------
    # 12: hostile files
    # ------------------------------------------------------------------

    def test_12a_external_entity(self):
        """R40: an external entity is never resolved; nothing of the file it
        names appears anywhere."""
        data = (
            b'<?xml version="1.0"?>\n'
            b'<!DOCTYPE ECF [<!ENTITY x SYSTEM "file:///etc/passwd">]>\n'
            b"<ECF><Encabezado><Emisor><RNCEmisor>&x;</RNCEmisor></Emisor>"
            b"</Encabezado></ECF>"
        )
        _action, batch = self.upload([("entidad.xml", data)])
        line = self.assertRefused(batch, "unsafe_xml")
        texts = [
            line.reason_message,
            self.es(line).reason_message,
            line.sudo().error_text or "",
            line.name,
            line.supplier_rnc or "",
            line.encf or "",
        ]
        texts += batch.sudo().message_ids.mapped("body")
        for text in texts:
            self.assertNotIn("root:", str(text))
        self.assertNothingCreated()

    def test_12b_billion_laughs(self):
        """R40: an entity bomb is refused at once."""
        entities = b'<!ENTITY a0 "lol">' + b"".join(
            b'<!ENTITY a%d "%s">' % (n, b"&a%d;" % (n - 1) * 10) for n in range(1, 10)
        )
        data = b"<?xml version=\"1.0\"?><!DOCTYPE ECF [" + entities + b"]><ECF>&a9;</ECF>"
        start = time.monotonic()
        _action, batch = self.upload([("risa.xml", data)])
        self.assertLess(time.monotonic() - start, 2)
        self.assertRefused(batch, "unsafe_xml")
        self.assertNothingCreated()

    def test_12c_too_large_not_parsed(self):
        """R41: over 10 MiB is refused before any parser sees it."""
        size = 10 * MIB + 1
        data = b"<ECF>" + b" " * (size - 11) + b"</ECF>"
        self.assertEqual(len(data), size)
        parsed = []
        real_etree = account_document_import_mixin.etree

        class SpyEtree:
            def __getattr__(self, name):
                return getattr(real_etree, name)

            def fromstring(self, text, *args, **kwargs):
                parsed.append(len(text))
                return real_etree.fromstring(text, *args, **kwargs)

        def spy_inbound(raw):
            parsed.append(len(raw))
            return real_inbound(raw)

        real_inbound = xmlcheck.parse_inbound
        with (
            patch.object(account_document_import_mixin, "etree", SpyEtree()),
            patch.object(xmlcheck, "parse_inbound", spy_inbound),
        ):
            _action, batch = self.upload([("grande.xml", data)])
        line = self.assertRefused(batch, "too_large")
        self.assertIn("10 MiB", line.reason_message)
        self.assertFalse([n for n in parsed if n >= size], "R41: never parsed")
        self.assertNothingCreated()

    def test_12d_zip_member_of_spaces(self):
        """R42.3: a member that expands to 200 MiB is read up to 10 MiB + 1."""
        archive = imp.zip_of_spaces("a.xml", 200 * MIB)
        reason, members = files.read_zip(archive)
        self.assertIsNone(reason)
        self.assertEqual(members[0]["reason"], "too_large")
        self.assertLessEqual(members[0]["bytes_read"], 10 * MIB + 1)
        _action, batch = self.upload([("lote.zip", archive)])
        line = self.assertRefused(batch, "too_large")
        self.assertEqual(line.name, "a.xml")
        self.assertEqual(line.container_name, "lote.zip")
        self.assertNothingCreated()

    def test_12e_nested_zip(self):
        """R42.5: a ZIP inside the ZIP is not opened."""
        inner = imp.make_zip([(F31_NAME, self.f31())])
        archive = imp.make_zip([("interno.zip", inner)])
        _action, batch = self.upload([("lote.zip", archive)])
        line = self.assertRefused(batch, "zip_nested")
        self.assertEqual(line.name, "interno.zip")
        self.assertNothingCreated()

    def test_12f_encrypted_member(self):
        """R42.5: a member with the encryption flag."""
        archive = imp.set_encryption_flag(imp.make_zip([(F31_NAME, self.f31())]))
        _action, batch = self.upload([("lote.zip", archive)])
        self.assertRefused(batch, "zip_encrypted")
        self.assertNothingCreated()

    def test_12g_too_many_members(self):
        """R42.2: 501 members: the whole archive, no bill."""
        archive = imp.make_zip([(f"m{n:03d}.xml", b"<a/>") for n in range(501)])
        _action, batch = self.upload([("lote.zip", archive)])
        line = self.assertRefused(batch, "zip_too_many")
        self.assertEqual(line.name, "lote.zip")
        self.assertNothingCreated()

    def test_12h_total_budget(self):
        """R42.4: twelve members of 9 MiB: the twelfth is not read."""
        archive = imp.zip_of_sizes(12, 9 * MIB)
        self.assertLess(len(archive), 25 * MIB)
        reason, members = files.read_zip(archive)
        self.assertIsNone(reason)
        self.assertEqual([m["reason"] for m in members[:11]], [None] * 11)
        self.assertEqual(members[11]["reason"], "zip_too_large")
        self.assertEqual(members[11]["bytes_read"], 0)
        self.assertLessEqual(sum(m["bytes_read"] for m in members), 100 * MIB)
        _action, batch = self.upload([("lote.zip", archive)])
        lines = self.lines(batch)
        self.assertEqual(len(lines), 12)
        self.assertEqual(lines[11].reason_code, "zip_too_large")
        # The eleven read members are XML but not e-CF: Community gets them
        # (R9); no e-CF record exists.
        self.assertFalse(self.env["l10n_do_ecf.received"].sudo().search([]))

    def test_12i_random_bytes(self):
        """R42.1: bytes with the ZIP signature that zipfile cannot open."""
        data = b"PK\x03\x04" + bytes(range(256)) * 8
        _action, batch = self.upload([("x.zip", data)])
        self.assertRefused(batch, "zip_invalid")
        self.assertNothingCreated()

    def test_12j_batch_limit(self):
        """R41: the 501st file of one upload is not processed."""
        names = [(f"otro{n:03d}.xml", imp.OTHER_XML) for n in range(501)]
        _action, batch = self.upload(names)
        lines = self.lines(batch)
        self.assertEqual(len(lines), 501)
        self.assertEqual(lines[-1].reason_code, "batch_limit")
        self.assertFalse(lines[-2].reason_code)

    def test_12k_member_names(self):
        """R42.6: member names are labels: control characters removed, at most
        255 characters, never a path."""
        long_name = "a" * 300 + ".xml"
        archive = imp.make_zip(
            [("../../etc/x\x07y.xml", imp.OTHER_XML), (long_name, imp.OTHER_XML)]
        )
        _action, batch = self.upload([("lote.zip", archive)])
        first, second = self.lines(batch)
        self.assertEqual(first.name, "xy.xml")
        self.assertEqual(len(second.name), 255)
