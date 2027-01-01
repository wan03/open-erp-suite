# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from pytz import timezone, utc

from odoo import api, fields, models
from odoo.exceptions import UserError

INTERVAL_STATES = [
    ("running", "Running"),
    ("logged", "Logged"),
    ("to_review", "To review"),
    ("too_short", "Too short"),
]
# R62
MIN_SECONDS = 60
MAX_SECONDS = 12 * 3600
# R63: what a dispatcher may change on an interval to review.
OFFICE_FIELDS = {"start", "stop"}


class FsmDayInterval(models.Model):
    """R57-R63: time a technician spent on an order, from the phone."""

    _name = "fsm.day.interval"
    _description = "Technician Time Interval"
    _order = "start desc, id desc"

    order_id = fields.Many2one(
        "fsm.order", required=True, ondelete="cascade", index=True, readonly=True
    )
    company_id = fields.Many2one(related="order_id.company_id", store=True)
    user_id = fields.Many2one(
        "res.users", string="Technician", required=True, index=True, readonly=True
    )
    employee_id = fields.Many2one("hr.employee", readonly=True)
    device_id = fields.Char(string="Device", readonly=True)
    start = fields.Datetime(required=True)
    stop = fields.Datetime()
    start_device = fields.Datetime(string="Start (phone time)", readonly=True)
    stop_device = fields.Datetime(string="Stop (phone time)", readonly=True)
    state = fields.Selection(
        INTERVAL_STATES, required=True, default="running", readonly=True, index=True
    )
    review_reason = fields.Char(readonly=True)
    timesheet_id = fields.Many2one(
        "account.analytic.line", string="Timesheet Line", readonly=True
    )
    minutes = fields.Integer(compute="_compute_minutes")

    @api.depends("start", "stop")
    def _compute_minutes(self):
        for interval in self:
            if interval.start and interval.stop:
                seconds = (interval.stop - interval.start).total_seconds()
                interval.minutes = round(seconds / 60)
            else:
                interval.minutes = 0

    def write(self, vals):
        """R63: dispatchers change only the start and stop of an interval
        to review; everything else is the module's."""
        if not self.env.su:
            if set(vals) - OFFICE_FIELDS or any(
                interval.state != "to_review" for interval in self
            ):
                raise UserError(
                    self.env._(
                        "Only the start and stop of an interval to review can "
                        "be changed."
                    )
                )
        return super().write(vals)

    # Logging time (R61, R62) -----------------------------------------------------

    def _fsm_day_employee(self):
        """R61: the technician's employee in the order's company."""
        self.ensure_one()
        return (
            self.env["hr.employee"]
            .sudo()
            .search(
                [
                    ("user_id", "=", self.user_id.id),
                    ("company_id", "=", self.order_id.company_id.id),
                ],
                limit=1,
            )
        )

    def _fsm_day_review(self):
        """R62: ``(state, reason)`` when no line may be created, else
        ``(False, False)``."""
        self.ensure_one()
        seconds = (self.stop - self.start).total_seconds()
        if seconds < 0:
            return "to_review", self.env._("The stop time is before the start time.")
        if seconds < MIN_SECONDS:
            return "too_short", False
        order = self.order_id.sudo()
        if not order.project_id:
            return "to_review", self.env._("The order has no project.")
        if not self._fsm_day_employee():
            return "to_review", self.env._(
                "The technician has no employee in %(company)s.",
                company=order.company_id.name,
            )
        if seconds > MAX_SECONDS:
            return "to_review", self.env._("Interval longer than 12 hours.")
        return False, False

    def _fsm_day_local_date(self):
        """R1, R61: the local date of the start, in the technician's time
        zone."""
        self.ensure_one()
        order = self.order_id.sudo()
        person = order._fsm_day_worker(self.user_id)
        tz = timezone(order._tz_name_for_route_day(person=person))
        return utc.localize(self.start).astimezone(tz).date()

    def _fsm_day_log(self):
        """R61, R62: create the timesheet line of each stopped interval, or
        say why not."""
        for interval in self.sudo():
            if not interval.stop or interval.timesheet_id:
                continue
            state, reason = interval._fsm_day_review()
            if state:
                interval.write({"state": state, "review_reason": reason})
                continue
            order = interval.order_id
            employee = interval._fsm_day_employee()
            seconds = (interval.stop - interval.start).total_seconds()
            values = {
                "fsm_order_id": order.id,
                "project_id": order.project_id.id,
                "task_id": order.project_task_id.id,
                "employee_id": employee.id,
                "date": interval._fsm_day_local_date(),
                "unit_amount": round(seconds / 3600, 2),
                "name": self.env._("On-site time %(order)s", order=order.name),
            }
            try:
                with self.env.cr.savepoint():
                    line = (
                        self.env["account.analytic.line"]
                        .sudo()
                        .with_company(order.company_id)
                        .create(values)
                    )
            except (UserError, ValueError) as error:
                # Timesheets refuse the line (for example a project without
                # analytic account): the office reviews it.
                interval.write(
                    {
                        "state": "to_review",
                        "review_reason": str(error.args[0] if error.args else error),
                    }
                )
                continue
            interval.write(
                {
                    "state": "logged",
                    "review_reason": False,
                    "employee_id": employee.id,
                    "timesheet_id": line.id,
                }
            )
        return True

    def _fsm_day_stop(self, stop, stop_device=False):
        """R59: stop a running interval at ``stop`` and log it."""
        for interval in self.sudo().filtered(lambda r: r.state == "running"):
            interval.write({"stop": stop, "stop_device": stop_device})
            interval._fsm_day_log()
        return True

    def action_fsm_day_log(self):
        """R63: «Registrar en horas» on intervals to review."""
        self.check_access("write")
        for interval in self:
            if interval.state != "to_review":
                continue
            interval.sudo()._fsm_day_log()
            if interval.state != "logged":
                raise UserError(
                    interval.review_reason
                    or self.env._("The interval is shorter than one minute.")
                )
        return True
