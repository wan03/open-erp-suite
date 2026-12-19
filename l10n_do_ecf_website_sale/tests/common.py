import re
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from odoo import Command, http
from odoo.http import root
from odoo.tests import HttpCase

from odoo.addons.l10n_do_ecf.tests.common import EcfCommon

STEP_URL = "/shop/fiscal_receipt"
_COMPOUND = re.compile(r"([a-z0-9]*)((?:[.#][\w-]+|\[[^\]]+\])*)")
_PART = re.compile(r"([.#])([\w-]+)|\[([\w-]+)(?:=([^\]]+))?\]")


def css(tree, selector):
    """Elements of `tree` matching a simple CSS selector: descendant
    combinators of tag, .class, #id, [attr] and [attr=value] (the CI image has
    no cssselect package)."""
    steps = []
    for compound in selector.split():
        tag, rest = _COMPOUND.fullmatch(compound).groups()
        conditions = []
        for dot, name, attr, value in _PART.findall(rest):
            if dot == ".":
                conditions.append(
                    f"contains(concat(' ', normalize-space(@class), ' '), ' {name} ')"
                )
            elif dot == "#":
                conditions.append(f"@id='{name}'")
            elif value:
                conditions.append(f"@{attr}='{value.strip(chr(39) + chr(34))}'")
            else:
                conditions.append(f"@{attr}")
        step = tag or "*"
        if conditions:
            step += "[" + " and ".join(conditions) + "]"
        steps.append(step)
    return tree.xpath(".//" + "//".join(steps))


SUBMIT_URL = "/shop/fiscal_receipt/submit"


class WebsiteSaleDoCommon(EcfCommon, HttpCase):
    """Data of the spec's acceptance tests (specs/website_storefront.md, "Acceptance
    tests"). Everything is fictional: the RNC 130000001 and the cédula 40299999991 are
    checksum-valid numbers made up for these tests."""

    @classmethod
    def get_default_groups(cls):
        # The test user also runs the shop: delivery methods, websites, orders.
        return (
            super().get_default_groups()
            | cls.quick_ref("sales_team.group_sale_manager")
            | cls.quick_ref("website.group_website_designer")
        )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        now = datetime.now()
        cls.company.l10n_do_ecf_certificate_id = cls._create_certificate(
            not_before=now - timedelta(days=1), not_after=now + timedelta(days=365)
        )
        cls.company.with_context(no_vat_validation=True).write(
            {
                "name": "Ejemplo Comercial SRL",
                "vat": "130000001",
                "phone": "+1 809 555 0100",
                "email": "ventas@ejemplo.test",
                "street": "Calle Ficticia 10",
                "city": "Santo Domingo",
                "state_id": cls.env.ref("base.state_DO_01").id,
            }
        )
        for code in ("31", "32", "34"):
            cls.create_range(code, 1, 1000, "2099-12-31")
        cls.country_do = cls.env.ref("base.do")
        cls.country_us = cls.env.ref("base.us")
        cls.dop = cls.env.ref("base.DOP")
        cls.usd = cls.env.ref("base.USD")
        cls.usd.active = True
        cls.env["res.lang"]._activate_lang("es_DO")
        cls.lang_en = cls.env.ref("base.lang_en")
        cls.lang_es_do = cls.env.ref("base.lang_es_DO")

        cls.website = cls.env["website"].create(
            {
                "name": "Tienda Ejemplo",
                "company_id": cls.company.id,
                "domain": cls.base_url(),
                "language_ids": [Command.set((cls.lang_en + cls.lang_es_do).ids)],
                "default_lang_id": cls.lang_en.id,
            }
        )
        cls.public_partner = cls.website.user_id.partner_id

        cls.company_us = cls.env["res.company"].create(
            {
                "name": "Example Inc",
                "country_id": cls.country_us.id,
                "currency_id": cls.usd.id,
            }
        )
        cls.website_us = cls.env["website"].create(
            {"name": "Example Shop", "company_id": cls.company_us.id}
        )

        cls.product_chair = cls._create_shop_product(
            "Silla Ejemplo", 1000.0, cls.tax_18, default_code="SE-1"
        )
        cls.product_table = cls._create_shop_product(
            "Mesa Grande", 300000.0, cls.tax_18
        )
        cls.product_consult = cls._create_shop_product(
            "Consulta", 0.0, cls.env["account.tax"], kind="service"
        )
        cls.product_tip = cls._create_shop_product(
            "Servicio de mesa", 100.0, cls.tax_tip, kind="service"
        )
        delivery_product = cls.env["product.product"].create(
            {"name": "Mensajería", "type": "service", "taxes_id": [Command.clear()]}
        )
        cls.carrier = cls.env["delivery.carrier"].create(
            {
                "name": "Mensajería",
                "delivery_type": "fixed",
                "fixed_price": 200.0,
                "product_id": delivery_product.id,
                "company_id": cls.company.id,
                "website_published": True,
            }
        )

    @classmethod
    def _create_shop_product(cls, name, price, taxes, kind="consu", **values):
        return cls.env["product.product"].create(
            {
                "name": name,
                "type": kind,
                "list_price": price,
                "taxes_id": [Command.set(taxes.ids)],
                "is_published": True,
                **values,
            }
        )

    @classmethod
    def _create_customer(cls, name, email, country=None, **values):
        country = country or cls.country_do
        vals = {
            "name": name,
            "email": email,
            "phone": "+1 809 555 0199",
            "street": "Calle Prueba 5",
            "city": "Santo Domingo",
            "zip": "10101",
            "country_id": country.id,
            "company_id": cls.company.id,
        }
        if country == cls.country_do:
            vals["state_id"] = cls.env.ref("base.state_DO_01").id
        else:
            vals.update(
                city="Springfield",
                zip="62701",
                state_id=cls.env.ref("base.state_us_14").id,
            )
        vals.update(values)
        return cls.env["res.partner"].create(vals)

    def _create_cart(self, partner, lines, website=None, carrier=True, **values):
        """A website cart that has passed the address step (R31)."""
        website = website or self.website
        order = self.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "website_id": website.id,
                "company_id": website.company_id.id,
                "order_line": [
                    Command.create({"product_id": product.id, "product_uom_qty": qty})
                    for product, qty in lines
                ],
                **values,
            }
        )
        if carrier and order._has_deliverable_products():
            order.set_delivery_line(self.carrier, self.carrier.fixed_price)
            order.carrier_id = self.carrier
        return order

    def _open_session(self, order, user=None):
        login = user.login if user else None
        session = self.authenticate(login, login)
        if order:
            session["sale_order_id"] = order.id
        root.session_store.save(session)
        return session

    def _get(self, url, **kwargs):
        kwargs.setdefault("allow_redirects", False)
        return self.url_open(url, **kwargs)

    def _submit(self, **data):
        data["csrf_token"] = http.Request.csrf_token(self)
        return self.url_open(SUBMIT_URL, data=data, allow_redirects=False)

    def assertRedirectsTo(self, response, path):
        self.assertIn(response.status_code, (301, 302, 303), response.text[:500])
        self.assertEqual(urlsplit(response.headers["Location"]).path, path)

    def _confirm_tax_credit(self, order, vat, name, user=None):
        self._open_session(order, user=user)
        response = self._submit(receipt_kind="31", credit_vat=vat, credit_name=name)
        self.assertRedirectsTo(response, "/shop/payment")
        return response

    @classmethod
    def _create_test_provider(cls):
        """Community's wire transfer (payment_custom, a dependency of website_sale)
        for Company DO: no gateway, no network call (standards/testing.md)."""
        provider = (
            cls.env.ref("payment.payment_provider_transfer")
            .sudo()
            .copy({"company_id": cls.company.id})
        )
        provider.write(
            {
                "state": "enabled",
                "is_published": True,
                "payment_method_ids": [
                    Command.set(
                        cls.env.ref("payment_custom.payment_method_wire_transfer").ids
                    )
                ],
            }
        )
        provider._transfer_ensure_pending_msg_is_set()
        return provider

    def _use_website(self, website):
        """Serve the test server's host name from `website`."""
        others = self.env["website"].search([]) - website
        others.write({"domain": False})
        # Flush first: both writes in one UPDATE can hit website_domain_unique
        # when another website held the URL and is updated after this one.
        others.flush_recordset(["domain"])
        website.domain = self.base_url()

    def _transaction_route(self, order, provider):
        return self.make_jsonrpc_request(
            f"/shop/payment/transaction/{order.id}",
            {
                "access_token": order._portal_ensure_token(),
                "provider_id": provider.id,
                "payment_method_id": provider.payment_method_ids[:1].id,
                "token_id": None,
                "amount": order.amount_total,
                "flow": "redirect",
                "tokenization_requested": False,
                "landing_route": "/shop/payment/validate",
                "is_validation": False,
                "csrf_token": http.Request.csrf_token(self),
            },
        )
