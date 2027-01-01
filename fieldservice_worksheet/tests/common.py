# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The common data of the acceptance tests of specs/fieldservice_worksheet.md
(section "Acceptance tests", "Common data"), the part that I1 needs. Every
name, number and place is fictional."""

import io
import re
from contextlib import contextmanager
from datetime import datetime

from PIL import Image

from odoo.tests import TransactionCase, freeze_time, new_test_user

FROZEN = "2027-03-15 12:00:00"
LANG = "es_DO"
TZ = "America/Santo_Domingo"


def jpeg_bytes(width=64, height=48, color=(200, 30, 30)):
    """A small JPEG made here (no file from anywhere)."""
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buffer, format="JPEG")
    return buffer.getvalue()


def png_bytes(width=8, height=8):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (10, 120, 10)).save(buffer, format="PNG")
    return buffer.getvalue()


def pdf_bytes():
    """The start of a PDF file: enough for a content check to see a PDF."""
    return (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n"
        b"<< /Root 1 0 R >>\n%%EOF\n"
    )


def setup_spanish(env):
    """R3: the tests read the Spanish texts the module ships."""
    env["res.lang"]._activate_lang(LANG)
    env["ir.module.module"]._load_module_terms(
        ["fieldservice_worksheet"], [LANG], overwrite=True
    )


def build_common_data(cls):
    """Company C, users, order types, category, locations, workers, the
    templates WT and WT2 and the orders O1-O4 (I1 needs no more)."""
    env = cls.env
    cls.company = env.ref("base.main_company")
    cls.company.write(
        {
            "name": "Climatización Ejemplo SRL",
            "country_id": env.ref("base.do").id,
        }
    )
    cls.company.partner_id.tz = TZ
    user_values = {"company_id": cls.company.id, "tz": TZ, "lang": LANG}
    cls.user_ana = new_test_user(
        env,
        login="ana.tecnico",
        name="Ana Rosario",
        groups="fieldservice.group_fsm_user_own",
        **user_values,
    )
    cls.user_marta = new_test_user(
        env,
        login="marta.despacho",
        name="Marta Cabral",
        groups="fieldservice.group_fsm_dispatcher",
        **user_values,
    )
    cls.user_jefe = new_test_user(
        env,
        login="jefe.campo",
        name="Rafael Peña",
        groups="fieldservice.group_fsm_manager",
        **user_values,
    )
    # L1 = 10, chosen by JEFE (Common data).
    cls.company.with_user(cls.user_jefe).sudo().write({"fsm_worksheet_retention": "10"})
    cls.type_mant = env["fsm.order.type"].create({"name": "Mantenimiento A/C"})
    cls.type_inst = env["fsm.order.type"].create({"name": "Instalación"})
    cls.cat_e = env["fsm.category"].create({"name": "Electricidad (prueba)"})
    cls.loc_pinos = env["fsm.location"].create(
        {
            "name": "Farmacia Los Pinos",
            "street": "Calle Duarte 25",
            "city": "Santiago de los Caballeros",
            "phone": "809-555-0101",
            "partner_latitude": 19.4517,
            "partner_longitude": -70.6970,
        }
    )
    cls.loc_rosa = env["fsm.location"].create(
        {
            "name": "Colmado Doña Rosa",
            "street": "Av. Estrella Sadhalá 300",
            "city": "Santiago de los Caballeros",
        }
    )
    cls.p_ana = env["fsm.person"].create(
        {"name": "Ana Rosario", "partner_id": cls.user_ana.partner_id.id}
    )
    cls.wt = env["fsm.worksheet.template"].create(
        {
            "name": "Mantenimiento de aire acondicionado",
            "company_id": cls.company.id,
            "order_type_ids": [(6, 0, cls.type_mant.ids)],
            "sequence": 10,
            "question_ids": [
                (0, 0, {"sequence": 1, "kind": "section", "label": "Inspección"}),
                (
                    0,
                    0,
                    {
                        "sequence": 2,
                        "kind": "yes_no",
                        "label": "¿El equipo enciende?",
                        "required": True,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "sequence": 3,
                        "kind": "number",
                        "label": "Presión de refrigerante",
                        "required": True,
                        "number_min": 0,
                        "number_min_set": True,
                        "number_max": 600,
                        "number_max_set": True,
                        "number_digits": 1,
                        "unit": "psi",
                    },
                ),
                (
                    0,
                    0,
                    {
                        "sequence": 4,
                        "kind": "choice",
                        "label": "Estado del filtro",
                        "required": True,
                        "option_ids": [
                            (0, 0, {"sequence": 1, "label": "Limpio"}),
                            (0, 0, {"sequence": 2, "label": "Sucio"}),
                            (0, 0, {"sequence": 3, "label": "Dañado"}),
                        ],
                    },
                ),
                (
                    0,
                    0,
                    {
                        "sequence": 5,
                        "kind": "photo",
                        "label": "Foto del filtro dañado",
                        "required": True,
                        "photo_min": 1,
                        "photo_max": 3,
                    },
                ),
                (
                    0,
                    0,
                    {
                        "sequence": 6,
                        "kind": "text",
                        "label": "Observaciones",
                        "text_max": 500,
                    },
                ),
            ],
        }
    )
    q3 = cls.wt.question_ids.filtered(lambda q: q.label == "Estado del filtro")
    q4 = cls.wt.question_ids.filtered(lambda q: q.kind == "photo")
    q4.write(
        {
            "condition_question_id": q3.id,
            "condition_option_id": q3.option_ids.filtered(
                lambda o: o.label == "Dañado"
            ).id,
        }
    )
    cls.wt.active = True
    cls.wt2 = env["fsm.worksheet.template"].create(
        {
            "name": "Revisión eléctrica",
            "company_id": cls.company.id,
            "category_ids": [(6, 0, cls.cat_e.ids)],
            "sequence": 20,
            "question_ids": [
                (
                    0,
                    0,
                    {
                        "kind": "yes_no",
                        "label": "¿Tiene conexión a tierra?",
                        "required": True,
                    },
                )
            ],
        }
    )
    cls.wt2.active = True
    Order = env["fsm.order"]
    cls.o1 = Order.create(
        {
            "name": "OS-0101",
            "type": cls.type_mant.id,
            "location_id": cls.loc_pinos.id,
            "person_id": cls.p_ana.id,
            "scheduled_date_start": datetime(2027, 3, 15, 13, 0),
        }
    )
    cls.o2 = Order.create(
        {
            "name": "OS-0102",
            "type": cls.type_mant.id,
            "location_id": cls.loc_rosa.id,
            "person_id": cls.p_ana.id,
            "scheduled_date_start": datetime(2027, 3, 15, 15, 0),
        }
    )
    cls.o4 = Order.create(
        {
            "name": "OS-0104",
            "type": cls.type_inst.id,
            "category_ids": [(6, 0, cls.cat_e.ids)],
            "location_id": cls.loc_rosa.id,
            "person_id": cls.p_ana.id,
            "scheduled_date_start": datetime(2027, 3, 14, 14, 0),
        }
    )
    cls.stage_completed = env.ref("fieldservice.fsm_stage_completed")
    cls.stage_cancelled = env.ref("fieldservice.fsm_stage_cancelled")


@freeze_time(FROZEN)
class WorksheetCase(TransactionCase):
    """Common data, in Spanish, at the frozen clock of the acceptance tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        setup_spanish(cls.env)
        cls.env = cls.env(context=dict(cls.env.context, lang=LANG, tz=TZ))
        build_common_data(cls)

    # Helpers ---------------------------------------------------------------

    @contextmanager
    def assertRaisesText(self, exception, pattern):
        """``assertRaises`` (rolled back to a savepoint, unlike unittest's
        ``assertRaisesRegex``) whose message matches ``pattern``."""
        with self.assertRaises(exception) as caught:
            yield caught
        self.assertTrue(
            re.search(pattern, str(caught.exception.args[0])),
            f"{caught.exception.args[0]!r} does not match {pattern!r}",
        )

    def line(self, order, label):
        """The worksheet line of ``order`` whose question is ``label``,
        visible or not."""
        line = order.worksheet_id.line_ids.filtered(lambda r: r.label == label)
        self.assertEqual(len(line), 1, label)
        return line

    def option(self, line, label):
        return line.option_ids.filtered(lambda r: r.label == label)

    def answer_o1(self, order=None, q1="yes", q2=245.5, q3="Limpio"):
        """Answer Q1-Q3 of ``order`` (O1 by default) through the ORM."""
        order = order or self.o1
        self.line(order, "¿El equipo enciende?").value_yes_no = q1
        self.line(order, "Presión de refrigerante").write(
            {"value_number": q2, "value_number_set": True}
        )
        q3_line = self.line(order, "Estado del filtro")
        q3_line.value_option_id = self.option(q3_line, q3)

    def add_photo(self, order=None, name="filtro.jpg", raw=None):
        line = self.line(order or self.o1, "Foto del filtro dañado")
        return line._fsm_add_photo(name, raw or jpeg_bytes())

    def complete(self, order):
        order.action_complete()
        self.assertEqual(order.stage_id, self.stage_completed)


def make_company(env, name):
    """A second company as in real use. When accounting is installed (CI
    installs every module) it gets a bank journal: OCA's
    account_payment_base_oca refuses a payment provider without one."""
    company = env["res.company"].create({"name": name})
    if "account.journal" in env:
        env["account.journal"].with_company(company).create(
            {
                "name": f"Banco {name}",
                "type": "bank",
                "code": "BNKW",
                "company_id": company.id,
            }
        )
    return company
