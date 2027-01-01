# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.tests import HttpCase, tagged

from .common import RecordFolderCase


@tagged("post_install", "-at_install")
class TestRecordFolderTour(HttpCase, RecordFolderCase):
    """Issue #309 (survey T5), in a real browser and in Spanish: the folder
    inside a contact, and the files list of the document app."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["web", "dms", "dms_field"], ["es_DO"], overwrite=True
        )
        (cls.ana | cls.bruno).write({"lang": "es_DO"})
        # A name a user could type to inject markup into the tree.
        cls.add_file(cls.folder, "<i>cursiva<i>.txt")

    def test_record_folder(self):
        """T5: Ana sees the folder of a contact she may open, with the files
        of its subfolders; file names are shown as text."""
        self.start_tour(
            f"/odoo/res.partner/{self.cliente.id}",
            "dms_field_record_tour",
            login="ana_ventas",
        )

    def test_rename_on_screen(self):
        """#328: Ana, who may edit contacts, renames a contact on its form;
        its documents tab still shows its files, and the document app's
        folders list shows its folder under the new name."""
        self.ana.group_ids += self.env.ref("base.group_partner_manager")
        self.start_tour(
            f"/odoo/res.partner/{self.cliente.id}",
            "dms_field_rename_tour",
            login="ana_ventas",
        )
        self.start_tour(
            "/odoo/action-dms.action_dms_directory?view_type=list",
            "dms_field_renamed_folder_list_tour",
            login="ana_ventas",
        )
        self.assertEqual(self.cliente.name, "Cliente Renombrado SRL")
        self.assertEqual(self.folder.name, "Cliente Renombrado SRL")

    def test_folder_of_other_model(self):
        """T5: a contact shows its own folder only, not the folder of a
        record of another model with the same id in the same storage. Here
        that record is a second template, whose own folder `dms_field` keeps
        in the storage, as it does for every template."""
        Template = self.env["dms.field.template"]
        self.assertFalse(Template.browse(self.cliente.id).exists())
        # The next template gets the contact's id.
        self.env.cr.execute(
            "SELECT setval('dms_field_template_id_seq', %s, false)", [self.cliente.id]
        )
        other = Template.create(
            {
                "name": "Usuarios",
                "storage_id": self.storage.id,
                "model_id": self.env.ref("base.model_res_users").id,
                "group_ids": [(6, 0, self.group_ventas.ids)],
            }
        )
        self.assertEqual(other.id, self.cliente.id)
        other_folder = other.with_context(
            res_model=other._name, res_id=other.id
        ).create_dms_directory()
        self.add_file(other_folder, "plantilla.txt")
        self.start_tour(
            f"/odoo/res.partner/{self.cliente.id}",
            "dms_field_other_model_tour",
            login="ana_ventas",
        )

    def test_record_but_not_files(self):
        """T5: Bruno opens the contact but is in no access group: the tab shows
        none of its files."""
        self.start_tour(
            f"/odoo/res.partner/{self.cliente.id}",
            "dms_field_no_group_tour",
            login="bruno_sin_grupo",
        )

    def test_files_list(self):
        """T5: the document app's files list never shows Ana the files of the
        contact she cannot open."""
        self.start_tour(
            "/odoo/action-dms.action_dms_file?view_type=list",
            "dms_field_files_list_tour",
            login="ana_ventas",
        )
