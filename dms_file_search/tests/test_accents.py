# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import tagged

from .common import ContentSearchCase, b64, make_pdf

# Made-up texts. The words with accents are the ones Community's reader of
# plain text drops: it keeps only runs of ASCII characters.
UTF8_TEXT = "Facturación electrónica del año 2027.\nRevisión del almacén."
CP1252_TEXT = "Información de pago: cuota única, sección norte."


@tagged("post_install", "-at_install")
class TestAccents(ContentSearchCase):
    """Issue #309: words with accents in plain-text files are found, in the
    three storage types, with and without the accents."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.nota_db = cls._file(cls.dir_contratos, "nota.txt", UTF8_TEXT.encode())
        cls.nota_file = cls._file(cls.dir_actas, "nota-disco.txt", UTF8_TEXT.encode())
        cls.nota_att_attachment = cls.env["ir.attachment"].create(
            {
                "name": "nota-adjunta.txt",
                "res_model": "res.partner",
                "res_id": cls.suplidor.id,
                "datas": b64(UTF8_TEXT.encode()),
            }
        )
        cls.nota_att = cls.File.search(
            [("attachment_id", "=", cls.nota_att_attachment.id)]
        )
        cls.pago_db = cls._file(
            cls.dir_contratos, "pago.txt", CP1252_TEXT.encode("cp1252")
        )
        cls.pago_file = cls._file(
            cls.dir_actas, "pago-disco.csv", CP1252_TEXT.encode("cp1252")
        )
        cls.notes = cls.nota_db | cls.nota_file | cls.nota_att

    def found(self, text):
        return self.matched(self.search_content(self.env.user, text))

    def test_utf8_three_storages(self):
        """A UTF-8 text file is read whole in each storage type."""
        self.assertEqual(
            sorted(self.notes.mapped("storage_id.save_type")),
            ["attachment", "database", "file"],
        )
        for record in self.notes:
            self.assertEqual(record.index_state, "indexed", record.name)
        expected = ["nota-adjunta.txt", "nota-disco.txt", "nota.txt"]
        self.assertEqual(self.found("Facturación electrónica"), expected)
        self.assertEqual(self.found("almacén"), expected)

    def test_without_accents(self):
        """Typed without accents, or in capitals, the words are found."""
        expected = ["nota-adjunta.txt", "nota-disco.txt", "nota.txt"]
        for text in ("facturacion electronica", "REVISION DEL ALMACEN", "ano 2027"):
            self.assertEqual(self.found(text), expected, text)

    def test_accents_typed_text_without(self):
        """Typed with accents, the words match a text written without them."""
        self._file(self.dir_contratos, "sin-tildes.txt", b"Revision del almacen")
        self.assertIn("sin-tildes.txt", self.found("revisión del almacén"))

    def test_windows_1252(self):
        """A text file that is not UTF-8 is read as Windows-1252, the usual
        encoding of Spanish files saved on Windows."""
        for record in self.pago_db | self.pago_file:
            self.assertEqual(record.index_state, "indexed", record.name)
        for text in ("Información de pago", "informacion", "UNICA", "sección norte"):
            self.assertEqual(self.found(text), ["pago-disco.csv", "pago.txt"], text)

    def test_byte_order_mark(self):
        """A UTF-8 byte order mark is not part of the text."""
        record = self._file(
            self.dir_contratos, "bom.txt", b"\xef\xbb\xbf" + "Dirección".encode()
        )
        self.assertEqual(record.index_text, "Dirección")

    def test_excerpt_keeps_accents(self):
        """The excerpt shows the text as written, found without accents."""
        rows = self.search_content(
            self.env.user, "facturacion", fields=("content_excerpt",)
        )
        excerpts = {row["name"]: row["content_excerpt"] for row in rows}
        self.assertIn("Facturación electrónica", excerpts["nota.txt"])
        self.assertIn("Facturación electrónica", excerpts["nota-disco.txt"])

    def test_pdf_without_accents(self):
        """The same holds for PDFs: their text keeps its accents, and a
        search without them finds it."""
        self._file(self.dir_contratos, "acta-tildes.pdf", make_pdf("Revisión técnica"))
        self.assertIn("acta-tildes.pdf", self.found("revision tecnica"))
        self.assertIn("acta-tildes.pdf", self.found("revisión técnica"))

    def test_empty_text_not_indexed(self):
        """A text file with nothing but blanks has no text to search."""
        record = self._file(self.dir_contratos, "vacio.txt", b" \n\t ")
        self.assertEqual(record.index_state, "not_indexed")

    def test_new_content_reread(self):
        """Replacing a text file's content replaces what it is found by."""
        for record in self.nota_db | self.nota_file:
            record.write({"content": b64("Garantía extendida".encode())})
        self.assertEqual(self.found("garantia"), ["nota-disco.txt", "nota.txt"])
        self.assertEqual(self.found("facturacion"), ["nota-adjunta.txt"])
