# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared set-up of specs/contract_recurring_revenue.md, acceptance tests 30-37
("C. Shop"), on top of the shared data of tests 10-23 (company Nube Caribe SRL
in DOP, ITBIS 18 %, Ferretería Alfa SRL).

No payment provider is set up here: `payment_demo` and `payment_custom` are not
dependencies of this module. The tests that pay are in the test-only addon
`website_sale_contract_demo_test`.

All names, RNCs and emails are fictional (RNCs in the 199... range).
"""

from urllib.parse import parse_qs, urlsplit

from odoo import Command
from odoo.http import root
from odoo.tests import new_test_user

from odoo.addons.contract_payment_token.tests.common import ContractChargeCommon


class ShopContractCommon(ContractChargeCommon):
    @classmethod
    def get_default_groups(cls):
        # The test user also sells: it makes and confirms the shop's orders.
        return super().get_default_groups() | cls.quick_ref(
            "sales_team.group_sale_manager"
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Sales setting "automatic invoice" on.
        cls.env["ir.config_parameter"].sudo().set_param("sale.automatic_invoice", True)
        cls.lang_en = cls.env.ref("base.lang_en")
        cls.env["res.lang"]._activate_lang("es_ES")
        cls.lang_es = cls.env["res.lang"]._lang_get("es_ES")
        cls.env["ir.module.module"]._load_module_terms(
            ["website_sale_contract"], ["es_ES"], overwrite=True
        )
        cls.website = cls.env["website"].create(
            {
                "name": "Tienda Nube Caribe",
                "company_id": cls.company.id,
                "language_ids": [Command.set((cls.lang_en + cls.lang_es).ids)],
                "default_lang_id": cls.lang_en.id,
                "account_on_checkout": "optional",
            }
        )
        cls.pricelist = cls.env["product.pricelist"].create(
            {
                "name": "Tienda DOP",
                "currency_id": cls.dop.id,
                "company_id": cls.company.id,
                "website_id": cls.website.id,
                "selectable": True,
                "sequence": 1,
            }
        )
        cls.template_online = cls.env["contract.template"].create(
            {
                "name": "Planes en línea",
                "contract_type": "sale",
                "charge_automatically": True,
                "company_id": cls.company.id,
            }
        )
        cls.template_no_charge = cls.env["contract.template"].create(
            {
                "name": "Planes sin cargo",
                "contract_type": "sale",
                "charge_automatically": False,
                "company_id": cls.company.id,
            }
        )
        cls.plan_mensual = cls._contract_product(
            "Plan Básico mensual", cls.template_online
        )
        cls.plan_flexible = cls._contract_product(
            "Plan Flexible", cls.template_no_charge
        )
        cls.router = cls.env["product.product"].create(
            {
                "name": "Router WiFi",
                "type": "consu",
                "list_price": 2000.0,
                "taxes_id": [Command.set(cls.itbis.ids)],
                "is_published": True,
            }
        )
        cls.country_do = cls.env.ref("base.do")
        cls.alfa.write(
            {
                "street": "Calle Ficticia 21",
                "city": "Santo Domingo",
                "zip": "10101",
                "country_id": cls.country_do.id,
                "state_id": cls.env.ref("base.state_DO_01").id,
                "phone": "+1 809 555 0121",
            }
        )
        company_vals = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
        }
        cls.alfa_portal = new_test_user(
            cls.env,
            login="alfa.portal",
            groups="base.group_portal",
            partner_id=cls.alfa.id,
            **company_vals,
        )
        cls.vendedor = new_test_user(
            cls.env,
            login="vendedor.web",
            name="Vendedor Web",
            email="ventas@nube.test",
            groups="sales_team.group_sale_salesman",
            **company_vals,
        )

    @classmethod
    def _contract_product(cls, name, template, **values):
        """A published contract product as in the shared set-up: monthly every 1,
        pre-paid, a term of 1 month, auto-renew every 1 month, start-date method
        manual, 1,500.00 with ITBIS."""
        product = cls.env["product.product"].create(
            {
                "name": name,
                "type": "service",
                "list_price": 1500.0,
                "taxes_id": [Command.set(cls.itbis.ids)],
                "is_published": True,
                "is_contract": True,
                "recurring_rule_type": "monthly",
                "recurring_interval": 1,
                "recurring_invoicing_type": "pre-paid",
                "recurrence_number": 1,
                "recurrence_interval": "monthly",
                "is_auto_renew": True,
                "auto_renew_interval": 1,
                "auto_renew_rule_type": "monthly",
                "contract_start_date_method": "manual",
                **values,
            }
        )
        product.product_tmpl_id.with_company(
            cls.company
        ).property_contract_template_id = template
        return product

    def _website_order(self, lines, partner=None, **values):
        """A cart of the shop, as the checkout leaves it before payment."""
        partner = partner or self.alfa
        return self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "website_id": self.website.id,
                "company_id": self.company.id,
                "user_id": self.vendedor.id,
                "order_line": [
                    Command.create({"product_id": product.id, "product_uom_qty": qty})
                    for product, qty in lines
                ],
                **values,
            }
        )

    def contracts(self, order):
        return order.order_line.contract_id

    # --------------------------------------------------------- HTTP helpers
    # (for the test classes that also inherit HttpCase)

    def _use_website(self, website=None):
        """Serve the test server's host name from the shop's website."""
        website = website or self.website
        others = self.env["website"].search([]) - website
        others.write({"domain": False})
        others.flush_recordset(["domain"])
        website.domain = self.base_url()

    def _open_session(self, order=None, user=None, **values):
        login = user.login if user else None
        session = self.authenticate(login, login)
        if order:
            session["sale_order_id"] = order.id
        session.update(values)
        root.session_store.save(session)
        return session

    def _get(self, url, **kwargs):
        kwargs.setdefault("allow_redirects", False)
        return self.url_open(url, **kwargs)

    def assertRedirectsTo(self, response, path, **query):
        self.assertIn(response.status_code, (301, 302, 303), response.text[:500])
        location = urlsplit(response.headers["Location"])
        self.assertEqual(location.path, path)
        params = parse_qs(location.query)
        for key, value in query.items():
            self.assertEqual(params.get(key), [value])
