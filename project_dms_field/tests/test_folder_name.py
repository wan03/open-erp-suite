# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.tests import new_test_user, tagged

from .common import ProjectFolderCase


@tagged("post_install", "-at_install")
class TestProjectFolderName(ProjectFolderCase):
    """Issue #328: a project's folder follows the project's name, unless a
    person renamed the folder."""

    def test_rename_project_renames_folder(self):
        """#328: a renamed project's folder takes the new name, with a "-"
        for a "/", and keeps its files."""
        self.obra.write({"name": "Obra Norte / Fase 2"})
        self.assertEqual(self.folder.name, "Obra Norte - Fase 2")
        self.assertEqual(self.folder_of(self.obra), self.folder)
        self.assertEqual(self.contrato.directory_id, self.folder)

    def test_renamed_by_manager_without_documents(self):
        """#328: a project manager who may not open the document app renames
        the project: the folder follows."""
        pablo = new_test_user(
            self.env,
            login="pablo_sin_documentos",
            name="Pablo Sin Documentos",
            groups="project.group_project_manager",
            company_id=self.env.company.id,
            company_ids=[Command.set(self.env.company.ids)],
        )
        self.assertFalse(pablo.has_group("dms.group_dms_user"))
        self.obra.with_user(pablo).name = "Obra de Pablo"
        self.assertEqual(self.folder.name, "Obra de Pablo")

    def test_name_typed_by_a_person_is_kept(self):
        """#328: once a person renamed the folder, renaming the project no
        longer changes it."""
        self.obra.name = "Obra Ficticia Ampliada"
        self.assertEqual(self.folder.name, "Obra Ficticia Ampliada")
        self.folder.with_user(self.ana).name = "Expediente de obra"
        self.obra.name = "Obra Ficticia Terminada"
        self.assertEqual(self.folder.name, "Expediente de obra")

    def test_name_in_another_language(self):
        """#328: a project's name is translated. Renamed in Spanish, its
        folder takes the Spanish name; a later write in English that does
        not rename the project leaves the folder as it is."""
        self.env["res.lang"]._activate_lang("es_DO")
        self.obra.with_context(lang="es_DO").name = "Obra Ficticia Norte"
        self.assertEqual(self.obra.with_context(lang="en_US").name, "Obra Ficticia")
        self.assertEqual(self.folder.name, "Obra Ficticia Norte")
        self.obra.with_context(lang="en_US").write({"description": "<p>Notas</p>"})
        self.assertEqual(self.folder.name, "Obra Ficticia Norte")
