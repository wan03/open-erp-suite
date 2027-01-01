# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fictional data of the spec's acceptance tests (T0), for rental_return.

All times of the spec are local, America/Santo_Domingo (UTC-4, no daylight
saving). ``local()`` turns them into the naive UTC datetimes Odoo stores.
"""

from datetime import datetime, timedelta

from odoo import Command, fields
from odoo.tests import TransactionCase, freeze_time

from odoo.addons.mail.tests.common import mail_new_test_user

UTC_OFFSET = timedelta(hours=4)


def local(text):
    """'2027-03-03 18:00' local -> naive UTC datetime."""
    return datetime.strptime(text, "%Y-%m-%d %H:%M") + UTC_OFFSET


class RentalReturnCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        dop = cls.env.ref("base.DOP")
        dop.active = True
        cls.company = cls._create_rental_company(
            "Alquileres Ficticios del Caribe SRL", dop
        )
        cls.env.user.company_ids = [Command.link(cls.company.id)]
        cls.env = cls.env(
            context=dict(cls.env.context, allowed_company_ids=cls.company.ids)
        )
        cls.company = cls.company.with_env(cls.env)
        cls.warehouse = cls.env["stock.warehouse"].search(
            [("company_id", "=", cls.company.id)], limit=1
        )
        cls.warehouse.rental_allowed = True
        cls.income_account = cls.env["account.account"].create(
            {
                "code": "41090000",
                "name": "Ingresos por cargos de alquiler",
                "account_type": "income",
                "company_ids": [Command.link(cls.company.id)],
            }
        )
        for kind in ("late", "damage", "loss", "other"):
            product = cls.company[f"rental_charge_product_{kind}_id"]
            product.with_company(
                cls.company
            ).property_account_income_id = cls.income_account
        cls.uom_day = cls.env.ref("uom.product_uom_day")
        Category = cls.env["product.category"]
        cls.categ_equipment = Category.create({"name": "Equipos"})
        cls.categ_power = Category.create(
            {"name": "Equipos de energía", "parent_id": cls.categ_equipment.id}
        )
        cls.categ_scaffold = Category.create({"name": "Andamios"})
        cls.gen, cls.s_gen = cls._create_rental_products(
            "Generador eléctrico 5 kW",
            "Alquiler de generador (día)",
            cls.categ_power,
            60000.0,
            1500.0,
        )
        cls.scaffold, cls.s_scaffold = cls._create_rental_products(
            "Andamio modular",
            "Alquiler de andamio (día)",
            cls.categ_scaffold,
            8000.0,
            300.0,
        )
        cls.cable = cls.env["product.product"].create(
            {
                "name": "Cable de extensión 20 m",
                "type": "consu",
                "list_price": 500.0,
                "taxes_id": [Command.clear()],
                "company_id": cls.company.id,
            }
        )
        cls._set_rental_stock(cls.gen, 10)
        cls._set_rental_stock(cls.scaffold, 50)
        cls.customer = cls.env["res.partner"].create(
            {
                "name": "Eventos Imaginarios SRL",
                "email": "eventos.imaginarios@example.com",
                "company_id": cls.company.id,
            }
        )
        cls.user_sal = cls._create_user(
            "u_sal",
            "Vendedora Ficticia",
            "sales_team.group_sale_salesman,stock.group_stock_user",
        )
        cls.user_mgr = cls._create_user(
            "u_mgr",
            "Gestor Ficticio",
            "rental_return.group_rental_charge_manager,"
            "account.group_account_invoice,stock.group_stock_user",
        )
        cls.user_acc = cls._create_user(
            "u_acc", "Contadora Ficticia", "account.group_account_manager"
        )
        # T0: the legal settings chosen by U-ACC in set-up
        cls._choose_legal_settings(
            cls.company,
            deposit="guarantee",
            late="additional_rent",
            damage="service",
            loss="compensation",
            compensation_tax="none",
        )

    # ------------------------------------------------------------------
    # Data
    # ------------------------------------------------------------------

    @classmethod
    def _create_rental_company(cls, name, currency):
        company = cls.env["res.company"].create(
            {"name": name, "currency_id": currency.id}
        )
        company.partner_id.tz = "America/Santo_Domingo"
        company.rental_tz = "America/Santo_Domingo"
        cls.env["account.chart.template"].try_loading(
            "generic_coa", company=company, install_demo=False
        )
        # Loading a chart gives the company the currency of its fiscal
        # country; T0 wants DOP (maintainer's answer on #269). No entry is
        # posted yet, so the currency may still change.
        company.currency_id = currency
        return company

    @classmethod
    def _create_rental_products(cls, name, service_name, categ, value, price):
        item = cls.env["product.product"].create(
            {
                "name": name,
                "type": "consu",
                "is_storable": True,
                "categ_id": categ.id,
                "company_id": cls.company.id,
            }
        )
        item.product_tmpl_id.with_company(cls.company).rental_replacement_value = value
        service = cls.env["product.product"].create(
            {
                "name": service_name,
                "type": "service",
                "uom_id": cls.uom_day.id,
                "list_price": price,
                "taxes_id": [Command.clear()],
                "must_have_dates": True,
                "rented_product_id": item.id,
                "company_id": cls.company.id,
            }
        )
        return item, service

    @classmethod
    def _set_rental_stock(cls, product, qty, warehouse=None):
        warehouse = warehouse or cls.warehouse
        cls.env["stock.quant"].with_context(inventory_mode=True).create(
            {
                "product_id": product.id,
                "inventory_quantity": qty,
                "location_id": warehouse.rental_in_location_id.id,
            }
        ).action_apply_inventory()

    @classmethod
    def _create_user(cls, login, name, groups, company=None):
        company = company or cls.company
        user = mail_new_test_user(
            cls.env,
            login=login,
            name=name,
            email=f"{login}@example.com",
            groups=f"base.group_user,{groups}",
            company_id=company.id,
            company_ids=[Command.set(company.ids)],
            tz="America/Santo_Domingo",
        )
        if "mrp.bom" in cls.env:
            # Confirming an order looks for kits; sale_mrp gives salespeople
            # that right, but CI installs modules without the bridges.
            user.group_ids += cls.env.ref("mrp.group_mrp_user")
        return user

    @classmethod
    def _choose_legal_settings(cls, company, **choices):
        """The settings as U-ACC chooses them (R33 logs U-ACC)."""
        vals = {}
        fields_by_key = {
            "deposit": "rental_tax_treatment_deposit",
            "late": "rental_tax_treatment_late",
            "damage": "rental_tax_treatment_damage",
            "loss": "rental_tax_treatment_loss",
        }
        for key, value in choices.items():
            if key == "compensation_tax":
                if value == "none":
                    vals["rental_compensation_tax_none"] = True
                    vals["rental_compensation_tax_id"] = False
                else:
                    vals["rental_compensation_tax_none"] = False
                    vals["rental_compensation_tax_id"] = value.id
            else:
                vals[fields_by_key[key]] = value
        company.with_user(cls.user_acc).sudo().write(vals)

    def _rental_order(
        self,
        service=None,
        rental_qty=2,
        start="2027-03-01",
        end="2027-03-03",
        confirm_at="2027-02-25 10:00",
        partner=None,
        extra_lines=None,
    ):
        """A rental order confirmed at ``confirm_at`` (local)."""
        service = service or self.s_gen
        days = (fields.Date.to_date(end) - fields.Date.to_date(start)).days + 1
        with freeze_time(local(confirm_at)):
            order = self.env["sale.order"].create(
                {
                    "partner_id": (partner or self.customer).id,
                    "company_id": self.company.id,
                    "warehouse_id": self.warehouse.id,
                    "type_id": self.env.ref("rental_base.rental_sale_type").id,
                    "user_id": self.user_sal.id,
                    "order_line": [
                        Command.create(
                            {
                                "product_id": service.id,
                                "rental": True,
                                "rental_type": "new_rental",
                                "rental_qty": rental_qty,
                                "start_date": start,
                                "end_date": end,
                                "product_uom_qty": rental_qty * days,
                            }
                        )
                    ]
                    + (extra_lines or []),
                }
            )
            order.action_confirm()
        return order

    def _rental(self, order):
        return self.env["sale.rental"].search([("start_order_id", "=", order.id)])

    def _deliver(self, order, moment):
        """Validate the order's rental delivery at ``moment`` (local)."""
        with freeze_time(local(moment)):
            picking = order.picking_ids.filtered(
                lambda p: p.picking_type_code == "outgoing"
                and p.state not in ("done", "cancel")
            )
            picking.action_assign()
            for move in picking.move_ids:
                move.write({"quantity": move.product_uom_qty, "picked": True})
            picking.button_validate()
        return picking

    def _rental_ra(self, deliver=True):
        """RA: SO-A, 2 GEN, 2027-03-01 -> 2027-03-03, delivered 03-01 09:00."""
        order = self._rental_order()
        if deliver:
            self._deliver(order, "2027-03-01 09:00")
        return order, self._rental(order)

    def _return_wizard(self, order, moment, mode="return", user=None):
        env = self.env(user=user) if user else self.env
        with freeze_time(local(moment)):
            action = (
                order.with_env(env).action_rental_return()
                if mode == "return"
                else order.with_env(env).action_rental_damage_loss()
            )
            wizard = (
                env["rental.return.wizard"]
                .with_context(**action["context"])
                .create({"moment": local(moment)})
            )
        return wizard

    def _confirm_wizard(self, wizard, moment):
        with freeze_time(local(moment)):
            return wizard.action_confirm()

    def _open_return_pickings(self, rental):
        return rental._rental_open_return_moves().picking_id

    def _validate_in_inventory(self, picking, moment, qty=None):
        """Validate a return transfer in Inventory at ``moment`` (local)."""
        with freeze_time(local(moment)):
            for move in picking.move_ids:
                move.write(
                    {
                        "quantity": move.product_uom_qty if qty is None else qty,
                        "picked": True,
                    }
                )
            picking.with_context(skip_backorder=True).button_validate()
        return picking
