# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import importlib.util
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import ContentSearchCase, b64, make_pdf


@tagged("post_install", "-at_install")
class TestContentSearch(ContentSearchCase):
    """Survey T6 / D6 (specs/office-tools-survey.md): DMS files are found by
    the text inside them, in each of the three storage types."""

    def test_t6_pdf_library_importable(self):
        """T6 needs R5: `pdfminer.six` is importable, so that Community's
        `attachment_indexation` reads PDFs (survey acceptance test 11)."""
        self.assertTrue(importlib.util.find_spec("pdfminer.high_level"))

    def test_t6_database_storage(self):
        """T6: a file kept in the database is indexed by this module, with
        Community's indexer, and found by its text."""
        self.assertEqual(self.contrato.storage_id.save_type, "database")
        self.assertEqual(self.contrato.index_state, "indexed")
        self.assertIn("servicio de mantenimiento 2027", self.contrato.index_text)
        rows = self.search_content(self.env.user, "mantenimiento 2027")
        self.assertEqual(self.matched(rows), ["contrato.pdf"])

    def test_t6_file_storage(self):
        """T6: a file kept in the filestore is found through Community's
        attachment index of its content; the module keeps no copy of it."""
        self.assertEqual(self.acta.storage_id.save_type, "file")
        attachment = (
            self.env["ir.attachment"]
            .sudo()
            .search(
                [
                    ("res_model", "=", "dms.file"),
                    ("res_field", "=", "content_file"),
                    ("res_id", "=", self.acta.id),
                ]
            )
        )
        self.assertIn("mantenimiento anual", attachment.index_content)
        self.assertFalse(self.acta.index_text)
        self.assertEqual(self.acta.index_state, "indexed")
        rows = self.search_content(self.env.user, "mantenimiento anual")
        self.assertEqual(self.matched(rows), ["acta.pdf"])

    def test_t6_attachment_storage(self):
        """T6: a contact's attachment, shown as a DMS file, is found through
        Community's attachment index."""
        self.assertTrue(self.factura)
        self.assertEqual(self.factura.storage_id.save_type, "attachment")
        self.assertIn(
            "mantenimiento preventivo", self.factura_attachment.index_content
        )
        self.assertFalse(self.factura.index_text)
        self.assertEqual(self.factura.index_state, "indexed")
        rows = self.search_content(self.env.user, "mantenimiento preventivo")
        self.assertEqual(self.matched(rows), ["factura.pdf"])

    def test_t6_all_storages_case_insensitive(self):
        """T6: one search covers the three storage types, ignores case, and
        lists the indexed files whose text matches, and no other indexed
        file."""
        rows = self.search_content(self.env.user, "MANTENIMIENTO")
        self.assertEqual(
            self.matched(rows),
            [
                "acta-gerencia.pdf",
                "acta.pdf",
                "contrato.pdf",
                "factura.pdf",
                "secreto.pdf",
            ],
        )
        rows = self.search_content(self.env.user, "palabra inexistente")
        self.assertFalse(self.matched(rows))

    def test_t6_wildcards_are_literal(self):
        """T6 (implementer's choice): `%` and `_` typed by the user are
        searched as characters, not as patterns."""
        self.assertFalse(self.matched(self.search_content(self.env.user, "%")))
        self.assertFalse(self.matched(self.search_content(self.env.user, "_")))

    def test_t6_new_content_is_reindexed(self):
        """T6: replacing a file's content replaces what it is found by, in
        the database and in the filestore."""
        for record in (self.contrato, self.acta):
            record.write({"content": b64(make_pdf("Garantia extendida"))})
            names = self.matched(self.search_content(self.env.user, "garantia"))
            self.assertIn(record.name, names)
            names = self.matched(self.search_content(self.env.user, "mantenimiento"))
            self.assertNotIn(record.name, names)

    def test_t6_migrated_file_still_found(self):
        """T6: a file moved from the database to the filestore by the DMS
        migration stays searchable."""
        self.storage_db.save_type = "file"
        self.contrato.action_migrate(should_logging=False)
        self.assertEqual(self.contrato.save_type, "file")
        self.assertEqual(self.contrato.index_state, "indexed")
        rows = self.search_content(self.env.user, "mantenimiento 2027")
        self.assertEqual(self.matched(rows), ["contrato.pdf"])

    def test_t6_excerpt(self):
        """T6: each match shows the piece of its text around the words."""
        rows = self.search_content(
            self.env.user, "mantenimiento 2027", fields=("content_excerpt",)
        )
        (row,) = [r for r in rows if r["index_state"] == "indexed"]
        self.assertEqual(row["name"], "contrato.pdf")
        self.assertIn("servicio de mantenimiento 2027", row["content_excerpt"])
        # Without a search, there is no excerpt.
        self.assertFalse(self.contrato.content_excerpt)

    def test_t6_reindex(self):
        """T6: a PDF stored while the PDF reader was missing is not indexed;
        "Re-index" makes it searchable once the reader is there."""
        attachment_class = type(self.env["ir.attachment"])
        with patch.object(attachment_class, "_index_pdf", return_value=""):
            late = self._file(
                self.dir_contratos, "tardio.pdf", make_pdf("clausula de penalidad")
            )
            late_file = self._file(
                self.dir_actas, "tardia.pdf", make_pdf("clausula de penalidad")
            )
        records = late | late_file
        self.assertEqual(set(records.mapped("index_state")), {"not_indexed"})
        records.action_reindex()
        self.assertEqual(set(records.mapped("index_state")), {"indexed"})
        rows = self.search_content(self.env.user, "penalidad")
        self.assertEqual(self.matched(rows), ["tardia.pdf", "tardio.pdf"])

    def test_t6_reindex_needs_write_access(self):
        """T6 (implementer's choice): re-indexing is for users who may edit
        the file; Ana only reads "Contratos"."""
        with self.assertRaises(AccessError):
            self.contrato.with_user(self.ana).action_reindex()
