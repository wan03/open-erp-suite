# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from dateutil.relativedelta import relativedelta
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

# R12: a change of these picks the worksheet template again.
PICK_FIELDS = {"template_id", "type", "category_ids"}
# R24: at most this many blockers in the refusal message.
MAX_LISTED_BLOCKERS = 10


class FsmOrder(models.Model):
    _inherit = "fsm.order"

    worksheet_ids = fields.One2many(
        "fsm.worksheet", "order_id", string="Worksheet Records"
    )
    worksheet_id = fields.Many2one("fsm.worksheet", compute="_compute_worksheet_id")
    worksheet_template_id = fields.Many2one(
        "fsm.worksheet.template",
        compute="_compute_worksheet_template_id",
        inverse="_inverse_worksheet_template_id",
        domain="[('company_id', '=', company_id)]",
    )
    fsm_worksheet_template_editable = fields.Boolean(
        string="Worksheet Template Can Change",
        compute="_compute_fsm_worksheet_template_editable",
    )
    worksheet_progress = fields.Char(compute="_compute_worksheet_progress")
    worksheet_line_ids = fields.One2many(
        "fsm.worksheet.line",
        "order_id",
        string="Worksheet Lines",
        domain=[("visible", "=", True)],
    )
    worksheet_log_ids = fields.One2many(
        "fsm.worksheet.answer.log", "order_id", string="Answer History"
    )
    fsm_blocker_count = fields.Integer(
        string="Pending items to complete",
        compute="_compute_fsm_blocker_count",
        store=True,
        help="How many reasons stop the order from being completed.",
    )
    fsm_blocker_badge = fields.Char(
        string="Pending Badge", compute="_compute_fsm_blocker_badge"
    )
    fsm_pending_html = fields.Html(
        string="Pending to Complete Box",
        compute="_compute_fsm_pending_html",
        sanitize=False,
    )

    # Worksheet -----------------------------------------------------------------

    @api.depends("worksheet_ids")
    def _compute_worksheet_id(self):
        for order in self:
            order.worksheet_id = order.worksheet_ids[:1]

    @api.depends("worksheet_ids.progress_text")
    def _compute_worksheet_progress(self):
        for order in self:
            order.worksheet_progress = order.worksheet_ids[:1].progress_text

    @api.depends("worksheet_ids.template_id")
    def _compute_worksheet_template_id(self):
        for order in self:
            order.worksheet_template_id = order.worksheet_ids[:1].template_id

    @api.depends("worksheet_ids.line_ids.is_answered")
    def _compute_fsm_worksheet_template_editable(self):
        for order in self:
            order.fsm_worksheet_template_editable = (
                not order.id or not order._fsm_worksheet_has_answers()
            )

    def _inverse_worksheet_template_id(self):
        """R14: dispatchers set or clear the template while no answer
        exists."""
        for order in self:
            template = order.worksheet_template_id
            if template == order.sudo().worksheet_ids[:1].template_id:
                continue
            if not (
                self.env.su
                or self.env.user.has_group("fieldservice.group_fsm_dispatcher")
            ):
                raise AccessError(
                    self.env._(
                        "Only dispatchers can change the worksheet template of "
                        "an order."
                    )
                )
            order._fsm_check_no_answers()
            order._fsm_apply_worksheet_template(template)

    def _fsm_worksheet_has_answers(self):
        self.ensure_one()
        return any(self.sudo().worksheet_ids.line_ids.mapped("is_answered"))

    def _fsm_check_no_answers(self):
        for order in self:
            if order._fsm_worksheet_has_answers():
                raise UserError(
                    self.env._("There are answers already; the template cannot change.")
                )

    def _fsm_pick_worksheet_template(self):
        """R12: the order template's worksheet template, else the templates
        of the order's type, else those sharing a category."""
        self.ensure_one()
        Template = self.env["fsm.worksheet.template"].sudo()
        chosen = self.template_id.sudo().worksheet_template_id
        if chosen.active and chosen.company_id == self.company_id:
            return chosen
        company = [("company_id", "=", self.company_id.id)]
        if self.type:
            chosen = Template.search(
                company + [("order_type_ids", "in", self.type.ids)],
                order="sequence, id",
                limit=1,
            )
            if chosen:
                return chosen
        if self.category_ids:
            return Template.search(
                company + [("category_ids", "in", self.category_ids.ids)],
                order="sequence, id",
                limit=1,
            )
        return Template

    def _fsm_apply_worksheet_template(self, template, recopy=False):
        """R12-R14: give the order a fresh copy of ``template`` (or no
        worksheet). The caller checked that no answer exists."""
        self.ensure_one()
        current = self.sudo().worksheet_ids
        if not recopy and current.template_id == template:
            return
        current.unlink()
        if template:
            self.env["fsm.worksheet"]._fsm_create_from_template(self, template)
        self.invalidate_recordset(["worksheet_ids", "worksheet_line_ids"])

    def action_fsm_worksheet_recopy(self):
        """R14: «Volver a copiar la plantilla»: copy the current version
        of the worksheet's template again, while no answer exists."""
        if not self.env.user.has_group("fieldservice.group_fsm_dispatcher"):
            raise AccessError(
                self.env._(
                    "Only dispatchers can change the worksheet template of an order."
                )
            )
        for order in self:
            order._fsm_check_no_answers()
            template = order.sudo().worksheet_ids.template_id
            if template:
                order._fsm_apply_worksheet_template(template, recopy=True)
        return True

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        for order, vals in zip(orders, vals_list, strict=True):
            # R12; R14 when the template is given. R15: only new orders.
            if vals.get("worksheet_template_id") or order.sudo().worksheet_ids:
                continue
            order._fsm_apply_worksheet_template(order._fsm_pick_worksheet_template())
        return orders

    def write(self, vals):
        completed = self.env.ref("fieldservice.fsm_stage_completed")
        completing = vals.get("stage_id") == completed.id
        if completing:
            self.filtered(
                lambda order: order.stage_id != completed
            )._fsm_check_completion()
        to_retain = self.filtered(lambda order: order.stage_id != completed)
        result = super().write(vals)
        if completing:
            to_retain._fsm_set_worksheet_retention()
        if PICK_FIELDS & set(vals) and "worksheet_template_id" not in vals:
            for order in self:
                if order.is_closed or order._fsm_worksheet_has_answers():
                    continue
                order._fsm_apply_worksheet_template(
                    order._fsm_pick_worksheet_template()
                )
        return result

    def _fsm_worksheet_answers_changed(self, lines, origin):
        """Called after answers of ``lines`` (worksheet lines of this order)
        changed, with the origin (``office`` or ``phone``).
        ``fieldservice_worker_day`` uses it to void a signature (R73)."""
        self.ensure_one()
        return True

    # Blockers (section E) ---------------------------------------------------------

    def _fsm_completion_blockers(self):
        """R23: why this order cannot be completed yet, as an ordered list
        of ``(code, message)``. Other modules extend it; the worksheet's
        come first."""
        self.ensure_one()
        blockers = []
        for line in self.sudo().worksheet_ids.line_ids.sorted(
            lambda r: (r.sequence, r.id)
        ):
            blocker = line.with_env(self.env)._fsm_blocker()
            if blocker:
                blockers.append(blocker)
        return blockers

    def _fsm_completion_info_lines(self):
        """R25: lines of information the «Pendiente para completar» box
        shows after the blockers. They do not block. Other modules extend
        it (R95)."""
        self.ensure_one()
        return []

    def _fsm_completion_error_message(self, blockers):
        """R24: «No se puede completar …:» and one line per blocker, at most
        ten, then «- y n más»."""
        self.ensure_one()
        lines = [self.env._("Cannot complete %(order)s:", order=self.name)]
        lines += [f"- {message}" for _code, message in blockers[:MAX_LISTED_BLOCKERS]]
        if len(blockers) > MAX_LISTED_BLOCKERS:
            lines.append(
                self.env._(
                    "- and %(count)s more", count=len(blockers) - MAX_LISTED_BLOCKERS
                )
            )
        return "\n".join(lines)

    def _fsm_check_completion(self):
        """R24: refuse completion while blockers exist, with one combined
        message."""
        for order in self:
            blockers = order._fsm_completion_blockers()
            if blockers:
                raise UserError(order._fsm_completion_error_message(blockers))

    @api.depends(
        "stage_id",
        "signature",
        "signed_by",
        "worksheet_ids.line_ids.visible",
        "worksheet_ids.line_ids.required",
        "worksheet_ids.line_ids.is_answered",
        "worksheet_ids.line_ids.photo_count",
    )
    def _compute_fsm_blocker_count(self):
        for order in self:
            order.fsm_blocker_count = (
                0 if order.is_closed else len(order._fsm_completion_blockers())
            )

    @api.depends("fsm_blocker_count")
    def _compute_fsm_blocker_badge(self):
        """R26: «n pendientes» on the card."""
        for order in self:
            count = order.fsm_blocker_count
            if not count:
                order.fsm_blocker_badge = False
            elif count == 1:
                order.fsm_blocker_badge = self.env._("1 pending item")
            else:
                order.fsm_blocker_badge = self.env._(
                    "%(count)s pending items", count=count
                )

    @api.depends("fsm_blocker_count", "stage_id")
    def _compute_fsm_pending_html(self):
        """R25: the box «Pendiente para completar» of the order form."""
        for order in self:
            if order.is_closed or not order.id:
                order.fsm_pending_html = False
                continue
            messages = [message for _code, message in order._fsm_completion_blockers()]
            messages += order._fsm_completion_info_lines()
            if not messages:
                order.fsm_pending_html = False
                continue
            items = Markup("").join(
                Markup("<li>%s</li>") % escape(message) for message in messages
            )
            order.fsm_pending_html = Markup(
                '<div class="o_fsm_pending"><strong>%s</strong><ul class="mb-0">%s'
                "</ul></div>"
            ) % (self.env._("Pending to complete"), items)

    def action_complete(self):
        self._fsm_check_completion()
        return super().action_complete()

    # Retention (section G) -------------------------------------------------------

    def _fsm_set_worksheet_retention(self):
        """R29, R35: on completion, keep the worksheet until the local
        completion date plus L1's years of the order's company now. A date
        already set is never shortened."""
        now = fields.Datetime.now()
        for order in self:
            worksheets = order.sudo().worksheet_ids
            years = order.company_id._fsm_worksheet_retention_years()
            if not worksheets or not years:
                continue
            tz = order.company_id.partner_id.tz or self.env.user.tz or "UTC"
            local_day = fields.Datetime.context_timestamp(
                order.with_context(tz=tz), now
            ).date()
            until = local_day + relativedelta(years=years)
            for worksheet in worksheets:
                if not worksheet.retention_until or worksheet.retention_until < until:
                    worksheet.retention_until = until

    def _fsm_check_worksheet_retention(self):
        """R30: refuse a deletion while the order's worksheet is kept.
        Code running with ``sudo`` is not stopped."""
        if self.env.su:
            return
        today = fields.Date.context_today(self)
        for worksheet in self.sudo().worksheet_ids:
            if worksheet.retention_until and today <= worksheet.retention_until:
                raise UserError(
                    self.env._(
                        "This worksheet is kept until %(date)s.",
                        date=worksheet.retention_until.strftime("%d/%m/%Y"),
                    )
                )
