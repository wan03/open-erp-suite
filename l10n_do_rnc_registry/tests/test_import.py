import glob
import os
import tempfile
from contextlib import closing
from datetime import date, datetime
from unittest.mock import patch

import psycopg2

from odoo.exceptions import UserError
from odoo.sql_db import db_connect
from odoo.tests import tagged
from odoo.tools import mute_logger

from ..models import l10n_do_rnc_import as import_module
from .common import L1_LAST_MODIFIED, PARAM, RncCommon
from .fixtures import (
    L1,
    L2,
    T1_LINES,
    csv_zip,
    make_csv,
    make_zip,
    synthetic_records,
    txt_zip,
)

FIELDS = [
    "number",
    "legal_name",
    "trade_name",
    "activity",
    "start_date",
    "status",
    "status_group",
    "regime",
    "listed",
    "first_listed_on",
    "unlisted_on",
    "previous_status",
    "status_since",
]


@tagged("post_install", "-at_install")
class TestImport(RncCommon):
    def snapshot(self):
        rows = self.Entry.search([], order="number").read(FIELDS, load=None)
        for row in rows:
            row.pop("id")
        return rows

    def test_at03_first_import(self):
        """AT-3 (R25, R26, R28, R30, R32, R37, R39): first scheduled import."""
        run = self.load()
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.file_format, "csv")
        self.assertEqual(run.source, "csv")
        self.assertFalse(run.user_id)
        self.assertEqual(run.list_date, date(2026, 11, 28))
        self.assertEqual(run.etag, '"a1"')
        self.assertEqual(run.last_modified, L1_LAST_MODIFIED)
        self.assertEqual(len(run.sha256), 64)
        self.assertEqual(run.count_read, 9)
        self.assertEqual(run.count_malformed, 0)
        self.assertEqual(run.count_invalid_dates, 1)
        self.assertEqual(run.count_created, 9)
        gamma = self.entry("199000021")
        self.assertEqual(gamma.legal_name, "GAMMA FICTICIA SA")
        self.assertEqual(gamma.status, "DADO DE BAJA")
        self.assertEqual(gamma.status_group, "closed")
        self.assertTrue(gamma.listed)
        self.assertEqual(gamma.first_listed_on, date(2026, 11, 28))
        self.assertEqual(gamma.last_import_id, run)
        self.assertFalse(self.entry("199000082").start_date)
        self.assertEqual(self.entry("199000005").start_date, date(2010, 3, 15))
        self.assertEqual(self.entry("199000048").legal_name, "ÉPSILON MUESTRA SRL")
        self.assertFalse(self.entry("199000048").activity)
        self.assertEqual(self.entry("199000048").status_group, "closed")
        self.assertEqual(self.entry("199000031").status_group, "inactive")
        self.assertEqual(self.entry("99900000029").status_group, "inactive")
        self.assertEqual(self.entry("199000005").status_group, "active")
        self.assertEqual(self.Registry._get_state()["list_date"], date(2026, 11, 28))
        headers = self.server.requests[-1]["headers"]
        self.assertEqual(headers["User-Agent"], "l10n_do_rnc_registry/19.0.1.0.0")
        self.assertNotIn("If-None-Match", headers)
        self.assertNotIn("If-Modified-Since", headers)
        # R39: staging area and the downloaded file are gone.
        self.assertEqual(self.staging_count(run), 0)
        self.assertFalse(run.attachment_id)

    def test_at04_unchanged_list(self):
        """AT-4 (R24, R26): conditional request answered 304, or the same
        bytes again: run unchanged, nothing written."""
        self.load()
        writes = self.Entry.search([]).mapped("write_date")
        checked = self.Registry._get_state()["last_checked"]
        self.env.cr.execute(
            "UPDATE ir_config_parameter SET value = '2026-01-01 00:00:00' "
            "WHERE key = %s",
            [PARAM + "last_checked"],
        )
        self.env.registry.clear_cache()
        run = self.cron()
        headers = self.server.requests[-1]["headers"]
        self.assertEqual(headers["If-None-Match"], '"a1"')
        self.assertEqual(headers["If-Modified-Since"], L1_LAST_MODIFIED)
        self.assertEqual(run.state, "unchanged")
        self.assertEqual(self.Entry.search([]).mapped("write_date"), writes)
        state = self.Registry._get_state()
        self.assertEqual(state["list_date"], date(2026, 11, 28))
        self.assertGreater(state["last_checked"], datetime(2026, 1, 1))
        self.assertTrue(checked)
        # Variant: the server ignores the conditional headers.
        self.serve_csv(csv_zip(L1), ignore_conditional=True)
        run = self.cron()
        self.assertEqual(run.state, "unchanged")
        self.assertEqual(self.Entry.search([]).mapped("write_date"), writes)

    def test_at05_changes_and_leaving_the_list(self):
        """AT-5 (R14, R37, R44): L2 then L1 again."""
        self.load()
        run = self.load(csv_zip(L2, when=(2026, 12, 5, 5, 0, 0)), etag='"a2"')
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.list_date, date(2026, 12, 5))
        self.assertEqual(
            (
                run.count_created,
                run.count_changed,
                run.count_status_changes,
                run.count_unchanged,
                run.count_unlisted,
            ),
            (1, 2, 1, 6, 1),
        )
        self.assertEqual(
            self.entry("199000005").legal_name, "ALFA PRUEBA DOMINICANA SRL"
        )
        beta = self.entry("199000013")
        self.assertEqual(beta.status, "ACTIVO")
        self.assertEqual(beta.previous_status, "SUSPENDIDO")
        self.assertEqual(beta.status_since, date(2026, 12, 5))
        self.assertEqual(beta.status_group, "active")
        gamma = self.entry("199000021")
        self.assertFalse(gamma.listed)
        self.assertEqual(gamma.unlisted_on, date(2026, 12, 5))
        self.assertEqual(gamma.status, "DADO DE BAJA")
        self.assertFalse(self.entry("199000005").status_since)
        run = self.load(csv_zip(L1, when=(2026, 12, 12, 5, 0, 0)), etag='"a3"')
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_listed_again, 1)
        self.assertTrue(gamma.listed)
        self.assertFalse(gamma.unlisted_on)
        self.assertFalse(self.entry("199000056").listed)

    def test_at06_txt_upload_held_then_csv(self):
        """AT-6 (R21, R29, R31, R36, R38, R46, R48): T1 uploaded after L1."""
        self.load()
        run = self.upload(txt_zip(T1_LINES))
        self.assertEqual(run.source, "upload")
        self.assertEqual(run.file_format, "txt")
        self.assertEqual(run.list_date, date(2026, 11, 21))
        self.assertEqual(run.count_read, 3)
        self.assertEqual(run.state, "held", run.message)
        self.assertTrue(self.entry("99900000029").listed)
        run.action_apply_anyway()
        self.process()
        self.assertEqual(run.state, "done", run.message)
        partida = self.entry("199000072")
        self.assertEqual(partida.legal_name, "PRUEBA PARTIDA SRL")
        self.assertEqual(partida.trade_name, "PARTIDA")
        alfa = self.entry("199000005")
        self.assertEqual(alfa.trade_name, "FERRETERIA ALFA")
        self.assertEqual(alfa.activity, "VENTA AL POR MAYOR DE ARTÍCULOS DE FERRETERÍA")
        # The spec's test 6 says "the six L1 entries missing from T1"; T1 holds
        # 2 of L1's 9 numbers, so 7 are missing (question on issue #77).
        unlisted = self.Entry.search([("listed", "=", False)])
        self.assertEqual(len(unlisted), 7)
        self.assertEqual(run.count_unlisted, 7)
        run = self.load(csv_zip(L1, when=(2026, 11, 29, 5, 0, 0)), etag='"a4"')
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_listed_again, 7)
        self.assertEqual(self.Entry.search([("listed", "=", False)]), partida)
        self.assertEqual(alfa.trade_name, "FERRETERIA ALFA")

    def test_r31_broken_record_bare_csv_and_txt_uploads(self):
        """R31, R48: a bare .txt upload; LF line ends; joined lines."""
        data = "\n".join(T1_LINES).encode("cp1252")
        run = self.upload(data, "lista.txt")
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_read, 3)
        self.assertEqual(self.entry("199000072").legal_name, "PRUEBA PARTIDA SRL")
        # R32: no ZIP timestamp and no Last-Modified: the run's start date.
        self.assertEqual(run.list_date, run.started_at.date())

    def test_at07_held_run(self):
        """AT-7 (R36, R46): a short list is held until accepted."""
        self.load()
        run = self.load(csv_zip(L1[:7]), etag='"short"')
        self.assertEqual(run.state, "held")
        self.assertIn("90%", run.message)
        self.assertTrue(self.entry("99900000029").listed)
        self.assertTrue(self.entry("99900000010").listed)
        requests = len(self.server.requests)
        self.assertEqual(self.cron(), run)
        self.assertEqual(len(self.server.requests), requests)
        self.assertEqual(run.state, "held")
        # R43: the administrators are told why.
        self.assertTrue(run.message_ids.filtered(lambda m: "90%" in (m.body or "")))
        run.action_apply_anyway()
        self.process()
        self.assertEqual(run.state, "done")
        self.assertEqual(run.count_unlisted, 2)
        self.assertFalse(self.entry("99900000010").listed)

    def test_at07_cancel_held_run(self):
        """AT-7 variant (R46): Cancel."""
        self.load()
        before = self.snapshot()
        run = self.load(csv_zip(L1[:7]), etag='"short"')
        self.assertEqual(run.state, "held")
        self.assertGreater(self.staging_count(run), 0)
        run.action_cancel()
        self.assertEqual(run.state, "cancelled")
        self.assertEqual(self.staging_count(run), 0)
        self.assertFalse(run.attachment_id)
        self.assertEqual(self.snapshot(), before)

    def test_at08_malformed_records(self):
        """AT-8 (R36, R39, R40): more than 1% malformed fails the run."""
        records = list(synthetic_records(200))
        for index in (10, 50, 150):
            records[index] = ("ABC",) + records[index][1:]
        run = self.load(csv_zip(records))
        self.assertEqual(run.state, "failed")
        self.assertEqual(run.count_malformed, 3)
        self.assertFalse(self.Entry.search_count([]))
        for line in (12, 52, 152):  # header is line 1
            self.assertIn(f"line {line}", run.log)
        self.assertEqual(self.staging_count(run), 0)
        records = list(synthetic_records(200))
        records[10] = ("ABC",) + records[10][1:]
        run = self.load(csv_zip(records), etag='"b"')
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_created, 199)
        self.assertEqual(run.count_malformed, 1)

    def test_at09_zip_checks(self):
        """AT-9 (R27): ZIP shapes that are refused, registry unchanged."""
        self.load()
        before = self.snapshot()
        csv_data = make_csv(L1)
        cases = [
            (
                make_zip(None, members=[("a.csv", csv_data), ("b.csv", csv_data)]),
                "exactly one list file",
            ),
            (make_zip(None, members=[("lista.pdf", csv_data)]), "lista.pdf"),
            (b"this is not a zip file", "not a ZIP"),
            (make_zip(b"hello|world\n", "lista.csv"), "not recognised"),
        ]
        for index, (data, message) in enumerate(cases):
            run = self.load(data, etag=f'"z{index}"')
            self.assertEqual(run.state, "failed", message)
            self.assertIn(message, run.message)
            self.assertEqual(self.snapshot(), before)
        # A member that declares 2 GB fails before any record is read.
        with patch.object(import_module, "MAX_MEMBER_BYTES", 1000):
            run = self.load(csv_zip(L1 * 20), etag='"big"')
        self.assertEqual(run.state, "failed")
        self.assertIn("1 GB", run.message)
        self.assertEqual(run.count_read, 0)
        self.assertEqual(self.snapshot(), before)

    def test_r30_csv_columns(self):
        """R30: a missing required column fails; extra columns are logged; CR LF
        accepted."""
        header = "RNC,RAZON SOCIAL,ACTIVIDAD ECONOMICA,ESTADO,REGIMEN DE PAGO,EXTRA"
        rows = [r[:3] + r[4:] + ("x",) for r in L1]
        data = make_csv(rows, header=header).replace(b"\n", b"\r\n")
        run = self.load(make_zip(data))
        self.assertEqual(run.state, "done", run.message)
        self.assertIn("EXTRA", run.log)
        self.assertFalse(self.entry("199000005").start_date)
        self.assertEqual(self.entry("199000005").regime, "NORMAL")
        data = make_csv([r[:4] for r in L1], header="RNC,RAZON SOCIAL,X,Y")
        run = self.load(make_zip(data), etag='"c2"')
        self.assertEqual(run.state, "failed")
        self.assertIn("ESTADO", run.message)

    def test_at10_http_errors(self):
        """AT-10 (R25): HTTP errors, refused redirects, oversized body."""
        for status in (403, 404, 500):
            self.serve_csv(b"", status=status)
            run = self.cron()
            self.assertEqual(run.state, "failed")
            self.assertIn(str(status), run.message)
        self.serve_csv(b"", status=302, location=self.server.url("/other.zip"))
        with patch.object(import_module, "TEST_REDIRECT_HOSTS", ("127.0.0.1",)):
            run = self.cron()
        self.assertEqual(run.state, "failed")
        self.assertIn("redirect", run.message)
        self.serve_csv(b"", status=302, location="https://example.com/list.zip")
        run = self.cron()
        self.assertEqual(run.state, "failed")
        self.assertIn("example.com", run.message)
        self.assertEqual(self.server.requests[-1]["path"], "/RNC_CONTRIBUYENTES.zip")
        self.icp.set_param(PARAM + "max_download_mb", "1")
        self.serve_csv(b"", size=2 * 1024 * 1024)
        pattern = os.path.join(tempfile.gettempdir(), "l10n_do_rnc_*")
        before = set(glob.glob(pattern))
        run = self.cron()
        self.assertEqual(run.state, "failed")
        self.assertIn("1 MB", run.message)
        self.assertFalse(run.attachment_id)
        self.assertEqual(set(glob.glob(pattern)), before)
        self.assertFalse(self.Entry.search_count([]))

    def test_r25_redirect_followed_on_allowed_host(self):
        """R25: an HTTPS redirect is followed only to DGII's hosts (the fake
        server's host is allowed by the test-only setting)."""
        self.assertTrue(import_module._redirect_allowed("https://dgii.gov.do/x.zip"))
        self.assertTrue(
            import_module._redirect_allowed("https://www.dgii.gov.do/app/x.zip")
        )
        self.assertFalse(import_module._redirect_allowed("http://dgii.gov.do/x.zip"))
        self.assertFalse(
            import_module._redirect_allowed("https://dgii.gov.do.evil.do/")
        )
        self.assertFalse(import_module._redirect_allowed("https://127.0.0.1/x.zip"))
        with patch.object(import_module, "TEST_REDIRECT_HOSTS", ("127.0.0.1",)):
            self.assertTrue(import_module._redirect_allowed("https://127.0.0.1/x.zip"))
            self.assertFalse(import_module._redirect_allowed("http://127.0.0.1/x.zip"))

    def test_r25_slow_body(self):
        """R25: a body that stops arriving fails the run (read timeout lowered
        for the test)."""
        self.serve_csv(csv_zip(L1), delay=3)
        with patch.object(import_module, "READ_TIMEOUT", 1):
            run = self.cron()
        self.assertEqual(run.state, "failed")
        self.assertFalse(self.Entry.search_count([]))

    def test_at11_resume_after_budget(self):
        """AT-11 (R35, R47, R84, R86): the cron's time runs out after the
        second batch; the next call resumes."""
        self.icp.set_param(PARAM + "batch_size", "3")
        self.serve_csv(csv_zip(L1))
        requests = len(self.server.requests)
        # progress calls: 1 queued->downloading, 2 download, 3 batch 1, 4 batch 2
        type(self).stop_after = 4
        run = self.cron()
        self.assertEqual(run.state, "reading")
        self.assertEqual(run.count_read, 6)
        self.assertEqual(self.staging_count(run), 6)
        self.assertFalse(self.Entry.search_count([]))
        type(self).stop_after = None
        self.assertEqual(self.cron(), run)
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_read, 9)
        self.assertEqual(run.count_duplicates, 0)
        self.assertEqual(run.count_created, 9)
        self.assertEqual(len(self.server.requests), requests + 1)

    def test_at11_resume_after_crash(self):
        """AT-11 variant (R47, R86): phase 1 raises inside the third batch;
        Resume finishes the run."""
        self.icp.set_param(PARAM + "batch_size", "3")
        self.serve_csv(csv_zip(L1))
        original = type(self.Run)._read_batch_hook

        def crash(run, batch):
            if batch == 3:
                raise RuntimeError("simulated crash")
            return original(run, batch)

        # Not self.assertRaises: it would roll back the whole call, while a
        # crash keeps what the earlier batches committed.
        crashed = False
        try:
            with patch.object(type(self.Run), "_read_batch_hook", crash):
                self.cron()
        except RuntimeError:
            crashed = True
        self.assertTrue(crashed)
        run = self.Run.search([], order="id desc", limit=1)
        run.invalidate_recordset()
        self.assertEqual(run.state, "reading")
        self.assertEqual(run.count_read, 6)
        self.assertEqual(self.staging_count(run), 6)
        self.assertTrue(run.can_resume)
        run.action_resume()
        self.process()
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_created, 9)

    def test_at12_apply_interrupted(self):
        """AT-12 (R37): phase 3 interrupted after its first transaction, then
        resumed, gives the same registry as an uninterrupted run."""
        self.load()
        expected = self.snapshot()
        self.env.cr.execute("DELETE FROM l10n_do_rnc_entry")
        self.Entry.invalidate_model()
        self.icp.set_param(PARAM + "apply_chunk_size", "4")
        # progress: 1 queued, 2 download, 3 read batch, 4 first apply chunk
        type(self).progress_calls = 0
        type(self).stop_after = 4
        # Same records, other bytes (member time), same list date.
        self.serve_csv(csv_zip(L1, when=(2026, 11, 28, 6, 0, 0)), etag='"again"')
        run = self.cron()
        self.assertEqual(run.state, "applying")
        self.assertEqual(self.Entry.search_count([]), 4)
        type(self).stop_after = None
        self.cron()
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_created, 9)
        self.assertEqual(self.snapshot(), expected)

    def test_at13_one_run_at_a_time(self):
        """AT-13 (R41): Import now is refused while a run is reading."""
        self.icp.set_param(PARAM + "batch_size", "3")
        self.serve_csv(csv_zip(L1))
        type(self).stop_after = 3
        run = self.cron()
        self.assertEqual(run.state, "reading")
        with self.assertRaises(UserError) as caught:
            self.Run.action_import_now()
        self.assertIn(run.display_name, str(caught.exception))
        with self.assertRaises(UserError):
            self.upload(csv_zip(L1), process=False)

    def test_at13_concurrent_starts(self):
        """AT-13 (R41): two cursors starting a run at once create one run. The
        database refuses a second active run, even when both cursors passed
        the friendly check before either committed."""
        dbname = self.env.cr.dbname
        insert = (
            "INSERT INTO l10n_do_rnc_import (source, state, is_active_run, "
            "create_date, write_date) VALUES ('csv', 'queued', true, "
            "now() AT TIME ZONE 'UTC', now() AT TIME ZONE 'UTC') RETURNING id"
        )
        with (
            closing(db_connect(dbname).cursor()) as cr_a,
            closing(db_connect(dbname).cursor()) as cr_b,
        ):
            # Both see no active run.
            for cr in (cr_a, cr_b):
                cr.execute(
                    "SELECT count(*) FROM l10n_do_rnc_import WHERE is_active_run"
                )
                self.assertEqual(cr.fetchone()[0], 0)
            cr_a.execute(insert)
            run_id = cr_a.fetchone()[0]
            cr_a.commit()
            try:
                with self.assertRaises(psycopg2.errors.UniqueViolation):
                    cr_b.execute(insert, log_exceptions=False)
                cr_b.rollback()
            finally:
                cr_a.execute("DELETE FROM l10n_do_rnc_import WHERE id = %s", [run_id])
                cr_a.commit()
        # Through the ORM: a start that loses the race is refused cleanly.
        run = self.Run._start_run("csv")
        with (
            patch.object(type(self.Run), "_active_run", lambda model: model.browse()),
            mute_logger("odoo.sql_db"),
            self.assertRaises(UserError) as caught,
        ):
            self.Run._start_run("csv")
        self.assertIn("just started", str(caught.exception))
        self.assertEqual(self.Run.search([("is_active_run", "=", True)]), run)

    def test_at14_duplicates(self):
        """AT-14 (R33): the later record wins."""
        records = [L1[0], L1[1], L1[0][:4] + ("SUSPENDIDO", "NORMAL")]
        run = self.load(csv_zip(records))
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_duplicates, 1)
        self.assertEqual(self.Entry.search_count([("number", "=", "199000005")]), 1)
        self.assertEqual(self.entry("199000005").status, "SUSPENDIDO")

    def test_r33_duplicates_across_batches(self):
        """R33, R35: a duplicate in a later batch also wins."""
        self.icp.set_param(PARAM + "batch_size", "2")
        records = [L1[0], L1[1], L1[2], L1[0][:4] + ("SUSPENDIDO", "NORMAL")]
        run = self.load(csv_zip(records))
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.count_duplicates, 1)
        self.assertEqual(self.entry("199000005").status, "SUSPENDIDO")

    def test_r15_status_groups(self):
        """R15: other statuses are group 'other'; RECHAZADO is closed."""
        records = [
            L1[0][:4] + ("RECHAZADO", "NORMAL"),
            L1[1][:4] + ("EN REVISION", "NORMAL"),
            L1[2][:4] + ("activo", "NORMAL"),
        ]
        self.load(csv_zip(records))
        self.assertEqual(self.entry("199000005").status_group, "closed")
        self.assertEqual(self.entry("199000013").status_group, "other")
        self.assertEqual(self.entry("199000021").status, "ACTIVO")
        self.assertEqual(self.entry("199000021").status_group, "active")

    def test_r29_cleaning(self):
        """R29: control characters, spaces, the undefined byte 0x90."""
        data = make_csv([L1[0]]).replace(b"ALFA PRUEBA", b"ALFA\t  PRUEBA\x90")
        run = self.load(make_zip(data))
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(self.entry("199000005").legal_name, "ALFA PRUEBA� SRL")

    def test_r32_list_date_from_last_modified(self):
        """R32: a ZIP member without a usable timestamp takes the HTTP
        Last-Modified date."""
        run = self.load(csv_zip(L1, when=(1980, 1, 1, 0, 0, 0)))
        self.assertEqual(run.state, "done", run.message)
        self.assertEqual(run.list_date, date(2026, 11, 28))
