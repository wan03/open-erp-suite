# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command
from odoo.exceptions import ValidationError

from .common import ScheduleCase


class TestRows(ScheduleCase):
    def add_products(self, products, with_components=False):
        wizard = self.env["mrp.schedule.add.product"].create(
            {
                "mrp_area_id": self.area.id,
                "product_ids": [Command.set(products.ids)],
                "with_components": with_components,
            }
        )
        action = wizard.action_apply()
        return wizard, action

    def pma(self, product, area=None):
        return self.Pma.search(
            [
                ("product_id", "=", product.id),
                ("mrp_area_id", "=", (area or self.area).id),
            ]
        )

    def test_07_add_with_components(self):
        """Acceptance 7 (R5): components at every level, through a kit."""
        wizard, action = self.add_products(self.desk, with_components=True)
        on = self.Pma.search(
            [("mrp_area_id", "=", self.area.id), ("schedule_active", "=", True)]
        )
        self.assertEqual(on.product_id, self.desk | self.top | self.leg)
        legset = self.pma(self.legset)
        self.assertEqual(len(legset), 1)
        self.assertFalse(legset.schedule_active)
        self.assertEqual(wizard.added_count, 3)
        self.assertIn("3", action["params"]["message"])
        wizard2, action2 = self.add_products(self.desk, with_components=True)
        self.assertEqual(wizard2.added_count, 0)
        self.assertIn("0", action2["params"]["message"])

    def test_08_add_without_components(self):
        """Acceptance 8 (R5): without the option only the product is added."""
        wizard, _action = self.add_products(self.table)
        self.assertTrue(self.pma_table.schedule_active)
        self.assertFalse(self.pma_leg.schedule_active)
        self.assertEqual(wizard.added_count, 1)
        self.assertTrue(self.area.schedule_needs_run)

    def test_08b_refused_product_named(self):
        """R5, R6: a picked product that cannot be on schedule is named."""
        wizard, action = self.add_products(self.service | self.legset | self.top)
        self.assertEqual(wizard.added_count, 1)
        self.assertIn("Service hour", action["params"]["message"])
        self.assertIn("Leg set", action["params"]["message"])

    def test_09_refuse_service_and_kit(self):
        """Acceptance 9 (R6): non-storable or kit products are refused."""
        service_pma = self.Pma.create(
            {"product_id": self.service.id, "mrp_area_id": self.area.id}
        )
        with self.assertRaisesRegex(ValidationError, "Service hour"):
            service_pma.schedule_active = True
            service_pma.flush_recordset()
        legset_pma = self.Pma.create(
            {"product_id": self.legset.id, "mrp_area_id": self.area.id}
        )
        with self.assertRaisesRegex(ValidationError, "Leg set"):
            legset_pma.schedule_active = True
            legset_pma.flush_recordset()

    def test_10_remove_keeps_records(self):
        """Acceptance 10 (R7): removing a row deletes nothing."""
        self.put_on_schedule(self.pma_top)
        self.pma_top.with_user(self.planner).schedule_set_forecast(
            self.d("2027-04-01"), 300
        )
        self.run_area(self.area)
        estimate = self.estimates_of(self.top)
        orders = self.pma_top.planned_order_ids
        self.assertTrue(orders)
        self.pma_top.with_user(self.planner).schedule_remove()
        data = self.area.schedule_get_data()
        self.assertIsNone(self.row(data, self.top))
        self.assertTrue(self.pma_top.exists())
        self.assertTrue(estimate.exists())
        self.assertTrue(orders.exists())

    def test_11_row_order(self):
        """Acceptance 11 (R4): sequence, then internal reference."""
        self.put_on_schedule(self.pma_top, self.pma_leg, self.pma_table)
        self.pma_top.schedule_sequence = 5
        names = [r["product_id"] for r in self.area.schedule_get_data()["rows"]]
        self.assertEqual(names, [self.top.id, self.leg.id, self.table.id])
        self.pma_top.schedule_sequence = 20
        names = [r["product_id"] for r in self.area.schedule_get_data()["rows"]]
        self.assertEqual(names, [self.leg.id, self.table.id, self.top.id])

    def test_12_row_settings(self):
        """Acceptance 12 (R8): the settings dialog writes the OCA record."""
        self.put_on_schedule(self.pma_top)
        self.area.schedule_needs_run = False
        settings = (
            self.env["mrp.schedule.row.settings"]
            .with_user(self.planner)
            .with_context(default_product_mrp_area_id=self.pma_top.id)
            .create({})
        )
        self.assertEqual(settings.supply_method, "buy")
        self.assertEqual(settings.main_supplier_id, self.vendor)
        settings.mrp_minimum_stock = 20
        settings.action_save()
        self.assertEqual(self.pma_top.mrp_minimum_stock, 20)
        self.assertTrue(self.area.schedule_needs_run)
