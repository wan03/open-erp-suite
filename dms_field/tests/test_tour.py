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

    def test_folder_of_other_model(self):
        """T5: the contact whose id is the id of the template shows its own
        folder only. The template's folder is in the same storage, linked to
        a record of another model with the same id."""
        partner = self.Partner.browse(self.template.id)
        self.assertTrue(partner.exists())
        partner.with_user(self.ana).check_access("read")
        folder = self.env["dms.field.template"].with_context(
            res_model=partner._name, res_id=partner.id
        ).create_dms_directory()
        self.add_file(folder, "ficha.txt")
        self.add_file(self.template_folder, "plantilla.txt")
        self.start_tour(
            f"/odoo/res.partner/{partner.id}",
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
