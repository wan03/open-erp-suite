# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data of specs/contract_recurring_revenue.md, acceptance tests 1-9.

All names, tax ids and amounts are the spec's fictional data.
"""

from datetime import date

from odoo import Command

D = date.fromisoformat


class RevenueDataMixin:
    """Builds the company, customers, products and contracts of the spec."""

    @classmethod
    def _setup_revenue_data(cls):
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.dop = cls.env.ref("base.DOP")
        cls.usd = cls.env.ref("base.USD")
        (cls.dop | cls.usd).active = True
        cls.country_do = cls.env.ref("base.do")
        cls.company = cls.env["res.company"].create(
            {
                "name": "Nube Caribe SRL",
                "currency_id": cls.dop.id,
                "country_id": cls.country_do.id,
                "vat": "199000013",
            }
        )
        Partner = cls.env["res.partner"]
        cls.alfa = Partner.create(cls._partner("Ferretería Alfa SRL", "199000021"))
        cls.beta = Partner.create(cls._partner("Clínica Beta SRL", "199000031"))
        cls.gamma = Partner.create(cls._partner("Colmado Gamma SRL", "199000048"))
        cls.delta = Partner.create(cls._partner("Delta Logística SRL", "199000056"))
        cls.epsilon = Partner.create(cls._partner("Hotel Épsilon SRL", "199000064"))
        cls.ana = Partner.create(
            dict(cls._partner("Ana Pérez", "00100000009"), is_company=False)
        )
        Product = cls.env["product.product"]
        cls.plan_basico = Product.create(cls._product("Plan Básico", 1500.0))
        cls.plan_pro = Product.create(cls._product("Plan Pro anual", 36000.0))
        cls.soporte = Product.create(cls._product("Soporte trimestral", 4500.0))
        cls.respaldo = Product.create(cls._product("Respaldo semanal", 700.0))

    @classmethod
    def _partner(cls, name, vat):
        return {
            "name": name,
            "vat": vat,
            "is_company": True,
            "country_id": cls.country_do.id,
        }

    @classmethod
    def _product(cls, name, price):
        return {"name": name, "type": "service", "list_price": price}

    @classmethod
    def _line(
        cls,
        product,
        start,
        end=None,
        qty=1.0,
        price=None,
        rule="monthly",
        interval=1,
        discount=0.0,
        **extra,
    ):
        vals = {
            "product_id": product.id,
            "name": product.name,
            "quantity": qty,
            "price_unit": product.list_price if price is None else price,
            "discount": discount,
            "recurring_rule_type": rule,
            "recurring_interval": interval,
            "recurring_invoicing_type": "pre-paid",
            "date_start": D(start),
            "recurring_next_date": D(start),
            "date_end": D(end) if end else False,
        }
        vals.update(extra)
        return vals

    @classmethod
    def _contract(
        cls, name, partner, lines, company=None, contract_type="sale", **extra
    ):
        vals = {
            "name": name,
            "partner_id": partner.id,
            "company_id": (company or cls.company).id,
            "contract_type": contract_type,
            "line_recurrence": True,
            "contract_line_ids": [Command.create(line) for line in lines],
        }
        vals.update(extra)
        return cls.env["contract.contract"].create(vals)

    @classmethod
    def _create_main_scenario(cls):
        """Contracts C1-C8 of acceptance test 2 (C9 has its own test, 6)."""
        basico, pro, soporte = cls.plan_basico, cls.plan_pro, cls.soporte
        cls.c1 = cls._contract(
            "C1", cls.alfa, [cls._line(basico, "2026-01-10", qty=2)]
        )
        cls.c2 = cls._contract(
            "C2",
            cls.beta,
            [
                cls._line(pro, "2026-01-01", "2026-02-28", rule="yearly"),
                cls._line(pro, "2026-03-01", price=48000.0, rule="yearly"),
            ],
        )
        cls.c3 = cls._contract(
            "C3", cls.gamma, [cls._line(basico, "2026-02-05", "2026-03-31")]
        )
        cls.c4 = cls._contract(
            "C4",
            cls.delta,
            [
                cls._line(soporte, "2026-01-20", "2026-02-14", rule="quarterly"),
                cls._line(soporte, "2026-02-15", rule="quarterly", discount=20.0),
            ],
        )
        cls.c5 = cls._contract(
            "C5",
            cls.ana,
            [
                cls._line(basico, "2026-01-05", "2026-01-31"),
                cls._line(basico, "2026-03-10"),
            ],
        )
        cls.c6 = cls._contract(
            "C6", cls.epsilon, [cls._line(basico, "2026-02-03", "2026-02-20")]
        )
        cls.c7 = cls._contract(
            "C7",
            cls.alfa,
            [cls._line(pro, "2026-01-01", rule="yearly", is_canceled=True)],
        )
        cls.c8 = cls._contract(
            "C8",
            cls.delta,
            [cls._line(basico, "2026-01-01", price=10000.0)],
            contract_type="purchase",
        )

    # Helpers to read the results ------------------------------------------

    def _rows(self, company=None, contracts=None):
        domain = [("company_id", "=", (company or self.company).id)]
        if contracts is not None:
            domain.append(("contract_id", "in", contracts.ids))
        return self.env["contract.revenue.month"].search(domain)

    def _row(self, contract, month):
        return self.env["contract.revenue.month"].search(
            [("contract_id", "=", contract.id), ("month", "=", D(month))]
        )

    def _summary(self, month, company=None):
        return self.env["contract.revenue.summary"].search(
            [
                ("company_id", "=", (company or self.company).id),
                ("month", "=", D(month)),
            ]
        )

    def _compute(self, as_of, company=None):
        (company or self.company)._contract_revenue_compute(D(as_of))
