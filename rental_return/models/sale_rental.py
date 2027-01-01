# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
from datetime import datetime, time, timedelta

import pytz
from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain
from odoo.tools import float_compare, float_is_zero

_logger = logging.getLogger(__name__)

INSTALLED_AT_PARAM = "rental_return.installed_at"


class SaleRental(models.Model):
    _inherit = "sale.rental"

    # R10
    due_at = fields.Datetime(
        string="Due moment",
        compute="_compute_due_at",
        store=True,
        help="End date at the return cut-off time, in the rental time zone.",
    )
    # R12. The compute method is not sale_rental's `_compute_rental_quantities`:
    # these fields are stored, sale_rental's are not, and an override of that
    # method would leave sale_rental's own quantities without a value.
    qty_delivered_rental = fields.Float(
        string="Delivered Items",
        compute="_compute_rental_return_quantities",
        store=True,
        digits="Product Unit",
    )
    qty_returned = fields.Float(
        string="Returned",
        compute="_compute_rental_return_quantities",
        store=True,
        digits="Product Unit",
    )
    qty_lost = fields.Float(
        string="Lost",
        compute="_compute_rental_return_quantities",
        store=True,
        digits="Product Unit",
    )
    qty_sold = fields.Float(
        string="Sold",
        compute="_compute_rental_return_quantities",
        store=True,
        digits="Product Unit",
        help="Items sold to the customer from this rental, delivered to them "
        "or still to be delivered.",
    )
    qty_pending = fields.Float(
        string="Pending",
        compute="_compute_rental_return_quantities",
        store=True,
        digits="Product Unit",
        help="Delivered and not yet returned, declared lost or sold.",
    )
    return_status = fields.Selection(
        [
            ("not_delivered", "Not delivered"),
            ("out", "Out"),
            ("partial", "Partly returned"),
            ("returned", "Returned"),
            ("closed_loss", "Closed with a loss"),
            ("cancel", "Cancelled"),
        ],
        compute="_compute_rental_return_quantities",
        store=True,
    )
    # R13
    is_overdue = fields.Boolean(
        string="Overdue",
        compute="_compute_lateness",
        search="_search_is_overdue",
    )
    late_hours = fields.Float(
        string="Hours late", compute="_compute_lateness", digits=(16, 1)
    )
    late_days = fields.Float(
        string="Days late", compute="_compute_lateness", digits=(16, 1)
    )
    # R15
    is_due_today = fields.Boolean(
        string="Due today",
        compute="_compute_due_soon",
        search="_search_is_due_today",
    )
    is_due_soon = fields.Boolean(
        string="Due within 3 days",
        compute="_compute_due_soon",
        search="_search_is_due_soon",
    )
    user_id = fields.Many2one(
        "res.users",
        string="Salesperson",
        related="start_order_id.user_id",
        store=True,
    )
    is_tracked = fields.Boolean(compute="_compute_is_tracked")
    # R16
    no_reminders = fields.Boolean(
        string="Do not send reminders",
        help="The daily job sends no overdue reminder for this rental.",
    )
    reminder_hold_end_date = fields.Date(
        copy=False,
        readonly=True,
        help="Technical: the rental was already overdue when the module was "
        "installed. The daily job sends it nothing while its end date stays "
        "this one.",
    )
    reminder_log_ids = fields.One2many(
        "rental.reminder.log", "rental_id", string="Reminders"
    )
    last_reminder_at = fields.Datetime(
        string="Last reminder sent", compute="_compute_last_reminder_at", store=True
    )
    # R20, R22
    loss_ids = fields.One2many("rental.loss", "rental_id", string="Losses")
    charge_ids = fields.One2many("rental.charge", "rental_id", string="Charges")
    charge_count = fields.Integer(compute="_compute_charge_count")

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends(
        "end_date",
        "company_id.rental_return_cutoff",
        "company_id.rental_tz",
        "company_id.partner_id.tz",
    )
    def _compute_due_at(self):
        for rental in self:
            rental.due_at = rental._rental_due_at_for(rental.end_date)

    def _rental_due_at_for(self, end_date):
        """R10: ``end_date`` at the company's cut-off time, in its rental
        zone, as a naive UTC datetime."""
        self.ensure_one()
        if not end_date:
            return False
        company = self.company_id or self.env.company
        minutes = min(int(round((company.rental_return_cutoff or 0.0) * 60)), 1439)
        tz = pytz.timezone(company._rental_tz_name())
        local = tz.localize(
            datetime.combine(end_date, time(minutes // 60, minutes % 60))
        )
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _rental_warehouse(self):
        self.ensure_one()
        return self.start_order_id.warehouse_id

    def _rental_out_moves(self):
        """The rental's outgoing moves (Rental In -> Rental Out)."""
        self.ensure_one()
        out_location = self._rental_warehouse().rental_out_location_id
        return self.start_order_line_id.move_ids.filtered(
            lambda m: m.product_id == self.rented_product_id
            and m.location_dest_id == out_location
        )

    def _rental_return_moves(self):
        """R11: the moves chained to the outgoing moves that go back to
        Rental In, backorders included."""
        self.ensure_one()
        in_location = self._rental_warehouse().rental_in_location_id
        return self._rental_out_moves().move_dest_ids.filtered(
            lambda m: m.product_id == self.rented_product_id
            and m.location_dest_id == in_location
        )

    def _rental_open_return_moves(self):
        self.ensure_one()
        return (
            self._rental_return_moves()
            .filtered(lambda m: m.state not in ("done", "cancel"))
            .sorted(lambda m: (m.date or datetime.min, m.id))
        )

    def _rental_sell_moves(self):
        self.ensure_one()
        return self.sell_order_line_ids.move_ids.filtered(
            lambda m: m.product_id == self.rented_product_id
            and m.state not in ("draft", "cancel")
        )

    @staticmethod
    def _rental_moves_qty(moves, product, done=True):
        total = 0.0
        for move in moves:
            qty = move.quantity if done else move.product_uom_qty
            total += move.product_uom._compute_quantity(qty, product.uom_id)
        return total

    @api.depends(
        "state",
        "rented_product_id",
        "start_order_line_id.move_ids.state",
        "start_order_line_id.move_ids.quantity",
        "start_order_line_id.move_ids.move_dest_ids.state",
        "start_order_line_id.move_ids.move_dest_ids.quantity",
        "sell_order_line_ids.move_ids.state",
        "sell_order_line_ids.move_ids.quantity",
        "sell_order_line_ids.move_ids.product_uom_qty",
        "loss_ids.quantity",
    )
    def _compute_rental_return_quantities(self):
        for rental in self:
            product = rental.rented_product_id
            if not product or not rental.start_order_line_id:
                rental.update(
                    {
                        "qty_delivered_rental": 0.0,
                        "qty_returned": 0.0,
                        "qty_lost": 0.0,
                        "qty_sold": 0.0,
                        "qty_pending": 0.0,
                        "return_status": "cancel"
                        if rental.state == "cancel"
                        else "not_delivered",
                    }
                )
                continue
            done = rental._rental_out_moves().filtered(lambda m: m.state == "done")
            delivered = self._rental_moves_qty(done, product)
            returned = self._rental_moves_qty(
                rental._rental_return_moves().filtered(lambda m: m.state == "done"),
                product,
            )
            lost = sum(rental.loss_ids.mapped("quantity"))
            sell_moves = rental._rental_sell_moves()
            sold = self._rental_moves_qty(
                sell_moves.filtered(lambda m: m.state == "done"), product
            ) + self._rental_moves_qty(
                sell_moves.filtered(lambda m: m.state != "done"), product, done=False
            )
            rounding = product.uom_id.rounding
            pending = max(delivered - returned - lost - sold, 0.0)
            if float_is_zero(pending, precision_rounding=rounding):
                pending = 0.0
            if rental.state == "cancel":
                status = "cancel"
            elif float_is_zero(delivered, precision_rounding=rounding):
                status = "not_delivered"
            elif float_compare(pending, delivered, precision_rounding=rounding) >= 0:
                status = "out"
            elif pending:
                status = "partial"
            elif float_is_zero(lost, precision_rounding=rounding):
                status = "returned"
            else:
                status = "closed_loss"
            rental.update(
                {
                    "qty_delivered_rental": delivered,
                    "qty_returned": returned,
                    "qty_lost": lost,
                    "qty_sold": sold,
                    "qty_pending": pending,
                    "return_status": status,
                }
            )

    def _get_rental_scrapped_qty(self, out_moves, in_moves):
        """R12, R20: lost items are accounted for in `state` too. Their scrap
        or move has no picking and no sale line, so sale_rental cannot see
        it."""
        return super()._get_rental_scrapped_qty(out_moves, in_moves) + sum(
            self.loss_ids.mapped("quantity")
        )

    @api.depends("loss_ids.quantity")
    def _compute_move_and_state(self):
        return super()._compute_move_and_state()

    @api.depends("due_at", "qty_pending")
    def _compute_lateness(self):
        now = fields.Datetime.now()
        for rental in self:
            overdue = bool(
                rental.qty_pending > 0 and rental.due_at and now > rental.due_at
            )
            rental.is_overdue = overdue
            hours = (now - rental.due_at).total_seconds() / 3600 if overdue else 0.0
            rental.late_hours = round(hours, 1)
            rental.late_days = round(hours / 24, 1)

    def _search_is_overdue(self, operator, value):
        if operator != "in":
            return NotImplemented
        domain = Domain("qty_pending", ">", 0) & Domain(
            "due_at", "<", fields.Datetime.now()
        )
        return domain if True in value else ~domain

    def _rental_local_today(self, company=None):
        company = company or self.company_id or self.env.company
        tz = pytz.timezone(company._rental_tz_name())
        return pytz.utc.localize(fields.Datetime.now()).astimezone(tz).date()

    @api.depends("due_at", "end_date", "qty_pending")
    def _compute_due_soon(self):
        now = fields.Datetime.now()
        for rental in self:
            not_late = bool(
                rental.qty_pending > 0 and rental.due_at and rental.due_at >= now
            )
            today = rental._rental_local_today()
            rental.is_due_today = not_late and rental.end_date == today
            rental.is_due_soon = not_late and rental.end_date <= today + timedelta(
                days=3
            )

    def _search_due_window(self, days):
        now = fields.Datetime.now()
        companies = self.env.user.company_ids | self.env.companies
        domains = []
        for company in companies:
            today = self._rental_local_today(company)
            domains.append(
                Domain("company_id", "=", company.id)
                & Domain("end_date", ">=", today)
                & Domain("end_date", "<=", today + timedelta(days=days))
            )
        return (
            Domain.OR(domains)
            & Domain("due_at", ">=", now)
            & Domain("qty_pending", ">", 0)
        )

    def _search_is_due_today(self, operator, value):
        if operator != "in":
            return NotImplemented
        domain = self._search_due_window(0)
        return domain if True in value else ~domain

    def _search_is_due_soon(self, operator, value):
        if operator != "in":
            return NotImplemented
        domain = self._search_due_window(3)
        return domain if True in value else ~domain

    @api.depends("rented_product_id.tracking")
    def _compute_is_tracked(self):
        for rental in self:
            rental.is_tracked = rental.rented_product_id.tracking not in (
                False,
                "none",
            )

    @api.depends("reminder_log_ids.date", "reminder_log_ids.mail_message_id")
    def _compute_last_reminder_at(self):
        for rental in self:
            dates = rental.reminder_log_ids.filtered("mail_message_id").mapped("date")
            rental.last_reminder_at = max(dates) if dates else False

    @api.depends("charge_ids")
    def _compute_charge_count(self):
        for rental in self:
            rental.charge_count = len(rental.charge_ids)

    # ------------------------------------------------------------------
    # Rights and writes
    # ------------------------------------------------------------------

    def _rental_check_manager(self):
        if not self.env.su and not self.env.user.has_group(
            "rental_return.group_rental_charge_manager"
        ):
            raise AccessError(
                self.env._(
                    "Only a charges and deposits manager of rentals can do this."
                )
            )

    def write(self, vals):
        if "no_reminders" in vals:
            changed = self.filtered(
                lambda r: r.no_reminders != bool(vals["no_reminders"])
            )
            if changed:
                changed._rental_check_manager()
        else:
            changed = self.browse()
        res = super().write(vals)
        for rental in changed:
            if rental.no_reminders:
                body = self.env._(
                    "Overdue reminders stopped for %(rental)s by %(user)s.",
                    rental=rental.display_name,
                    user=self.env.user.name,
                )
            else:
                body = self.env._(
                    "Overdue reminders restarted for %(rental)s by %(user)s.",
                    rental=rental.display_name,
                    user=self.env.user.name,
                )
            rental.start_order_id.sudo().message_post(body=body)
        return res

    # ------------------------------------------------------------------
    # Extension points for rental_late_fee and rental_deposit
    # ------------------------------------------------------------------

    def _rental_return_estimate_late_fee(self, moment, quantity):
        """R14, R76: the late fee that returning ``quantity`` items at
        ``moment`` would cost, in the order's currency. None when no module
        computes late fees (the wizard then hides the estimate)."""
        self.ensure_one()
        return None

    def _rental_return_on_return_event(self, picking, quantity, moment):
        """R11, R75: called once per rental and validated return transfer,
        with the quantity of this rental it returned and its moment. Returns
        the charges created (none here: rental_late_fee adds late fees)."""
        self.ensure_one()
        return self.env["rental.charge"]

    def _rental_return_on_loss(self, loss):
        """R20 step 4, R75: called after a loss declaration. Returns the
        charges created."""
        self.ensure_one()
        return self.env["rental.charge"]

    def _rental_return_on_due_moment_change(self):
        """R18, R79: called when the end date of rentals changed (a
        confirmed extension, rental_base's "Update Times")."""
        return True

    def _rental_return_on_event_moment_change(self, picking):
        """R11, R79: called when the moment of a return event is corrected
        (``date_done`` of a done return transfer)."""
        return True

    def _rental_reminder_extra_body(self):
        """R76: HTML added at the end of an overdue reminder, rendered in the
        customer's language (rental_late_fee adds the estimated charge)."""
        self.ensure_one()
        return Markup()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_rental_return(self):
        self.ensure_one()
        return self.start_order_id.with_context(
            rental_return_rental_ids=self.ids
        ).action_rental_return()

    def action_rental_damage_loss(self):
        self.ensure_one()
        return self.start_order_id.with_context(
            rental_return_rental_ids=self.ids
        ).action_rental_damage_loss()

    def _rental_action_open_returns(self):
        """R14: tracked products are returned in Inventory."""
        pickings = self.env["stock.picking"]
        for rental in self:
            pickings |= rental._rental_open_return_moves().picking_id
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "stock.action_picking_tree_all"
        )
        if len(pickings) == 1:
            action.update(
                {"views": [(False, "form")], "view_mode": "form", "res_id": pickings.id}
            )
        else:
            action["domain"] = [("id", "in", pickings.ids)]
        return action

    def action_rental_extend(self):
        self.ensure_one()
        if not self.end_date:
            raise UserError(self.env._("This rental has no end date."))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Extend rental"),
            "res_model": "rental.extend.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_rental_id": self.id},
        }

    def action_view_rental_charges(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "rental_return.rental_charge_action"
        )
        action["domain"] = [("rental_id", "=", self.id)]
        action["context"] = {
            "default_rental_id": self.id,
            "default_kind": "other",
        }
        return action

    def action_rental_stop_reminders(self):
        self.write({"no_reminders": True})
        return True

    def action_rental_restart_reminders(self):
        self.write({"no_reminders": False})
        return True

    def action_rental_send_reminder(self):
        """R16: a reminder sent by hand, also for rentals the job skips."""
        for rental in self:
            if not rental.is_overdue:
                raise UserError(
                    self.env._("%(rental)s is not overdue.", rental=rental.display_name)
                )
            template = self.env.ref("rental_return.mail_template_rental_overdue")
            message = rental._rental_post_reminder(template)
            self.env["rental.reminder.log"].sudo().create(
                {
                    "rental_id": rental.id,
                    "due_at": rental.due_at,
                    "mail_message_id": message.id,
                    "manual": True,
                }
            )
        return True

    # ------------------------------------------------------------------
    # Reminders after the due date (R16)
    # ------------------------------------------------------------------

    @api.model
    def _rental_return_mark_installation(self, moment=None):
        """R16: record the installation moment, and hold the reminders of
        every rental already overdue then, until its end date changes."""
        moment = moment or fields.Datetime.now()
        self.env["ir.config_parameter"].sudo().set_param(
            INSTALLED_AT_PARAM, fields.Datetime.to_string(moment)
        )
        rentals = (
            self.sudo()
            .with_context(active_test=False)
            .search([("due_at", "!=", False), ("due_at", "<", moment)])
        )
        for rental in rentals:
            rental.reminder_hold_end_date = rental.end_date
        return rentals

    def _rental_reminder_held(self):
        self.ensure_one()
        return bool(
            self.reminder_hold_end_date and self.reminder_hold_end_date == self.end_date
        )

    @api.model
    def _cron_send_overdue_reminders(self):
        rentals = (
            self.sudo()
            .search([("is_overdue", "=", True), ("no_reminders", "=", False)])
            .sorted("due_at")
        )
        for rental in rentals:
            if rental._rental_reminder_held():
                continue
            try:
                with self.env.cr.savepoint():
                    rental.with_company(rental.company_id)._rental_send_due_reminder()
            except Exception:
                _logger.exception("Overdue reminder of rental %s failed", rental.id)
        return True

    def _rental_days_late(self):
        """R16: calendar days between the end date and today, in the rental
        zone."""
        self.ensure_one()
        return (self._rental_local_today() - self.end_date).days

    def _rental_reminder_steps_due(self):
        """R16: the active steps reached and not yet done for this due
        moment, fewest days first."""
        self.ensure_one()
        days_late = self._rental_days_late()
        steps = (
            self.env["rental.reminder.step"]
            .sudo()
            .search(
                [
                    ("company_id", "=", self.company_id.id),
                    ("days", "<=", days_late),
                ],
                order="days",
            )
        )
        done = self.reminder_log_ids.filtered(
            lambda log: log.due_at == self.due_at
        ).step_id
        return steps - done

    def _rental_send_due_reminder(self):
        self.ensure_one()
        steps = self._rental_reminder_steps_due()
        if not steps:
            return False
        step = steps[-1]
        template = step.mail_template_id or self.env.ref(
            "rental_return.mail_template_rental_overdue"
        )
        message = self._rental_post_reminder(template)
        now = fields.Datetime.now()
        self.env["rental.reminder.log"].sudo().create(
            [
                {
                    "rental_id": self.id,
                    "step_id": done_step.id,
                    "due_at": self.due_at,
                    "date": now,
                    "mail_message_id": message.id if done_step == step else False,
                }
                for done_step in steps
            ]
        )
        if step.create_activity:
            order = self.start_order_id.sudo()
            order.activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=self._rental_local_today(),
                summary=self.env._("Overdue return"),
                note=self.display_name,
                user_id=(order.user_id or self.env.user).id,
            )
        return message

    def _rental_post_reminder(self, template):
        """Email the order's customer in their language and log the email in
        the order's chatter."""
        self.ensure_one()
        order = self.start_order_id.sudo()
        template = template.sudo()
        lang = template._render_lang(self.ids)[self.id] or order.partner_id.lang
        values = template.with_context(lang=lang)._generate_template(
            self.ids, ["subject", "body_html"]
        )[self.id]
        body = (
            Markup(values.get("body_html") or "")
            + self.with_context(lang=lang)._rental_reminder_extra_body()
        )
        return order.with_context(lang=lang).message_post(
            body=body,
            subject=values.get("subject"),
            partner_ids=order.partner_id.ids,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
            email_layout_xmlid="mail.mail_notification_light",
        )

    # ------------------------------------------------------------------
    # Losses (R20)
    # ------------------------------------------------------------------

    def _rental_declare_loss(self, quantity, moment, amount, reason=False):
        """R20: declare ``quantity`` items lost at ``moment``. Returns the
        loss and the charges created."""
        self.ensure_one()
        company = self.company_id
        treatment = company._rental_charge_treatment("loss")
        product = self.rented_product_id
        rounding = product.uom_id.rounding
        if float_compare(quantity, self.qty_pending, precision_rounding=rounding) > 0:
            raise UserError(
                self.env._(
                    "Only %(qty)s item(s) of %(rental)s are still out.",
                    qty=self.qty_pending,
                    rental=self.display_name,
                )
            )
        order = self.start_order_id
        warehouse = self._rental_warehouse()
        Move = self.env["stock.move"].sudo()
        # 1. the open return moves lose that quantity
        remaining = quantity
        for move in self._rental_open_return_moves().sudo():
            if float_compare(remaining, 0, precision_rounding=rounding) <= 0:
                break
            move_qty = move.product_qty
            move._do_unreserve()
            if float_compare(move_qty, remaining, precision_rounding=rounding) <= 0:
                move._action_cancel()
                remaining -= move_qty
            else:
                new_move = Move.create(move._split(remaining))
                new_move._action_confirm(merge=False)
                new_move._action_cancel()
                move._action_assign()
                remaining = 0.0
        # 2. the items leave Rental Out
        loss_vals = {
            "rental_id": self.id,
            "quantity": quantity,
            "moment": moment,
            "amount": amount,
            "reason": reason,
            "treatment": treatment,
        }
        if treatment == "compensation":
            scrap = (
                self.env["stock.scrap"]
                .sudo()
                .create(
                    {
                        "product_id": product.id,
                        "product_uom_id": product.uom_id.id,
                        "scrap_qty": quantity,
                        "location_id": warehouse.rental_out_location_id.id,
                        "origin": order.name,
                        "company_id": company.id,
                    }
                )
            )
            scrap.do_scrap()
            loss_vals["scrap_id"] = scrap.id
        else:
            move = Move.create(
                {
                    "product_id": product.id,
                    "product_uom": product.uom_id.id,
                    "product_uom_qty": quantity,
                    "location_id": warehouse.rental_out_location_id.id,
                    "location_dest_id": self.env.ref(
                        "stock.stock_location_customers"
                    ).id,
                    "origin": order.name,
                    "company_id": company.id,
                    "partner_id": order.partner_shipping_id.id,
                    "warehouse_id": warehouse.id,
                }
            )
            move._action_confirm(merge=False)
            move._action_assign()
            move.write({"quantity": quantity, "picked": True})
            move._action_done()
            loss_vals["move_id"] = move.id
        loss = self.env["rental.loss"].create(loss_vals)
        # 3. the loss charge
        charges = self.env["rental.charge"]._rental_create_charge(
            self,
            "loss",
            quantity,
            amount,
            description=self.env._(
                "Charge for a lost rented item — %(product)s: %(qty)s item(s)",
                product=product.display_name,
                qty=self._rental_format_qty(quantity),
            )
            + (f". {reason}" if reason else ""),
            extra_vals={"loss_id": loss.id},
            treatment=treatment,
        )
        # 4. late fees run until the declaration (rental_late_fee)
        charges |= self._rental_return_on_loss(loss)
        return loss, charges

    @api.model
    def _rental_format_qty(self, qty):
        return f"{qty:g}"

    def _rental_format_moment(self, moment):
        """A moment in the rental zone, as dd/mm/aaaa HH:MM (R74)."""
        self.ensure_one()
        tz = pytz.timezone(self.company_id._rental_tz_name())
        local = pytz.utc.localize(moment).astimezone(tz)
        return local.strftime("%d/%m/%Y %H:%M")

    def _rental_damaged_transfer(self, quantity):
        """R19: move damaged items from Rental In to the damaged-items
        location of the warehouse, when it has one."""
        self.ensure_one()
        warehouse = self._rental_warehouse()
        location = warehouse.rental_damaged_location_id
        if not location or float_is_zero(
            quantity, precision_rounding=self.rented_product_id.uom_id.rounding
        ):
            return self.env["stock.picking"]
        product = self.rented_product_id
        picking = (
            self.env["stock.picking"]
            .sudo()
            .create(
                {
                    "picking_type_id": warehouse.int_type_id.id,
                    "location_id": warehouse.rental_in_location_id.id,
                    "location_dest_id": location.id,
                    "origin": self.start_order_id.name,
                    "company_id": self.company_id.id,
                    "move_ids": [
                        Command.create(
                            {
                                "product_id": product.id,
                                "product_uom": product.uom_id.id,
                                "product_uom_qty": quantity,
                                "location_id": warehouse.rental_in_location_id.id,
                                "location_dest_id": location.id,
                                "company_id": self.company_id.id,
                            }
                        )
                    ],
                }
            )
        )
        picking.action_confirm()
        picking.action_assign()
        move = picking.move_ids
        if (
            float_compare(
                move.quantity, quantity, precision_rounding=product.uom_id.rounding
            )
            >= 0
            and not self.is_tracked
        ):
            move.write({"quantity": quantity, "picked": True})
            picking.with_context(skip_backorder=True).button_validate()
        return picking
