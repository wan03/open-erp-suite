# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import tagged

from .common import RecordFolderCase


@tagged("post_install", "-at_install")
class TestRecordFolderLifecycle(RecordFolderCase):
    """Issue #309 (survey T5): a record that is deleted, archived, merged or
    renamed does not lose its files."""

    def _files_of(self, folder):
        return self.File.sudo().search([("directory_id", "child_of", folder.id)])

    def test_delete_keeps_files(self):
        """Deleting a contact keeps its folder, its subfolders and its files.
        With the contact gone, nobody can open it any more, so only DMS
        managers of the folder's access group still see them (issue #309,
        implementer's choice, asked on the issue)."""
        files = self._files_of(self.folder)
        self.assertEqual(len(files), 2)
        folder_id = self.folder.id
        self.cliente.unlink()
        self.assertTrue(self.Directory.sudo().browse(folder_id).exists())
        self.assertEqual(files.exists(), files)
        self.assertEqual(
            self.visible_file_names(self.dora), ["anexo.txt", "contrato.pdf"]
        )
        self.assertEqual(self.visible_file_names(self.ana), [])

    def test_delete_keeps_access_group(self):
        """The group made for the contact stays with its folder."""
        group = self.env["dms.access.group"]._get_item_from_dms_field_ref(self.cliente)
        self.assertIn(group, self.folder.group_ids)
        self.cliente.unlink()
        self.assertTrue(group.exists())
        self.assertIn(group, self.folder.group_ids)

    def test_group_of_record_follows_record(self):
        """Issue #323: the group made for a record is named after the record,
        so it is read by the same users as the record's folder: before the
        deletion, whoever may open the contact; after it, DMS managers only.
        The group of a contact of another company stays hidden from Ana."""
        Group = self.env["dms.access.group"]
        group = Group._get_item_from_dms_field_ref(self.cliente)
        group_b = Group._get_item_from_dms_field_ref(self.cliente_b)
        self.assertEqual(
            Group.with_user(self.ana).search([("id", "=", group.id)]), group
        )
        self.assertFalse(Group.with_user(self.ana).search([("id", "=", group_b.id)]))
        self.cliente.unlink()
        self.env.invalidate_all()
        self.assertFalse(Group.with_user(self.ana).search([("id", "=", group.id)]))
        self.assertFalse(Group.with_user(self.bruno).search([("id", "=", group.id)]))
        self.assertEqual(group.with_user(self.dora).read(["name"])[0]["id"], group.id)

    def test_archive_keeps_files(self):
        """An archived contact keeps its folder, still shown in the contact
        and to the same users."""
        self.cliente.action_archive()
        self.assertFalse(self.cliente.active)
        # The folder links to its record by an integer: read it afresh.
        self.env.invalidate_all()
        partner = self.cliente.with_user(self.ana)
        self.assertEqual(partner.dms_directory_ids, self.folder)
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )
        self.cliente.action_unarchive()
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )

    def test_rename_keeps_files(self):
        """A renamed contact keeps its folder and its files."""
        self.cliente.write({"name": "Cliente Renombrado SRL"})
        self.env.invalidate_all()
        partner = self.cliente.with_user(self.ana)
        self.assertEqual(partner.dms_directory_ids, self.folder)
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )

    def _merge(self, sources, destination):
        self.env["base.partner.merge.automatic.wizard"]._merge(
            (sources | destination).ids, destination, extra_checks=False
        )

    def test_merge_into_contact_without_folder(self):
        """Merging a contact into one that has no folder gives its folder to
        the contact that stays."""
        destino = self.Partner.with_context(skip_track_dms_field_template=True).create(
            {"name": "Destino Ficticio SRL", "is_company": True}
        )
        files = self._files_of(self.folder)
        self._merge(self.cliente, destino)
        self.assertFalse(self.cliente.exists())
        self.assertEqual(self.folder_of(destino), self.folder)
        self.assertEqual(files.exists(), files)
        self.env.invalidate_all()
        self.assertEqual(destino.with_user(self.ana).dms_directory_ids, self.folder)
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )

    def test_merge_into_contact_with_folder(self):
        """Merging a contact into one that has its own folder in the same
        storage keeps both: the merged contact's folder becomes a subfolder
        of the other's, with all its files."""
        destino = self.Partner.create(
            {"name": "Destino Ficticio SRL", "is_company": True}
        )
        folder_destino = self.folder_of(destino)
        self.assertTrue(folder_destino)
        self.add_file(folder_destino, "propio.txt")
        files = self._files_of(self.folder)
        self._merge(self.cliente, destino)
        self.assertFalse(self.cliente.exists())
        self.assertEqual(self.folder_of(destino), folder_destino)
        self.assertEqual(self.folder.parent_id, folder_destino)
        self.assertEqual(files.exists(), files)
        self.assertEqual(
            self.visible_file_names(self.ana),
            ["anexo.txt", "contrato.pdf", "propio.txt"],
        )
        self.assertEqual(
            self.File.with_user(self.ana).search_count(
                [("directory_id", "child_of", folder_destino.id)]
            ),
            3,
        )

    def test_merge_contacts_with_access_groups(self):
        """Both contacts have a group made for them: the merge does not fail,
        and each group keeps giving access to the files it gave access to."""
        destino = self.Partner.create(
            {"name": "Destino Ficticio SRL", "is_company": True}
        )
        Group = self.env["dms.access.group"]
        group_src = Group._get_item_from_dms_field_ref(self.cliente)
        group_dst = Group._get_item_from_dms_field_ref(destino)
        self.assertTrue(group_src and group_dst)
        group_src.explicit_user_ids = [(4, self.bruno.id)]
        self._merge(self.cliente, destino)
        self.assertTrue(group_src.exists() and group_dst.exists())
        self.assertEqual(
            self.visible_file_names(self.bruno), ["anexo.txt", "contrato.pdf"]
        )

    def test_folder_names_of_records(self):
        """Issue #323: a record whose name another record already has, or
        whose name holds a "/", still gets its folder, and its creation does
        not fail. The folder takes the record's number when the name is
        taken, and a "-" for a "/"."""
        homonimo = self.Partner.create(
            {"name": "Cliente Ficticio SRL", "is_company": True}
        )
        folder = self.folder_of(homonimo)
        self.assertEqual(folder.name, f"Cliente Ficticio SRL #{homonimo.id}")
        self.assertEqual(self.folder.name, "Cliente Ficticio SRL")
        barra = self.Partner.create({"name": "Pérez / Hijos SRL", "is_company": True})
        self.assertEqual(self.folder_of(barra).name, "Pérez - Hijos SRL")
