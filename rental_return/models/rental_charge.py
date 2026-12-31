# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare
from odoo.tools.misc import formatLang

MANAGER_GROUP = "rental_return.group_rental_charge_manager"


class RentalCharge(models.Model):
    """R22: an amount the customer owes for a rental beyond the order."""

    _name = "rental.charge"
    _description = "Rental charge"
    _inherit = ["mail.thread"]
    _order = "id desc"
    _rec_name = "description"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company",
        related="rental_id.company_id",
        store=True,
        index=True,
        precompute=True,
    )
    rental_id = fields.Many2one(
        "sale.rental",
        required=True,
        index=True,
        ondelete="restrict",
        check_company=True,
    )
    order_id = fields.Many2one(
        "sale.order",
        string="Order",
        related="rental_id.start_order_id",
        store=True,
        index=True,
        precompute=True,
    )
    partner_id = fields.Many2one(
        "res.partner",
        string="Customer",
        compute="_compute_partner_currency",
        store=True,
        precompute=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        compute="_compute_partner_currency",
        store=True,
        precompute=True,
    )
    kind = fields.Selection(
        [
            ("late", "Late return"),
            ("damage", "Damage"),
            ("loss", "Loss"),
            ("other", "Other"),
        ],
        required=True,
        default="other",
        tracking=True,
    )
    quantity = fields.Float(string="Items", digits="Product Unit", default=1.0)
    description = fields.Char(required=True, tracking=True)
    amount_computed = fields.Monetary(string="Computed amount", readonly=True)
    amount = fields.Monetary(tracking=True, help="The amount that will be invoiced.")
    amount_original = fields.Monetary(
        string="Original amount",
        readonly=True,
        help="The amount before the first waiver or reduction.",
    )
    state = fields.Selection(
        [
            ("draft", "To review"),
            ("confirmed", "Confirmed"),
            ("invoiced", "Invoiced"),
            ("waived", "Waived"),
        ],
        default="draft",
        required=True,
        readonly=True,
        tracking=True,
    )
    picking_id = fields.Many2one(
        "stock.picking",
        string="Return transfer",
        readonly=True,
        index="btree_not_null",
        help="The return event that created the charge.",
    )
    loss_id = fields.Many2one(
        "rental.loss",
        string="Loss declaration",
        readonly=True,
        index="btree_not_null",
    )
    details = fields.Text(string="Computation details", readonly=True)
    tax_treatment = fields.Selection(
        [
            ("additional_rent", "Additional rent"),
            ("service", "Service"),
            ("sale_of_goods", "Sale of the item"),
            ("compensation", "Compensation"),
        ],
        readonly=True,
        help="The legal setting the charge was created under.",
    )
    tax_ids = fields.Many2many(
        "account.tax",
        string="Taxes",
        readonly=True,
        check_company=True,
        help="The taxes of the treatment, before the fiscal position.",
    )
    product_id = fields.Many2one(
        "product.product",
        string="Invoiced product",
        readonly=True,
        check_company=True,
    )
    invoice_line_id = fields.Many2one(
        "account.move.line",
        string="Invoice line",
        readonly=True,
        copy=False,
        ondelete="set null",
        index="btree_not_null",
    )
    invoice_id = fields.Many2one(
        "account.move",
        string="Invoice",
        related="invoice_line_id.move_id",
        store=True,
    )
    waive_category = fields.Selection(
        [
            ("extension", "Extension agreed"),
            ("goodwill", "Commercial gesture"),
            ("our_fault", "Our error or responsibility"),
            ("other", "Other"),
        ],
        string="Waiver category",
        readonly=True,
    )
    waive_reason = fields.Text(string="Waiver reason", readonly=True)
    waived_by_id = fields.Many2one("res.users", string="Waived by", readonly=True)
    waived_at = fields.Datetime(string="Waived at", readonly=True)

    @api.depends("rental_id.start_order_id")
    def _compute_partner_currency(self):
        for charge in self:
            order = charge.rental_id.start_order_id
            charge.partner_id = order.partner_invoice_id
            charge.currency_id = order.currency_id or charge.company_id.currency_id

    # ------------------------------------------------------------------
    # Rights
    # ------------------------------------------------------------------

    def _rental_is_manager(self):
        return self.env.su or self.env.user.has_group(MANAGER_GROUP)

    def _rental_check_manager(self):
        if not self._rental_is_manager():
            raise AccessError(
                self.env._(
                    "Only a charges and deposits manager of rentals can do this."
                )
            )

    # ------------------------------------------------------------------
    # Creation (R22)
    # ------------------------------------------------------------------

    @api.model
    def _rental_tax_snapshot(self, rental, kind, treatment):
        """R26, R32: the product and taxes of a new charge, under the
        treatment of its legal setting."""
        company = rental.company_id
        products = {
            "late": company.rental_charge_product_late_id,
            "damage": company.rental_charge_product_damage_id,
            "loss": company.rental_charge_product_loss_id,
            "other": company.rental_charge_product_other_id,
        }
        product = products[kind]
        if kind == "loss" and treatment == "sale_of_goods":
            product = rental.rented_product_id
        if treatment == "compensation":
            taxes = company.rental_compensation_tax_id
        elif kind == "late" and treatment == "additional_rent":
            taxes = rental.start_order_line_id.product_id.taxes_id
        else:
            taxes = product.taxes_id
        taxes = taxes.filtered_domain(
            self.env["account.tax"]._check_company_domain(company)
        )
        return {
            "product_id": product.id,
            "tax_ids": [Command.set(taxes.ids)],
            "tax_treatment": treatment or False,
        }

    @api.model
    def _rental_create_charge(
        self,
        rental,
        kind,
        quantity,
        amount,
        description,
        extra_vals=None,
        treatment=None,
    ):
        """Create a charge "To review" for ``rental`` (R22). A computed
        amount of 0 creates no charge. ``treatment`` is the legal setting
        already checked by the caller (R30); it is checked here otherwise."""
        currency = rental.start_order_id.currency_id or rental.company_id.currency_id
        if currency.is_zero(amount or 0.0):
            return self.browse()
        if treatment is None:
            treatment = rental.company_id._rental_charge_treatment(kind)
        vals = {
            "rental_id": rental.id,
            "kind": kind,
            "quantity": quantity,
            "description": description,
            "amount_computed": amount,
            "amount": amount,
            **self._rental_tax_snapshot(rental, kind, treatment),
            **(extra_vals or {}),
        }
        return self.create(vals)

    @api.model_create_multi
    def create(self, vals_list):
        is_manager = self._rental_is_manager()
        for vals in vals_list:
            if not is_manager or vals.get("state") not in ("draft", "waived"):
                # R22: always "To review" (R77: a manager may create it waived)
                vals["state"] = "draft"
            if "amount" in vals and "amount_computed" not in vals:
                vals["amount_computed"] = vals["amount"]
            if vals.get("kind", "other") == "other" and "product_id" not in vals:
                rental = self.env["sale.rental"].browse(vals.get("rental_id"))
                if rental:
                    vals.update(self._rental_tax_snapshot(rental, "other", False))
        charges = super().create(vals_list)
        # R23: late-return charges confirmed at once when the company says so
        charges.filtered(
            lambda c: c.kind == "late"
            and c.state == "draft"
            and c.company_id.rental_late_fee_auto_confirm
        ).sudo().write({"state": "confirmed"})
        return charges

    def write(self, vals):
        if not self.env.su and not self.env.context.get("rental_charge_internal"):
            self._rental_check_manager()
            if {"amount", "description", "quantity"} & set(vals) and any(
                charge.state != "draft" for charge in self
            ):
                raise UserError(self.env._("Only charges to review can be edited."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.env.su:
            return
        self._rental_check_manager()
        if any(charge.state != "draft" for charge in self):
            raise UserError(self.env._("Only charges to review can be deleted."))

    # ------------------------------------------------------------------
    # Review and waiver (R23, R24)
    # ------------------------------------------------------------------

    def action_confirm(self):
        self._rental_check_manager()
        if any(charge.state != "draft" for charge in self):
            raise UserError(self.env._("Only charges to review can be confirmed."))
        self.with_context(rental_charge_internal=True).write({"state": "confirmed"})
        return True

    def action_waive(self):
        self._rental_check_manager()
        self.ensure_one()
        self._rental_check_waivable()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Waive"),
            "res_model": "rental.charge.waive.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_charge_id": self.id},
        }

    def _rental_check_waivable(self):
        for charge in self:
            if charge.state not in ("draft", "confirmed"):
                raise UserError(
                    self.env._(
                        "A charge already invoiced or waived cannot be waived: "
                        "credit its invoice instead."
                    )
                )

    def _rental_waive(self, mode, category, reason, new_amount=0.0):
        """R24: full waiver or reduction, logged on the charge and in the
        order's chatter."""
        self._rental_check_manager()
        self._rental_check_waivable()
        reason = (reason or "").strip()
        if len(reason) < 10:
            raise UserError(self.env._("The reason must have at least 10 characters."))
        if not category:
            raise UserError(self.env._("Choose a reason category."))
        for charge in self:
            old = charge.amount
            if mode == "reduce":
                if (
                    float_compare(
                        new_amount,
                        0.0,
                        precision_rounding=charge.currency_id.rounding,
                    )
                    < 0
                    or float_compare(
                        new_amount,
                        old,
                        precision_rounding=charge.currency_id.rounding,
                    )
                    >= 0
                ):
                    raise UserError(
                        self.env._(
                            "The new amount must be at least 0 and below the "
                            "current amount."
                        )
                    )
                new = new_amount
                vals = {"amount": new}
            else:
                new = 0.0
                vals = {"amount": 0.0, "state": "waived"}
            vals.update(
                {
                    "amount_original": charge.amount_original or old,
                    "waive_category": category,
                    "waive_reason": reason,
                    "waived_by_id": self.env.uid,
                    "waived_at": fields.Datetime.now(),
                }
            )
            charge.with_context(rental_charge_internal=True).sudo().write(vals)
            kind = dict(charge._fields["kind"]._description_selection(self.env))[
                charge.kind
            ]
            order = charge.sudo().order_id
            order.message_post(
                body=self.env._(
                    "Charge %(kind)s of %(order)s waived by %(user)s: "
                    "%(old)s → %(new)s. Reason: %(reason)s",
                    kind=kind,
                    order=order.name,
                    user=self.env.user.name,
                    old=formatLang(self.env, old, currency_obj=charge.currency_id),
                    new=formatLang(self.env, new, currency_obj=charge.currency_id),
                    reason=reason,
                )
            )
        return True

    # ------------------------------------------------------------------
    # Charge invoices (R25)
    # ------------------------------------------------------------------

    def _rental_check_invoice_rights(self):
        self._rental_check_manager()
        if not self.env.su and not self.env.user.has_group(
            "account.group_account_invoice"
        ):
            raise AccessError(
                self.env._(
                    "Making a charge invoice needs the rights to create invoices."
                )
            )

    def _rental_to_invoice(self):
        return self.filtered(
            lambda c: c.state == "confirmed"
            and not c.invoice_line_id
            and float_compare(c.amount, 0.0, precision_rounding=c.currency_id.rounding)
            > 0
        )

    def action_invoice(self):
        """R25: one draft invoice per order from the confirmed charges."""
        self._rental_check_invoice_rights()
        charges = self._rental_to_invoice()
        if not charges:
            raise UserError(self.env._("There are no confirmed charges to invoice."))
        moves = charges.sudo()._rental_create_invoices()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "account.action_move_out_invoice_type"
        )
        if len(moves) == 1:
            action.update(
                {
                    "views": [(False, "form")],
                    "view_mode": "form",
                    "res_id": moves.id,
                }
            )
        else:
            action["domain"] = [("id", "in", moves.ids)]
        return action

    def _rental_create_invoices(self):
        moves = self.env["account.move"]
        for order in self.order_id:
            charges = self.filtered(lambda c, o=order: c.order_id == o).sorted("id")
            company = order.company_id
            fiscal_position = order.fiscal_position_id
            Move = (
                self.env["account.move"]
                .with_company(company)
                .with_context(default_move_type="out_invoice")
            )
            lines = []
            for charge in charges:
                taxes = fiscal_position.map_tax(charge.tax_ids)
                lines.append(
                    Command.create(
                        {
                            "product_id": charge.product_id.id,
                            "name": charge.description,
                            "quantity": 1.0,
                            "price_unit": charge.amount,
                            "tax_ids": [Command.set(taxes.ids)],
                        }
                    )
                )
            move = Move.create(
                {
                    "move_type": "out_invoice",
                    "company_id": company.id,
                    "partner_id": order.partner_invoice_id.id,
                    "partner_shipping_id": order.partner_shipping_id.id,
                    "currency_id": order.currency_id.id,
                    "invoice_payment_term_id": order.payment_term_id.id,
                    "fiscal_position_id": fiscal_position.id,
                    "invoice_origin": order.name,
                    "ref": self.env._("Rental charges %(order)s", order=order.name),
                    "invoice_user_id": order.user_id.id,
                    "team_id": order.team_id.id,
                    "rental_charge_order_id": order.id,
                    "invoice_line_ids": lines,
                }
            )
            invoice_lines = move.invoice_line_ids.sorted("id")
            for charge, line in zip(charges, invoice_lines, strict=True):
                charge.with_context(rental_charge_internal=True).write(
                    {"invoice_line_id": line.id}
                )
            moves |= move
        return moves

    def _rental_sync_invoice_state(self):
        """R25: "Invoiced" while the invoice is posted, "Confirmed" when it
        is cancelled or deleted."""
        for charge in self.sudo().with_context(rental_charge_internal=True):
            move = charge.invoice_line_id.move_id
            if move.state == "posted":
                if charge.state == "confirmed":
                    charge.state = "invoiced"
            elif charge.state == "invoiced":
                charge.state = "confirmed"
            if move.state == "cancel":
                charge.invoice_line_id = False
