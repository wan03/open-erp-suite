# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import ContentSearchCase


@tagged("post_install", "-at_install")
class TestContentSearchAccess(ContentSearchCase):
    """Issue #300: a search never shows a file, its name or a piece of its
    text to someone who cannot open that file. Checked here by direct calls,
    as any client can make them over RPC; the tour checks the search view."""

    def test_reader_sees_only_readable_matches(self):
        """Ana reads "Contratos", "Actas" and "Contactos", not the
        management directories: their files never come back, whatever she
        searches for."""
        rows = self.search_content(self.ana, "mantenimiento", ("content_excerpt",))
        self.assertEqual(
            self.matched(rows), ["acta.pdf", "contrato.pdf", "factura.pdf"]
        )
        for word in ("confidencial", "reservada", "gerencia"):
            rows = self.search_content(self.ana, word, ("content_excerpt",))
            self.assertFalse(self.matched(rows), word)
            text = repr(rows)
            for secret in ("secreto", "acta-gerencia", "confidencial", "reservada"):
                self.assertNotIn(secret, text)

    def test_manager_group_sees_its_files(self):
        """Gema, in the group "Gerencia", finds the management files and not
        Ana's."""
        rows = self.search_content(self.gema, "mantenimiento")
        self.assertEqual(self.matched(rows), ["acta-gerencia.pdf", "secreto.pdf"])

    def test_users_without_access_group_find_nothing(self):
        """A DMS user with no access group, an internal user without the DMS
        groups and a portal user: the search answers, with no file."""
        for user in (self.pedro, self.ines, self.paula):
            rows = self.search_content(user, "mantenimiento", ("content_excerpt",))
            self.assertEqual(rows, [], user.login)

    def test_count_and_groups_do_not_reveal(self):
        """Counting and grouping the results count only readable files."""
        domain = [("content_search", "ilike", "confidencial")]
        File = self.File.with_user(self.ana)
        self.assertEqual(File.search_count(domain), 0)
        # With the unread files: only her two, never Gema's.
        File = File.with_context(dms_include_not_indexed=True)
        self.assertEqual(File.search_count(domain), 2)
        self.assertEqual(
            sum(
                count
                for _directory, count in File._read_group(
                    domain, ["directory_id"], ["__count"]
                )
            ),
            2,
        )
        self.assertEqual(self.File.with_user(self.pedro).search_count(domain), 0)

    def test_unread_count_only_readable(self):
        """Issue #309: the number of files a search could not read counts
        only the files the user may open."""
        domain = [("content_search", "ilike", "mantenimiento")]
        self.assertEqual(self.File.with_user(self.ana).get_not_indexed_count(domain), 2)
        self.assertEqual(
            self.File.with_user(self.gema).get_not_indexed_count(domain), 1
        )
        self.assertEqual(
            self.File.with_user(self.pedro).get_not_indexed_count(domain), 0
        )
        # Not a content search: nothing to report.
        self.assertFalse(
            self.File.with_user(self.ana).get_not_indexed_count([("name", "!=", False)])
        )

    def test_reading_by_id_is_refused(self):
        """Ana cannot read the name, the indexed text or the excerpt of a
        management file by its id, with or without a search term."""
        for record in (self.secreto, self.acta_gerencia):
            for context in ({}, {"dms_content_search": "mantenimiento"}):
                with self.assertRaises(AccessError):
                    record.with_user(self.ana).with_context(**context).read(
                        ["name", "content_excerpt", "index_text", "index_state"]
                    )

    def test_attachment_index_not_reachable(self):
        """The filestore copy of a management file keeps its text in
        Community's attachment index: Ana cannot reach it there either."""
        rows = (
            self.env["ir.attachment"]
            .with_user(self.ana)
            .search_read(
                [
                    ("res_model", "=", "dms.file"),
                    ("res_field", "=", "content_file"),
                    ("index_content", "ilike", "reservada"),
                ],
                ["name", "res_id"],
            )
        )
        self.assertEqual(rows, [])

    def test_unread_files_listed_only_when_readable(self):
        """With "Incluir los no indexados", the files that could not be
        indexed are listed to users who can open them, and only to them."""
        rows = self.search_content(self.ana, "mantenimiento", include_unread=True)
        self.assertEqual(self.unread(rows), ["foto.png", "roto.pdf"])
        rows = self.search_content(self.gema, "mantenimiento", include_unread=True)
        self.assertEqual(self.unread(rows), ["foto-gerencia.png"])
