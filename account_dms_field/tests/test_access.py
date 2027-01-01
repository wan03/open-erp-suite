# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import InvoiceFolderCase


@tagged("post_install", "-at_install")
class TestInvoiceFolderAccess(InvoiceFolderCase):
    """Issue #323: someone who may not open an invoice never sees its files,
    its folder's name or how many files it has. Checked here by direct
    calls, as any client can make them over RPC; the tours check the
    screens."""

    def test_setup(self):
        """The users' rights on the invoices are as the case describes, and
        each invoice has its folder inside the archive folder."""
        self.factura.with_user(self.ana).check_access("read")
        self.factura_b.with_user(self.gema).check_access("read")
        with self.assertRaises(AccessError):
            self.factura_b.with_user(self.ana).check_access("read")
        with self.assertRaises(AccessError):
            self.factura.with_user(self.bruno).check_access("read")
        self.assertEqual(self.folder.parent_id, self.archive)
        self.assertEqual(self.folder_b.parent_id, self.archive)
        # The default name of the folder is the invoice's display name.
        self.assertIn("Draft Invoice", self.folder.name)

    def test_tab_of_invoice(self):
        """#323: the invoice's folder is in the invoice, for a user who may
        open the invoice and is in the folder's access group."""
        self.env.invalidate_all()
        self.assertEqual(
            self.factura.with_user(self.ana).dms_directory_ids, self.folder
        )
        rows = self.factura.with_user(self.ana).web_read(
            {"dms_directory_ids": {"fields": {"name": {}}}}
        )
        self.assertEqual(rows[0]["dms_directory_ids"][0]["name"], self.folder.name)

    def test_other_company_invoice(self):
        """#323: Ana, in the group, cannot open the second company's invoice:
        no file, folder or subfolder of it comes back, by search, by id or
        by the invoice's own field."""
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )
        for record in (self.secreto_b, self.anexo_b):
            with self.assertRaises(AccessError):
                record.with_user(self.ana).read(["name"])
        for folder in (self.folder_b, self.subfolder(self.folder_b)):
            with self.assertRaises(AccessError):
                folder.with_user(self.ana).read(["name"])
        with self.assertRaises(AccessError):
            self.factura_b.with_user(self.ana).read(["dms_directory_ids"])
        self.assertEqual(
            self.File.with_user(self.ana).search_count(
                [("directory_id", "child_of", self.folder_b.id)]
            ),
            0,
        )

    def _readable_names(self, user):
        """Every name of a folder, file or access group the user can read
        over RPC, in the storage of the invoices."""
        Directory = self.Directory.with_user(user)
        names = [
            row["name"]
            for row in Directory.search_read(
                [("storage_id", "=", self.storage.id)], ["name", "complete_name"]
            )
        ]
        names += [
            row["complete_name"]
            for row in Directory.search_read(
                [("storage_id", "=", self.storage.id)], ["complete_name"]
            )
        ]
        names += [name for _id, name in Directory.name_search("", limit=1000)]
        names += [
            row["name"]
            for row in self.env["dms.access.group"]
            .with_user(user)
            .search_read([], ["name"], limit=1000)
        ]
        return names

    def test_no_folder_name(self):
        """#323: Bruno is in the folder's access group but may open no
        invoice: no folder name, folder or access group made for an
        invoice comes back, and neither does any name that contains the
        invoice's."""
        names = self._readable_names(self.bruno)
        self.assertIn("Archivo de facturas", names)
        for folder in (self.folder, self.folder_b):
            self.assertFalse(
                [name for name in names if folder.name in name],
                f"Bruno reads the name of {folder.name}",
            )
        self.assertFalse([name for name in names if "Journal Entry" in name])
        Group = self.env["dms.access.group"]
        group = Group._get_item_from_dms_field_ref(self.factura)
        self.assertTrue(group)
        self.assertFalse(Group.with_user(self.bruno).search([("id", "=", group.id)]))
        with self.assertRaises(AccessError):
            group.with_user(self.bruno).read(["name"])
        self.assertEqual(self.visible_file_names(self.bruno), [])

    def test_ana_reads_no_name_of_other_company(self):
        """#323: nor does Ana read the names of the second company's
        invoice folder or its access group."""
        names = self._readable_names(self.ana)
        self.assertIn(self.folder.name, names)
        self.assertFalse([name for name in names if self.folder_b.name in name])

    def test_no_count(self):
        """#323: Bruno learns nowhere how many files or folders an invoice
        has: not from the archive folder that holds the invoices' folders,
        not from the storage, the access group, nor from a grouped count."""
        archive = self.archive.with_user(self.bruno)
        self.env.invalidate_all()
        self.assertEqual(
            archive.read(
                [
                    "count_directories",
                    "count_files",
                    "count_elements",
                    "count_total_directories",
                    "count_total_files",
                    "count_total_elements",
                ]
            )[0],
            {
                "id": archive.id,
                "count_directories": 0,
                "count_files": 0,
                "count_elements": 0,
                "count_total_directories": 0,
                "count_total_files": 0,
                "count_total_elements": 0,
            },
        )
        self.assertFalse(archive.child_directory_ids)
        storage = self.storage.with_user(self.bruno)
        self.assertEqual(storage.count_storage_files, 0)
        # The archive, the template's folder and its subfolder.
        self.assertEqual(storage.count_storage_directories, 3)
        group = self.group_facturacion.with_user(self.bruno)
        self.assertEqual(group.count_directories, 2)
        groups = self.File.with_user(self.bruno).formatted_read_group(
            [], ["directory_id"], ["__count"]
        )
        self.assertFalse(
            [
                row
                for row in groups
                if row["directory_id"]
                and row["directory_id"][0]
                in (self.folder | self.subfolder(self.folder)).ids
            ]
        )
        self.assertEqual(
            self.Directory.with_user(self.bruno).search_count(
                [("res_model", "=", "account.move")]
            ),
            0,
        )

    def test_cannot_make_folder(self):
        """#323: nobody makes a folder for an invoice they cannot open."""
        other = self.make_invoice(self.company_b, track=False)
        for user in (self.ana, self.bruno):
            with self.assertRaises(AccessError):
                self.env["dms.field.template"].with_user(user).with_context(
                    res_model=other._name, res_id=other.id
                ).create_dms_directory()
        self.assertFalse(self.folder_of(other))

    def test_folders_for_invoices_only(self):
        """#323: customer and vendor invoices, credit notes and receipts get
        a folder; a journal entry does not (implementer's choice: the tab is
        for invoices, and a folder per payment or statement entry would
        fill the storage)."""
        for move_type in ("out_invoice", "out_refund", "in_invoice", "in_refund"):
            move = self.make_invoice(self.company_a, move_type=move_type)
            self.assertTrue(self.folder_of(move), move_type)
        entry = self.Move.create(
            {
                "move_type": "entry",
                "line_ids": [
                    Command.create(
                        {
                            "name": "Asiento ficticio",
                            "account_id": self.company_data[
                                "default_account_revenue"
                            ].id,
                            "credit": 10.0,
                        }
                    ),
                    Command.create(
                        {
                            "name": "Asiento ficticio",
                            "account_id": self.company_data[
                                "default_account_expense"
                            ].id,
                            "debit": 10.0,
                        }
                    ),
                ],
            }
        )
        self.assertFalse(self.folder_of(entry))
