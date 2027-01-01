# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import HttpCase, tagged

from .common import ProjectFolderCase


@tagged("post_install", "-at_install")
class TestProjectFolderTour(HttpCase, ProjectFolderCase):
    """Issue #323, in a real browser and in Spanish: the documents tab of a
    project, and the document screens of someone who may not open a
    project."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["web", "project", "dms", "dms_field", "project_dms_field"],
            ["es_DO"],
            overwrite=True,
        )
        (cls.ana | cls.bruno).write({"lang": "es_DO"})

    def test_project_tab(self):
        """#323: Ana opens the project, finds its files and those of its
        subfolder in the documents tab, none of the reserved project's, and
        drops a new file on the project's folder."""
        self.start_tour(
            f"/odoo/project.project/{self.obra.id}",
            "project_dms_field_project_tour",
            login="ana_obras",
        )
        acta = self.File.sudo().search([("name", "=", "acta.txt")])
        self.assertEqual(acta.directory_id, self.folder)

    def test_rename_on_screen(self):
        """#328: Ana, made project manager, renames the project on its form;
        its documents tab still shows its files, and the document app's
        folders list shows its folder under the new name."""
        self.ana.group_ids += self.env.ref("project.group_project_manager")
        self.start_tour(
            f"/odoo/project.project/{self.obra.id}",
            "project_dms_field_rename_tour",
            login="ana_obras",
        )
        self.start_tour(
            "/odoo/action-dms.action_dms_directory?view_type=list",
            "project_dms_field_renamed_folder_list_tour",
            login="ana_obras",
        )
        # Ana writes in Spanish: the Spanish name is the one she changed.
        self.assertEqual(
            self.obra.with_context(lang="es_DO").name, "Obra Ficticia Norte"
        )
        self.assertEqual(self.folder.name, "Obra Ficticia Norte")

    def test_project_but_not_files(self):
        """#323: Bruno opens the project but is in no access group: the tab
        shows none of its files."""
        self.start_tour(
            f"/odoo/project.project/{self.obra.id}",
            "project_dms_field_no_group_tour",
            login="bruno_sin_grupo",
        )

    def test_reserved_project_screens(self):
        """#323: in the document screens Ana finds no file, folder name or
        access group of the project she may not open, and the count of
        files of the access group leaves its folder out."""
        self.start_tour(
            "/odoo/action-dms.action_dms_file?view_type=list",
            "project_dms_field_files_tour",
            login="ana_obras",
        )
        self.start_tour(
            "/odoo/action-dms.action_dms_directory?view_type=list",
            "project_dms_field_folders_tour",
            login="ana_obras",
        )
        self.start_tour(
            "/odoo/action-dms.action_dms_access_groups",
            "project_dms_field_groups_tour",
            login="ana_obras",
        )
