# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import datetime

from odoo.tests import tagged

from .common import DayCase, make_company


@tagged("post_install", "-at_install")
class TestDay(DayCase):
    """Sections J and K, server side: ``/mi-dia/api/day`` (tests 24, 25)."""

    def add_second_company(self):
        """C2 with an order OS-0201 of ANA at 16:00 UTC (test 24)."""
        c2 = make_company(self.env, "Otra Empresa Ejemplo SRL")
        self.user_ana.company_ids = [(4, c2.id)]
        team = self.env["fsm.team"].create(
            {"name": "Equipo Norte", "company_id": c2.id}
        )
        location = (
            self.env["fsm.location"]
            .with_company(c2)
            .create(
                {
                    "name": "Taller Norte",
                    "street": "Calle Segunda 2",
                    "city": "Moca",
                    "company_id": c2.id,
                }
            )
        )
        order = self.env["fsm.order"].create(
            {
                "name": "OS-0201",
                "company_id": c2.id,
                "team_id": team.id,
                "location_id": location.id,
                "person_id": self.p_ana.id,
                "scheduled_date_start": datetime(2027, 3, 15, 16, 0),
            }
        )
        return c2, order

    def test_24_sections_and_order(self):
        """Test 24 (R1, R44, R45, R46, R50, R68): today in route order,
        support role, late orders in the technician's time zone, no other
        day, no undated, no cancelled, nobody else's."""
        self.o1.todo = "<p>Llevar <b>escalera</b></p><p>Llamar antes</p>"
        day = self.day()
        self.assertNotIn("error", day)
        self.assertEqual(day["server_time"], "2027-03-15T12:00:00Z")
        self.assertEqual(
            day["user"],
            {
                "id": self.user_ana.id,
                "name": "Ana Rosario",
                "tz": "America/Santo_Domingo",
            },
        )
        sections = {}
        for order in day["orders"]:
            sections.setdefault(order["section"], []).append(order["name"])
        self.assertEqual(sections.get("today"), ["OS-0101", "OS-0102", "OS-0105"])
        self.assertEqual(sections.get("late"), ["OS-0104"])
        self.assertNotIn("done", sections)
        o1 = self.order_of(day, self.o1)
        o5 = self.order_of(day, self.o5)
        self.assertEqual(o1["role"], "assigned")
        self.assertEqual(o5["role"], "support")
        self.assertEqual(o1["instructions"], "Llevar escalera\nLlamar antes")
        self.assertEqual(o1["company"], "Climatización Ejemplo SRL")
        self.assertEqual(o1["scheduled_start"], "2027-03-15T13:00:00Z")
        self.assertEqual(o1["type"], "Mantenimiento A/C")
        self.assertEqual(o1["location"]["name"], "Farmacia Los Pinos")
        self.assertEqual(o1["location"]["street"], "Calle Duarte 25")
        self.assertEqual(o1["location"]["city"], "Santiago de los Caballeros")
        self.assertTrue(o1["signature_capture"])
        self.assertTrue(o1["signature_required"])
        self.assertIsNone(o1["signature"])
        self.assertEqual(
            [blocker["message"] for blocker in o1["blockers"]],
            [
                "Falta responder: ¿El equipo enciende?",
                "Falta responder: Presión de refrigerante",
                "Falta responder: Estado del filtro",
                "Falta la firma del cliente.",
            ],
        )
        self.assertEqual(
            day["settings"],
            {
                "location_mode": "events",
                "signer_id_mode": "name",
                "photo_notice": "Fotografíe solo el equipo y el trabajo realizado. "
                "Evite que aparezcan personas o documentos personales.",
                "signature_statement": "Con mi firma confirmo que se realizó el "
                "servicio descrito arriba.",
            },
        )
        names = {order["name"] for order in day["orders"]}
        self.assertFalse(names & {"OS-0103", "OS-0106", "OS-0107", "OS-0108"})
        self.company.fsm_signature_capture = False
        o1 = self.order_of(self.day(), self.o1)
        self.assertFalse(o1["signature_capture"])
        self.assertFalse(o1["signature_required"])

    def test_24_worksheet_lines(self):
        """Section R: each worksheet line with its settings, condition,
        answer and version."""
        q3 = self.q(3)
        self.answer_all(q3="Dañado")
        o1 = self.order_of(self.day(), self.o1)
        self.assertEqual(
            o1["worksheet"]["template"], "Mantenimiento de aire acondicionado"
        )
        lines = {line["label"]: line for line in o1["worksheet"]["lines"]}
        self.assertEqual(
            [line["kind"] for line in o1["worksheet"]["lines"]],
            ["section", "yes_no", "number", "choice", "photo", "text"],
        )
        q2 = lines["Presión de refrigerante"]
        self.assertEqual(
            (q2["min"], q2["max"], q2["digits"], q2["unit"], q2["required"]),
            (0.0, 600.0, 1, "psi", True),
        )
        self.assertEqual(q2["answer"], {"number": 245.5})
        self.assertEqual(q2["version"], 1)
        self.assertEqual(lines["¿El equipo enciende?"]["answer"], {"yes_no": "yes"})
        damaged = self.option(q3, "Dañado")
        self.assertEqual(
            lines["Estado del filtro"]["answer"], {"option_id": damaged.id}
        )
        self.assertEqual(
            [option["label"] for option in lines["Estado del filtro"]["options"]],
            ["Limpio", "Sucio", "Dañado"],
        )
        q4 = lines["Foto del filtro dañado"]
        self.assertEqual(q4["condition"], {"line_id": q3.id, "option_id": damaged.id})
        self.assertEqual((q4["photo_min"], q4["photo_max"]), (1, 3))
        self.assertIsNone(q4["answer"])
        self.assertIsNone(lines["Observaciones"]["answer"])
        self.assertEqual(lines["Observaciones"]["max_length"], 500)

    def test_24_second_company(self):
        """Test 24 (R41): orders of every allowed company, with the
        company's name."""
        c2, order = self.add_second_company()
        day = self.day()
        found = self.order_of(day, order)
        self.assertEqual(found["company"], "Otra Empresa Ejemplo SRL")
        self.assertEqual(found["section"], "today")
        self.assertEqual(
            [item["name"] for item in day["orders"] if item["section"] == "today"],
            ["OS-0101", "OS-0102", "OS-0201", "OS-0105"],
        )
        # R41, R43: that company has no legal choices yet: changes on its
        # orders are refused and kept.
        result = self.sync_one(self.change("notes", order, {"text": "Hecho"}))
        self.assertEqual(result["state"], "rejected")
        self.assertEqual(result["code"], "setup_incomplete")
        kept = self.env["fsm.day.change"].search([("client_id", "=", result["id"])])
        self.assertEqual(kept.order_id, order)
        self.assertEqual(kept.company_id, c2)

    def test_24_completed_today(self):
        """R44: an order completed today is listed under «Completadas
        hoy»."""
        self.answer_all()
        self.sign(self.o1)
        result = self.sync_one(self.change("complete", self.o1))
        self.assertEqual(result["state"], "applied", result)
        found = self.order_of(self.day(), self.o1)
        self.assertEqual(found["section"], "done")

    def test_25_links(self):
        """Test 25 (R48, R49): directions and call links, as text."""
        day = self.day()
        o1 = self.order_of(day, self.o1)["location"]
        o2 = self.order_of(day, self.o2)["location"]
        self.assertEqual(
            o1["directions_url"],
            "https://www.google.com/maps/dir/?api=1&destination=19.4517,-70.697",
        )
        self.assertEqual(o1["call_url"], "tel:8095550101")
        self.assertEqual(
            o2["directions_url"],
            "https://www.google.com/maps/dir/?api=1&destination="
            "Av.+Estrella+Sadhal%C3%A1+300%2C+Santiago+de+los+Caballeros",
        )
        self.assertIsNone(o2["call_url"])
        self.company.fsm_day_directions_app = "geo"
        day = self.day()
        self.assertEqual(
            self.order_of(day, self.o1)["location"]["directions_url"],
            "geo:19.4517,-70.697",
        )
        self.assertEqual(
            self.order_of(day, self.o2)["location"]["directions_url"],
            o2["directions_url"],
        )
        self.loc_rosa.phone = "+1 (809) 555-0199"
        self.assertEqual(
            self.order_of(self.day(), self.o2)["location"]["call_url"],
            "tel:+18095550199",
        )

    def test_32_products(self):
        """R65: the goods flagged for field service, active only."""
        products = self.rpc("/mi-dia/api/products")
        ours = [p for p in products if p["id"] in (self.m1 + self.m2 + self.m3).ids]
        self.assertEqual(
            ours,
            [
                {
                    "id": self.m1.id,
                    "name": "Filtro de aire 20x25",
                    "code": "FIL-2025",
                    "uom": self.m1.uom_id.name,
                },
                {
                    "id": self.m2.id,
                    "name": "Gas refrigerante R-410A",
                    "code": "GAS-410",
                    "uom": self.m2.uom_id.name,
                },
            ],
        )
        self.m2.active = False
        ids = [p["id"] for p in self.rpc("/mi-dia/api/products")]
        self.assertNotIn(self.m2.id, ids)
