# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The common data of the acceptance tests of specs/fieldservice_worksheet.md
("Acceptance tests", "Common data"), for the day server (I2). Every name,
number and place is fictional. Phone requests are made over HTTP, as the
user, with JSON-RPC (spec: "Phone requests in server tests")."""

import hashlib
import json
import re
from contextlib import contextmanager
from datetime import datetime

from odoo import http
from odoo.tests import HttpCase, freeze_time, new_test_user

from odoo.addons.fieldservice_worksheet.tests.common import (
    FROZEN,
    LANG,
    TZ,
    build_common_data,
    jpeg_bytes,
    make_company,
    pdf_bytes,
    png_bytes,
)

__all__ = [
    "DEVICE",
    "FROZEN",
    "LANG",
    "TZ",
    "DayCase",
    "build_day_data",
    "setup_spanish",
    "jpeg_bytes",
    "make_company",
    "pdf_bytes",
    "png_bytes",
    "sha256",
]

DEVICE = "11111111-1111-4111-8111-111111111111"
TECHNICIAN = "fieldservice_worker_day.group_fsm_day_technician"
MODULES = ["fieldservice", "fieldservice_worksheet", "fieldservice_worker_day"]


def sha256(data):
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def setup_spanish(env):
    """R3: the tests read the Spanish texts the modules ship."""
    env["res.lang"]._activate_lang(LANG)
    env["ir.module.module"]._load_module_terms(MODULES, [LANG], overwrite=True)


def build_day_data(cls):
    """Common data of I2 on top of I1's: the technician group, company
    settings, LUIS, SINP, E_ANA, PRJ, products M1-M3 and orders O1-O8."""
    build_common_data(cls)
    env = cls.env
    technician = env.ref(TECHNICIAN)
    # ANA is in «Técnico de campo» only (test 20).
    cls.user_ana.write({"group_ids": [(6, 0, technician.ids)]})
    user_values = {"company_id": cls.company.id, "tz": TZ, "lang": LANG}
    cls.user_luis = new_test_user(
        env, login="luis.tecnico", name="Luis Batista", groups=TECHNICIAN, **user_values
    )
    cls.user_sinp = new_test_user(
        env,
        login="pedro.sinvinculo",
        name="Pedro Ozuna",
        groups=TECHNICIAN,
        **user_values,
    )
    cls.p_luis = env["fsm.person"].create(
        {"name": "Luis Batista", "partner_id": cls.user_luis.partner_id.id}
    )
    cls.e_ana = env["hr.employee"].create(
        {
            "name": "Ana Rosario",
            "user_id": cls.user_ana.id,
            "company_id": cls.company.id,
        }
    )
    # L2 = events, L3 = name, by JEFE; fieldservice_sign's capture and
    # requirement on (worker-day tests).
    cls.company.with_user(cls.user_jefe).sudo().write(
        {
            "fsm_day_location_mode": "events",
            "fsm_day_signer_id_mode": "name",
            "fsm_day_directions_app": "google",
            "fsm_signature_capture": True,
            "fsm_require_signature_to_complete": True,
        }
    )
    cls.project = env["project.project"].create(
        {
            "name": "Servicio de campo",
            "allow_timesheets": True,
            "company_id": cls.company.id,
        }
    )
    Product = env["product.product"]
    cls.m1 = Product.create(
        {
            "name": "Filtro de aire 20x25",
            "default_code": "FIL-2025",
            "type": "consu",
            "uom_id": env.ref("uom.product_uom_unit").id,
            "fsm_day_material_ok": True,
        }
    )
    cls.m2 = Product.create(
        {
            "name": "Gas refrigerante R-410A",
            "default_code": "GAS-410",
            "type": "consu",
            "uom_id": env.ref("uom.product_uom_kgm").id,
            "fsm_day_material_ok": True,
        }
    )
    cls.m3 = Product.create({"name": "Servicio de instalación", "type": "service"})
    Order = env["fsm.order"]

    def order(name, location, person, start, **values):
        return Order.create(
            dict(
                {
                    "name": name,
                    "type": cls.type_mant.id,
                    "location_id": location.id,
                    "person_id": person.id,
                    "scheduled_date_start": start,
                },
                **values,
            )
        )

    cls.o3 = order("OS-0103", cls.loc_pinos, cls.p_luis, datetime(2027, 3, 15, 14, 0))
    cls.o5 = order(
        "OS-0105",
        cls.loc_pinos,
        cls.p_luis,
        datetime(2027, 3, 15, 17, 0),
        person_ids=[(6, 0, cls.p_ana.ids)],
    )
    cls.o6 = order("OS-0106", cls.loc_pinos, cls.p_ana, datetime(2027, 3, 16, 13, 0))
    cls.o7 = order("OS-0107", cls.loc_pinos, cls.p_ana, False)
    cls.o8 = order("OS-0108", cls.loc_pinos, cls.p_ana, datetime(2027, 3, 15, 19, 0))
    cls.all_orders = (
        cls.o1 + cls.o2 + cls.o3 + cls.o4 + cls.o5 + cls.o6 + cls.o7 + cls.o8
    )
    cls.all_orders.write({"project_id": cls.project.id})
    cls.o8.action_cancel()


@freeze_time(FROZEN)
class DayCase(HttpCase):
    """Common data, in Spanish, at the frozen clock, with helpers that talk
    to the day screen's API as a phone does."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        setup_spanish(cls.env)
        cls.env = cls.env(context=dict(cls.env.context, lang=LANG, tz=TZ))
        build_day_data(cls)
        cls._seq = 0

    def setUp(self):
        super().setUp()
        self._login = None

    # Phone requests ---------------------------------------------------------------

    def login(self, user):
        login = user.login if user else None
        if login != self._login:
            if login:
                self.authenticate(login, login)
            else:
                self.logout()
            self._login = login

    def rpc(self, route, params=None, user=None):
        """A JSON-RPC call as ``user`` (ANA by default); the ``result``, or
        the whole answer when the call failed."""
        self.login(user or self.user_ana)
        response = self.url_open(
            route,
            json={"jsonrpc": "2.0", "method": "call", "id": 1, "params": params or {}},
        )
        self.env.invalidate_all()
        body = response.json()
        return body["result"] if "result" in body else body

    def day(self, user=None):
        return self.rpc("/mi-dia/api/day", {"device_id": DEVICE}, user=user)

    def next_seq(self):
        type(self)._seq += 1
        return type(self)._seq

    def change(self, kind, order, payload=None, device_time=None, **extra):
        """One change as the phone builds it (R82)."""
        seq = extra.pop("seq", None) or self.next_seq()
        return dict(
            {
                "id": extra.pop("id", None) or f"chg-{seq}-{kind}",
                "seq": seq,
                "order_id": order.id if hasattr(order, "id") else order,
                "kind": kind,
                "device_time": device_time or "2027-03-15T12:00:00Z",
                "payload": payload or {},
            },
            **extra,
        )

    def sync(self, changes, user=None, device_time="2027-03-15T12:00:00Z", **params):
        """``/mi-dia/api/sync``; returns the results keyed by change id when
        the call succeeds."""
        values = {
            "device_id": DEVICE,
            "app_version": "19.0.1.0.0",
            "device_time": device_time,
            "pending": {"total": 0, "orders": []},
            "changes": changes,
        }
        values.update(params)
        return self.rpc("/mi-dia/api/sync", values, user=user)

    def results(self, answer):
        self.assertIn("results", answer, answer)
        return {result["id"]: result for result in answer["results"]}

    def sync_one(self, change, **kwargs):
        answer = self.sync([change], **kwargs)
        return self.results(answer)[change["id"]]

    def answer(self, order, line, value, **extra):
        return self.change(
            "answer", order, {"line_id": line.id, "value": value}, **extra
        )

    def blob(self, fields, raw, filename="foto.jpg", user=None):
        """``/mi-dia/api/blob``: multipart, with Community's CSRF token."""
        self.login(user or self.user_ana)
        data = {name: str(value) for name, value in fields.items()}
        data["csrf_token"] = http.Request.csrf_token(self)
        response = self.url_open(
            "/mi-dia/api/blob", data=data, files={"file": (filename, raw)}
        )
        self.env.invalidate_all()
        self.assertEqual(response.status_code, 200, response.text[:500])
        return response.json()

    def photo_fields(self, order, line, raw, **extra):
        seq = extra.pop("seq", None) or self.next_seq()
        return dict(
            {
                "device_id": DEVICE,
                "id": f"foto-{seq}",
                "seq": seq,
                "order_id": order.id,
                "kind": "photo",
                "sha256": sha256(raw),
                "device_time": "2027-03-15T12:00:00Z",
                "line_id": line.id,
            },
            **extra,
        )

    def signature_fields(self, order, name="Pedro Almonte", summary=None, **extra):
        seq = extra.pop("seq", None) or self.next_seq()
        raw = extra.pop("raw", None) or png_bytes(120, 40)
        summary = summary or json.dumps(
            {"order": order.name, "lines": [], "materials": []},
            sort_keys=True,
            separators=(",", ":"),
        )
        fields = dict(
            {
                "device_id": DEVICE,
                "id": f"firma-{seq}",
                "seq": seq,
                "order_id": order.id,
                "kind": "signature",
                "sha256": sha256(raw),
                "device_time": "2027-03-15T12:00:00Z",
                "signer_name": name,
                "summary": summary,
                "summary_sha256": sha256(summary),
            },
            **extra,
        )
        return fields, raw

    def sign(self, order, **extra):
        fields, raw = self.signature_fields(order, **extra)
        return self.blob(fields, raw, filename="firma.png")

    # Data helpers -------------------------------------------------------------

    @contextmanager
    def assertRaisesText(self, exception, pattern):
        with self.assertRaises(exception) as caught:
            yield caught
        self.assertTrue(
            re.search(pattern, str(caught.exception.args[0])),
            f"{caught.exception.args[0]!r} does not match {pattern!r}",
        )

    def line(self, order, label):
        line = order.worksheet_id.line_ids.filtered(lambda r: r.label == label)
        self.assertEqual(len(line), 1, label)
        return line

    def option(self, line, label):
        return line.option_ids.filtered(lambda r: r.label == label)

    def q(self, number, order=None):
        """Q1-Q5 of WT on ``order`` (O1 by default)."""
        labels = {
            1: "¿El equipo enciende?",
            2: "Presión de refrigerante",
            3: "Estado del filtro",
            4: "Foto del filtro dañado",
            5: "Observaciones",
        }
        return self.line(order or self.o1, labels[number])

    def answer_all(self, order=None, q3="Limpio"):
        """Answer Q1-Q3 from the phone (Q1 yes, Q2 245.5, Q3 ``q3``)."""
        order = order or self.o1
        q3_line = self.q(3, order)
        results = self.results(
            self.sync(
                [
                    self.answer(order, self.q(1, order), "yes"),
                    self.answer(order, self.q(2, order), 245.5),
                    self.answer(order, q3_line, self.option(q3_line, q3).id),
                ]
            )
        )
        self.assertEqual(
            {result["state"] for result in results.values()}, {"applied"}, results
        )
        return results

    def order_of(self, day, order):
        found = [item for item in day["orders"] if item["id"] == order.id]
        self.assertEqual(len(found), 1, order.name)
        return found[0]
