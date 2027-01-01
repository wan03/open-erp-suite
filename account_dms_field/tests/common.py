# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Made-up invoices with a document folder each, and users with different
rights, for the tests of issue #323."""

import base64

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


def b64(text):
    return base64.b64encode(text.encode())


class InvoiceFolderCase(AccountTestInvoicingCommon):
    """A storage "Expedientes contables" with a template for invoices. The
    template puts each invoice's folder inside the folder "Archivo de
    facturas", with a subfolder "Soportes".

    - The access group "Facturación" (Ana, Bruno, Gema, Dora) may read,
      create, edit and delete the folders of the template.
    - `factura` is a customer invoice of the first company. Its folder holds
      `contrato.pdf`, and its subfolder "Soportes" holds `anexo.txt`.
    - `factura_b` is a customer invoice of the second company, which Ana
      does not have. Its folder holds `secreto-b.pdf`, and its subfolder
      holds `anexo-b.txt`.
    - Ana may open the invoices of the first company.
    - Bruno is in the access group but has no accounting rights: he may
      open no invoice at all.
    - Gema opens the invoices of both companies.
    - Dora is a DMS manager who may open the invoices of the first company.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The accounting test user may not set up document storage: the
        # made-up data is written as superuser, in that user's company.
        cls.env = cls.env(su=True, context=dict(cls.env.context, test_dms_field=True))
        cls.Directory = cls.env["dms.directory"]
        cls.File = cls.env["dms.file"]
        cls.Move = cls.env["account.move"]
        cls.company_a = cls.company_data["company"]
        # The chart of accounts gives the second company its bank journal.
        cls.company_b = cls.setup_other_company(name="Otra Ficticia SRL")["company"]
        companies_a = {
            "company_id": cls.company_a.id,
            "company_ids": [Command.set(cls.company_a.ids)],
        }
        cls.ana = new_test_user(
            cls.env,
            login="ana_facturas",
            name="Ana Facturas",
            groups="account.group_account_invoice,dms.group_dms_user",
            **companies_a,
        )
        cls.bruno = new_test_user(
            cls.env,
            login="bruno_sin_contabilidad",
            name="Bruno Sin Contabilidad",
            groups="dms.group_dms_user",
            **companies_a,
        )
        cls.gema = new_test_user(
            cls.env,
            login="gema_dos_empresas",
            name="Gema Dos Empresas",
            groups="account.group_account_invoice,dms.group_dms_user",
            company_id=cls.company_a.id,
            company_ids=[Command.set((cls.company_a | cls.company_b).ids)],
        )
        cls.dora = new_test_user(
            cls.env,
            login="dora_gestora",
            name="Dora Gestora",
            groups="account.group_account_invoice,dms.group_dms_manager",
            **companies_a,
        )
        cls.group_facturacion = cls.env["dms.access.group"].create(
            {
                "name": "Facturación",
                "perm_create": True,
                "perm_write": True,
                "perm_unlink": True,
                "explicit_user_ids": [
                    Command.set((cls.ana | cls.bruno | cls.gema | cls.dora).ids)
                ],
            }
        )
        cls.storage = cls.env["dms.storage"].create(
            {"name": "Expedientes contables", "save_type": "database"}
        )
        cls.archive = cls.Directory.create(
            {
                "name": "Archivo de facturas",
                "storage_id": cls.storage.id,
                "is_root_directory": True,
                "group_ids": [Command.set(cls.group_facturacion.ids)],
            }
        )
        cls.template = cls.env["dms.field.template"].create(
            {
                "name": "Plantilla de facturas",
                "storage_id": cls.storage.id,
                "model_id": cls.env.ref("account.model_account_move").id,
                "parent_directory_id": cls.archive.id,
                "group_ids": [Command.set(cls.group_facturacion.ids)],
            }
        )
        cls.template_folder = cls.template.with_context(
            res_model=cls.template._name, res_id=cls.template.id
        ).create_dms_directory()
        cls.Directory.create({"name": "Soportes", "parent_id": cls.template_folder.id})
        cls.template.invalidate_recordset(["dms_directory_ids"])
        cls.cliente = cls.env["res.partner"].create(
            {"name": "Cliente Ficticio SRL", "is_company": True}
        )
        cls.factura = cls.make_invoice(cls.company_a)
        cls.factura_b = cls.make_invoice(cls.company_b)
        cls.folder = cls.folder_of(cls.factura)
        cls.folder_b = cls.folder_of(cls.factura_b)
        cls.contrato = cls.add_file(cls.folder, "contrato.pdf")
        cls.anexo = cls.add_file(cls.subfolder(cls.folder), "anexo.txt")
        cls.secreto_b = cls.add_file(cls.folder_b, "secreto-b.pdf")
        cls.anexo_b = cls.add_file(cls.subfolder(cls.folder_b), "anexo-b.txt")

    @classmethod
    def make_invoice(cls, company, move_type="out_invoice", track=True):
        """An invoice of one made-up line; with `track`, the template makes
        its folder as it does outside tests."""
        Move = cls.Move.with_company(company)
        if not track:
            Move = Move.with_context(skip_track_dms_field_template=True)
        return Move.create(
            {
                "move_type": move_type,
                "partner_id": cls.cliente.id,
                "invoice_date": "2026-12-15",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Servicio ficticio",
                            "quantity": 1,
                            "price_unit": 100.0,
                            "tax_ids": [Command.clear()],
                        }
                    )
                ],
            }
        )

    @classmethod
    def folder_of(cls, record):
        """The folder the template made for `record`, read as superuser."""
        return cls.Directory.sudo().search(
            [("res_model", "=", record._name), ("res_id", "=", record.id)]
        )

    @classmethod
    def subfolder(cls, folder):
        return folder.sudo().child_directory_ids.filtered(
            lambda child: child.name == "Soportes"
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
