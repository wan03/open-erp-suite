# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fixtures for specs/currency_rate_update_bcrd.md (R45, R46).

The workbooks are generated here with openpyxl, with fictional values, in the
layout the spec measured on BCRD's files (R8, R9). Nothing from BCRD is committed
(R4). Downloads go to a fake HTTP server on 127.0.0.1 (R46, R47).
"""

import io
import logging
import math
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import openpyxl

from odoo import Command
from odoo.tests import TransactionCase

_logger = logging.getLogger(__name__)
# OCA logs a failed run at WARNING (R33, R55).
OCA_LOGGER = "odoo.addons.currency_rate_update.models.res_currency_rate_provider"

USD_HEADER = ["Año", "Mes", "Día", "Compra", "Venta"]
# Acceptance data U1 (spec, "Acceptance tests"): sheet rows 4 to 9.
U1_ROWS = [
    [2025, "Dic", 30, 60, 60.5],
    [2025, "Dic ", 31, 60.0, 60.4],
    [2026, "Nov", 5, 58.1, 58.5],
    [2026, "Nov", 6, 58.2, 58.6],
    [2026, "Nov", 10, 58.3, 58.7],
    [2026, "Nov", 11, 58.4, 58.8],
]
OTHER_HEADER = [
    "Año",
    "Mes",
    "Día",
    "DOLAR CANADIENSE",
    "EURO",
    "YEN JAPONES",
    "DOLAR ESTADOUNIDENSE",
    "*BOLIVAR FUERTE VENEZOLANO",
]
# Acceptance data O1: sheet rows 4 to 7.
O1_ROWS = [
    [2026, "Nov", 5, 41.1, 67.1, 0.38, 58.1, 0.07],
    [2026, "Nov", 6, 41.2, 67.2, 0.381, 58.2, 0.07],
    [2026, "Nov", 10, 41.3, 67.3, 0.382, 58.3, 0.07],
    [2026, "Nov", 11, 41.4, 67.4, 0.383, 58.4, 0.07],
]


def cut_after(rows, day):
    """U2/O2 and friends: the rows up to 2026-11-<day>."""
    return [r for r in rows if r[0] < 2026 or r[2] <= day]


def make_workbook(
    sheet,
    header,
    rows,
    trailing_empty=3,
    footnote=None,
    title="Tasas de prueba",
    extra_sheets=("Mensual",),
    blank_rows=1,
):
    """Build an .xlsx in BCRD's measured layout (R8, R9): a title row, an empty
    row, the header row (row 3, later with more blank rows), the data rows,
    trailing empty rows (cells that exist but hold no value) and an optional
    footnote row."""
    workbook = openpyxl.Workbook()
    for name in extra_sheets:
        workbook.create_sheet(name).append(["Promedios de prueba"])
    daily = workbook.active
    daily.title = sheet
    daily.append([title])
    for _blank in range(blank_rows):
        daily.append([])
    daily.append(header)
    for row in rows:
        daily.append(list(row))
    start = daily.max_row + 1
    for offset in range(trailing_empty):
        for column in range(1, len(header) + 1):
            daily.cell(row=start + offset, column=column).number_format = "0.0000"
    if footnote:
        daily.cell(row=start + trailing_empty, column=1, value=footnote)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def usd_workbook(rows=None, **kwargs):
    return make_workbook(
        kwargs.pop("sheet", "Diaria"),
        kwargs.pop("header", USD_HEADER),
        U1_ROWS if rows is None else rows,
        **kwargs,
    )


def other_workbook(rows=None, **kwargs):
    kwargs.setdefault("trailing_empty", 2)
    kwargs.setdefault("footnote", "* Nota de prueba")
    return make_workbook(
        kwargs.pop("sheet", "Diario"),
        kwargs.pop("header", OTHER_HEADER),
        O1_ROWS if rows is None else rows,
        **kwargs,
    )


class FakeBcrdServer:
    """A fake CDN on 127.0.0.1 (R46).

    ``routes`` maps a path to a response: ``("file", bytes)``, ``("status",
    code)``, ``("redirect", location)``, ``("stall", seconds)`` (headers, then
    silence) or ``("big", size)`` (a body of ``size`` bytes that starts like a
    ZIP file). ``log`` keeps (method, path, headers) of every request.
    """

    def __init__(self):
        self.routes = {}
        self.log = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def do_GET(self):
                server.log.append(("GET", self.path, dict(self.headers.items())))
                kind, value = server.routes.get(self.path, ("status", 404))
                try:
                    self._answer(kind, value)
                except (BrokenPipeError, ConnectionResetError) as error:
                    # The module hung up on purpose (size limit, timeout).
                    _logger.debug("fake BCRD server: %s", error)

            def do_HEAD(self):  # pragma: no cover - the module only GETs
                server.log.append(("HEAD", self.path, dict(self.headers.items())))
                self.send_response(405)
                self.end_headers()

            def _answer(self, kind, value):
                if kind == "file":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(value)))
                    self.send_header("Last-Modified", "Fri, 06 Nov 2026 21:15:00 GMT")
                    self.end_headers()
                    self.wfile.write(value)
                elif kind == "status":
                    body = b"<html>error</html>"
                    self.send_response(value)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif kind == "redirect":
                    self.send_response(302)
                    self.send_header("Location", value)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                elif kind == "stall":
                    self.send_response(200)
                    self.send_header("Content-Length", "100000")
                    self.end_headers()
                    self.wfile.flush()
                    time.sleep(value)
                elif kind == "big":
                    # No Content-Length: the limit must hold while reading.
                    self.send_response(200)
                    self.send_header("Connection", "close")
                    self.end_headers()
                    chunk = b"PK\x03\x04" + b"\0" * (1024 * 1024 - 4)
                    sent = 0
                    while sent < value:
                        self.wfile.write(chunk)
                        sent += len(chunk)
                    self.close_connection = True

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def paths(self):
        return [path for _method, path, _headers in self.log]

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class BcrdCommon(TransactionCase):
    """Common data of the acceptance tests: fictional company, currencies,
    provider and fake server (spec, "Acceptance tests")."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = FakeBcrdServer()
        cls.addClassCleanup(cls.server.stop)
        params = cls.env["ir.config_parameter"].sudo()
        params.set_param("currency_rate_update_bcrd.usd_url", cls.server.url("/usd"))
        params.set_param(
            "currency_rate_update_bcrd.other_url", cls.server.url("/other")
        )
        params.set_param("currency_rate_update_bcrd.test_allowed_hosts", "127.0.0.1")
        # The test user has no time zone: OCA's "today" is the UTC date.
        cls.env.user.tz = False
        cls.Rate = cls.env["res.currency.rate"]
        cls.Provider = cls.env["res.currency.rate.provider"]
        cls.dop = cls.env.ref("base.DOP")
        cls.usd = cls.env.ref("base.USD")
        cls.eur = cls.env.ref("base.EUR")
        cls.cad = cls.env.ref("base.CAD")
        cls.jpy = cls.env.ref("base.JPY")
        (cls.dop | cls.usd | cls.eur | cls.cad | cls.jpy).active = True
        # Rates shared by every company would blur the conversions below.
        cls.Rate.search([("company_id", "=", False)]).unlink()
        cls.company = cls.env["res.company"].create(
            {
                "name": "Cambios Ficticios SRL",
                "currency_id": cls.dop.id,
                "vat": "199000099",
                "currency_rates_autoupdate": True,
            }
        )
        cls.env.user.company_ids += cls.company
        cls.provider = cls.Provider.create(
            {
                "service": "bcrd",
                "company_id": cls.company.id,
                "currency_ids": [Command.set((cls.usd | cls.eur).ids)],
                "interval_type": "days",
                "interval_number": 1,
            }
        )
        cls.serve()

    @classmethod
    def serve(cls, usd=None, other=None):
        """Serve U1 and O1 unless told otherwise."""
        cls.server.routes["/usd"] = ("file", usd or usd_workbook())
        cls.server.routes["/other"] = ("file", other or other_workbook())

    # -- helpers ---------------------------------------------------------------

    def run_wizard(self, date_from, date_to, providers=None):
        wizard = self.env["res.currency.rate.update.wizard"].create(
            {
                "date_from": date_from,
                "date_to": date_to,
                "provider_ids": [Command.set((providers or self.provider).ids)],
            }
        )
        wizard.action_update()

    def run_wizard_failing(self, date_from, date_to, providers=None):
        """Run the wizard for a run that fails: OCA logs it at WARNING."""
        with self.assertLogs(OCA_LOGGER, "WARNING") as logs:
            self.run_wizard(date_from, date_to, providers)
        self.assertIn("failed to obtain data", logs.output[0])

    def rates(self, currency, company=None):
        """{date: inverse_company_rate} of a company's records for a currency."""
        records = self.Rate.search(
            [
                ("company_id", "=", (company or self.company).id),
                ("currency_id", "=", currency.id),
            ]
        )
        return {r.name: r.inverse_company_rate for r in records}

    def record(self, currency, day, company=None):
        return self.Rate.search(
            [
                ("company_id", "=", (company or self.company).id),
                ("currency_id", "=", currency.id),
                ("name", "=", day),
            ]
        )

    def assertRates(self, currency, expected, company=None):
        """The company's records for ``currency`` are exactly ``expected``
        ({date: DOP value}), compared with a relative tolerance of 1e-9."""
        actual = self.rates(currency, company)
        self.assertEqual(
            sorted(actual), sorted(expected), f"dates of {currency.name} rates"
        )
        for day, value in expected.items():
            self.assertTrue(
                math.isclose(actual[day], value, rel_tol=1e-9),
                f"{currency.name} on {day}: {actual[day]!r} != {value!r}",
            )

    def assertConverts(self, amount, currency, day, expected, company=None):
        result = currency._convert(
            amount, (company or self.company).currency_id, company or self.company, day
        )
        self.assertAlmostEqual(result, expected, places=2)

    def failure_messages(self, provider=None):
        provider = provider or self.provider
        return provider.message_ids.filtered(
            lambda m: "failed to obtain data" in (m.body or "")
        )

    def notes(self, provider=None):
        provider = provider or self.provider
        return provider.message_ids.filtered(
            lambda m: "skipped" in (m.body or "").lower()
        )
