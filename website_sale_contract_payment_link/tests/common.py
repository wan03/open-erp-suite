# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Shared data of specs/payment_btcpay_coins.md, acceptance tests 99, 100 and
105 (section 15.12, M8), on top of the shop data of `website_sale_contract`
(company Nube Caribe SRL in DOP, ITBIS 18 %, Ferretería Alfa SRL and its
portal user, the shop "Tienda Nube Caribe").

Contract template CT1 is monthly with "send a payment link with each invoice"
(R120). "Plan Enlace mensual" is a contract product of CT1, sold in the shop
like the other plans of the shared data: monthly, pre-paid, auto-renewed,
1,500.00 + ITBIS.

No payment provider is set up here: `payment_custom` and `payment_demo` are
not dependencies of this module. The tests that pay are in the test-only addon
`website_sale_contract_payment_link_demo_test` (spec section 15, Q8).

All names, RNCs and emails are fictional.
"""

from odoo.addons.website_sale_contract.tests.common import ShopContractCommon

LANG_ES = "es_ES"
# R134
LINK_TEXT_EN = "You will pay each period with a link that we will email to you."
LINK_TEXT_ES = "Pagará cada periodo con un enlace que le enviaremos por correo."
# website_sale_contract R39, shown for templates that charge automatically.
TOKEN_TEXT_EN = "Later invoices are charged to the payment method you save at checkout."


class ShopContractLinkCommon(ShopContractCommon):
    @classmethod
    def get_default_groups(cls):
        groups = super().get_default_groups()
        # Confirming an order looks for kits when mrp is installed; sale_mrp,
        # which lets salespeople read them, is an automatic bridge that CI
        # does not install.
        mrp_user = cls.env.ref("mrp.group_mrp_user", raise_if_not_found=False)
        return groups | mrp_user if mrp_user else groups

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["website_sale_contract", "website_sale_contract_payment_link"],
            [LANG_ES],
            overwrite=True,
        )
        cls.ct1 = cls.env["contract.template"].create(
            {
                "name": "CT1 mensual por enlace",
                "contract_type": "sale",
                "charge_by_link": True,
                "company_id": cls.company.id,
            }
        )
        cls.plan_enlace = cls._contract_product("Plan Enlace mensual", cls.ct1)

    def tokenization_required(self, order):
        """What the payment step asks (`payment` portal and `website_sale`
        `_get_payment_values`)."""
        return self.env["payment.provider"]._is_tokenization_required(
            sale_order_id=order.id
        )
