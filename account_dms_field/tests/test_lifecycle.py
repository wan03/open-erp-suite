# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import InvoiceFolderCase


@tagged("post_install", "-at_install")
class TestInvoiceFolderLifecycle(InvoiceFolderCase):
    """Issue #323: a posted invoice's folder still takes files; a cancelled
    or deleted draft does not lose them."""

    def _files_of(self, folder):
        return self.File.sudo().search([("directory_id", "child_of", folder.id)])

    def test_posted_invoice_takes_files(self):
        """#323: once the invoice is posted (and so renamed), its folder is
        still the invoice's, and Ana adds, renames and deletes files in it
        and in its subfolder."""
        self.factura.action_post()
        self.assertEqual(self.factura.state, "posted")
        self.env.invalidate_all()
        factura = self.factura.with_user(self.ana)
        self.assertEqual(factura.dms_directory_ids, self.folder)
        recibo = self.add_file(self.folder, "recibo.txt", user=self.ana)
        nota = self.add_file(self.subfolder(self.folder), "nota.txt", user=self.ana)
        self.assertEqual(
            self.visible_file_names(self.ana),
            ["anexo.txt", "contrato.pdf", "nota.txt", "recibo.txt"],
        )
        recibo.write({"name": "recibo-firmado.txt"})
        nota.unlink()
        self.assertEqual(
            self.visible_file_names(self.ana),
            ["anexo.txt", "contrato.pdf", "recibo-firmado.txt"],
        )
        self.assertEqual(self.factura.state, "posted")

    def test_posted_invoice_other_company_refuses_files(self):
        """#323: posting changes nothing for Ana on the second company's
        invoice: she still cannot add a file to its folder."""
        self.factura_b.action_post()
        with self.assertRaises(AccessError):
            self.add_file(self.folder_b, "intruso.txt", user=self.ana)

    def test_cancelled_draft_keeps_files(self):
        """#323: a cancelled draft keeps its folder and files, shown in the
        invoice and to the same users."""
        files = self._files_of(self.folder)
        self.factura.button_cancel()
        self.assertEqual(self.factura.state, "cancel")
        self.assertEqual(files.exists(), files)
        self.env.invalidate_all()
        self.assertEqual(
            self.factura.with_user(self.ana).dms_directory_ids, self.folder
        )
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )
        self.add_file(self.folder, "anulacion.txt", user=self.ana)

    def test_deleted_draft_keeps_files(self):
        """#323: deleting a draft keeps its folder, subfolder, files and
        access group. With the invoice gone nobody can open it, so only DMS
        managers of the folder's groups still see them (the rule of
        `dms_field`)."""
        files = self._files_of(self.folder)
        self.assertEqual(len(files), 2)
        group = self.env["dms.access.group"]._get_item_from_dms_field_ref(self.factura)
        folder_id = self.folder.id
        self.factura.unlink()
        self.assertFalse(self.factura.exists())
        self.assertTrue(self.Directory.sudo().browse(folder_id).exists())
        self.assertEqual(files.exists(), files)
        self.assertTrue(group.exists())
        self.assertEqual(
            self.visible_file_names(self.dora), ["anexo.txt", "contrato.pdf"]
        )
        self.assertEqual(self.visible_file_names(self.ana), [])
        self.assertEqual(self.visible_file_names(self.bruno), [])

    def test_duplicate_gets_its_own_folder(self):
        """#323: a copy of the invoice gets a folder of its own, empty but
        for the template's subfolders; the original keeps its files."""
        copia = self.factura.copy()
        folder = self.folder_of(copia)
        self.assertTrue(folder)
        self.assertNotEqual(folder, self.folder)
        self.assertFalse(self._files_of(folder))
        self.assertEqual(len(self._files_of(self.folder)), 2)

    def test_every_invoice_gets_a_folder(self):
        """#323: every draft is named "Draft Invoice" until it is posted, and
        a vendor bill's reference may hold a "/": creating such invoices
        next to each other does not fail, and each gets its own folder,
        told apart by the invoice's number in the database."""
        otra = self.make_invoice(self.company_a)
        factura_proveedor = self.make_invoice(self.company_a, move_type="in_invoice")
        factura_proveedor.ref = "F/001"
        con_barra = self.Move.create(
            {
                "move_type": "in_invoice",
                "partner_id": self.cliente.id,
                "ref": "B/002",
                "invoice_date": "2026-12-15",
            }
        )
        folders = self.folder_of(otra) | self.folder_of(con_barra)
        self.assertEqual(len(folders), 2)
        self.assertEqual(self.folder_of(otra).name, f"Draft Invoice #{otra.id}")
        self.assertEqual(self.folder_of(con_barra).name, "Draft Bill (B-002)")
        self.assertTrue(self.folder_of(factura_proveedor))
        names = (self.archive.child_directory_ids).mapped("name")
        self.assertEqual(len(names), len(set(names)))
