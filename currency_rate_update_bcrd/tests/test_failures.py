# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Acceptance tests 13-15 of specs/currency_rate_update_bcrd.md ("Failures"),
and the download and reading rules they rest on (R16-R23, R33, R35)."""

import contextlib
from datetime import date
from unittest import mock

import requests
import urllib3.util.connection

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import _super_send
from odoo.tools import file_open

from ..models.bcrd_workbook import normalize
from .common import (
    O1_ROWS,
    OTHER_HEADER,
    U1_ROWS,
    USD_HEADER,
    BcrdCommon,
    other_workbook,
    usd_workbook,
)

MODELS = "odoo.addons.currency_rate_update_bcrd.models.res_currency_rate_provider"


@contextlib.contextmanager
def watch_connections():
    """Record every URL handed to requests and every socket connection."""
    sent, connected = [], []
    previous_send = requests.sessions.Session.send
    previous_connect = urllib3.util.connection.create_connection

    def send(session, request, **kwargs):
        sent.append(request.url)
        return previous_send(session, request, **kwargs)

    def connect(address, *args, **kwargs):
        connected.append(address)
        return previous_connect(address, *args, **kwargs)

    with (
        mock.patch.object(requests.sessions.Session, "send", send),
        mock.patch.object(urllib3.util.connection, "create_connection", connect),
    ):
        yield sent, connected


@tagged("post_install", "-at_install")
class TestFailures(BcrdCommon):
    def assertFailure(self, *fragments):
        """No rate was written and OCA's failure message names the reason."""
        self.assertFalse(self.Rate.search([("company_id", "=", self.company.id)]))
        messages = self.failure_messages()
        self.assertEqual(len(messages), 1)
        for fragment in fragments:
            self.assertIn(fragment, messages.body)
        messages.unlink()

    def run_and_fail(self, *fragments):
        self.run_wizard(date(2026, 11, 1), date(2026, 11, 11))
        self.assertFailure(*fragments)

    # -- test 13: downloads ------------------------------------------------------

    def test_13a_not_found(self):
        """R17, R33 (test 13a): a 404 on the USD file fails the run, and no EUR
        rate is written either, although the other file was fine."""
        self.server.routes["/usd"] = ("status", 404)
        self.run_and_fail("404", "TASA_DOLAR_REFERENCIA_MC")
        self.assertFalse(self.rates(self.eur))

    def test_13b_server_error(self):
        """R17, R33 (test 13b): a 500 fails the run."""
        self.server.routes["/usd"] = ("status", 500)
        self.run_and_fail("500")

    def test_13c_redirect_to_other_host(self):
        """R16 (test 13c): a redirect outside BCRD's hosts fails before any
        connection is made to it."""
        self.server.routes["/usd"] = ("redirect", "https://example.org/x.xlsx")
        self.server.log.clear()
        with watch_connections() as (sent, connected):
            self.run_and_fail("example.org")
        self.assertFalse([url for url in sent if "example.org" in url])
        self.assertEqual({host for host, _port in connected}, {"127.0.0.1"})
        self.assertNotIn("/x.xlsx", self.server.paths())

    def test_13d_redirect_to_plain_http(self):
        """R16 (test 13d): a redirect to BCRD's host over plain HTTP fails
        before any connection is made to it."""
        self.server.routes["/usd"] = ("redirect", "http://bancentral.gov.do/x.xlsx")
        with watch_connections() as (sent, connected):
            self.run_and_fail("http://bancentral.gov.do/x.xlsx")
        self.assertFalse([url for url in sent if "bancentral" in url])
        self.assertEqual({host for host, _port in connected}, {"127.0.0.1"})

    def test_13e_too_large(self):
        """R17 (test 13e): a body over 20 MB fails the run."""
        self.server.routes["/usd"] = ("big", 21 * 1024 * 1024)
        self.run_and_fail("20 MB")

    def test_13f_not_a_workbook(self):
        """R17 (test 13f): a body that is not a ZIP file fails the run."""
        self.server.routes["/usd"] = ("file", b"<html>error</html>")
        self.run_and_fail("not an Excel workbook")

    def test_13g_stalled(self):
        """R15, R33 (test 13g): a server that stalls after its headers times
        out (the timeout is lowered to 1 s for the test)."""
        self.server.routes["/usd"] = ("stall", 4)

        def send(session, request, **kwargs):
            # Odoo's test guard raises short timeouts to 10 s; keep 1 s here,
            # still for the fake server only.
            self.assertTrue(request.url.startswith(self.server.url("/")))
            return _super_send(session, request, **kwargs)

        with (
            mock.patch(MODELS + ".TIMEOUT", 1),
            mock.patch.object(requests.sessions.Session, "send", send),
        ):
            self.run_and_fail("TASA_DOLAR_REFERENCIA_MC")

    def test_redirects_followed(self):
        """R16: allowed redirects are followed by the module, at most 3."""
        self.server.routes["/r1"] = ("redirect", "/r2")
        self.server.routes["/r2"] = ("redirect", self.server.url("/usd"))
        self.env["ir.config_parameter"].sudo().set_param(
            "currency_rate_update_bcrd.usd_url", self.server.url("/r1")
        )
        self.provider.currency_ids = self.usd
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 6))
        self.assertTrue(self.rates(self.usd))
        self.assertFalse(self.failure_messages())

        self.Rate.search([("company_id", "=", self.company.id)]).unlink()
        for hop in range(4):
            self.server.routes[f"/h{hop}"] = ("redirect", f"/h{hop + 1}")
        self.server.routes["/h4"] = self.server.routes["/usd"]
        self.env["ir.config_parameter"].sudo().set_param(
            "currency_rate_update_bcrd.usd_url", self.server.url("/h0")
        )
        self.run_and_fail("redirect")
        self.assertNotIn("/h4", self.server.paths())

    def test_url_rule(self):
        """R16, R46: only https on bancentral.gov.do or its subdomains; the
        test hosts are allowed (over http too) only in test mode."""
        provider = self.provider
        good = [
            "https://bancentral.gov.do/x.xlsx",
            "https://cdn.bancentral.gov.do/documents/x.xlsx",
            "https://CDN.BANCENTRAL.GOV.DO/x.xlsx",
            self.server.url("/usd"),
        ]
        bad = [
            "http://cdn.bancentral.gov.do/x.xlsx",
            "ftp://cdn.bancentral.gov.do/x.xlsx",
            "https://evilbancentral.gov.do/x.xlsx",
            "https://bancentral.gov.do.example.org/x.xlsx",
            "https://bancentral.gov.do@example.org/x.xlsx",
            "https://example.org/x.xlsx",
            "http://127.0.0.2/x.xlsx",
            "http://localhost/x.xlsx",
            "",
        ]
        for url in good:
            provider._bcrd_check_url(url, "TEST.xlsx")
        for url in bad:
            with self.assertRaises(UserError, msg=url):
                provider._bcrd_check_url(url, "TEST.xlsx")
        # Outside test mode the extra hosts have no effect.
        with (
            mock.patch(MODELS + ".config", {"test_enable": False}),
            self.assertRaises(UserError),
        ):
            provider._bcrd_check_url(self.server.url("/usd"), "TEST.xlsx")
        provider._bcrd_check_url("https://cdn.bancentral.gov.do/x.xlsx", "TEST.xlsx")

    def test_url_parameters(self):
        """R14: the two addresses are system parameters, set at install to
        BCRD's addresses (R6)."""
        params = self.env["ir.config_parameter"].sudo()
        data = self.env.ref("currency_rate_update_bcrd.param_usd_url")
        self.assertEqual(data.key, "currency_rate_update_bcrd.usd_url")
        self.assertEqual(
            self.env.ref("currency_rate_update_bcrd.param_other_url").key,
            "currency_rate_update_bcrd.other_url",
        )
        # setUpClass pointed them at the fake server; the shipped values are
        # BCRD's CDN addresses.
        self.assertTrue(params.get_param("currency_rate_update_bcrd.usd_url"))
        base = (
            "https://cdn.bancentral.gov.do/documents/estadisticas/"
            "mercado-cambiario/documents/"
        )
        with file_open("currency_rate_update_bcrd/data/ir_config_parameter.xml") as f:
            content = f.read()
        self.assertIn(base + "TASA_DOLAR_REFERENCIA_MC.xlsx", content)
        self.assertIn(base + "TASAS_CONVERTIBLES_OTRAS_MONEDAS.xlsx", content)

    # -- test 14: layout ---------------------------------------------------------

    def test_14a_sheet_missing(self):
        """R19 (test 14a): no daily sheet: the message names it."""
        self.serve(usd=usd_workbook(sheet="Hoja1"))
        self.run_and_fail("Diaria")

    def test_14b_column_missing(self):
        """R21 (test 14b): Compra renamed: the message names COMPRA."""
        header = ["Año", "Mes", "Día", "Compra USD", "Venta"]
        self.serve(usd=usd_workbook(header=header))
        self.run_and_fail("COMPRA")

    def test_14c_currency_column_missing(self):
        """R21 (test 14c): EURO missing while EUR is requested."""
        header = [h for h in OTHER_HEADER if h != "EURO"]
        rows = [r[:4] + r[5:] for r in O1_ROWS]
        self.serve(other=other_workbook(rows, header=header))
        self.run_and_fail("EURO")

    def test_14d_duplicate_date(self):
        """R23 (test 14d): two rows dated 2026-11-06 fail the run."""
        rows = U1_ROWS + [[2026, "Nov", 6, 58.25, 58.65]]
        self.serve(usd=usd_workbook(rows))
        self.run_and_fail("2026-11-06")

    def test_header_not_found(self):
        """R21: no header row among the first 10 rows."""
        self.serve(usd=usd_workbook(header=["Fecha", "Mes", "Día", "Compra", "Venta"]))
        self.run_and_fail("TASA_DOLAR_REFERENCIA_MC")

    def test_unreadable_zip(self):
        """R17, R19: a ZIP that is not a workbook fails the run."""
        self.serve(usd=b"PK\x03\x04" + b"\0" * 200)
        self.run_and_fail("TASA_DOLAR_REFERENCIA_MC")

    def test_flexible_layout(self):
        """R19, R20, R21: the sheet name ignores case, accents and spaces; the
        header row may move; columns are found by name, not position."""
        header = ["AÑO ", "mes", "DIA", "Venta", " compra"]
        rows = [r[:3] + [r[4], r[3]] for r in U1_ROWS]
        workbook = usd_workbook(
            rows, header=header, sheet=" DIÁRIA", title="X", blank_rows=4
        )
        self.serve(usd=workbook)
        self.provider.bcrd_date_rule = "market"
        self.provider.currency_ids = self.usd
        self.run_wizard(date(2026, 11, 5), date(2026, 11, 5))
        self.assertRates(self.usd, {date(2026, 11, 5): 58.1})

    def test_normalize(self):
        """R20: labels are compared without accents, case, leading asterisks
        or extra spaces."""
        self.assertEqual(normalize("*BOLIVAR FUERTE VENEZOLANO "), "BOLIVAR FUERTE VENEZOLANO")
        self.assertEqual(normalize("Día"), "DIA")
        self.assertEqual(normalize("Año"), "ANO")
        self.assertEqual(normalize("  Real   Brasileño "), "REAL BRASILENO")
        self.assertEqual(normalize(None), "")
        self.assertEqual(normalize(2026), "2026")

    # -- test 15: skipped rows and cells ----------------------------------------

    def test_15_skipped_rows_note(self):
        """R22, R35 (test 15): malformed rows and cells are skipped, counted and
        reported in one note."""
        rows = [list(r) for r in U1_ROWS]
        rows[5][4] = "n/d"  # sheet row 9, Venta
        rows += [[2026, "Xyz", 12, 58.5, 58.9], [2026, "Nov", 31, 58.5, 58.9]]
        self.serve(usd=usd_workbook(rows))
        self.provider.bcrd_date_rule = "market"
        self.provider.bcrd_usd_side = "sell"
        self.run_wizard(date(2026, 11, 1), date(2026, 11, 30))
        usd = self.rates(self.usd)
        self.assertEqual(
            sorted(usd), [date(2026, 11, 5), date(2026, 11, 6), date(2026, 11, 10)]
        )
        notes = self.notes()
        self.assertEqual(len(notes), 1)
        body = notes.body
        self.assertIn("TASA_DOLAR_REFERENCIA_MC", body)
        self.assertIn("2 skipped rows (sheet rows 10, 11)", body)
        self.assertIn("1 skipped cell (sheet row 9)", body)
        self.assertNotIn("TASAS_CONVERTIBLES_OTRAS_MONEDAS", body)
        self.assertFalse(self.failure_messages())

    def test_malformed_cells_only_in_used_columns(self):
        """R35: a bad cell in a column the run does not use is not counted;
        text, zero and negative values are; an empty cell is silently no
        rate; whole-number floats in Año and Día are accepted (R22)."""
        rows = [list(r) for r in U1_ROWS]
        rows[2][4] = "n/d"  # Venta, unused with "Buy"
        rows[3][3] = 0  # Compra: zero
        rows[4][3] = -1  # Compra: negative
        rows[5][3] = None  # Compra: empty
        rows.append([2026.0, "Noviembre", 12.0, 58.5, 58.9])
        self.serve(usd=usd_workbook(rows))
        self.provider.bcrd_date_rule = "market"
        self.provider.currency_ids = self.usd
        self.run_wizard(date(2026, 11, 1), date(2026, 11, 30))
        self.assertRates(
            self.usd, {date(2026, 11, 5): 58.1, date(2026, 11, 12): 58.5}
        )
        self.assertIn("2 skipped cells (sheet rows 7, 8)", self.notes().body)
        self.assertIn("0 skipped rows", self.notes().body)
