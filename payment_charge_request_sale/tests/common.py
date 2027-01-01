# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Common data of specs/payment_charge_request.md for step 2 (quotations and
orders): the data of payment_charge_request's tests, plus quotation `S00010`
of acceptance test 5.

Nothing here depends on other installed modules: the quotation's prepayment,
validity and invoicing policy are set explicitly, Community's automatic
invoicing is set by each test, and a salesperson who confirms an order also
gets the manufacturing user group when manufacturing is installed (its order
confirmation reads bills of materials).
"""

from odoo import Command

from odoo.addons.payment_charge_request.tests.common import ChargeCommon

LANG = "es_DO"


class SaleChargeCommon(ChargeCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.module.module"]._load_module_terms(
            ["sale", "payment_charge_request_sale"], [LANG], overwrite=True
        )
        if "mrp.bom" in cls.env:
            group = cls.env.ref("mrp.group_mrp_user")
            for user in (cls.rosa, cls.luis, cls.marta, cls.ana):
                user.group_ids = [Command.link(group.id)]
        cls.mesa.invoice_policy = "order"
        cls.mesa.type = "service"
        cls.set_auto_invoice(False)

    @classmethod
    def set_auto_invoice(cls, value):
        cls.env["ir.config_parameter"].sudo().set_param(
            "sale.automatic_invoice", "True" if value else "False"
        )

    def create_order(
        self,
        partner=None,
        quantity=2,
        user=None,
        require_payment=True,
        prepayment=0.5,
        company=None,
        product=None,
        price=10000.0,
        taxes=None,
        validity="2027-01-31",
        pricelist=None,
    ):
        """Quotation `S00010` of acceptance test 5 by default: 2 x Mesa de
        comedor = 23,600.00 for Hotel Brisa SRL, online payment of 50 %."""
        company = company or self.company
        product = product or self.mesa
        taxes = self.itbis if taxes is None else taxes
        # The salesperson makes the quotation; tests then read it as
        # superuser (the framework's default user has no Sales rights).
        user = user or self.rosa
        order = (
            self.env["sale.order"]
            .with_user(user)
            .with_company(company)
            .create(
                {
                    "partner_id": (partner or self.brisa).id,
                    "company_id": company.id,
                    "user_id": user.id,
                    "require_payment": require_payment,
                    "prepayment_percent": prepayment,
                    "validity_date": validity,
                    **({"pricelist_id": pricelist.id} if pricelist else {}),
                    "order_line": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "product_uom_qty": quantity,
                                "price_unit": price,
                                "tax_ids": [Command.set(taxes.ids)],
                            }
                        )
                    ],
                }
            )
        )
        return order.sudo()

    def order_charge(self, order, amount=None, user=None, **values):
        """A charge made through the wizard from `order`."""
        if not order.company_id.charge_invoice_policy:
            self.set_policy("manual")
        wizard = self.wizard(order, user)
        if amount is not None:
            values["amount"] = amount
        if values:
            wizard.write(values)
        wizard.action_preview()
        wizard.action_create_link()
        return wizard.charge_id.sudo(False).with_user(self.env.user)

    def order_invoices(self, order):
        return order.sudo().invoice_ids.filtered(
            lambda move: move.move_type == "out_invoice"
        )

    @staticmethod
    def deduction_lines(invoice):
        """The lines of an invoice that deduct an earlier down payment."""
        return invoice.invoice_line_ids.filtered(
            lambda line: line.sale_line_ids.filtered("is_downpayment")
            and line.quantity < 0
        )
