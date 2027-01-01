# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import HttpCase, tagged

from .common import InvoiceFolderCase


@tagged("post_install", "-at_install")
class TestInvoiceFolderTour(HttpCase, InvoiceFolderCase):
    """Issue #323, in a real browser and in Spanish: the documents tab of an
    invoice, and the document screens of someone who may open no invoice."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.env["ir.module.module"]._load_module_terms(
            ["web", "account", "dms", "dms_field", "account_dms_field"],
            ["es_DO"],
            overwrite=True,
        )
        (cls.ana | cls.bruno).write({"lang": "es_DO"})

    def test_posted_invoice_tab(self):
        """#323: Ana opens a posted invoice, finds its files and those of its
        subfolder in the documents tab, not the other company's, and drops a
        new file on the invoice's folder."""
        self.factura.action_post()
        self.start_tour(
            f"/odoo/account.move/{self.factura.id}",
            "account_dms_field_invoice_tour",
            login="ana_facturas",
        )
        recibo = self.File.sudo().search([("name", "=", "recibo.txt")])
        self.assertEqual(recibo.directory_id, self.folder)
        self.assertEqual(self.factura.state, "posted")

    def test_post_renames_folder_tab(self):
        """#328: Ana confirms a draft invoice on screen; its documents tab
        still shows its files, and in the document app the folder that holds
        the invoices' folders lists it under the invoice's number."""
        self.assertEqual(self.folder.name, "Draft Invoice")
        self.start_tour(
            f"/odoo/account.move/{self.factura.id}",
            "account_dms_field_post_tour",
            login="ana_facturas",
        )
        self.start_tour(
            f"/odoo/action-dms.action_dms_directory/{self.archive.id}",
            "account_dms_field_posted_folder_list_tour",
            login="ana_facturas",
        )
        self.assertEqual(self.factura.state, "posted")
        self.assertEqual(self.folder.name, self.factura.name.replace("/", "-"))

    def test_cancelled_invoice_tab(self):
        """#323: a cancelled draft still shows its files."""
        self.factura.button_cancel()
        self.start_tour(
            f"/odoo/account.move/{self.factura.id}",
            "account_dms_field_cancelled_tour",
            login="ana_facturas",
        )

    def test_entry_has_no_tab(self):
        """#323: a journal entry has no documents tab (implementer's
        choice, see test_access)."""
        entry = self.Move.create(
            {"move_type": "entry", "ref": "Asiento ficticio sin carpeta"}
        )
        self.start_tour(
            f"/odoo/account.move/{entry.id}",
            "account_dms_field_entry_tour",
            login="ana_facturas",
        )

    def test_no_invoice_rights_screens(self):
        """#323: Bruno, in the folder's access group but with no right on
        invoices, finds no invoice file, folder name, access group or count
        in the document screens."""
        self.assertIn("Draft Invoice", self.folder.name)
        self.start_tour(
            "/odoo/action-dms.action_dms_file?view_type=list",
            "account_dms_field_no_rights_files_tour",
            login="bruno_sin_contabilidad",
        )
        self.start_tour(
            "/odoo/action-dms.action_dms_directory?view_type=list",
            "account_dms_field_no_rights_folders_tour",
            login="bruno_sin_contabilidad",
        )
        self.start_tour(
            "/odoo/action-dms.action_dms_access_groups",
            "account_dms_field_no_rights_groups_tour",
            login="bruno_sin_contabilidad",
        )
