# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo.tests import new_test_user, tagged

from .common import RecordFolderCase


@tagged("post_install", "-at_install")
class TestFolderFollowsRecordName(RecordFolderCase):
    """Issue #328: a record's folder follows the record's name, as long as
    it keeps the name it was given; a name a person typed is never changed.
    The rules of #323 still hold: a name taken next to the folder gets the
    record's number, a "/" becomes a "-"."""

    def test_rename_contact_renames_folder(self):
        """#328: a renamed contact's folder takes the new name, and keeps
        its files and subfolder; the subfolder keeps its own name."""
        files = self.File.search([("directory_id", "child_of", self.folder.id)])
        self.cliente.write({"name": "Cliente Renombrado SRL"})
        self.assertEqual(self.folder.name, "Cliente Renombrado SRL")
        self.assertEqual(self.folder_of(self.cliente), self.folder)
        self.assertTrue(self.subfolder(self.folder))
        self.assertEqual(
            self.File.search([("directory_id", "child_of", self.folder.id)]), files
        )

    def test_renamed_twice(self):
        """#328: the folder follows every rename, not only the first."""
        self.cliente.name = "Primer Nombre SRL"
        self.cliente.name = "Segundo Nombre SRL"
        self.assertEqual(self.folder.name, "Segundo Nombre SRL")

    def test_rename_with_slash(self):
        """#328, rule of #323: a "/" in the new name becomes a "-"."""
        self.cliente.name = "Gómez / Asociados SRL"
        self.assertEqual(self.folder.name, "Gómez - Asociados SRL")

    def test_rename_to_taken_name(self):
        """#328, rule of #323: a name another folder next to it already has
        gets the record's number."""
        otro = self.Partner.create({"name": "Nombre Ocupado SRL", "is_company": True})
        self.assertEqual(self.folder_of(otro).name, "Nombre Ocupado SRL")
        self.cliente.name = "Nombre Ocupado SRL"
        self.assertEqual(self.folder.name, f"Nombre Ocupado SRL #{self.cliente.id}")
        self.assertEqual(self.folder_of(otro).name, "Nombre Ocupado SRL")

    def test_name_typed_by_a_person_is_kept(self):
        """#328: once a person renamed the folder, renaming the contact no
        longer changes it."""
        self.cliente.name = "Cliente Renombrado SRL"
        self.assertEqual(self.folder.name, "Cliente Renombrado SRL")
        self.folder.with_user(self.ana).name = "Carpeta de Ana"
        self.cliente.name = "Cliente Otra Vez Renombrado SRL"
        self.assertEqual(self.folder.name, "Carpeta de Ana")

    def test_folder_moved_by_a_person(self):
        """#328: a folder a person moved into another folder, keeping its
        name, stays where they put it and still follows the contact's name,
        unique among its new neighbours."""
        antiguos = self.Directory.create(
            {
                "name": "Clientes antiguos",
                "storage_id": self.storage.id,
                "is_root_directory": True,
                "group_ids": [(6, 0, self.group_ventas.ids)],
            }
        )
        self.Directory.create(
            {"name": "Cliente Movido SRL", "parent_id": antiguos.id}
        )
        self.folder.with_user(self.ana).write(
            {"is_root_directory": False, "parent_id": antiguos.id}
        )
        self.cliente.name = "Cliente Movido SRL"
        self.assertEqual(self.folder.parent_id, antiguos)
        self.assertEqual(self.folder.name, f"Cliente Movido SRL #{self.cliente.id}")
        self.cliente.name = "Cliente Trasladado SRL"
        self.assertEqual(self.folder.parent_id, antiguos)
        self.assertEqual(self.folder.name, "Cliente Trasladado SRL")

    def test_other_write_keeps_number(self):
        """#328: a write that does not change the contact's name leaves a
        folder named with the record's number as it is, even once the name
        it shared is free again."""
        homonimo = self.Partner.create(
            {"name": "Cliente Ficticio SRL", "is_company": True}
        )
        folder = self.folder_of(homonimo)
        self.assertEqual(folder.name, f"Cliente Ficticio SRL #{homonimo.id}")
        self.cliente.name = "Cliente Renombrado SRL"
        self.assertEqual(self.folder.name, "Cliente Renombrado SRL")
        homonimo.write({"phone": "809-555-0101"})
        self.assertEqual(folder.name, f"Cliente Ficticio SRL #{homonimo.id}")

    def test_renamed_by_user_without_documents(self):
        """#328: someone who edits contacts but may not open the document
        app renames a contact: the write does not fail, and the folder
        follows, though that person cannot see it."""
        carla = new_test_user(
            self.env,
            login="carla_sin_documentos",
            name="Carla Sin Documentos",
            groups="base.group_user,base.group_partner_manager",
            company_id=self.company_a.id,
            company_ids=[(6, 0, self.company_a.ids)],
        )
        self.assertFalse(carla.has_group("dms.group_dms_user"))
        self.cliente.with_user(carla).write({"name": "Cliente de Carla SRL"})
        self.assertEqual(self.folder.name, "Cliente de Carla SRL")

    def test_many_contacts_renamed_at_once(self):
        """#328: one write renaming several contacts renames each folder,
        with its own number when the names are the same."""
        otros = self.Partner.create(
            [{"name": f"Cliente Lote {n} SRL", "is_company": True} for n in range(3)]
        )
        todos = self.cliente | otros
        todos.write({"name": "Cliente Agrupado SRL"})
        names = sorted(self.folder_of(partner).name for partner in todos)
        self.assertEqual(len(set(names)), 4)
        self.assertIn("Cliente Agrupado SRL", names)
        for partner in todos:
            self.assertIn(
                self.folder_of(partner).name,
                ("Cliente Agrupado SRL", f"Cliente Agrupado SRL #{partner.id}"),
            )

    def test_template_folder_follows_template(self):
        """#328: the template's own folder follows the template's name."""
        self.template.name = "Contactos y clientes"
        self.assertEqual(self.template_folder.name, "Contactos y clientes")
