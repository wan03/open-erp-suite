# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import ProjectFolderCase


@tagged("post_install", "-at_install")
class TestProjectFolderAccess(ProjectFolderCase):
    """Issue #323: someone who may not open a project never sees its files,
    its folder's name or how many files it has. Checked here by direct
    calls, as any client can make them over RPC; the tours check the
    screens."""

    def test_setup(self):
        """The users' rights on the projects are as the case describes."""
        for user in (self.ana, self.bruno, self.dora):
            self.obra.with_user(user).check_access("read")
            with self.assertRaises(AccessError):
                self.obra_reservada.with_user(user).check_access("read")
        self.obra_reservada.with_user(self.gema).check_access("read")
        self.assertEqual(self.folder.name, "Obra Ficticia")
        self.assertEqual(self.folder_r.name, "Obra Reservada")

    def test_tab_of_project(self):
        """#323: the project's folder is in the project, for a user who may
        open the project and is in the folder's access group."""
        self.env.invalidate_all()
        self.assertEqual(self.obra.with_user(self.ana).dms_directory_ids, self.folder)
        self.assertEqual(
            self.obra_reservada.with_user(self.gema).dms_directory_ids, self.folder_r
        )
        self.assertEqual(
            self.visible_file_names(self.gema),
            ["anexo.txt", "contrato.pdf", "plano-reservado.txt", "secreto.pdf"],
        )

    def test_reserved_project_no_files(self):
        """#323: Ana is in the group but may not open "Obra Reservada": no
        file, folder or subfolder of it comes back, by search, by id or by
        the project's own field."""
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )
        for record in (self.secreto, self.plano_r):
            with self.assertRaises(AccessError):
                record.with_user(self.ana).read(["name"])
        for folder in (self.folder_r, self.subfolder(self.folder_r)):
            with self.assertRaises(AccessError):
                folder.with_user(self.ana).read(["name"])
        with self.assertRaises(AccessError):
            self.obra_reservada.with_user(self.ana).read(["dms_directory_ids"])
        with self.assertRaises(AccessError):
            self.add_file(self.folder_r, "intruso.txt", user=self.ana)
        with self.assertRaises(AccessError):
            self.secreto.with_user(self.ana).write({"name": "cambiado.pdf"})

    def test_reserved_project_no_name(self):
        """#323: nor does Ana read the name of the reserved project's folder,
        or of the access group made for it, anywhere."""
        Directory = self.Directory.with_user(self.ana)
        names = [
            value
            for row in Directory.search_read([], ["name", "complete_name"])
            for value in (row["name"], row["complete_name"])
        ]
        names += [name for _id, name in Directory.name_search("Obra", limit=1000)]
        groups = self.env["dms.access.group"].with_user(self.ana)
        names += [row["name"] for row in groups.search_read([], ["name"], limit=1000)]
        self.assertTrue([name for name in names if "Obra Ficticia" in name])
        self.assertFalse([name for name in names if "Obra Reservada" in name])
        group = groups.sudo()._get_item_from_dms_field_ref(self.obra_reservada)
        self.assertTrue(group)
        with self.assertRaises(AccessError):
            group.with_user(self.ana).read(["name"])

    def test_reserved_project_no_count(self):
        """#323: Ana learns nowhere how many files or folders the reserved
        project has: not from the storage, the access group, or a grouped
        count of files."""
        self.env.invalidate_all()
        storage = self.storage.with_user(self.ana)
        self.assertEqual(storage.count_storage_files, 2)
        # The template's folder and its subfolder, the project's folder and
        # its subfolder.
        self.assertEqual(storage.count_storage_directories, 4)
        self.assertEqual(self.group_obras.with_user(self.ana).count_directories, 2)
        rows = self.File.with_user(self.ana).formatted_read_group(
            [("storage_id", "=", self.storage.id)], ["directory_id"], ["__count"]
        )
        self.assertEqual(sum(row["__count"] for row in rows), 2)
        self.assertEqual(
            self.File.with_user(self.ana).search_count(
                [("directory_id", "child_of", self.folder_r.id)]
            ),
            0,
        )

    def test_project_but_not_files(self):
        """#323: Bruno opens "Obra Ficticia" but is in no access group: the
        project shows no folder and no file comes back."""
        self.env.invalidate_all()
        obra = self.obra.with_user(self.bruno)
        self.assertFalse(obra.dms_directory_ids)
        rows = obra.web_read({"dms_directory_ids": {"fields": {"name": {}}}})
        self.assertEqual(rows[0]["dms_directory_ids"], [])
        self.assertEqual(self.visible_file_names(self.bruno), [])
        with self.assertRaises(AccessError):
            self.contrato.with_user(self.bruno).read(["name"])

    def test_cannot_make_folder(self):
        """#323: Ana cannot make a folder for a project she cannot open."""
        otra = self.Project.with_context(skip_track_dms_field_template=True).create(
            {"name": "Obra Sin Carpeta", "privacy_visibility": "followers"}
        )
        with self.assertRaises(AccessError):
            self.env["dms.field.template"].with_user(self.ana).with_context(
                res_model=otra._name, res_id=otra.id
            ).create_dms_directory()
        self.assertFalse(self.folder_of(otra))

    def test_losing_project_access_hides_files(self):
        """#323: when "Obra Ficticia" becomes reserved to invited users, its
        files disappear for Ana at once."""
        self.assertIn("contrato.pdf", self.visible_file_names(self.ana))
        self.obra.privacy_visibility = "followers"
        self.env.flush_all()
        self.assertEqual(self.visible_file_names(self.ana), [])
