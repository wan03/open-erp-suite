# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import RecordFolderCase


@tagged("post_install", "-at_install")
class TestRecordFolderAccess(RecordFolderCase):
    """Issue #309 (survey T5): a record's folder never shows files to someone
    who cannot open the record, or who can open the record but not the
    files. Checked here by direct calls, as any client can make them over
    RPC; the tours check the screens."""

    def test_setup(self):
        """The users' rights on the contacts are as the case describes."""
        self.cliente.with_user(self.ana).check_access("read")
        self.cliente.with_user(self.bruno).check_access("read")
        self.cliente_b.with_user(self.gema).check_access("read")
        with self.assertRaises(AccessError):
            self.cliente_b.with_user(self.ana).check_access("read")
        self.assertTrue(self.folder and self.folder_b)

    def test_cannot_open_record_no_files(self):
        """T5: Ana is in the folder's access group but cannot open the contact
        of the other company: no file, folder or subfolder of that contact
        comes back, by search, by id or through the contact."""
        self.assertEqual(
            self.visible_file_names(self.ana), ["anexo.txt", "contrato.pdf"]
        )
        Directory = self.Directory.with_user(self.ana)
        folders = Directory.search([("storage_id", "=", self.storage.id)])
        self.assertIn(self.folder, folders)
        self.assertFalse(folders & (self.folder_b | self.subfolder(self.folder_b)))
        for record in (self.secreto_b, self.anexo_b):
            with self.assertRaises(AccessError):
                record.with_user(self.ana).read(["name"])
        for folder in (self.folder_b, self.subfolder(self.folder_b)):
            with self.assertRaises(AccessError):
                folder.with_user(self.ana).read(["name"])
        self.assertFalse(
            Directory.search_read_parents(
                [("res_model", "=", "res.partner"), ("res_id", "=", self.cliente_b.id)],
                fields=["name"],
            )
        )
        self.assertEqual(
            self.File.with_user(self.ana).search_count(
                [("directory_id", "child_of", self.folder_b.id)]
            ),
            0,
        )

    def test_cannot_open_record_no_write(self):
        """T5: Ana cannot add, change or delete files in that folder."""
        with self.assertRaises(AccessError):
            self.File.with_user(self.ana).create(
                {
                    "name": "intruso.txt",
                    "directory_id": self.folder_b.id,
                    "content": b"",
                }
            )
        with self.assertRaises(AccessError):
            self.secreto_b.with_user(self.ana).write({"name": "cambiado.pdf"})
        with self.assertRaises(AccessError):
            self.secreto_b.with_user(self.ana).unlink()

    def test_cannot_open_record_no_new_folder(self):
        """T5: Ana cannot make a folder for a contact she cannot open."""
        other = self.Partner.with_context(skip_track_dms_field_template=True).create(
            {"name": "Sin Carpeta B SRL", "company_id": self.company_b.id}
        )
        with self.assertRaises(AccessError):
            self.env["dms.field.template"].with_user(self.ana).with_context(
                res_model=other._name, res_id=other.id
            ).create_dms_directory()
        self.assertFalse(self.folder_of(other))

    def test_open_record_but_not_files(self):
        """T5: Bruno opens the contact but is in no access group: the contact
        shows no folder, and no file comes back."""
        self.env.invalidate_all()
        partner = self.cliente.with_user(self.bruno)
        self.assertEqual(partner.read(["name"])[0]["name"], "Cliente Ficticio SRL")
        self.assertFalse(partner.dms_directory_ids)
        self.assertEqual(self.visible_file_names(self.bruno), [])
        self.assertFalse(
            self.Directory.with_user(self.bruno).search(
                [("storage_id", "=", self.storage.id)]
            )
        )
        with self.assertRaises(AccessError):
            self.contrato.with_user(self.bruno).read(["name"])
        with self.assertRaises(AccessError):
            self.folder.with_user(self.bruno).read(["name"])
        rows = partner.web_read({"dms_directory_ids": {"fields": {"name": {}}}})
        self.assertEqual(rows[0]["dms_directory_ids"], [])

    def test_open_both(self):
        """T5: Gema opens both contacts and is in the group: she sees both
        folders' files."""
        self.assertEqual(
            self.visible_file_names(self.gema),
            ["anexo-b.txt", "anexo.txt", "contrato.pdf", "secreto-b.pdf"],
        )
        self.env.invalidate_all()
        self.assertEqual(
            self.cliente_b.with_user(self.gema).dms_directory_ids, self.folder_b
        )

    def test_losing_record_access_hides_files(self):
        """T5: when the contact moves to a company Ana does not have, its
        files disappear for her at once."""
        self.assertIn("contrato.pdf", self.visible_file_names(self.ana))
        self.cliente.company_id = self.company_b
        self.env.flush_all()
        self.assertEqual(self.visible_file_names(self.ana), [])
