# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import datetime, time, timedelta

import pytz

from odoo import fields, models
from odoo.tools.misc import format_date


class ResCompany(models.Model):
    _inherit = "res.company"

    payroll_approver_distinct = fields.Boolean(
        string="Approver other than the preparer",
        default=True,
        help="The person who confirmed a payroll order cannot approve it.",
    )
    payroll_total_threshold = fields.Integer(
        string="Minimum employees to show the total",
        default=5,
        help="Below this number of employees, users without a payroll group do not "
        "see the total of a payroll order: it would reveal their pay.",
    )

    # TODO(question 5 on the issue): P-W1 names the Dominican labour code.
    def _payroll_date_warning(self, day):
        """R17, P-W1: a Sunday, or a global time-off day of the company's working
        calendar."""
        self.ensure_one()
        closed = day.weekday() == 6
        calendar = self.resource_calendar_id
        if not closed and calendar:
            zone = pytz.timezone(calendar.tz or "UTC")
            start = (
                zone.localize(datetime.combine(day, time.min))
                .astimezone(pytz.utc)
                .replace(tzinfo=None)
            )
            end = start + timedelta(days=1)
            closed = bool(
                self.env["resource.calendar.leaves"]
                .sudo()
                .search_count(
                    [
                        ("resource_id", "=", False),
                        ("calendar_id", "in", [calendar.id, False]),
                        ("company_id", "in", [self.id, False]),
                        ("date_from", "<", end),
                        ("date_to", ">=", start),
                    ],
                    limit=1,
                )
            )
        if not closed:
            return False
        return self.env._(
            "The execution date %(date)s is not a working day (Sunday or holiday). "
            "The Labour Code (art. 196) asks for salary to be paid on a working day.",
            date=format_date(self.env, day),
        )
