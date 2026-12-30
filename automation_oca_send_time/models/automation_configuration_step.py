# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

import babel.dates
import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import get_lang

from odoo.addons.base.models.res_partner import _tz_get

from . import send_window

WEEKDAY_FIELDS = (
    "send_monday",
    "send_tuesday",
    "send_wednesday",
    "send_thursday",
    "send_friday",
    "send_saturday",
    "send_sunday",
)
# R63, Q12: the interactions looked at, and how many make a best hour.
BEST_HOUR_DAYS = 90
BEST_HOUR_MINIMUM = 3
# Context key: give automation_oca's scheduled date, before the window.
SKIP_WINDOW_KEY = "automation_send_time_skip_window"
# R67: the timing settings carried by the JSON export.
EXPORT_FIELDS = (
    "send_time_mode",
    *WEEKDAY_FIELDS,
    "send_hour_from",
    "send_hour_to",
    "send_tz_source",
    "send_tz",
)


class AutomationConfigurationStep(models.Model):
    _inherit = "automation.configuration.step"

    # R60
    send_time_mode = fields.Selection(
        [
            ("any", "Any time"),
            ("window", "Within a sending window"),
            ("best_hour", "Best hour for the recipient"),
        ],
        string="Timing",
        required=True,
        default="any",
        help="When the step may run. Any time: as soon as it is due. Within a "
        "sending window: only on the chosen days, between the two hours. Best "
        "hour: within the window, at the hour the recipient opened or clicked "
        "most messages in the last 90 days.",
    )
    send_monday = fields.Boolean(string="Monday", default=True)
    send_tuesday = fields.Boolean(string="Tuesday", default=True)
    send_wednesday = fields.Boolean(string="Wednesday", default=True)
    send_thursday = fields.Boolean(string="Thursday", default=True)
    send_friday = fields.Boolean(string="Friday", default=True)
    send_saturday = fields.Boolean(string="Saturday")
    send_sunday = fields.Boolean(string="Sunday")
    send_hour_from = fields.Float(string="From", default=9.0)
    send_hour_to = fields.Float(string="To", default=17.0)
    send_tz_source = fields.Selection(
        [("recipient", "Recipient's time zone"), ("fixed", "Fixed time zone")],
        string="Time zone of the window",
        required=True,
        default="recipient",
    )
    send_tz = fields.Selection(
        _tz_get,
        string="Fixed time zone",
        default=lambda self: self.env.user.tz or "UTC",
        help="The time zone of the window when it is fixed, and for recipients "
        "who have no time zone.",
    )
    send_time_summary = fields.Char(
        string="Timing summary", compute="_compute_send_time_summary"
    )

    @api.constrains("send_time_mode", "send_hour_from", "send_hour_to", *WEEKDAY_FIELDS)
    def _check_send_window(self):
        """R60: hours in steps of 15 minutes, start before end, both within
        00:00 to 24:00, and at least one day."""
        for step in self.filtered(lambda s: s._send_time_has_window()):
            for value in (step.send_hour_from, step.send_hour_to):
                quarters = value * 4
                if abs(quarters - round(quarters)) > 1e-6:
                    raise ValidationError(
                        self.env._(
                            "Step %(step)s: the hours of the sending window go in "
                            "steps of 15 minutes.",
                            step=step.name,
                        )
                    )
            if not 0 <= step.send_hour_from < step.send_hour_to <= 24:
                raise ValidationError(
                    self.env._(
                        "Step %(step)s: the sending window must start before it "
                        "ends, between 00:00 and 24:00.",
                        step=step.name,
                    )
                )
            if not step._send_time_weekdays():
                raise ValidationError(
                    self.env._(
                        "Step %(step)s: choose at least one day for the sending "
                        "window.",
                        step=step.name,
                    )
                )

    # ------------------------------------------------------------
    # Summary (R64)
    # ------------------------------------------------------------

    @api.depends_context("lang")
    @api.depends(
        "send_time_mode",
        "send_hour_from",
        "send_hour_to",
        "send_tz_source",
        "send_tz",
        *WEEKDAY_FIELDS,
    )
    def _compute_send_time_summary(self):
        for step in self:
            step.send_time_summary = step._get_send_time_summary()

    def _get_send_time_summary(self):
        self.ensure_one()
        if not self._send_time_has_window():
            return self.env._("Runs at any time")
        days = self._send_time_days_text()
        if not days:
            return self.env._("Choose at least one day")
        values = {
            "days": days,
            "start": send_window.format_minutes(
                send_window.hour_to_minutes(self.send_hour_from)
            ),
            "end": send_window.format_minutes(
                send_window.hour_to_minutes(self.send_hour_to)
            ),
            "tz": self.send_tz or "UTC",
        }
        if self.send_time_mode == "best_hour":
            if self.send_tz_source == "recipient":
                return self.env._(
                    "Runs at the recipient's most active hour, %(days)s, "
                    "%(start)s to %(end)s, in the recipient's time zone "
                    "(fallback %(tz)s)",
                    **values,
                )
            return self.env._(
                "Runs at the recipient's most active hour, %(days)s, "
                "%(start)s to %(end)s, in the time zone %(tz)s",
                **values,
            )
        if self.send_tz_source == "recipient":
            return self.env._(
                "Runs %(days)s, %(start)s to %(end)s, in the recipient's time "
                "zone (fallback %(tz)s)",
                **values,
            )
        return self.env._(
            "Runs %(days)s, %(start)s to %(end)s, in the time zone %(tz)s", **values
        )

    def _send_time_days_text(self):
        """The chosen days in words: "every day", "Monday to Friday" for three
        or more days in a row, otherwise a list."""
        weekdays = sorted(self._send_time_weekdays())
        if not weekdays:
            return ""
        if len(weekdays) == 7:
            return self.env._("every day")
        names = babel.dates.get_day_names("wide", locale=get_lang(self.env).code)
        if len(weekdays) >= 3 and weekdays[-1] - weekdays[0] == len(weekdays) - 1:
            return self.env._(
                "%(first)s to %(last)s",
                first=names[weekdays[0]],
                last=names[weekdays[-1]],
            )
        if len(weekdays) == 1:
            return names[weekdays[0]]
        return self.env._(
            "%(days)s and %(last)s",
            days=", ".join(names[day] for day in weekdays[:-1]),
            last=names[weekdays[-1]],
        )

    # ------------------------------------------------------------
    # Scheduling (R60, R61, R63)
    # ------------------------------------------------------------

    def _send_time_has_window(self):
        self.ensure_one()
        return self.send_time_mode in ("window", "best_hour")

    def _send_time_weekdays(self):
        """The allowed days, 0 for Monday."""
        self.ensure_one()
        return {day for day, name in enumerate(WEEKDAY_FIELDS) if self[name]}

    def _send_time_tz(self, record):
        """R60: the recipient's time zone (the document's, or its contact's),
        else the step's fixed time zone, else UTC."""
        self.ensure_one()
        name = False
        if self.send_tz_source == "recipient" and record:
            record = record.sudo()
            if record._name == "res.partner":
                name = record.tz
            else:
                field = record._fields.get("partner_id")
                if field and field.type == "many2one":
                    if field.comodel_name == "res.partner":
                        name = record.partner_id.tz
        name = name or self.send_tz or "UTC"
        try:
            return pytz.timezone(name)
        except pytz.UnknownTimeZoneError:
            return pytz.utc

    def _send_time_window_date(self, record, date):
        """R61: the first moment at or after ``date`` inside the window."""
        self.ensure_one()
        moved = send_window.first_in_window(
            date,
            self._send_time_tz(record),
            self._send_time_weekdays(),
            send_window.hour_to_minutes(self.send_hour_from),
            send_window.hour_to_minutes(self.send_hour_to),
        )
        return moved or date

    def _send_time_adjust(self, record, date):
        """R61, R63: ``date`` moved into the window, and for "best hour" into
        the recipient's best hour when it lies within the window."""
        self.ensure_one()
        if not date or not self._send_time_has_window():
            return date
        if self.send_time_mode == "best_hour" and record:
            tz = self._send_time_tz(record)
            start = send_window.hour_to_minutes(self.send_hour_from)
            end = send_window.hour_to_minutes(self.send_hour_to)
            hour, _count = send_window.best_hour(
                self._send_time_interactions(record, date),
                tz,
                minimum=BEST_HOUR_MINIMUM,
            )
            # TODO(issue #202, question D1): the hour "lies within the
            # window's hours" when its start does; the target is then that
            # hour, cut at the window's end.
            if hour is not None and start <= hour * 60 < end:
                moved = send_window.first_in_window(
                    date,
                    tz,
                    self._send_time_weekdays(),
                    hour * 60,
                    min(hour * 60 + 60, end),
                )
                if moved:
                    return moved
        return self._send_time_window_date(record, date)

    def _send_time_interactions(self, record, date):
        """R63: open and click times of Community's traces of the document
        (any mailing), in the 90 days before ``date``."""
        since = date - timedelta(days=BEST_HOUR_DAYS)
        traces = (
            self.env["mailing.trace"]
            .sudo()
            .search_read(
                [
                    ("model", "=", record._name),
                    ("res_id", "=", record.id),
                    "|",
                    "&",
                    ("open_datetime", ">=", since),
                    ("open_datetime", "<", date),
                    "&",
                    ("links_click_datetime", ">=", since),
                    ("links_click_datetime", "<", date),
                ],
                ["open_datetime", "links_click_datetime"],
            )
        )
        moments = []
        for trace in traces:
            for name in ("open_datetime", "links_click_datetime"):
                moment = trace[name]
                if moment and since <= moment < date:
                    moments.append(moment)
        return moments

    def _get_record_activity_scheduled_date(self, record, force=False):
        """R61, R63: automation_oca's date, moved into the sending window."""
        date = super()._get_record_activity_scheduled_date(record, force=force)
        if (
            date
            and not self.env.context.get(SKIP_WINDOW_KEY)
            and self._send_time_has_window()
        ):
            date = self._send_time_adjust(record, date)
        return date

    def _create_record_activity_vals(self, record, **kwargs):
        """R61, R64: a participant step created outside the window gets the
        window's date and is marked as moved."""
        if not self._send_time_has_window():
            return super()._create_record_activity_vals(record, **kwargs)
        vals = super(
            AutomationConfigurationStep,
            self.with_context(**{SKIP_WINDOW_KEY: True}),
        )._create_record_activity_vals(record, **kwargs)
        date = vals.get("scheduled_date")
        moved = self._send_time_adjust(record, date)
        if moved != date:
            vals.update(
                {
                    "scheduled_date": moved,
                    # automation_oca's rule: run at once only when past.
                    "do_not_wait": moved < fields.Datetime.now(),
                    "send_time_moved": True,
                }
            )
        return vals

    # ------------------------------------------------------------
    # JSON export and import (R67)
    # ------------------------------------------------------------

    def _export_step(self, extra_data):
        data = super()._export_step(extra_data)
        if data is not None:
            for name in EXPORT_FIELDS:
                data[name] = self[name]
        return data
