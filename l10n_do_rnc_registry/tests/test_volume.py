import logging
import os
import tempfile
import time
import tracemalloc

from odoo.tests import tagged

from .common import PARAM, RncCommon
from .fixtures import write_synthetic_zip

_logger = logging.getLogger(__name__)
MB = 1024 * 1024


class VolumeMixin:
    def zip_file(self, count, changed=0, when=(2026, 11, 28, 5, 0, 0)):
        handle, path = tempfile.mkstemp(prefix="rnc_volume_", suffix=".zip")
        os.close(handle)
        self.addCleanup(os.unlink, path)
        write_synthetic_zip(path, count, changed=changed, when=when)
        with open(path, "rb") as stream:
            return stream.read()

    def timed_import(self, data, etag, trace=False):
        self.serve_csv(data, etag=etag)
        if trace:
            tracemalloc.start()
            base = tracemalloc.get_traced_memory()[0]
        start = time.monotonic()
        try:
            run = self.cron()
        finally:
            elapsed = time.monotonic() - start
            peak = 0
            if trace:
                peak = tracemalloc.get_traced_memory()[1] - base
                tracemalloc.stop()
        self.assertEqual(run.state, "done", run.message)
        _logger.info(
            "RNC import of %s records: %.1f s, %s created, %s changed, peak %.1f MB",
            run.count_read,
            elapsed,
            run.count_created,
            run.count_changed,
            peak / MB,
        )
        return run, elapsed, peak

    def phase1_queries(self, data, etag):
        """SQL queries of phase 1 alone: stop after the download, then read."""
        self.serve_csv(data, etag=etag)
        type(self).progress_calls = 0
        type(self).stop_after = 2
        run = self.cron()
        type(self).stop_after = None
        self.assertEqual(run.state, "reading")
        before = self.env.cr.sql_log_count
        run._phase_read(run._claim())
        count = self.env.cr.sql_log_count - before
        self.assertIn(run.state, ("applying", "held"))
        run._end("cancelled")
        return count


@tagged("post_install", "-at_install")
class TestVolume(VolumeMixin, RncCommon):
    def test_at17_volume_50000(self):
        """AT-17 (R35, R88 a): 50,000 records, then 500 changed: time, query
        count of phase 1 and memory within the limits."""
        q5000 = self.phase1_queries(self.zip_file(5000), '"q1"')
        q50000 = self.phase1_queries(self.zip_file(50000), '"q2"')
        _logger.info("phase 1 queries: 5,000 records %s, 50,000 %s", q5000, q50000)
        self.assertLessEqual(q50000, 10 * q5000 + 50)
        run, elapsed, _peak = self.timed_import(self.zip_file(50000), '"v1"')
        self.assertEqual(run.count_created, 50000)
        self.assertLess(elapsed, 120)
        data = self.zip_file(50000, changed=500, when=(2026, 12, 5, 5, 0, 0))
        run, elapsed, peak = self.timed_import(data, '"v2"', trace=True)
        self.assertEqual(run.count_changed, 500)
        self.assertEqual(run.count_created, 0)
        self.assertLess(elapsed, 120)
        self.assertLess(peak, 100 * MB)
        self.assertEqual(self.env["l10n_do_rnc.entry"].search_count([]), 50000)


@tagged("-standard", "rnc_registry_volume")
class TestVolumeMillion(VolumeMixin, RncCommon):
    def test_r88b_volume_1000000(self):
        """R88 b: 1,000,000 records, then 1% changed (not in the default
        run; run with --test-tags rnc_registry_volume)."""
        self.icp.set_param(PARAM + "max_download_mb", "200")
        run, elapsed, peak = self.timed_import(
            self.zip_file(1000000), '"m1"', trace=True
        )
        self.assertEqual(run.count_created, 1000000)
        self.assertLess(elapsed, 20 * 60)
        self.assertLess(peak, 200 * MB)
        data = self.zip_file(1000000, changed=10000, when=(2026, 12, 5, 5, 0, 0))
        run, elapsed, peak = self.timed_import(data, '"m2"', trace=True)
        self.assertEqual(run.count_changed, 10000)
        self.assertLess(elapsed, 10 * 60)
        self.assertLess(peak, 200 * MB)
