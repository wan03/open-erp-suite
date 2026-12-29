# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Fixture F of specs/mrp_multi_level_schedule.md (acceptance tests).

Every name, code and figure is fictional.
"""

from datetime import date, datetime

from freezegun import freeze_time

from odoo import Command, fields
from odoo.tests.common import TransactionCase, new_test_user

FROZEN_NOW = "2027-03-10 12:00:00"  # a Wednesday, UTC


class ScheduleCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        freezer = freeze_time(FROZEN_NOW)
        freezer.start()
        cls.addClassCleanup(freezer.stop)
        cls.env = cls.env(
            context=dict(cls.env.context, tracking_disable=True, tz="UTC")
        )
        cls.env.user.tz = "UTC"
        cls.company = cls.env.company
        cls.Estimate = cls.env["stock.demand.estimate"]
        cls.Pma = cls.env["product.mrp.area"]
        cls.Move = cls.env["mrp.move"]
        cls.PlannedOrder = cls.env["mrp.planned.order"]

        cls.wh = cls.env.ref("stock.warehouse0")
        cls.wh.calendar_id = False
        cls.stock = cls.wh.lot_stock_id
        cls.customers = cls.env.ref("stock.stock_location_customers")
        cls.suppliers = cls.env.ref("stock.stock_location_suppliers")
        cls.area = cls.env.ref("mrp_multi_level.mrp_area_stock_wh0")
        cls.area.write(
            {
                "schedule_period": "month",
                "schedule_period_count": 3,
                "estimate_demand_and_other_sources_strat": "all",
            }
        )
        cls.wh2 = cls.env["stock.warehouse"].create(
            {"name": "Fictional Annex", "code": "WH2", "company_id": cls.company.id}
        )
        cls.stock2 = cls.wh2.lot_stock_id
        cls.area2 = cls.env["mrp.area"].create(
            {
                "name": "WH2/Stock",
                "warehouse_id": cls.wh2.id,
                "location_id": cls.stock2.id,
            }
        )
        cls.shelf = cls.env["stock.location"].create(
            {"name": "Shelf 1", "location_id": cls.stock.id, "usage": "internal"}
        )

        cls.vendor = cls.env["res.partner"].create({"name": "Fictional Supplies"})
        route_buy = cls.env.ref("purchase_stock.route_warehouse0_buy")
        route_mfg = cls.env.ref("mrp.route_warehouse0_manufacture")
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")

        def storable(name, code, routes, seller=False):
            vals = {
                "name": name,
                "default_code": code,
                "type": "consu",
                "is_storable": True,
                "uom_id": cls.uom_unit.id,
                "route_ids": [Command.set(routes.ids)],
            }
            if seller:
                vals["seller_ids"] = [
                    Command.create(
                        {"partner_id": cls.vendor.id, "delay": 0, "price": 1.0}
                    )
                ]
            return cls.env["product.product"].create(vals)

        cls.top = storable("Top", "FT-TOP", route_buy, seller=True)
        cls.leg = storable("Leg", "FT-LEG", route_buy, seller=True)
        cls.table = storable("Table", "FT-TABLE", route_mfg)
        cls.legset = storable("Leg set", "FT-LEGSET", cls.env["stock.route"])
        cls.desk = storable("Desk", "FT-DESK", route_mfg)
        cls.service = cls.env["product.product"].create(
            {"name": "Service hour", "type": "service"}
        )
        Bom = cls.env["mrp.bom"]
        cls.bom_table = Bom.create(
            {
                "product_tmpl_id": cls.table.product_tmpl_id.id,
                "product_qty": 1,
                "produce_delay": 0,
                "bom_line_ids": [
                    Command.create({"product_id": cls.leg.id, "product_qty": 4})
                ],
            }
        )
        cls.bom_legset = Bom.create(
            {
                "product_tmpl_id": cls.legset.product_tmpl_id.id,
                "product_qty": 1,
                "type": "phantom",
                "bom_line_ids": [
                    Command.create({"product_id": cls.leg.id, "product_qty": 4})
                ],
            }
        )
        cls.bom_desk = Bom.create(
            {
                "product_tmpl_id": cls.desk.product_tmpl_id.id,
                "product_qty": 1,
                "produce_delay": 0,
                "bom_line_ids": [
                    Command.create({"product_id": cls.top.id, "product_qty": 1}),
                    Command.create({"product_id": cls.legset.id, "product_qty": 1}),
                ],
            }
        )
        cls.pma_top = cls.Pma.create(
            {"product_id": cls.top.id, "mrp_area_id": cls.area.id}
        )
        cls.pma_leg = cls.Pma.create(
            {"product_id": cls.leg.id, "mrp_area_id": cls.area.id}
        )
        cls.pma_table = cls.Pma.create(
            {"product_id": cls.table.id, "mrp_area_id": cls.area.id}
        )

        cls.grp_mrp_user = cls.env.ref("mrp.group_mrp_user")
        cls.grp_mrp_manager = cls.env.ref("mrp.group_mrp_manager")
        cls.grp_run = cls.env.ref("mrp_multi_level.group_mrp_multi_level_run")
        cls.planner = new_test_user(
            cls.env,
            login="ft_planner",
            groups="mrp.group_mrp_manager,mrp_multi_level.group_mrp_multi_level_run,"
            "purchase.group_purchase_user",
            tz="UTC",
        )

    # Helpers -----------------------------------------------------------------

    def make_estimate(self, product, location, date_from, date_to, qty, **extra):
        vals = {
            "product_id": product.id,
            "location_id": location.id,
            "manual_date_from": date_from,
            "manual_date_to": date_to,
            "product_uom": product.uom_id.id,
            "product_uom_qty": qty,
        }
        vals.update(extra)
        return self.Estimate.create(vals)

    def estimates_of(self, product, location=None):
        domain = [("product_id", "=", product.id)]
        if location:
            domain.append(("location_id", "=", location.id))
        return self.Estimate.search(domain)

    def put_on_schedule(self, *pmas):
        for pma in pmas:
            pma.schedule_active = True

    def row(self, data, product):
        for row in data["rows"]:
            if row["product_id"] == product.id:
                return row
        return None

    def set_on_hand(self, product, qty, location=None):
        self.env["stock.quant"]._update_available_quantity(
            product, location or self.stock, qty
        )

    def run_area(self, *areas, user=None):
        env = self.env(user=user) if user else self.env
        wiz = env["mrp.multi.level"].create(
            {"mrp_area_ids": [Command.set([a.id for a in areas])]}
        )
        wiz.run_mrp_multi_level()

    def done_move(self, product, src, dest, qty, when):
        """A done stock move dated ``when`` (no picking, quantity set)."""
        move = self.env["stock.move"].create(
            {
                "product_id": product.id,
                "product_uom": product.uom_id.id,
                "product_uom_qty": qty,
                "location_id": src.id,
                "location_dest_id": dest.id,
            }
        )
        move._action_confirm()
        move.quantity = qty
        move.picked = True
        move._action_done()
        move.date = fields.Datetime.to_datetime(when)
        return move

    @staticmethod
    def d(text):
        return date.fromisoformat(text)

    @staticmethod
    def dt(text):
        return datetime.fromisoformat(text)
