# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

import logging

import psycopg2

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

PORTAL_ORDER = "date_from desc, id desc"
TEMPLATE = "payroll_portal.mail_template_payslip_published"


class HrPayslip(models.Model):
    _inherit = "hr.payslip"

    payroll_portal_viewed_at = fields.Datetime(
        string="Seen by the employee on",
        compute="_compute_payroll_portal_viewed_at",
        groups="payroll.group_payroll_user",
        help="When the employee first opened the PDF of this payslip in the "
        "portal.",
    )

    def _compute_payroll_portal_viewed_at(self):
        """R63: read from the record of first views, which is kept apart so
        that a locked, confirmed payslip is never written to."""
        ids = [slip._origin.id for slip in self if slip._origin.id]
        views = (
            self.env["payroll.portal.payslip.view"]
            .sudo()
            .search([("payslip_id", "in", ids)])
        )
        viewed = {view.payslip_id.id: view.viewed_at for view in views}
        for slip in self:
            slip.payroll_portal_viewed_at = viewed.get(slip._origin.id, False)

    # What a user reaches in the portal (R54, R56, R62, section I) -------------

    @api.model
    def _payroll_portal_employees(self, user):
        """R54: every employee record linked to ``user``, in any company,
        active or archived. Only the user link counts: a work contact shared
        with another employee record gives nothing."""
        if not user:
            return self.env["hr.employee"]
        return (
            self.env["hr.employee"]
            .sudo()
            .with_context(active_test=False)
            .search([("user_id", "=", user.id)])
        )

    @api.model
    def _payroll_portal_today(self, user):
        return fields.Date.context_today(self.with_user(user))

    @api.model
    def _payroll_portal_scope(self, user, today=None):
        """R54, R56, section I: the search domain of the payslips ``user``
        may see today, and the notices of the employee records the
        former-employee policy hides (one per company)."""
        today = today or self._payroll_portal_today(user)
        allowed = self.env["hr.employee"]
        notices = []
        for employee in self._payroll_portal_employees(user):
            notice = employee._payroll_portal_notice(today)
            if not notice:
                allowed |= employee
            elif notice not in notices:
                notices.append(notice)
        domain = [
            ("employee_id", "in", allowed.ids),
            ("state", "=", "done"),
            "|",
            ("paid", "=", True),
            "|",
            ("company_id", "=", False),
            ("company_id.payroll_portal_publish", "=", "confirm"),
        ]
        return domain, notices

    @api.model
    def _payroll_portal_visible(self, user, domain=None, today=None, **kwargs):
        """The payslips ``user`` may see (with ``domain`` added), in sudo:
        callers show them only through the portal pages."""
        scope, _notices = self._payroll_portal_scope(user, today)
        kwargs.setdefault("order", PORTAL_ORDER)
        return self.sudo().search(scope + (domain or []), **kwargs)

    def _payroll_portal_is_visible(self, today=None):
        """Whether this payslip is visible to the user of its employee."""
        self.ensure_one()
        user = self.sudo().employee_id.user_id
        if not user:
            return False
        return bool(
            self._payroll_portal_visible(
                user, [("id", "=", self.id)], today=today, limit=1
            )
        )

    # First view (R63) -----------------------------------------------------

    def _payroll_portal_mark_viewed(self):
        """R63: record the first opening of the PDF by the employee; later
        openings change nothing."""
        View = self.env["payroll.portal.payslip.view"].sudo()
        for slip in self:
            if View.search_count([("payslip_id", "=", slip.id)], limit=1):
                continue
            try:
                with self.env.cr.savepoint():
                    View.create({"payslip_id": slip.id})
            except psycopg2.errors.UniqueViolation:
                # Opened twice at the same moment: the other request won.
                _logger.debug("First view of payslip %s already recorded", slip.id)

    # Email when a payslip becomes visible (R64) ------------------------------

    def _payroll_portal_to_notify(self):
        """The payslips whose company sends the email, with a user to tell."""
        return self.sudo().filtered(
            lambda slip: slip.company_id.payroll_portal_notify
            and slip.employee_id.user_id
        )

    def _payroll_portal_notify(self, already_visible):
        """R64: email the user of each payslip that is visible now and was
        not before."""
        template = self.env.ref(TEMPLATE, raise_if_not_found=False)
        if not template:
            return
        for slip in self:
            if slip in already_visible or not slip._payroll_portal_is_visible():
                continue
            template.sudo().send_mail(slip.id)

    @api.model_create_multi
    def create(self, vals_list):
        slips = super().create(vals_list)
        slips._payroll_portal_to_notify()._payroll_portal_notify(self.browse())
        return slips

    def write(self, vals):
        if "state" not in vals and "paid" not in vals:
            return super().write(vals)
        watched = self._payroll_portal_to_notify()
        already_visible = watched.filtered(
            lambda slip: slip._payroll_portal_is_visible()
        )
        res = super().write(vals)
        watched._payroll_portal_notify(already_visible)
        return res
