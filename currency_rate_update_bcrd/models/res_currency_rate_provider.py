# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The BCRD provider for OCA's currency_rate_update
(specs/currency_rate_update_bcrd.md)."""

import bisect
import logging
from datetime import timedelta
from urllib.parse import urljoin, urlsplit

import requests
from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import config

from .bcrd_workbook import WorkbookError, read_daily_sheet

_logger = logging.getLogger(__name__)

SERVICE = "bcrd"
# R14: system parameters holding the two addresses, and R16's test hosts.
PARAM_USD_URL = "currency_rate_update_bcrd.usd_url"
PARAM_OTHER_URL = "currency_rate_update_bcrd.other_url"
PARAM_TEST_HOSTS = "currency_rate_update_bcrd.test_allowed_hosts"
# R15-R17
TIMEOUT = 30
USER_AGENT = "currency_rate_update_bcrd/19.0"
MAX_REDIRECTS = 3
MAX_BYTES = 20 * 1024 * 1024
ZIP_SIGNATURE = b"PK\x03\x04"
ALLOWED_DOMAIN = "bancentral.gov.do"
# R8, R9: file names (used in messages, whatever the configured address) and
# daily sheets.
USD_FILE = "TASA_DOLAR_REFERENCIA_MC.xlsx"
OTHER_FILE = "TASAS_CONVERTIBLES_OTRAS_MONEDAS.xlsx"
USD_SHEET = "Diaria"
OTHER_SHEET = "Diario"
# R21: the other workbook's columns that are read.
OTHER_COLUMNS = {
    "AUD": "DOLAR AUSTRALIANO",
    "BRL": "REAL BRASILENO",
    "CAD": "DOLAR CANADIENSE",
    "CHF": "FRANCO SUIZO",
    "CNY": "YUAN CHINO",
    "DKK": "CORONA DANESA",
    "EUR": "EURO",
    "GBP": "LIBRA ESTERLINA",
    "JPY": "YEN JAPONES",
    "NOK": "CORONA NORUEGA",
    "SEK": "CORONA SUECA",
}
USD_COLUMNS = {"buy": "COMPRA", "sell": "VENTA"}
# R31
SUPPORTED_CURRENCIES = ["DOP", "USD", "EUR"] + sorted(set(OTHER_COLUMNS) - {"EUR"})
# R24, R26, R27: the longest gap accepted between market days, and the margin
# of the clean-up and of the "next rate" look-ahead.
MAX_GAP = timedelta(days=7)
NOTE_FIRST_ROWS = 5
# Key in the cursor's cache under which _obtain_rates hands each provider's run
# to _update.
RUNS_KEY = "currency_rate_update_bcrd.runs"


def next_weekday(day):
    """The next Monday-Friday after ``day`` (R24, R25)."""
    day += timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


class ResCurrencyRateProvider(models.Model):
    _inherit = "res.currency.rate.provider"

    service = fields.Selection(
        selection_add=[(SERVICE, "Banco Central de la República Dominicana")],
        ondelete={SERVICE: "set default"},
    )
    bcrd_date_rule = fields.Selection(
        selection=[("applicable", "Day it is used"), ("market", "BCRD market date")],
        string="Date rule",
        required=True,
        default="applicable",
        help="Day it is used: each rate is dated the next market day after BCRD "
        "publishes it, which is how DGII lists the rates (a Friday rate applies "
        "from Monday). Until that day is known, the newest rate is dated the next "
        "weekday and moved if that day turns out to be a holiday.\n"
        "BCRD market date: each rate is dated the day of the market that set it, "
        "as in BCRD's files and certificates.",
    )
    bcrd_usd_side = fields.Selection(
        selection=[("buy", "Buy"), ("sell", "Sell")],
        string="USD rate",
        required=True,
        default="buy",
        help="Which of BCRD's two US dollar reference rates to store. DGII and the "
        "Junta Monetaria use the buy rate. BCRD publishes one rate only for the "
        "other currencies, so this setting changes the US dollar only.",
    )

    # -- OCA's hooks -----------------------------------------------------------

    def _get_supported_currencies(self):
        self.ensure_one()
        if self.service != SERVICE:
            return super()._get_supported_currencies()
        # R31, R44: a static list, no request.
        return list(SUPPORTED_CURRENCIES)

    def _obtain_rates(self, base_currency, currencies, date_from, date_to):
        self.ensure_one()
        if self.service != SERVICE:
            return super()._obtain_rates(base_currency, currencies, date_from, date_to)
        if base_currency not in SUPPORTED_CURRENCIES:
            raise UserError(
                self.env._(
                    "BCRD rates can be stored only for a company whose currency is "
                    "one of %(supported)s. This company's currency is %(currency)s.",
                    supported=", ".join(SUPPORTED_CURRENCIES),
                    currency=base_currency,
                )
            )
        requested = [
            c for c in currencies if c in SUPPORTED_CURRENCIES and c != base_currency
        ]
        needed = (set(requested) | {base_currency}) - {"DOP"}

        # R18: only the workbooks the run needs, each once.
        series = {}
        market_days = set()
        files = []
        if "USD" in needed:
            usd_column = USD_COLUMNS[self.bcrd_usd_side]
            sheet = self._bcrd_read(
                PARAM_USD_URL, USD_FILE, USD_SHEET, {usd_column: "USD"}, files
            )
            series.update(sheet.values)
            market_days |= sheet.dates
        others = sorted(needed - {"USD"})
        if others:
            sheet = self._bcrd_read(
                PARAM_OTHER_URL,
                OTHER_FILE,
                OTHER_SHEET,
                {OTHER_COLUMNS[c]: c for c in others},
                files,
            )
            series.update(sheet.values)
            market_days |= sheet.dates

        # R30: DOP values of each currency, divided by the company currency's.
        series["DOP"] = dict.fromkeys(market_days, 1.0)
        base = series[base_currency]
        values = {
            currency: {
                day: value / base[day]
                for day, value in series[currency].items()
                if day in base
            }
            for currency in requested
        }

        # R24, R27: dates.
        days = sorted(market_days)
        result = {}
        for currency, by_market_day in values.items():
            if self.bcrd_date_rule == "market":
                dated = by_market_day
                selected = {d: v for d, v in dated.items() if date_from <= d <= date_to}
            else:
                dated = {
                    self._bcrd_applicable_date(days, d): v
                    for d, v in sorted(by_market_day.items())
                }
                selected = {d: v for d, v in dated.items() if date_from <= d <= date_to}
                later = sorted(
                    d
                    for d in dated
                    if d > date_to and d >= date_from and d <= date_to + MAX_GAP
                )
                if later:
                    selected[later[0]] = dated[later[0]]
            for day, value in selected.items():
                # R28: units of company currency per unit of the currency.
                result.setdefault(day.isoformat(), {})[currency] = {"inverted": value}

        newest = days[-1] if days else None
        # Handed to _update, which finishes the run once OCA has written it.
        self.env.cr.cache.setdefault(RUNS_KEY, {})[self.id] = dict(
            currencies=requested,
            market_days=market_days,
            newest=newest,
            written={
                currency: {
                    fields.Date.to_date(day)
                    for day, rates in result.items()
                    if currency in rates
                }
                for currency in requested
            },
            files=files,
        )
        _logger.info(
            "BCRD provider %s (company %s): window %s to %s, %s, "
            "newest market date %s, %s rates",
            self.id,
            self.company_id.name,
            date_from,
            date_to,
            "; ".join(
                f"{f['file']} {f['size']} bytes, Last-Modified {f['last_modified']}"
                for f in files
            ),
            newest,
            sum(len(rates) for rates in result.values()),
        )
        return result

    def _update(self, date_from, date_to, newest_only=False):
        others = self.filtered(lambda p: p.service != SERVICE)
        if others:
            super(ResCurrencyRateProvider, others)._update(
                date_from, date_to, newest_only=newest_only
            )
        runs = self.env.cr.cache.setdefault(RUNS_KEY, {})
        for provider in self - others:
            runs.pop(provider.id, None)
            super(ResCurrencyRateProvider, provider)._update(
                date_from, date_to, newest_only=newest_only
            )
            # Present only when _obtain_rates succeeded (R26, R35).
            run = runs.pop(provider.id, None)
            if run:
                provider._bcrd_after_run(run, date_from, date_to, newest_only)
        return None

    # -- dates ------------------------------------------------------------------

    @api.model
    def _bcrd_applicable_date(self, days, market_day):
        """R24.1, R25: the next market day after ``market_day``, or the next
        weekday when there is none yet or it is more than 7 days away."""
        index = bisect.bisect_right(days, market_day)
        if index < len(days) and days[index] - market_day <= MAX_GAP:
            return days[index]
        return next_weekday(market_day)

    # -- after a successful run --------------------------------------------------

    def _bcrd_after_run(self, run, date_from, date_to, newest_only):
        self.ensure_one()
        deleted = 0
        if self.bcrd_date_rule == "applicable" and run["newest"]:
            deleted = self._bcrd_remove_stale(run, date_from, date_to, newest_only)
        _logger.info(
            "BCRD provider %s (company %s): %s provisional rates removed",
            self.id,
            self.company_id.name,
            deleted,
        )
        self._bcrd_post_skipped_note(run["files"])

    def _bcrd_remove_stale(self, run, date_from, date_to, newest_only):
        """R26: remove the provider's provisional records that the files now
        show to be on a day without market."""
        written = run["written"]
        if newest_only:
            newest_written = max(
                (day for days in written.values() for day in days), default=None
            )
            written = {
                c: {d for d in days if d == newest_written}
                for c, days in written.items()
            }
        start = min(date_from, date_to) - MAX_GAP
        end = max(date_from, date_to) + MAX_GAP
        currencies = self.env["res.currency"].search(
            [("name", "in", run["currencies"])]
        )
        candidates = self.env["res.currency.rate"].search(
            [
                ("company_id", "=", self.company_id.id),
                ("currency_id", "in", currencies.ids),
                ("provider_id", "=", self.id),
                ("name", ">=", start),
                ("name", "<=", end),
                ("name", "<", run["newest"]),
            ]
        )
        stale = candidates.filtered(
            lambda r: r.name not in run["market_days"]
            # A date written by this very run is not stale (R24.1's gap rule
            # can write one before the newest market date).
            and r.name not in written.get(r.currency_id.name, ())
        )
        stale.unlink()
        return len(stale)

    def _bcrd_post_skipped_note(self, files):
        """R35: one note listing the skipped rows and cells of each file."""
        lines = []
        for info in files:
            rows, cells = info["skipped_rows"], info["skipped_cells"]
            if not rows and not cells:
                continue
            lines.append(
                self.env._(
                    "%(file)s: %(rows)s, %(cells)s.",
                    file=info["file"],
                    rows=self._bcrd_count_text(rows, "row"),
                    cells=self._bcrd_count_text(cells, "cell"),
                )
            )
        if not lines:
            return
        intro = self.env._(
            "BCRD rates were updated, but some rows or cells of BCRD's files could "
            "not be read and were skipped. This usually means that the file layout "
            "has changed."
        )
        body = Markup("<p>%s</p><ul>%s</ul>") % (
            intro,
            Markup("").join(Markup("<li>%s</li>") % escape(line) for line in lines),
        )
        self.message_post(body=body)

    def _bcrd_count_text(self, row_numbers, kind):
        first = ", ".join(str(n) for n in row_numbers[:NOTE_FIRST_ROWS])
        count = len(row_numbers)
        if kind == "row":
            if not count:
                return self.env._("0 skipped rows")
            if count == 1:
                return self.env._("1 skipped row (sheet row %(rows)s)", rows=first)
            return self.env._(
                "%(count)s skipped rows (sheet rows %(rows)s)", count=count, rows=first
            )
        if not count:
            return self.env._("0 skipped cells")
        if count == 1:
            return self.env._("1 skipped cell (sheet row %(rows)s)", rows=first)
        return self.env._(
            "%(count)s skipped cells (sheet rows %(rows)s)", count=count, rows=first
        )

    # -- downloads ----------------------------------------------------------------

    def _bcrd_read(self, param, file_name, sheet_name, columns, files):
        """Download one workbook and read its daily sheet (R15-R23)."""
        url = self.env["ir.config_parameter"].sudo().get_param(param) or ""
        content, last_modified = self._bcrd_download(url, file_name)
        try:
            sheet = read_daily_sheet(content, sheet_name, columns)
        except WorkbookError as error:
            raise UserError(self._bcrd_layout_message(error, file_name)) from error
        files.append(
            {
                "file": file_name,
                "size": len(content),
                "last_modified": last_modified or "unknown",
                "skipped_rows": sheet.skipped_rows,
                "skipped_cells": sheet.skipped_cells,
            }
        )
        return sheet

    def _bcrd_layout_message(self, error, file_name):
        params = dict(error.params, file=file_name)
        if error.code == "sheet":
            return self.env._(
                'BCRD file %(file)s has no daily sheet named "%(sheet)s".', **params
            )
        if error.code == "header":
            return self.env._(
                "BCRD file %(file)s: no header row with the year, month and day "
                'columns was found in the first rows of sheet "%(sheet)s".',
                **params,
            )
        if error.code == "column":
            return self.env._(
                'BCRD file %(file)s: sheet "%(sheet)s" has no column %(columns)s.',
                **params,
            )
        if error.code == "duplicate":
            return self.env._(
                'BCRD file %(file)s: sheet "%(sheet)s" has two rows dated %(date)s, '
                "so the right rate is unknown.",
                **params,
            )
        return self.env._(
            "BCRD file %(file)s could not be read as an Excel workbook: %(error)s",
            **params,
        )

    def _bcrd_test_hosts(self):
        """R16: extra hosts, honoured only when Odoo runs its tests."""
        if not config["test_enable"]:
            return set()
        value = self.env["ir.config_parameter"].sudo().get_param(PARAM_TEST_HOSTS) or ""
        return {host.strip().lower() for host in value.split(",") if host.strip()}

    def _bcrd_check_url(self, url, file_name):
        """R16: https on bancentral.gov.do or one of its subdomains, checked
        before any connection."""
        parts = urlsplit(url or "")
        host = (parts.hostname or "").lower()
        allowed = parts.scheme == "https" and (
            host == ALLOWED_DOMAIN or host.endswith("." + ALLOWED_DOMAIN)
        )
        if not allowed and host and parts.scheme in ("http", "https"):
            test_hosts = self._bcrd_test_hosts()
            allowed = host in test_hosts or parts.netloc.lower() in test_hosts
        if not allowed or parts.username or parts.password:
            raise UserError(
                self.env._(
                    "BCRD file %(file)s: the address %(url)s is not allowed. Only "
                    "https:// addresses on bancentral.gov.do are requested.",
                    file=file_name,
                    url=url or '""',
                )
            )

    def _bcrd_download(self, url, file_name):
        """R15-R17: one GET per address, redirects followed here (at most 3),
        the body streamed and limited to 20 MB. Returns (bytes, Last-Modified)."""
        for _hop in range(MAX_REDIRECTS + 1):
            self._bcrd_check_url(url, file_name)
            try:
                response = requests.get(
                    url,
                    headers={"User-Agent": USER_AGENT},
                    timeout=TIMEOUT,
                    allow_redirects=False,
                    stream=True,
                )
            except requests.RequestException as error:
                raise UserError(self._bcrd_network_message(file_name, error)) from error
            try:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                content = self._bcrd_body(response, file_name)
                return content, response.headers.get("Last-Modified")
            finally:
                response.close()
        raise UserError(
            self.env._(
                "BCRD file %(file)s: more than %(count)s redirects.",
                file=file_name,
                count=MAX_REDIRECTS,
            )
        )

    def _bcrd_body(self, response, file_name):
        if response.status_code != 200:
            raise UserError(
                self.env._(
                    "BCRD file %(file)s: the server answered %(status)s.",
                    file=file_name,
                    status=response.status_code,
                )
            )
        too_large = UserError(
            self.env._(
                "BCRD file %(file)s is larger than 20 MB; it was not read.",
                file=file_name,
            )
        )
        length = response.headers.get("Content-Length")
        if length and length.isdigit() and int(length) > MAX_BYTES:
            raise too_large
        chunks = []
        size = 0
        try:
            for chunk in response.iter_content(chunk_size=65536):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise too_large
                chunks.append(chunk)
        except requests.RequestException as error:
            raise UserError(self._bcrd_network_message(file_name, error)) from error
        content = b"".join(chunks)
        if not content.startswith(ZIP_SIGNATURE):
            raise UserError(
                self.env._(
                    "BCRD file %(file)s is not an Excel workbook (.xlsx).",
                    file=file_name,
                )
            )
        return content

    def _bcrd_network_message(self, file_name, error):
        return self.env._(
            "BCRD file %(file)s could not be downloaded: %(error)s",
            file=file_name,
            error=str(error) or type(error).__name__,
        )

    # -- morning retry (R38) ------------------------------------------------------

    @api.model
    def _bcrd_scheduled_update(self):
        """OCA's scheduled update, for BCRD providers only."""
        return self.with_context(bcrd_scheduled_only=True)._scheduled_update()

    @api.model
    def _search(self, domain, *args, **kwargs):
        if self.env.context.get("bcrd_scheduled_only"):
            domain = Domain.AND([Domain(domain), Domain("service", "=", SERVICE)])
        return super()._search(domain, *args, **kwargs)
