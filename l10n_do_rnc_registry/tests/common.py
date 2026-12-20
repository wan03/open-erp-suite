import base64

from odoo.tests import TransactionCase

from .fake_server import FakeDgiiServer
from .fixtures import L1, csv_zip

PARAM = "l10n_do_rnc_registry."
L1_LAST_MODIFIED = "Sat, 28 Nov 2026 05:01:12 GMT"


class RncCommon(TransactionCase):
    """Fake DGII server (R82) and a patched cron progress API (R86): no
    commit, and a time budget that tests can make run out."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.server = FakeDgiiServer()
        cls.server.start()
        cls.addClassCleanup(cls.server.stop)
        cls.icp = cls.env["ir.config_parameter"].sudo()
        cls.icp.set_param(PARAM + "url_csv", cls.server.url("/RNC_CONTRIBUYENTES.zip"))
        cls.icp.set_param(PARAM + "url_txt", cls.server.url("/DGII_RNC.zip"))
        cls.Entry = cls.env["l10n_do_rnc.entry"]
        cls.Run = cls.env["l10n_do_rnc.import"]
        cls.Registry = cls.env["l10n_do_rnc.registry"]
        cls.progress_calls = 0
        cls.stop_after = None

        def fake_commit_progress(cron, processed=0, *, remaining=None, **kw):
            cls.progress_calls += 1
            if cls.stop_after is not None and cls.progress_calls >= cls.stop_after:
                return 0
            return float("inf")

        cls.classPatch(
            cls.registry["ir.cron"], "_commit_progress", fake_commit_progress
        )

    def setUp(self):
        super().setUp()
        type(self).progress_calls = 0
        type(self).stop_after = None

    # ------------------------------------------------------------------

    def serve_csv(self, data, etag='"a1"', last_modified=L1_LAST_MODIFIED, **kw):
        self.server.serve(
            "/RNC_CONTRIBUYENTES.zip",
            data,
            etag=etag,
            last_modified=last_modified,
            **kw,
        )

    def serve_txt(self, data, etag='"t1"', last_modified=None, **kw):
        self.server.serve(
            "/DGII_RNC.zip", data, etag=etag, last_modified=last_modified, **kw
        )

    def cron(self):
        """The scheduled action's method (R50, R86)."""
        self.Run._cron_update()
        return self.Run.search([], order="id desc", limit=1)

    def process(self):
        """The job that carries on runs started by a button or an upload."""
        self.Run._cron_process()

    def load(self, data=None, **kw):
        """Serve a CSV list and run the scheduled action until the run ends."""
        self.serve_csv(data or csv_zip(L1), **kw)
        return self.cron()

    def upload(self, data, file_name="DGII_RNC.zip", process=True):
        wizard = self.env["l10n_do_rnc.upload"].create(
            {"file": base64.b64encode(data), "file_name": file_name}
        )
        wizard.action_upload()
        run = self.Run.search([], order="id desc", limit=1)
        if process:
            self.process()
        return run

    def entry(self, number):
        return self.Entry.search([("number", "=", number)])

    def staging_count(self, run):
        self.env.cr.execute(
            "SELECT count(*) FROM l10n_do_rnc_staging WHERE run_id = %s", [run.id]
        )
        return self.env.cr.fetchone()[0]
