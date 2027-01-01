# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.tests import new_test_user, tagged

from .common import InvoiceFolderCase


def folder_name(move):
    """The name `dms_field` gives a folder for `move` under its current
    name: the move's name, with a "-" for each "/" (rule of #323)."""
    return move.display_name.replace("/", "-")


@tagged("post_install", "-at_install")
class TestInvoiceFolderName(InvoiceFolderCase):
    """Issue #328: an invoice's folder, named "Draft Invoice" (or "Draft
    Invoice #<id>") while the invoice is a draft, takes the invoice's number
    when it is posted, unless a person renamed it. Resetting the invoice to
    draft does not rename it back."""

    def test_post_renames_folder(self):
        """#328: posting the invoice gives its folder the invoice's number,
        with a "-" for each "/"; the folder keeps its files and subfolder."""
        self.assertEqual(self.folder.name, "Draft Invoice")
        self.factura.action_post()
        self.assertTrue(self.factura.name.startswith("INV/"))
        self.assertEqual(self.folder.name, self.factura.name.replace("/", "-"))
        self.assertEqual(self.folder_of(self.factura), self.folder)
        self.assertEqual(self.subfolder(self.folder).name, "Soportes")
        self.assertEqual(self.contrato.directory_id, self.folder)

    def test_post_draft_with_number(self):
        """#328: a draft whose folder got the invoice's record number (the
        name "Draft Invoice" was taken) also takes the invoice's number."""
        otra = self.make_invoice(self.company_a)
        folder = self.folder_of(otra)
        self.assertEqual(folder.name, f"Draft Invoice #{otra.id}")
        otra.action_post()
        self.assertEqual(folder.name, folder_name(otra))
        self.assertEqual(self.folder.name, "Draft Invoice")

    def test_reset_to_draft_keeps_name(self):
        """#328: resetting a posted invoice to draft, editing it, cancelling
        it or posting it again leaves its folder with the invoice's
        number."""
        self.factura.action_post()
        numero = self.factura.name.replace("/", "-")
        self.assertEqual(self.folder.name, numero)
        self.factura.button_draft()
        self.assertEqual(self.factura.state, "draft")
        self.assertEqual(self.folder.name, numero)
        self.factura.write({"ref": "Pedido 77"})
        self.assertEqual(self.folder.name, numero)
        self.factura.action_post()
        self.assertEqual(self.folder.name, f"{numero} (Pedido 77)")
        self.factura.button_draft()
        self.factura.button_cancel()
        self.assertEqual(self.factura.state, "cancel")
        self.assertEqual(self.folder.name, f"{numero} (Pedido 77)")

    def test_draft_edits_and_cancel_keep_name(self):
        """#328: a draft is not renamed by its edits or by cancelling it,
        which leaves it without a number; only posting renames it."""
        otra = self.make_invoice(self.company_a)
        folder = self.folder_of(otra)
        otra.write({"ref": "Presupuesto 12"})
        self.assertEqual(folder.name, f"Draft Invoice #{otra.id}")
        otra.button_cancel()
        self.assertEqual(folder.name, f"Draft Invoice #{otra.id}")
        self.factura.action_post()
        self.assertEqual(self.folder.name, folder_name(self.factura))

    def test_many_posted_at_once(self):
        """#328: posting many invoices in one go gives each folder its own
        invoice's number."""
        facturas = self.factura
        for _n in range(5):
            facturas |= self.make_invoice(self.company_a)
        facturas.action_post()
        self.assertEqual(set(facturas.mapped("state")), {"posted"})
        folders = self.Directory.sudo().browse()
        for factura in facturas:
            folder = self.folder_of(factura)
            self.assertEqual(folder.name, folder_name(factura))
            folders |= folder
        self.assertEqual(len(folders), 6)
        self.assertEqual(len(set(folders.mapped("name"))), 6)

    def test_posted_by_user_without_documents(self):
        """#328: someone who may post invoices but not open the document app
        posts one: posting does not fail, and the folder is renamed though
        that person cannot see it."""
        carlos = new_test_user(
            self.env,
            login="carlos_sin_documentos",
            name="Carlos Sin Documentos",
            groups="account.group_account_invoice",
            company_id=self.company_a.id,
            company_ids=[Command.set(self.company_a.ids)],
        )
        self.assertFalse(carlos.has_group("dms.group_dms_user"))
        self.factura.with_user(carlos).action_post()
        self.assertEqual(self.factura.state, "posted")
        self.assertEqual(self.folder.name, folder_name(self.factura))

    def test_name_typed_by_a_person_is_kept(self):
        """#328: a folder a person renamed keeps their name when the invoice
        is posted; the other invoice posted with it is renamed."""
        otra = self.make_invoice(self.company_a)
        self.folder.with_user(self.ana).name = "Contrato marco"
        (self.factura | otra).action_post()
        self.assertEqual(self.folder.name, "Contrato marco")
        self.assertEqual(self.folder_of(otra).name, folder_name(otra))

    def test_folder_moved_by_a_person(self):
        """#328: a folder a person moved into another folder, keeping its
        name, stays there and takes the invoice's number when it is posted."""
        revisadas = self.Directory.create(
            {"name": "Revisadas", "parent_id": self.archive.id}
        )
        self.folder.with_user(self.ana).parent_id = revisadas
        self.factura.action_post()
        self.assertEqual(self.folder.parent_id, revisadas)
        self.assertEqual(self.folder.name, folder_name(self.factura))

    def test_number_taken_next_to_folder(self):
        """#328, rule of #323: both companies number their first invoice the
        same, and their folders share a parent: the second one posted gets
        the invoice's record number."""
        self.factura.action_post()
        self.factura_b.action_post()
        self.assertEqual(self.factura_b.name, self.factura.name)
        numero = folder_name(self.factura)
        self.assertEqual(self.folder.name, numero)
        self.assertEqual(self.folder_b.name, f"{numero} #{self.factura_b.id}")

    def test_bill_reference_with_slash(self):
        """#328, rule of #323: a posted bill's folder shows its number and
        the vendor's reference, with a "-" for each "/"."""
        factura_proveedor = self.make_invoice(self.company_a, move_type="in_invoice")
        factura_proveedor.ref = "F/001"
        factura_proveedor.action_post()
        self.assertIn("(F/001)", factura_proveedor.display_name)
        folder = self.folder_of(factura_proveedor)
        self.assertEqual(folder.name, folder_name(factura_proveedor))
        self.assertTrue(folder.name.endswith("(F-001)"))
        self.assertNotIn("/", folder.name)
