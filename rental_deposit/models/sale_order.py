# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain
from odoo.tools import float_compare, float_is_zero
from odoo.tools.misc import formatLang

from .res_company import DEPOSIT_DUE, DEPOSIT_MODES

MANAGER_GROUP = "rental_return.group_rental_charge_manager"
DEPOSIT_FIELDS = (
    "rental_deposit_mode",
    "rental_deposit_fixed",
    "rental_deposit_percent",
)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # R85
    rental_deposit_applies = fields.Boolean(
        compute="_compute_rental_deposit_applies",
        help="Technical: a rental order with at least one new-rental line.",
    )
    # R87
    rental_deposit_mode = fields.Selection(
        DEPOSIT_MODES,
        string="Deposit mode",
        compute="_compute_rental_deposit_mode",
        store=True,
        readonly=False,
        precompute=True,
        tracking=True,
    )
    rental_deposit_mode_reason = fields.Char(
        string="Reason for no deposit",
        compute="_compute_rental_deposit_mode",
        store=True,
        readonly=False,
        precompute=True,
    )
    rental_deposit_fixed = fields.Monetary(string="Deposit amount")
    rental_deposit_percent = fields.Float(string="Deposit percent", digits=(16, 2))
    rental_deposit_required = fields.Monetary(
        string="Security deposit",
        compute="_compute_rental_deposit_required",
        store=True,
        help="Refundable security deposit asked for this order. It is not "
        "part of the order's total.",
    )
    # R88
    rental_deposit_due = fields.Selection(
        DEPOSIT_DUE,
        string="Deposit collection",
        compute="_compute_rental_deposit_due",
        store=True,
        readonly=False,
        precompute=True,
    )
    rental_deposit_override_user_id = fields.Many2one(
        "res.users", string="Handed over without deposit by", readonly=True, copy=False
    )
    rental_deposit_override_date = fields.Datetime(
        string="Handed over without deposit on", readonly=True, copy=False
    )
    rental_deposit_override_reason = fields.Char(
        string="Reason for handing over without deposit", readonly=True, copy=False
    )
    # R89
    rental_deposit_id = fields.Many2one(
        "rental.deposit", string="Deposit record", readonly=True, copy=False
    )
    rental_deposit_state = fields.Selection(
        related="rental_deposit_id.state", string="Deposit status"
    )
    rental_deposit_received = fields.Monetary(
        related="rental_deposit_id.amount_received", string="Deposit received"
    )
    rental_deposit_outstanding = fields.Monetary(
        related="rental_deposit_id.amount_outstanding", string="Deposit outstanding"
    )
    rental_deposit_held = fields.Monetary(
        related="rental_deposit_id.amount_held", string="Deposit held"
    )
    rental_deposit_warning = fields.Char(compute="_compute_rental_deposit_warning")
    rental_has_pending_items = fields.Boolean(
        string="Items still out",
        compute="_compute_rental_has_pending_items",
        search="_search_rental_has_pending_items",
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    def _rental_deposit_lines(self):
        """R85, R86: the order's new-rental lines."""
        self.ensure_one()
        return self.order_line.filtered(
            lambda line: line.rental_type == "new_rental" and not line.display_type
        )

    @api.depends("is_rental_order", "order_line.rental_type")
    def _compute_rental_deposit_applies(self):
        for order in self:
            order.rental_deposit_applies = bool(
                order.is_rental_order and order._rental_deposit_lines()
            )

    def _compute_rental_has_pending_items(self):
        for order in self:
            order.rental_has_pending_items = any(
                rental.qty_pending > 0 for rental in order._rental_return_rentals()
            )

    def _search_rental_has_pending_items(self, operator, value):
        """R110: "To settle" lists deposits whose items are all back."""
        if operator != "in":
            return NotImplemented
        rentals = self.env["sale.rental"].search([("qty_pending", ">", 0)])
        domain = Domain("id", "in", rentals.start_order_id.ids)
        return domain if True in value else ~domain

    @api.depends("partner_id", "company_id")
    def _compute_rental_deposit_mode(self):
        """R87: the company's default mode, or none for an exempt customer."""
        for order in self:
            company = order.company_id or self.env.company
            partner = order.partner_id.with_company(company)
            exempt = partner if partner.rental_no_deposit else False
            if not exempt and partner.commercial_partner_id.rental_no_deposit:
                exempt = partner.commercial_partner_id
            if exempt:
                order.rental_deposit_mode = "none"
                order.rental_deposit_mode_reason = exempt.rental_no_deposit_reason
            else:
                order.rental_deposit_mode = company.rental_deposit_mode_default
                order.rental_deposit_mode_reason = False

    @api.depends("company_id")
    def _compute_rental_deposit_due(self):
        for order in self:
            company = order.company_id or self.env.company
            order.rental_deposit_due = company.rental_deposit_due_default

    def _rental_deposit_convert(self, amount):
        """R8: an amount of the company's currency in the order's currency,
        at the order's date, not rounded."""
        self.ensure_one()
        company = self.company_id or self.env.company
        currency = self.currency_id or company.currency_id
        return company.currency_id._convert(
            amount,
            currency,
            company,
            fields.Date.to_date(self.date_order) or fields.Date.context_today(self),
            round=False,
        )

    def _rental_deposit_line_amount(self, line):
        """R86: the deposit of one new-rental line, from the rule of its
        rented product, in the order's currency (not rounded)."""
        self.ensure_one()
        company = self.company_id or self.env.company
        rented = line.product_id.rented_product_id
        if not rented:
            return 0.0
        template = rented.product_tmpl_id.with_company(company)
        kind = template.rental_deposit_type or "none"
        value = template.rental_deposit_value
        qty = line.rental_qty or 0.0
        if kind == "fixed":
            return self._rental_deposit_convert(value * qty)
        if kind == "percent_rental":
            return value / 100.0 * line.price_subtotal
        if kind == "percent_value":
            return self._rental_deposit_convert(
                value / 100.0 * template.rental_replacement_value * qty
            )
        return 0.0

    @api.depends(
        "is_rental_order",
        "order_line.rental_type",
        "order_line.rental_qty",
        "order_line.price_subtotal",
        "order_line.product_id",
        "rental_deposit_mode",
        "rental_deposit_fixed",
        "rental_deposit_percent",
        "currency_id",
        "company_id",
        "date_order",
    )
    def _compute_rental_deposit_required(self):
        """R86, R87, R8: the required deposit, in the order's currency,
        rounded half up."""
        for order in self:
            amount = 0.0
            lines = order._rental_deposit_lines() if order.is_rental_order else False
            if lines:
                mode = order.rental_deposit_mode or "products"
                if mode == "products":
                    amount = sum(
                        order._rental_deposit_line_amount(line) for line in lines
                    )
                elif mode == "fixed":
                    amount = order.rental_deposit_fixed
                elif mode == "percent":
                    amount = (
                        order.rental_deposit_percent
                        / 100.0
                        * sum(lines.mapped("price_subtotal"))
                    )
            currency = order.currency_id or order.company_id.currency_id
            order.rental_deposit_required = (
                currency.round(max(amount, 0.0)) if currency else max(amount, 0.0)
            )

    @api.depends(
        "state",
        "rental_deposit_due",
        "rental_deposit_id.amount_outstanding",
        "rental_deposit_id.amount_held",
    )
    def _compute_rental_deposit_warning(self):
        """R88 (no block), R106: the banners of the order."""
        for order in self:
            deposit = order.rental_deposit_id
            text = False
            if deposit and order.state == "cancel" and deposit.amount_held > 0:
                text = self.env._(
                    "Deposit still to be returned: %(amount)s",
                    amount=formatLang(
                        self.env, deposit.amount_held, currency_obj=deposit.currency_id
                    ),
                )
            elif (
                deposit
                and order.state == "sale"
                and order.rental_deposit_due == "no_block"
                and deposit.amount_outstanding > 0
            ):
                text = self.env._(
                    "Deposit not collected yet: %(amount)s",
                    amount=formatLang(
                        self.env,
                        deposit.amount_outstanding,
                        currency_obj=deposit.currency_id,
                    ),
                )
            order.rental_deposit_warning = text

    @api.constrains("rental_deposit_mode", "rental_deposit_mode_reason")
    def _check_rental_deposit_mode_reason(self):
        for order in self:
            if (
                order.is_rental_order
                and order.rental_deposit_mode == "none"
                and not (order.rental_deposit_mode_reason or "").strip()
            ):
                raise ValidationError(
                    self.env._("Give the reason why this order has no deposit.")
                )

    @api.constrains("rental_deposit_fixed", "rental_deposit_percent")
    def _check_rental_deposit_values(self):
        for order in self:
            if order.rental_deposit_fixed < 0 or order.rental_deposit_percent < 0:
                raise ValidationError(self.env._("A deposit cannot be negative."))
            if order.rental_deposit_percent > 1000:
                raise ValidationError(
                    self.env._("The deposit percent cannot be above 1000.")
                )

    # ------------------------------------------------------------------
    # Rights (R5, R87)
    # ------------------------------------------------------------------

    def _rental_deposit_is_manager(self):
        return self.env.su or self.env.user.has_group(MANAGER_GROUP)

    def _rental_deposit_partner_exempt(self, partner_id=None, company_id=None):
        self.ensure_one()
        company = (
            self.env["res.company"].browse(company_id)
            if company_id
            else self.company_id or self.env.company
        )
        partner = (
            self.env["res.partner"].browse(partner_id)
            if partner_id
            else self.partner_id
        ).with_company(company)
        return bool(
            partner.rental_no_deposit or partner.commercial_partner_id.rental_no_deposit
        )

    def _rental_deposit_check_rights(self, vals):
        """R87: only a manager chooses no deposit (unless the customer is
        exempt) or changes the deposit of a confirmed order."""
        if self._rental_deposit_is_manager():
            return
        for order in self:
            if (
                vals.get("rental_deposit_mode") == "none"
                and order.rental_deposit_mode != "none"
                and not order._rental_deposit_partner_exempt(
                    vals.get("partner_id"), vals.get("company_id")
                )
            ):
                raise AccessError(
                    self.env._(
                        "Only a charges and deposits manager of rentals can "
                        "choose no deposit."
                    )
                )
            if order.state == "sale" and any(
                fname in vals
                and order._fields[fname].convert_to_cache(vals[fname], order)
                != order._fields[fname].convert_to_cache(order[fname], order)
                for fname in DEPOSIT_FIELDS
            ):
                raise AccessError(
                    self.env._(
                        "Only a charges and deposits manager of rentals can "
                        "change the deposit of a confirmed order."
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        if not self._rental_deposit_is_manager():
            for vals in vals_list:
                if vals.get("rental_deposit_mode") == "none":
                    order = self.new({"partner_id": vals.get("partner_id")})
                    if not order._rental_deposit_partner_exempt(
                        vals.get("partner_id"), vals.get("company_id")
                    ):
                        raise AccessError(
                            self.env._(
                                "Only a charges and deposits manager of rentals "
                                "can choose no deposit."
                            )
                        )
        orders = super().create(vals_list)
        orders._rental_deposit_log_none()
        return orders

    def write(self, vals):
        if set(vals) & set(DEPOSIT_FIELDS):
            self._rental_deposit_check_rights(vals)
            before = {order: order.rental_deposit_mode for order in self}
        else:
            before = {}
        res = super().write(vals)
        if before:
            self.filtered(
                lambda o: o.rental_deposit_mode == "none" and before[o] != "none"
            )._rental_deposit_log_none()
        if set(vals) & {*DEPOSIT_FIELDS, "order_line", "partner_id", "pricelist_id"}:
            self._rental_deposit_after_change()
        return res

    def _rental_deposit_log_none(self):
        """R87: choosing no deposit is logged with its reason."""
        for order in self.filtered(
            lambda o: o.is_rental_order and o.rental_deposit_mode == "none"
        ):
            order.message_post(
                body=self.env._(
                    "No security deposit for this order (%(user)s). Reason: "
                    "%(reason)s",
                    user=self.env.user.name,
                    reason=order.rental_deposit_mode_reason,
                )
            )

    # ------------------------------------------------------------------
    # The deposit record (R89, R93)
    # ------------------------------------------------------------------

    def _rental_deposit_needed(self):
        self.ensure_one()
        return bool(
            self.rental_deposit_applies
            and self.rental_deposit_mode != "none"
            and self.rental_deposit_required > 0
        )

    def _rental_deposit_ensure(self):
        """R89: create and request the deposit of each order that needs one.
        R30: this needs the legal setting L1."""
        Deposit = self.env["rental.deposit"].sudo()
        for order in self:
            deposit = order.rental_deposit_id
            if not deposit and order._rental_deposit_needed():
                order.company_id._rental_check_legal_setting("deposit")
                deposit = Deposit.create({"order_id": order.id})
                order.sudo().rental_deposit_id = deposit
            if deposit and deposit.state == "draft":
                deposit.sudo()._rental_deposit_request()

    def _rental_deposit_after_change(self):
        """R89, R97: a change of a requested order updates its deposit."""
        for order in self:
            if order.state == "sale" and order.is_rental_order:
                order._rental_deposit_ensure()
            deposit = order.rental_deposit_id
            if deposit and deposit.state not in ("draft", "settled", "cancel"):
                deposit.sudo()._rental_deposit_sync_invoices()

    def _rental_deposit_blocking(self):
        """R88: the outstanding deposit that blocks the order, or 0.0."""
        self.ensure_one()
        if (
            not self.rental_deposit_applies
            or self.rental_deposit_due == "no_block"
            or self.rental_deposit_override_date
            or not self._rental_deposit_needed()
        ):
            return 0.0
        deposit = self.rental_deposit_id
        currency = self.currency_id
        if not deposit:
            return self.rental_deposit_required
        if deposit.state in ("settled", "cancel"):
            return 0.0
        if deposit.state == "draft":
            return self.rental_deposit_required
        outstanding = deposit.amount_outstanding
        if float_is_zero(outstanding, precision_rounding=currency.rounding):
            return 0.0
        return outstanding

    def _rental_deposit_block_message(self, amount):
        self.ensure_one()
        return self.env._(
            "The security deposit of order %(order)s has not been fully "
            "collected (outstanding: %(amount)s). Register it or ask a manager "
            "to authorise the handover without a deposit.",
            order=self.name,
            amount=formatLang(self.env, amount, currency_obj=self.currency_id),
        )

    def action_confirm(self):
        """R93: under "before confirmation", the deposit must be received
        first. R89: confirming creates and requests the deposit."""
        for order in self:
            if order.rental_deposit_due != "before_confirmation":
                continue
            amount = order._rental_deposit_blocking()
            if amount:
                raise UserError(order._rental_deposit_block_message(amount))
        res = super().action_confirm()
        self.filtered(lambda o: o.state == "sale")._rental_deposit_ensure()
        return res

    def action_quotation_sent(self):
        res = super().action_quotation_sent()
        self._rental_deposit_on_sent()
        return res

    def message_post(self, **kwargs):
        sent = (
            self.filtered(lambda o: o.state == "draft")
            if self.env.context.get("mark_so_as_sent")
            else self.browse()
        )
        res = super().message_post(**kwargs)
        sent.filtered(lambda o: o.state == "sent")._rental_deposit_on_sent()
        return res

    def _rental_deposit_on_sent(self):
        """R89: sending a quotation requests the deposit under "before
        confirmation"."""
        self.filtered(
            lambda o: o.rental_deposit_due == "before_confirmation"
        )._rental_deposit_ensure()

    def action_rental_deposit_request(self):
        """R89: "Request deposit" on a quotation."""
        for order in self:
            if not order._rental_deposit_needed():
                raise UserError(
                    self.env._("Order %(order)s needs no deposit.", order=order.name)
                )
        self._rental_deposit_ensure()
        return self.action_view_rental_deposit() if len(self) == 1 else True

    def action_rental_deposit_override(self):
        """R88: a manager hands the items over without the deposit."""
        self.ensure_one()
        if not self._rental_deposit_is_manager():
            raise AccessError(
                self.env._(
                    "Only a charges and deposits manager of rentals can authorise "
                    "a handover without a deposit."
                )
            )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Authorise without deposit"),
            "res_model": "rental.deposit.override.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_order_id": self.id},
        }

    def _rental_deposit_override(self, reason):
        self.ensure_one()
        if not self._rental_deposit_is_manager():
            raise AccessError(
                self.env._(
                    "Only a charges and deposits manager of rentals can authorise "
                    "a handover without a deposit."
                )
            )
        if self.rental_deposit_override_date:
            raise UserError(
                self.env._(
                    "The handover of %(order)s without a deposit was already "
                    "authorised.",
                    order=self.name,
                )
            )
        if not (reason or "").strip():
            raise UserError(self.env._("Give the reason."))
        now = fields.Datetime.now()
        self.sudo().write(
            {
                "rental_deposit_override_user_id": self.env.uid,
                "rental_deposit_override_date": now,
                "rental_deposit_override_reason": reason,
            }
        )
        self.message_post(
            body=self.env._(
                "Handover without the security deposit authorised by %(user)s on "
                "%(date)s. Reason: %(reason)s",
                user=self.env.user.name,
                date=fields.Datetime.to_string(now),
                reason=reason,
            )
        )

    def action_rental_deposit_register(self):
        self.ensure_one()
        self._rental_deposit_ensure()
        return self.rental_deposit_id.action_register()

    def action_view_rental_deposit(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "rental.deposit",
            "view_mode": "form",
            "res_id": self.rental_deposit_id.id,
        }

    # ------------------------------------------------------------------
    # Cancellation (R106)
    # ------------------------------------------------------------------

    def _action_cancel(self):
        res = super()._action_cancel()
        for order in self:
            deposit = order.rental_deposit_id.sudo()
            if deposit and deposit.state not in ("settled", "cancel"):
                deposit._rental_deposit_on_order_cancel()
        return res

    # ------------------------------------------------------------------
    # Terms on documents (R34)
    # ------------------------------------------------------------------

    def _rental_terms_placeholders(self):
        values = super()._rental_terms_placeholders()
        if self._rental_deposit_needed():
            due = dict(
                self._fields["rental_deposit_due"]._description_selection(self.env)
            ).get(self.rental_deposit_due)
            values["deposit"] = self.env._(
                "%(amount)s, to be paid %(due)s",
                amount=formatLang(
                    self.env,
                    self.rental_deposit_required,
                    currency_obj=self.currency_id,
                ),
                due=(due or "").lower(),
            )
        return values

    def _rental_deposit_amount_compare(self, amount1, amount2):
        self.ensure_one()
        return float_compare(
            amount1, amount2, precision_rounding=self.currency_id.rounding
        )


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.order_id._rental_deposit_after_change()
        return lines

    def write(self, vals):
        res = super().write(vals)
        if {"product_uom_qty", "rental_qty", "price_unit", "product_id"} & set(vals):
            self.order_id._rental_deposit_after_change()
        return res

    def unlink(self):
        orders = self.order_id
        res = super().unlink()
        orders.exists()._rental_deposit_after_change()
        return res
