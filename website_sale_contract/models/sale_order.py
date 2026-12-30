# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models
from odoo.exceptions import ValidationError


class SaleOrder(models.Model):
    _inherit = "sale.order"

    def _website_contract_lines(self):
        return self.order_line.filtered(
            lambda line: not line.display_type and line.product_id.is_contract
        )

    def _website_contract_requires_token(self):
        """R42: a shop order whose cart holds a contract product whose template
        charges automatically must save the payment method."""
        self.ensure_one()
        if not self.website_id:
            return False
        return any(
            line.product_id.product_tmpl_id.with_company(
                self.company_id
            )._website_contract_charges_automatically()
            for line in self._website_contract_lines()
        )

    def _website_contracts(self):
        """R48: the contracts created from the order."""
        return self.order_line.contract_id

    # === Cart (R40, R41, R42) ===

    def _verify_updated_quantity(
        self, order_line, product_id, new_qty, uom_id, **kwargs
    ):
        """R40: refuse the contract products the shop cannot sell."""
        new_qty, warning = super()._verify_updated_quantity(
            order_line, product_id, new_qty, uom_id, **kwargs
        )
        if new_qty > 0:
            product = self.env["product.product"].browse(product_id)
            problem = product.product_tmpl_id._website_contract_cart_problem(
                self.website_id
            )
            if problem:
                return 0, problem
        return new_qty, warning

    def _check_cart_is_ready_to_be_paid(self):
        """R41: a cart with a contract product is paid by a signed-in customer."""
        res = super()._check_cart_is_ready_to_be_paid()
        if self._website_contract_lines() and (
            self.env.user._is_public() or self.partner_id.is_public
        ):
            raise ValidationError(
                self.env._("Please sign in to buy a contract product.")
            )
        return res

    def _allow_express_checkout(self):
        """R42: no express checkout for a cart with a contract product. Express
        checkout would also skip the sign-in of R41."""
        return super()._allow_express_checkout() and not self._website_contract_lines()

    # === Confirmation by the payment transaction (R43) ===

    def action_confirm(self):
        if self.env.context.get("website_sale_contract_payment"):
            orders = self.filtered("website_id")
            # R43 step 1: the contract starts on the day of confirmation, and
            # its end is recomputed from the term (product_contract's
            # _compute_contract_line_date_end).
            today = fields.Date.context_today(self)
            orders._website_contract_lines().filtered(
                lambda line: not line.contract_id
                and line.contract_start_date_method in (False, "manual")
            ).write({"date_start": today})
            # R43 step 2: product_contract creates the contracts when the
            # company option is on; a paid website order creates them anyway.
            orders.filtered(
                lambda order: order.state in ("draft", "sent")
                and not order.company_id.create_contract_at_sale_order_confirmation
            ).action_create_contract()
        return super().action_confirm()

    # === Order invoice (R46) ===

    def _force_lines_to_invoice_policy_order(self):
        """R46: Community's automatic invoice forces every line to be invoiced.
        Contract product lines of shop orders stay out of the order's invoice:
        their contract invoices them."""
        res = super()._force_lines_to_invoice_policy_order()
        self.filtered("website_id")._website_contract_lines().filtered(
            lambda line: line.state == "sale"
        ).write({"qty_to_invoice": 0.0})
        return res

    def _website_contract_report_error(self, contract, error):
        """R45: the first invoice of a contract could not be made. The order
        stays confirmed and the contract is kept; the salesperson is told."""
        self.ensure_one()
        reason = error.args[0] if getattr(error, "args", None) else error
        note = self.env._(
            "The first invoice of contract %(contract)s could not be made: "
            "%(error)s. The payment stays unreconciled until the contract is "
            "invoiced.",
            contract=contract.display_name,
            error=reason,
        )
        self.message_post(body=note)
        user = (
            self.user_id
            or self.team_id.user_id
            or self.env.ref("base.user_admin", raise_if_not_found=False)
            or self.env.user
        )
        self.activity_schedule(
            "mail.mail_activity_data_todo",
            summary=self.env._("Invoice the contract of a paid shop order"),
            note=note,
            user_id=user.id,
        )
