# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Made-up documents in the three storage types of `dms`, and users of
different groups. Every PDF is generated here; no file comes from outside."""

import base64
import io

from PIL import Image
from reportlab.pdfgen import canvas

from odoo.tests import new_test_user

from odoo.addons.base.tests.common import BaseCommon


def make_pdf(*lines):
    """A one-page PDF with a text layer holding `lines`."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    for index, line in enumerate(lines):
        pdf.drawString(72, 720 - 18 * index, line)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def make_png():
    """A small image: it has no text to index."""
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 30, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


# A file that claims to be a PDF but cannot be read.
BROKEN_PDF = b"%PDF-1.4\n1 0 obj <</Type /Catalog /Pages 9 0 R>> endobj\n%%EOF\n"


def b64(data):
    return base64.b64encode(data)


class ContentSearchCase(BaseCommon):
    """Storages, directories, files and users shared by the tests.

    - "Archivo" (database) holds "Contratos", readable by the group
      "Lectura" (Ana), and "Gerencia", readable by the group "Gerencia"
      (Gema) only.
    - "Disco" (file) holds "Actas" (Lectura) and "Actas de gerencia"
      (Gerencia).
    - "Adjuntos" (attachment) mirrors the attachments of contacts, under a
      root directory readable by the group "Lectura".
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.File = cls.env["dms.file"]
        cls.Directory = cls.env["dms.directory"]
        cls.Storage = cls.env["dms.storage"]
        cls.ana = new_test_user(
            cls.env,
            login="ana_prueba",
            name="Ana Prueba",
            groups="dms.group_dms_user",
        )
        cls.gema = new_test_user(
            cls.env,
            login="gema_gerencia",
            name="Gema Gerencia",
            groups="dms.group_dms_user",
        )
        cls.pedro = new_test_user(
            cls.env,
            login="pedro_sin_grupo",
            name="Pedro Sin Grupo",
            groups="dms.group_dms_user",
        )
        cls.ines = new_test_user(
            cls.env,
            login="ines_interna",
            name="Ines Interna",
            groups="base.group_user",
        )
        cls.paula = new_test_user(
            cls.env,
            login="paula_portal",
            name="Paula Portal",
            groups="base.group_portal",
        )
        AccessGroup = cls.env["dms.access.group"]
        cls.group_lectura = AccessGroup.create(
            {
                "name": "Lectura",
                "perm_create": False,
                "perm_write": False,
                "perm_unlink": False,
                "explicit_user_ids": [(6, 0, cls.ana.ids)],
            }
        )
        cls.group_gerencia = AccessGroup.create(
            {
                "name": "Gerencia",
                "perm_create": True,
                "perm_write": True,
                "perm_unlink": True,
                "explicit_user_ids": [(6, 0, cls.gema.ids)],
            }
        )
        cls.storage_db = cls.Storage.create(
            {"name": "Archivo", "save_type": "database"}
        )
        cls.storage_file = cls.Storage.create({"name": "Disco", "save_type": "file"})
        cls.storage_att = cls.Storage.create(
            {
                "name": "Adjuntos",
                "save_type": "attachment",
                "inherit_access_from_parent_record": False,
                "model_ids": [(6, 0, cls.env.ref("base.model_res_partner").ids)],
            }
        )
        cls.dir_contratos = cls._root("Contratos", cls.storage_db, cls.group_lectura)
        cls.dir_gerencia = cls._root("Gerencia", cls.storage_db, cls.group_gerencia)
        cls.dir_actas = cls._root("Actas", cls.storage_file, cls.group_lectura)
        cls.dir_actas_gerencia = cls._root(
            "Actas de gerencia", cls.storage_file, cls.group_gerencia
        )
        cls.dir_contactos = cls._root(
            "Contactos",
            cls.storage_att,
            cls.group_lectura,
            model_id=cls.env.ref("base.model_res_partner").id,
        )
        cls.contrato = cls._file(
            cls.dir_contratos,
            "contrato.pdf",
            make_pdf("Contrato de servicio", "servicio de mantenimiento 2027"),
        )
        cls.secreto = cls._file(
            cls.dir_gerencia,
            "secreto.pdf",
            make_pdf("Plan de mantenimiento confidencial de gerencia"),
        )
        cls.acta = cls._file(
            cls.dir_actas,
            "acta.pdf",
            make_pdf("Acta de la reunion", "revision del mantenimiento anual"),
        )
        cls.acta_gerencia = cls._file(
            cls.dir_actas_gerencia,
            "acta-gerencia.pdf",
            make_pdf("Acta reservada sobre el mantenimiento de la gerencia"),
        )
        cls.suplidor = cls.env["res.partner"].create(
            {"name": "Suplidor Ficticio SRL", "is_company": True}
        )
        cls.factura_attachment = cls.env["ir.attachment"].create(
            {
                "name": "factura.pdf",
                "res_model": "res.partner",
                "res_id": cls.suplidor.id,
                "datas": b64(make_pdf("Factura del mantenimiento preventivo")),
            }
        )
        cls.factura = cls.File.search(
            [("attachment_id", "=", cls.factura_attachment.id)]
        )
        cls.foto = cls._file(cls.dir_contratos, "foto.png", make_png())
        cls.roto = cls._file(cls.dir_contratos, "roto.pdf", BROKEN_PDF)
        cls.foto_gerencia = cls._file(cls.dir_gerencia, "foto-gerencia.png", make_png())

    @classmethod
    def _root(cls, name, storage, group, model_id=False):
        values = {
            "name": name,
            "is_root_directory": True,
            "storage_id": storage.id,
            "group_ids": [(6, 0, group.ids)],
        }
        if model_id:
            values["model_id"] = model_id
        return cls.Directory.create(values)

    @classmethod
    def _file(cls, directory, name, data):
        return cls.File.create(
            {"name": name, "directory_id": directory.id, "content": b64(data)}
        )

    def search_content(self, user, text, fields=(), include_unread=False):
        """The direct call a client can make over RPC. `include_unread` is
        what the filter "Incluir los no indexados" adds to the search."""
        context = {"dms_content_search": text}
        if include_unread:
            context["dms_include_not_indexed"] = True
        return (
            self.File.with_user(user)
            .with_context(**context)
            .search_read(
                [("content_search", "ilike", text)],
                ["name", "index_state", *fields],
            )
        )

    def names(self, rows):
        return sorted(row["name"] for row in rows)

    def matched(self, rows):
        """Names of the indexed files a search found by their text."""
        return sorted(row["name"] for row in rows if row["index_state"] == "indexed")

    def unread(self, rows):
        """Names of the files a search listed because it could not read
        them."""
        return sorted(
            row["name"] for row in rows if row["index_state"] == "not_indexed"
        )
