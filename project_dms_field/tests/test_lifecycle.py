# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import tagged

from .common import ProjectFolderCase


@tagged("post_install", "-at_install")
class TestProjectFolderLifecycle(ProjectFolderCase):
    """Issue #323: a project that is archived, renamed or deleted does not
    lose its files (the rules of `dms_field`)."""

    def _files_of(self, folder):
        return self.File.sudo().search([("directory_id", "child_of", folder.id)])

    def test_archive_keeps_files(self):
        """An archived project keeps its folder, still shown in the project,
        to the same users, and still taking files."""
        self.obra.action_archive()
        self.assertFalse(self.obra.active)
        self.env.invalidate_all()
        self.assertEqual(self.obra.with_user(self.ana).dms_directory_ids, self.folder)
        self.add_file(self.folder, "acta-cierre.txt", user=self.ana)
        self.assertEqual(
            self.visible_file_names(self.ana),
            ["acta-cierre.txt", "anexo.txt", "contrato.pdf"],
        )
        self.obra.action_unarchive()
        self.assertEqual(len(self._files_of(self.folder)), 3)

    def test_rename_keeps_files(self):
        """A renamed project keeps its folder and its files."""
        self.obra.write({"name": "Obra Renombrada"})
        self.env.invalidate_all()
        self.assertEqual(self.obra.with_user(self.ana).dms_directory_ids, self.folder)
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )

    def test_delete_keeps_files(self):
        """Deleting a project keeps its folder, subfolder, files and access
        group. With the project gone nobody can open it, so only DMS
        managers of the folder's groups still see them."""
        files = self._files_of(self.folder)
        self.assertEqual(len(files), 2)
        group = self.env["dms.access.group"]._get_item_from_dms_field_ref(self.obra)
        folder_id = self.folder.id
        self.obra.unlink()
        self.assertTrue(self.Directory.sudo().browse(folder_id).exists())
        self.assertEqual(files.exists(), files)
        self.assertTrue(group.exists())
        self.assertEqual(
            self.visible_file_names(self.dora), ["anexo.txt", "contrato.pdf"]
        )
        self.assertEqual(self.visible_file_names(self.ana), [])

    def test_duplicate_gets_its_own_folder(self):
        """A copy of the project gets a folder of its own, without the
        original's files."""
        copia = self.obra.copy()
        folder = self.folder_of(copia)
        self.assertTrue(folder)
        self.assertNotEqual(folder, self.folder)
        self.assertFalse(self._files_of(folder))
        self.assertEqual(len(self._files_of(self.folder)), 2)
