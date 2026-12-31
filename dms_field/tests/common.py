# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Made-up contacts with a document folder each, and users with different
rights, for the tests of issue #309 (survey T5)."""

import base64

from odoo.tests import new_test_user

from odoo.addons.base.tests.common import BaseCommon


def b64(text):
    return base64.b64encode(text.encode())


class RecordFolderCase(BaseCommon):
    """A storage "Expedientes" with a template for contacts.

    - The access group "Ventas" (Ana, Gema) may read, create and edit the
      folders of the template.
    - "Cliente Ficticio SRL" belongs to no company: every internal user may
      open it. Its folder holds `contrato.pdf`, and its subfolder
      "Contratos" holds `anexo.txt`.
    - "Cliente Otra Ficticia SRL" belongs to the second company, which Ana
      does not have: she cannot open it. Its folder holds `secreto-b.pdf`,
      and its subfolder holds `anexo-b.txt`.
    - Bruno may open both contacts of his company but is in no access group.
    - Gema has both companies and the group: she sees everything.
    - Dora is a DMS manager in the group, with the first company only.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, test_dms_field=True))
        cls.Directory = cls.env["dms.directory"]
        cls.File = cls.env["dms.file"]
        cls.Partner = cls.env["res.partner"]
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create(
            {"name": "Otra Ficticia SRL"}
        )
        companies_a = {
            "company_id": cls.company_a.id,
            "company_ids": [(6, 0, cls.company_a.ids)],
        }
        cls.ana = new_test_user(
            cls.env,
            login="ana_ventas",
            name="Ana Ventas",
            groups="dms.group_dms_user",
            **companies_a,
        )
        cls.bruno = new_test_user(
            cls.env,
            login="bruno_sin_grupo",
            name="Bruno Sin Grupo",
            groups="dms.group_dms_user",
            **companies_a,
        )
        cls.gema = new_test_user(
            cls.env,
            login="gema_dos_empresas",
            name="Gema Dos Empresas",
            groups="dms.group_dms_user",
            company_id=cls.company_a.id,
            company_ids=[(6, 0, (cls.company_a | cls.company_b).ids)],
        )
        cls.dora = new_test_user(
            cls.env,
            login="dora_gestora",
            name="Dora Gestora",
            groups="dms.group_dms_manager",
            **companies_a,
        )
        cls.group_ventas = cls.env["dms.access.group"].create(
            {
                "name": "Ventas",
                "perm_create": True,
                "perm_write": True,
                "perm_unlink": True,
                "explicit_user_ids": [
                    (6, 0, (cls.ana | cls.gema | cls.dora).ids)
                ],
            }
        )
        cls.storage = cls.env["dms.storage"].create(
            {"name": "Expedientes", "save_type": "database"}
        )
        cls.template = cls.env["dms.field.template"].create(
            {
                "name": "Contactos",
                "storage_id": cls.storage.id,
                "model_id": cls.env.ref("base.model_res_partner").id,
                "group_ids": [(6, 0, cls.group_ventas.ids)],
            }
        )
        cls.template_folder = cls.template.with_context(
            res_model=cls.template._name, res_id=cls.template.id
        ).create_dms_directory()
        cls.Directory.create(
            {"name": "Contratos", "parent_id": cls.template_folder.id}
        )
        cls.template.invalidate_recordset(["dms_directory_ids"])
        cls.cliente = cls.Partner.create(
            {"name": "Cliente Ficticio SRL", "is_company": True}
        )
        cls.cliente_b = cls.Partner.create(
            {
                "name": "Cliente Otra Ficticia SRL",
                "is_company": True,
                "company_id": cls.company_b.id,
            }
        )
        cls.folder = cls.folder_of(cls.cliente)
        cls.folder_b = cls.folder_of(cls.cliente_b)
        cls.contrato = cls.add_file(cls.folder, "contrato.pdf")
        cls.anexo = cls.add_file(cls.subfolder(cls.folder), "anexo.txt")
        cls.secreto_b = cls.add_file(cls.folder_b, "secreto-b.pdf")
        cls.anexo_b = cls.add_file(cls.subfolder(cls.folder_b), "anexo-b.txt")

    @classmethod
    def folder_of(cls, record):
        """The folder the template made for `record`, read as superuser."""
        return cls.Directory.sudo().search(
            [("res_model", "=", record._name), ("res_id", "=", record.id)]
        )

    @classmethod
    def subfolder(cls, folder):
        return folder.sudo().child_directory_ids.filtered(
            lambda child: child.name == "Contratos"
        )

    @classmethod
    def add_file(cls, folder, name):
        return cls.File.create(
            {
                "name": name,
                "directory_id": folder.id,
                "content": b64(f"Documento ficticio {name}"),
            }
        )

    def visible_file_names(self, user, domain=()):
        """The direct call a client can make over RPC."""
        domain = [("storage_id", "=", self.storage.id), *domain]
        rows = self.File.with_user(user).search_read(domain, ["name"])
        return sorted(row["name"] for row in rows)
