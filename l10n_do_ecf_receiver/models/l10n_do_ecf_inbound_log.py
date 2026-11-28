import math
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import SQL

from ..const import (
    FAILURE_BLOCK_MINUTES,
    FAILURE_LIMIT_DEFAULT,
    FAILURE_LIMIT_PARAM,
    FAILURE_WINDOW_MINUTES,
    GLOBAL_LIMIT_DEFAULT,
    GLOBAL_LIMIT_PARAM,
    LOG_RETENTION_DAYS,
    NOT_RECEIVED_CODES,
    RATE_LIMIT_DEFAULTS,
    RATE_LIMIT_PARAM,
    RECEIPT_STATES,
    SERVICES,
)

LIMITED_SERVICES = tuple(RATE_LIMIT_DEFAULTS)


class L10nDoEcfInboundLog(models.Model):
    """R29: one line per request to the inbound services; also the source of the
    rate-limit counts of R23 (the pattern of Community auth_totp's rate-limit log).
    Never the body, the token or the Authorization header."""

    _name = "l10n_do_ecf.inbound_log"
    _description = "e-CF inbound request log"
    _order = "request_time desc, id desc"
    _rec_name = "reference"

    _ip_service_time_idx = models.Index("(client_ip, service, request_time)")

    request_time = fields.Datetime(
        string="Time", required=True, readonly=True, index=True
    )
    service = fields.Selection(SERVICES, required=True, readonly=True)
    client_ip = fields.Char(string="Client IP", readonly=True)
    http_status = fields.Integer(string="HTTP status", readonly=True)
    verdict = fields.Selection(RECEIPT_STATES, string="Receipt verdict", readonly=True)
    reason_code = fields.Selection(NOT_RECEIVED_CODES, readonly=True)
    company_id = fields.Many2one("res.company", readonly=True)
    encf = fields.Char(string="e-NCF", readonly=True)
    duration_ms = fields.Integer(string="Duration (ms)", readonly=True)
    reference = fields.Char(readonly=True, index=True)
    internal_reason = fields.Text(readonly=True)

    # ------------------------------------------------------------------
    # Rate limits (R23)
    # ------------------------------------------------------------------

    @api.model
    def _param(self, key, default):
        value = self.env["ir.config_parameter"].sudo().get_param(key)
        try:
            return int(value) if value not in (None, False, "") else default
        except ValueError:
            return default

    @api.model
    def _limits(self, service):
        """(per minute, per hour) of a service; 0 means no limit."""
        minute, hour = RATE_LIMIT_DEFAULTS[service]
        return (
            self._param(RATE_LIMIT_PARAM % (service, "minute"), minute),
            self._param(RATE_LIMIT_PARAM % (service, "hour"), hour),
        )

    def _count_since(self, since, client_ip=None, service=None):
        """(count, oldest time) of the counted requests since `since`. Requests
        refused with 429 are not counted."""
        query = SQL(
            "SELECT count(*), min(request_time) FROM l10n_do_ecf_inbound_log"
            " WHERE request_time > %s AND http_status != 429",
            since,
        )
        if client_ip is not None:
            query = SQL("%s AND client_ip = %s", query, client_ip)
        if service:
            query = SQL("%s AND service = %s", query, service)
        else:
            query = SQL("%s AND service IN %s", query, LIMITED_SERVICES)
        self.env.cr.execute(query)
        return self.env.cr.fetchone()

    def _window_wait(self, now, window, limit, client_ip=None, service=None):
        """Seconds until a sliding window of `window` allows one more request."""
        if limit <= 0:
            return 0
        count, oldest = self._count_since(now - window, client_ip, service)
        if count < limit:
            return 0
        return (oldest + window - now).total_seconds()

    def _failure_wait(self, client_ip, now):
        """R23: an IP that made `limit` failed requests (4xx except 429) within 10
        minutes is refused on every service for 15 minutes."""
        limit = self._param(FAILURE_LIMIT_PARAM, FAILURE_LIMIT_DEFAULT)
        if limit <= 0:
            return 0
        window = timedelta(minutes=FAILURE_WINDOW_MINUTES)
        block = timedelta(minutes=FAILURE_BLOCK_MINUTES)
        self.env.cr.execute(
            SQL(
                "SELECT request_time FROM l10n_do_ecf_inbound_log"
                " WHERE client_ip = %s AND request_time > %s"
                " AND http_status >= 400 AND http_status < 500"
                " AND http_status != 429 ORDER BY request_time",
                client_ip,
                now - window - block,
            )
        )
        times = [row[0] for row in self.env.cr.fetchall()]
        wait = 0
        for index in range(limit - 1, len(times)):
            if times[index] - times[index - limit + 1] <= window:
                wait = max(wait, (times[index] + block - now).total_seconds())
        return wait

    @api.model
    def _retry_after(self, service, client_ip, now):
        """R23: seconds before this request would be allowed (at least 1), or 0
        when it is allowed now."""
        waits = [self._failure_wait(client_ip, now)]
        if service in LIMITED_SERVICES:
            per_minute, per_hour = self._limits(service)
            waits += [
                self._window_wait(
                    now, timedelta(minutes=1), per_minute, client_ip, service
                ),
                self._window_wait(
                    now, timedelta(hours=1), per_hour, client_ip, service
                ),
                self._window_wait(
                    now,
                    timedelta(minutes=1),
                    self._param(GLOBAL_LIMIT_PARAM, GLOBAL_LIMIT_DEFAULT),
                ),
            ]
        wait = max(waits)
        if wait <= 0:
            return 0
        return max(1, math.ceil(wait))

    # ------------------------------------------------------------------
    # Retention (R29)
    # ------------------------------------------------------------------

    @api.model
    def _cron_purge(self):
        """R29 (our design): lines older than 90 days are deleted."""
        limit = fields.Datetime.now() - timedelta(days=LOG_RETENTION_DAYS)
        self.search([("request_time", "<", limit)]).unlink()
