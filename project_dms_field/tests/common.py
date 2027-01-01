# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Made-up projects with a document folder each, and users with different
rights, for the tests of issue #323."""

import base64

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.base.tests.common import BaseCommon


def b64(text):
    return base64.b64encode(text.encode())


class ProjectFolderCase(BaseCommon):
    """A storage "Expedientes de proyectos" with a template for projects;
    each project's folder has a subfolder "Planos".

    - The access group "Obras" (Ana, Gema, Dora) may read, create, edit and
      delete the folders of the template.
    - "Obra Ficticia" is open to every internal user. Its folder holds
      `contrato.pdf`, and its subfolder holds `anexo.txt`.
    - "Obra Reservada" is open to its invited users only: Gema. Its folder
      holds `secreto.pdf`, and its subfolder holds `plano-reservado.txt`.
    - Ana may open "Obra Ficticia" only.
    - Bruno opens "Obra Ficticia" too but is in no access group.
    - Dora is a DMS manager in the group who may open "Obra Ficticia" only.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, test_dms_field=True))
        cls.Directory = cls.env["dms.directory"]
        cls.File = cls.env["dms.file"]
        cls.Project = cls.env["project.project"]
        company = {
            "company_id": cls.env.company.id,
            "company_ids": [Command.set(cls.env.company.ids)],
        }
        cls.ana = new_test_user(
            cls.env,
            login="ana_obras",
            name="Ana Obras",
            groups="project.group_project_user,dms.group_dms_user",
            **company,
        )
        cls.bruno = new_test_user(
            cls.env,
            login="bruno_sin_grupo",
            name="Bruno Sin Grupo",
            groups="project.group_project_user,dms.group_dms_user",
            **company,
        )
        cls.gema = new_test_user(
            cls.env,
            login="gema_invitada",
            name="Gema Invitada",
            groups="project.group_project_user,dms.group_dms_user",
            **company,
        )
        cls.dora = new_test_user(
            cls.env,
            login="dora_gestora",
            name="Dora Gestora",
            groups="project.group_project_user,dms.group_dms_manager",
            **company,
        )
        cls.group_obras = cls.env["dms.access.group"].create(
            {
                "name": "Obras",
                "perm_create": True,
                "perm_write": True,
                "perm_unlink": True,
                "explicit_user_ids": [
                    Command.set((cls.ana | cls.gema | cls.dora).ids)
                ],
            }
        )
        cls.storage = cls.env["dms.storage"].create(
            {"name": "Expedientes de proyectos", "save_type": "database"}
        )
        cls.template = cls.env["dms.field.template"].create(
            {
                "name": "Plantilla de proyectos",
                "storage_id": cls.storage.id,
                "model_id": cls.env.ref("project.model_project_project").id,
                "group_ids": [Command.set(cls.group_obras.ids)],
            }
        )
        cls.template_folder = cls.template.with_context(
            res_model=cls.template._name, res_id=cls.template.id
        ).create_dms_directory()
        cls.Directory.create({"name": "Planos", "parent_id": cls.template_folder.id})
        cls.template.invalidate_recordset(["dms_directory_ids"])
        cls.obra = cls.Project.create(
            {"name": "Obra Ficticia", "privacy_visibility": "employees"}
        )
        cls.obra_reservada = cls.Project.create(
            {"name": "Obra Reservada", "privacy_visibility": "followers"}
        )
        cls.obra_reservada.message_subscribe(partner_ids=cls.gema.partner_id.ids)
        cls.folder = cls.folder_of(cls.obra)
        cls.folder_r = cls.folder_of(cls.obra_reservada)
        cls.contrato = cls.add_file(cls.folder, "contrato.pdf")
        cls.anexo = cls.add_file(cls.subfolder(cls.folder), "anexo.txt")
        cls.secreto = cls.add_file(cls.folder_r, "secreto.pdf")
        cls.plano_r = cls.add_file(cls.subfolder(cls.folder_r), "plano-reservado.txt")

    @classmethod
    def folder_of(cls, record):
        """The folder the template made for `record`, read as superuser."""
        return cls.Directory.sudo().search(
            [("res_model", "=", record._name), ("res_id", "=", record.id)]
        )

    @classmethod
    def subfolder(cls, folder):
        return folder.sudo().child_directory_ids.filtered(
            lambda child: child.name == "Planos"
        )

    @classmethod
    def add_file(cls, folder, name, user=None):
        File = cls.File.with_user(user) if user else cls.File
        return File.create(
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
