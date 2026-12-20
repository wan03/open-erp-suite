# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixture F of specs/sale_commission_oca_target.md (fictional data)."""

from datetime import date

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class TargetPlanCommon(AccountTestInvoicingCommon):
    @classmethod
    def setup_independent_company(cls, **kwargs):
        dop = cls.env.ref("base.DOP")
        dop.active = True
        return super().setup_independent_company(currency_id=dop.id, **kwargs)

    @classmethod
    def get_default_groups(cls):
        return (
            super().get_default_groups()
            | cls.env.ref("sales_team.group_sale_manager")
            | cls.env.ref("commission_oca.group_commission_manager")
            | cls.env.ref("account_commission_oca.group_invoicing_commission")
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.dop = cls.env.ref("base.DOP")
        cls.company = cls.env.company
        cls.company.write({"name": "Distribuidora Ejemplo SRL"})
        cls.company.partner_id.tz = "America/Santo_Domingo"
        cls.other_company_data = cls.setup_other_company(
            name="Otra Empresa SA", currency_id=cls.dop.id
        )
        cls.other_company = cls.other_company_data["company"]
        cls.usd = cls.setup_other_currency("USD", rates=[("2027-01-01", 1.0 / 60.0)])
        cls.tax_18 = cls.env["account.tax"].create(
            {
                "name": "Impuesto ventas 18%",
                "amount": 18.0,
                "amount_type": "percent",
                "type_tax_use": "sale",
                "company_id": cls.company.id,
            }
        )
        cls.payout_commission = cls.env.ref(
            "sale_commission_oca_target.commission_target_plan_payout"
        )
        # Users and agents
        groups = "base.group_user,sales_team.group_sale_salesman"
        cls.user_ana = new_test_user(
            cls.env,
            login="ana_target",
            name="Ana Pérez",
            groups=groups,
            company_id=cls.company.id,
            company_ids=[Command.set((cls.company | cls.other_company).ids)],
        )
        cls.user_luis = new_test_user(
            cls.env,
            login="luis_target",
            name="Luis Gómez",
            groups=groups,
            company_id=cls.company.id,
            company_ids=[Command.set((cls.company | cls.other_company).ids)],
        )
        cls.user_marta = new_test_user(
            cls.env,
            login="marta_target",
            name="Marta Díaz",
            groups=groups + ",commission_oca.group_commission_manager",
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.ana = cls.user_ana.partner_id
        cls.luis = cls.user_luis.partner_id
        cls.marta = cls.user_marta.partner_id
        agent_vals = {
            "agent": True,
            "agent_type": "agent",
            "commission_id": cls.payout_commission.id,
        }
        (cls.ana | cls.luis | cls.marta).write(agent_vals)
        cls.agencia = cls.env["res.partner"].create(
            dict(agent_vals, name="Agencia Norte", vat="199000001")
        )
        cls.team = cls.env["crm.team"].create(
            {
                "name": "Ventas Norte",
                "company_id": False,
                "user_id": cls.user_marta.id,
            }
        )
        cls.env["crm.team.member"].create(
            [
                {"crm_team_id": cls.team.id, "user_id": cls.user_ana.id},
                {"crm_team_id": cls.team.id, "user_id": cls.user_luis.id},
            ]
        )
        # Products
        Category = cls.env["product.category"]
        cls.categ_hardware = Category.create({"name": "Hardware"})
        cls.categ_accessories = Category.create(
            {"name": "Accessories", "parent_id": cls.categ_hardware.id}
        )
        cls.categ_services = Category.create({"name": "Services"})
        for categ in cls.categ_hardware | cls.categ_accessories | cls.categ_services:
            categ.write(
                {
                    "property_account_income_categ_id": cls.company_data[
                        "default_account_revenue"
                    ].id,
                    "property_account_expense_categ_id": cls.company_data[
                        "default_account_expense"
                    ].id,
                }
            )
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        cls.uom_dozen = cls.env.ref("uom.product_uom_dozen")
        cls.uom_dozen.active = True
        Product = cls.env["product.product"]
        product_vals = {
            "taxes_id": [Command.set(cls.tax_18.ids)],
            "uom_id": cls.uom_unit.id,
        }
        cls.widget_a = Product.create(
            dict(
                product_vals,
                name="Widget A",
                type="consu",
                categ_id=cls.categ_hardware.id,
                list_price=1000.0,
                standard_price=600.0,
            )
        )
        cls.cable_c = Product.create(
            dict(
                product_vals,
                name="Cable C",
                type="consu",
                categ_id=cls.categ_accessories.id,
                list_price=100.0,
                standard_price=40.0,
            )
        )
        cls.setup_b = Product.create(
            dict(
                product_vals,
                name="Setup B",
                type="service",
                categ_id=cls.categ_services.id,
                list_price=2000.0,
                standard_price=0.0,
            )
        )
        cls.cliente = cls.env["res.partner"].create(
            {"name": "Cliente Uno SRL", "vat": "199000002"}
        )
        cls.plan_pq = cls.create_plan_pq()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @classmethod
    def create_plan(cls, **vals):
        values = {
            "name": "Plan",
            "participant_kind": "agent",
            "credit_rule": "salesperson",
            "date_start": date(2027, 1, 1),
            "date_end": date(2027, 12, 31),
            "frequency": "quarterly",
            "full_payout": 30000.0,
        }
        values.update(vals)
        return cls.env["commission.target.plan"].create(values)

    @classmethod
    def set_targets(cls, plan, targets):
        for period, target in zip(
            plan.period_ids.sorted("date_start"), targets, strict=False
        ):
            period.target = target

    @classmethod
    def create_plan_pq(cls, participants=None, **vals):
        plan = cls.create_plan(name="PQ", **vals)
        cls.set_targets(plan, [1000000, 1000000, 1200000, 1500000])
        plan.write(
            {
                "measure_ids": [Command.create({"kind": "invoiced_amount"})],
                "level_ids": [Command.clear()]
                + [
                    Command.create({"completion": c, "payout_rate": p})
                    for c, p in ((0, 0), (50, 25), (100, 100), (150, 150))
                ],
                "participant_ids": [
                    Command.create({"agent_id": p.id})
                    for p in (participants or (cls.ana | cls.luis))
                ],
            }
        )
        return plan

    @classmethod
    def create_invoice(
        cls,
        invoice_date,
        lines,
        user=None,
        move_type="out_invoice",
        team=False,
        currency=None,
        company=None,
        post=True,
    ):
        """lines: list of (product, quantity, price_unit[, uom[, agents]])."""
        company = company or cls.company
        line_cmds = []
        for line in lines:
            product, qty, price = line[:3]
            uom = line[3] if len(line) > 3 and line[3] else product.uom_id
            vals = {
                "product_id": product.id,
                "quantity": qty,
                "price_unit": price,
                "product_uom_id": uom.id,
                "tax_ids": [Command.set(cls.tax_18.ids)]
                if company == cls.company
                else [Command.clear()],
            }
            line_cmds.append(Command.create(vals))
        move = (
            cls.env["account.move"]
            .with_company(company)
            .create(
                {
                    "move_type": move_type,
                    "partner_id": cls.cliente.id,
                    "invoice_date": invoice_date,
                    "date": invoice_date,
                    "invoice_user_id": user.id if user else False,
                    "currency_id": (currency or company.currency_id).id,
                    "company_id": company.id,
                    "invoice_line_ids": line_cmds,
                }
            )
        )
        move.team_id = team
        # Agents are set once the move exists: OCA recomputes the agents of
        # the lines from the customer while the move is being created.
        for move_line, line in zip(move.invoice_line_ids, lines, strict=True):
            if len(line) > 4:
                move_line.agent_ids = [Command.clear()] + [
                    Command.create(
                        {
                            "agent_id": agent.id,
                            "commission_id": cls.payout_commission.id,
                        }
                    )
                    for agent in line[4]
                ]
        if post:
            move.action_post()
        return move

    @classmethod
    def invoice_amount(cls, invoice_date, amount, user, move_type="out_invoice"):
        """An invoice of ``amount`` untaxed DOP: Widget A at 1,000 per unit."""
        return cls.create_invoice(
            invoice_date,
            [(cls.widget_a, amount / 1000.0, 1000.0)],
            user=user,
            move_type=move_type,
        )

    def result(self, plan, partner, label):
        return plan.result_ids.filtered(
            lambda r: r.participant_id.agent_id == partner and r.period_name == label
        )
