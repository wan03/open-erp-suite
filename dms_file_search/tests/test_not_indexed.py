# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import tagged

from .common import BROKEN_PDF, ContentSearchCase, b64, make_png


@tagged("post_install", "-at_install")
class TestNotIndexed(ContentSearchCase):
    """Issue #300: a file that cannot be read is listed as not indexed, not
    silently skipped, in the three storage types."""

    def test_unreadable_files_marked(self):
        """An image and a broken PDF in the database are not indexed."""
        self.assertEqual(self.foto.index_state, "not_indexed")
        self.assertEqual(self.roto.index_state, "not_indexed")
        self.assertFalse(self.roto.index_text)

    def test_unreadable_in_file_and_attachment_storage(self):
        """The same holds for the filestore and for a contact's attachment."""
        in_file = self._file(self.dir_actas, "plano.png", make_png())
        attachment = self.env["ir.attachment"].create(
            {
                "name": "dañado.pdf",
                "res_model": "res.partner",
                "res_id": self.suplidor.id,
                "datas": b64(BROKEN_PDF),
            }
        )
        in_attachment = self.File.search([("attachment_id", "=", attachment.id)])
        self.assertEqual(in_attachment.storage_id.save_type, "attachment")
        self.assertEqual(in_file.storage_id.save_type, "file")
        self.assertEqual(
            (in_file | in_attachment).mapped("index_state"),
            ["not_indexed", "not_indexed"],
        )
        rows = self.search_content(self.ana, "cualquier texto", include_unread=True)
        self.assertEqual(
            self.unread(rows), ["dañado.pdf", "foto.png", "plano.png", "roto.pdf"]
        )
        self.assertFalse(self.matched(rows))

    def test_search_returns_only_matches(self):
        """Issue #309: a content search returns only the files whose text
        matches."""
        rows = self.search_content(self.env.user, "mantenimiento 2027")
        self.assertEqual(self.names(rows), ["contrato.pdf"])
        self.assertEqual(self.unread(rows), [])

    def test_include_not_indexed(self):
        """Issue #309: the filter "Incluir los no indexados" adds the files
        that could not be read to the matches."""
        rows = self.search_content(
            self.env.user, "mantenimiento 2027", include_unread=True
        )
        self.assertEqual(self.matched(rows), ["contrato.pdf"])
        self.assertEqual(
            self.unread(rows), ["foto-gerencia.png", "foto.png", "roto.pdf"]
        )

    def test_include_not_indexed_alone(self):
        """The filter changes nothing without a content search."""
        File = self.File.with_context(dms_include_not_indexed=True)
        self.assertEqual(
            File.search([("id", "in", self.all_files.ids)]), self.all_files
        )

    def test_filters(self):
        """The filters "Indexed" and "Not indexed" split the files."""
        not_indexed = self.File.search(
            [("index_state", "=", "not_indexed"), ("id", "in", self.all_files.ids)]
        )
        self.assertEqual(not_indexed, self.foto | self.roto | self.foto_gerencia)
        found = self.File.search(
            [
                ("content_search", "ilike", "mantenimiento"),
                ("index_state", "=", "indexed"),
            ]
        )
        self.assertEqual(
            found,
            self.contrato
            | self.secreto
            | self.acta
            | self.acta_gerencia
            | self.factura,
        )

    @property
    def all_files(self):
        return (
            self.contrato
            | self.secreto
            | self.acta
            | self.acta_gerencia
            | self.factura
            | self.foto
            | self.roto
            | self.foto_gerencia
        )
