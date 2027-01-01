# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from urllib.parse import parse_qs, urlparse

from lxml import html

from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import DayCase


@tagged("post_install", "-at_install")
class TestAccess(DayCase):
    """Section I and the setup gate (tests 20-23)."""

    def test_20_own_orders(self):
        """Test 20 (R36-R38): a technician sees only own orders, as the
        responsible worker or as support; a dispatcher sees all."""
        Order = self.env["fsm.order"]
        self.assertEqual(
            Order.with_user(self.user_ana).search([]) & self.all_orders,
            self.o1 + self.o2 + self.o4 + self.o5 + self.o6 + self.o7 + self.o8,
        )
        self.assertEqual(
            Order.with_user(self.user_luis).search([]) & self.all_orders,
            self.o3 + self.o5,
        )
        self.assertEqual(
            Order.with_user(self.user_marta).search([]) & self.all_orders,
            self.all_orders,
        )
        lines = self.o3.worksheet_id.line_ids
        self.assertTrue(lines)
        with self.assertRaises(AccessError):
            lines.with_user(self.user_ana).read(["label"])
        with self.assertRaises(AccessError):
            self.o3.with_user(self.user_ana).read(["name"])
        technician = self.env.ref("fieldservice_worker_day.group_fsm_day_technician")
        own = self.env.ref("fieldservice.group_fsm_user_own")
        timesheet = self.env.ref("hr_timesheet.group_hr_timesheet_user")
        self.assertEqual(self.user_ana.group_ids, technician)
        self.assertIn(own, self.user_ana.all_group_ids)
        self.assertIn(timesheet, self.user_ana.all_group_ids)

    def test_20_archived_worker_sees_nothing(self):
        """R37: only an active worker makes an order own."""
        self.p_ana.active = False
        self.assertFalse(
            self.env["fsm.order"].with_user(self.user_ana).search([]) & self.all_orders
        )

    def test_20_own_rule_on_day_records(self):
        """R38: the records of this module that belong to an order follow
        the order's rule."""
        self.answer_all(self.o1)
        self.login(self.user_luis)
        results = self.results(
            self.sync(
                [self.change("timer_start", self.o3)],
                user=self.user_luis,
            )
        )
        self.assertEqual(list(results.values())[0]["state"], "applied")
        Interval = self.env["fsm.day.interval"]
        self.assertFalse(Interval.with_user(self.user_ana).search([]))
        self.assertEqual(len(Interval.with_user(self.user_luis).search([])), 1)
        self.assertEqual(len(Interval.with_user(self.user_marta).search([])), 1)
        log = self.env["fsm.worksheet.answer.log"]
        self.assertTrue(log.with_user(self.user_ana).search([]))
        self.assertFalse(log.with_user(self.user_luis).search([]))

    def test_21_rule_reloaded_after_oca(self):
        """Test 21 (R38): OCA's rule has the module's domain, and upgrading
        fieldservice also upgrades this module, so that its data is loaded
        again after OCA's."""
        rule = self.env.ref("fieldservice.fsm_order_own_rule")
        self.assertIn("person_ids", rule.domain_force)
        self.assertIn("partner_id.user_ids", rule.domain_force)
        self.assertIn("company_ids", rule.domain_force)
        Module = self.env["ir.module.module"]
        Module.search([("name", "=", "fieldservice")]).button_upgrade()
        self.assertEqual(
            Module.search([("name", "=", "fieldservice_worker_day")]).state,
            "to upgrade",
        )

    def test_22_setup_gate_and_page(self):
        """Test 22 (R42, R43, R100, R107): the API refuses while a legal
        choice is empty; an anonymous visitor goes to the login page; the
        page links Community's scoped manifest."""
        self.company.fsm_day_signer_id_mode = False
        self.assertEqual(
            self.day(),
            {
                "error": {
                    "code": "setup_incomplete",
                    "message": "La empresa aún no completó la configuración de la "
                    "jornada del técnico. Avise a su supervisor.",
                }
            },
        )
        answer = self.sync([self.answer(self.o1, self.q(1), "yes")])
        self.assertEqual(answer["error"]["code"], "setup_incomplete")
        self.assertFalse(self.q(1).value_yes_no)
        self.company.fsm_day_signer_id_mode = "name"
        self.login(None)
        response = self.url_open("/mi-dia", allow_redirects=False)
        self.assertIn(response.status_code, (302, 303))
        location = urlparse(response.headers["Location"])
        self.assertEqual(location.path, "/web/login")
        self.assertTrue(parse_qs(location.query)["redirect"][0].startswith("/mi-dia"))
        self.login(self.user_ana)
        response = self.url_open("/mi-dia")
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        manifest = page.xpath("//link[@rel='manifest']/@href")
        self.assertEqual(len(manifest), 1)
        url = urlparse(manifest[0])
        self.assertEqual(url.path, "/web/manifest.scoped_app_manifest")
        query = parse_qs(url.query)
        self.assertEqual(query["app_id"], ["fieldservice_worker_day"])
        self.assertEqual(query["path"], ["/mi-dia"])
        self.assertEqual(query["app_name"], ["Mi jornada"])
        self.assertEqual(page.xpath("//title/text()"), ["Mi jornada"])
        self.assertEqual(
            page.xpath("//p[@class='o_fsm_day_loading']/text()"), ["Cargando…"]
        )
        # R99: the shell holds no data of the user.
        self.assertNotIn(b"Ana Rosario", response.content)

    def test_22_gate_uses_default_company(self):
        """R43: L2 empty closes the day as L3 does."""
        self.company.fsm_day_location_mode = False
        self.assertEqual(self.day()["error"]["code"], "setup_incomplete")

    def test_23_not_linked(self):
        """Test 23 (R40): a technician without a worker."""
        expected = {
            "code": "not_linked",
            "message": "Su usuario no está vinculado a un técnico de servicio de "
            "campo. Pida a la oficina que lo vincule.",
        }
        self.assertEqual(self.day(user=self.user_sinp), {"error": expected})
        self.assertEqual(
            self.sync([], user=self.user_sinp),
            {"error": expected},
        )
        self.assertEqual(
            self.rpc("/mi-dia/api/products", user=self.user_sinp), {"error": expected}
        )

    def test_23_not_a_technician(self):
        """R36, R39: a user outside «Técnico de campo» gets nothing, even
        when linked to a worker."""
        self.env["fsm.person"].create(
            {"name": "Marta Cabral", "partner_id": self.user_marta.partner_id.id}
        )
        self.assertEqual(self.day(user=self.user_marta)["error"]["code"], "not_linked")
        answer = self.sync(
            [self.answer(self.o1, self.q(1), "yes")], user=self.user_marta
        )
        self.assertEqual(answer["error"]["code"], "not_linked")
        self.assertFalse(self.q(1).value_yes_no)
