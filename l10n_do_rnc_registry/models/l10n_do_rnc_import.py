"""Sections E-G of specs/l10n_do_rnc_registry.md: import runs.

A run downloads (or receives) one file, reads it into a staging table (phase
1), checks it (phase 2) and only then changes the registry (phase 3, R34).
Every step runs in a savepoint and is committed through the cron progress
API, so that a run can stop anywhere and continue later (R35, R37, R86)."""

import contextlib
import hashlib
import itertools
import json
import logging
import os
import tempfile
import uuid
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import psycopg2
import requests
from markupsafe import Markup
from requests.adapters import HTTPAdapter

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.modules.module import get_manifest

from ..tools.listfile import (
    FORMAT_CSV,
    FORMAT_TXT,
    ListFile,
    ListFileError,
    ListReader,
    detect_format,
)
from .l10n_do_rnc_entry import status_group_sql
from .l10n_do_rnc_registry import format_date

_logger = logging.getLogger(__name__)

MODULE = "l10n_do_rnc_registry"
MB = 1024 * 1024
MAX_MEMBER_BYTES = 1024**3  # R27
CONNECT_TIMEOUT = 30  # R25
READ_TIMEOUT = 120
MAX_REDIRECTS = 3
DEFAULT_DOWNLOAD_MB = 200
DEFAULT_BATCH = 5000  # R35, R84
DEFAULT_APPLY_CHUNK = 50000  # R37
LOG_LIMIT = 100  # R39
ALLOWED_DOMAIN = "dgii.gov.do"
# R82: hosts a test may allow for redirects. Only tests change it.
TEST_REDIRECT_HOSTS = ()
DEFAULT_URLS = {
    "csv": "https://dgii.gov.do/app/WebApps/Consultas/RNC/RNC_CONTRIBUYENTES.zip",
    "txt": "https://dgii.gov.do/app/WebApps/Consultas/RNC/DGII_RNC.zip",
}

SOURCES = [
    ("csv", "Download of the CSV list"),
    ("txt", "Download of the TXT list"),
    ("upload", "Upload"),
]
STATES = [
    ("queued", "Queued"),
    ("downloading", "Downloading"),
    ("reading", "Reading"),
    ("applying", "Applying"),
    ("done", "Done"),
    ("unchanged", "Unchanged"),
    ("failed", "Failed"),
    ("held", "Held"),
    ("cancelled", "Cancelled"),
]
RUNNING_STATES = ("queued", "downloading", "reading", "applying")
ACTIVE_STATES = RUNNING_STATES + ("held",)  # R41
FINAL_STATES = ("done", "unchanged", "failed", "cancelled")

STAGING_COLUMNS = (
    "run_id",
    "number",
    "record_no",
    "legal_name",
    "trade_name",
    "activity",
    "start_date",
    "status",
    "regime",
)


def _redirect_allowed(url):
    """R25: redirects only to https:// on dgii.gov.do or its subdomains."""
    parts = urlsplit(url)
    if parts.scheme != "https":
        return False
    host = (parts.hostname or "").lower()
    if host == ALLOWED_DOMAIN or host.endswith("." + ALLOWED_DOMAIN):
        return True
    return host in TEST_REDIRECT_HOSTS


class _TimeoutAdapter(HTTPAdapter):
    """R25: 30 s to connect, 120 s without data, no retry."""

    def send(self, request, **kwargs):
        kwargs["timeout"] = (CONNECT_TIMEOUT, READ_TIMEOUT)
        return super().send(request, **kwargs)


class ImportFailure(Exception):
    """Ends a run in state failed with ``message`` (R40)."""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


class L10nDoRncImport(models.Model):
    """R39: one attempt to bring the registry up to date from one file."""

    _name = "l10n_do_rnc.import"
    _description = "DGII taxpayer list import"
    _inherit = ["mail.thread"]
    _order = "id desc"

    # R41: at most one run queued to applying, or held.
    _one_active_run = models.UniqueIndex(
        "(is_active_run) WHERE is_active_run",
        "Another import of the DGII taxpayer list is not finished.",
    )

    source = fields.Selection(SOURCES, required=True, readonly=True)
    url = fields.Char(string="URL", readonly=True)
    user_id = fields.Many2one(
        "res.users",
        string="Started by",
        readonly=True,
        help="Empty for runs started by the scheduled action.",
    )
    started_at = fields.Datetime(readonly=True)
    ended_at = fields.Datetime(readonly=True)
    state = fields.Selection(STATES, default="queued", required=True, readonly=True)
    is_active_run = fields.Boolean(readonly=True, copy=False)
    message = fields.Text(readonly=True)
    file_name = fields.Char(readonly=True)
    file_size = fields.Integer(readonly=True)
    sha256 = fields.Char(string="SHA-256", readonly=True)
    etag = fields.Char(string="ETag", readonly=True)
    last_modified = fields.Char(readonly=True)
    file_format = fields.Selection(
        [(FORMAT_CSV, "CSV list"), (FORMAT_TXT, "TXT list")],
        string="Format",
        readonly=True,
    )
    list_date = fields.Date(readonly=True)
    count_read = fields.Integer(string="Records read", readonly=True)
    count_malformed = fields.Integer(string="Malformed", readonly=True)
    count_duplicates = fields.Integer(string="Duplicates", readonly=True)
    count_invalid_dates = fields.Integer(string="Invalid dates", readonly=True)
    count_created = fields.Integer(string="Created", readonly=True)
    count_changed = fields.Integer(string="Changed", readonly=True)
    count_status_changes = fields.Integer(string="Status changes", readonly=True)
    count_unchanged = fields.Integer(string="Unchanged", readonly=True)
    count_listed_again = fields.Integer(string="Listed again", readonly=True)
    count_unlisted = fields.Integer(string="No longer listed", readonly=True)
    count_staged = fields.Integer(string="Valid records", readonly=True)
    log = fields.Text(readonly=True)
    log_count = fields.Integer(readonly=True)
    # Progress (R35, R37)
    bytes_read = fields.Integer(readonly=True)
    lines_read = fields.Integer(readonly=True)
    format_info = fields.Text(readonly=True)
    apply_position = fields.Char(readonly=True)
    process_token = fields.Char(readonly=True, copy=False)
    attachment_id = fields.Many2one(
        "ir.attachment", string="File", readonly=True, ondelete="set null"
    )
    can_resume = fields.Boolean(compute="_compute_can_resume")

    def init(self):
        """R34: the staging area, a plain table for speed."""
        result = super().init()
        self.env.cr.execute(
            """
            CREATE TABLE IF NOT EXISTS l10n_do_rnc_staging (
                run_id integer NOT NULL
                    REFERENCES l10n_do_rnc_import(id) ON DELETE CASCADE,
                number varchar NOT NULL,
                record_no integer,
                legal_name varchar,
                trade_name varchar,
                activity varchar,
                start_date date,
                status varchar,
                regime varchar,
                PRIMARY KEY (run_id, number)
            )
            """
        )
        return result

    @api.depends("started_at")
    def _compute_display_name(self):
        for run in self:
            when = (
                fields.Datetime.context_timestamp(run, run.started_at).strftime(
                    "%d/%m/%Y %H:%M"
                )
                if run.started_at
                else ""
            )
            run.display_name = self.env._(
                "Taxpayer list import #%(id)s %(when)s", id=run.id, when=when
            ).strip()

    def _compute_can_resume(self):
        for run in self:
            run.can_resume = run.state in RUNNING_STATES

    # ------------------------------------------------------------------
    # Rights and helpers
    # ------------------------------------------------------------------

    @api.model
    def _check_manager(self):
        """R17: accounting managers and administrators only."""
        user = self.env.user
        if not (
            self.env.su
            or user.has_group("account.group_account_manager")
            or user.has_group("base.group_system")
        ):
            raise AccessError(
                self.env._(
                    "Only accounting managers and administrators can import the "
                    "DGII taxpayer list."
                )
            )

    @api.model
    def _param(self, key, default=None):
        return self.env["l10n_do_rnc.registry"]._param(key, default)

    @api.model
    def _int_param(self, key, default):
        try:
            value = int(self._param(key, default))
        except (TypeError, ValueError):
            value = default
        return value if value > 0 else default

    @api.model
    def _set_param(self, key, value):
        self.env["l10n_do_rnc.registry"]._set_param(key, value)

    @api.model
    def _configured_source(self):
        source = self._param("source", "csv")
        return source if source in ("csv", "txt") else "csv"

    @api.model
    def _active_run(self):
        return self.sudo().search([("state", "in", ACTIVE_STATES)], limit=1)

    def _set_state(self, state, **values):
        self.write(
            dict(
                values,
                state=state,
                is_active_run=state in ACTIVE_STATES,
                ended_at=fields.Datetime.now() if state in FINAL_STATES else False,
            )
        )

    @api.model
    def _trigger_job(self):
        self.env.ref(f"{MODULE}.ir_cron_process").sudo()._trigger()

    # ------------------------------------------------------------------
    # Starting runs (R41, R48, R49, R50)
    # ------------------------------------------------------------------

    @api.model
    def _start_run(self, source, user=None, **values):
        """Create a queued run, refused while another one is active (R41).
        The unique index makes two concurrent starts create one run."""
        active = self._active_run()
        if active:
            raise UserError(
                self.env._(
                    "%(run)s is not finished (%(state)s); wait for it, or apply or "
                    "cancel it, before starting another import.",
                    run=active.display_name,
                    state=dict(STATES)[active.state],
                )
            )
        vals = {
            "source": source,
            "user_id": user.id if user else False,
            "started_at": fields.Datetime.now(),
            "state": "queued",
            "is_active_run": True,
            **values,
        }
        if source in ("csv", "txt"):
            vals["url"] = self._param(f"url_{source}") or DEFAULT_URLS[source]
        try:
            with self.env.cr.savepoint():
                run = (
                    self.sudo()
                    .with_context(mail_create_nolog=True, tracking_disable=True)
                    .create(vals)
                )
        except psycopg2.errors.UniqueViolation as error:
            raise UserError(
                self.env._("Another import of the DGII taxpayer list has just started.")
            ) from error
        return run.sudo(False) if not self.env.su else run

    @api.model
    def action_import_now(self):
        """R49: start a run of the configured source as a job."""
        self._check_manager()
        run = self._start_run(self._configured_source(), user=self.env.user)
        run.sudo().message_subscribe(partner_ids=self.env.user.partner_id.ids)
        self._trigger_job()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "info",
                "message": self.env._(
                    "The import of the DGII taxpayer list has started in the "
                    "background."
                ),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    @api.model
    def _cron_update(self):
        """R50: the weekly scheduled action. Continues a running run, does
        nothing while one is held, otherwise starts one."""
        run = self._active_run()
        if run.state == "held":
            return
        if not run:
            try:
                run = self._start_run(self._configured_source())
            except UserError:
                return
        run._process()

    @api.model
    def _cron_process(self):
        """Carries on runs started by Import now, an upload, Resume or Apply
        anyway (R46, R47, R49)."""
        run = self._active_run()
        if run and run.state != "held":
            run._process()

    # ------------------------------------------------------------------
    # Buttons (R46, R47)
    # ------------------------------------------------------------------

    def action_apply_anyway(self):
        self._check_manager()
        for run in self.sudo():
            if run.state != "held":
                raise UserError(self.env._("Only a held import can be applied anyway."))
            run._set_state("applying", apply_position="")
            run.message_post(
                body=self.env._("Applied anyway by %s.", self.env.user.name),
                subtype_xmlid="mail.mt_note",
            )
        self._trigger_job()
        return True

    def action_cancel(self):
        self._check_manager()
        for run in self.sudo():
            if run.state not in ("held", "queued"):
                raise UserError(
                    self.env._("Only a held or queued import can be cancelled.")
                )
            run._end("cancelled", self.env._("Cancelled by %s.", self.env.user.name))
        return True

    def action_resume(self):
        """R47: the job continues the run from its last committed point."""
        self._check_manager()
        if any(run.state not in RUNNING_STATES for run in self):
            raise UserError(
                self.env._(
                    "Only an import that has stopped while running can be resumed."
                )
            )
        self._trigger_job()
        return True

    # ------------------------------------------------------------------
    # Processing loop
    # ------------------------------------------------------------------

    def _commit(self):
        """Commit and report progress (R35, R50). False when the cron's time
        is over and the run must stop here."""
        final = self.state not in RUNNING_STATES
        remaining = self.env["ir.cron"]._commit_progress(1, remaining=0 if final else 1)
        return final or remaining > 0

    def _claim(self):
        token = uuid.uuid4().hex
        self.process_token = token
        return token

    def _is_mine(self, token):
        """Another worker that took the run over makes this one stop."""
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute(
                    "SELECT process_token FROM l10n_do_rnc_import WHERE id = %s "
                    "FOR NO KEY UPDATE NOWAIT",
                    [self.id],
                )
                row = self.env.cr.fetchone()
        except (
            psycopg2.errors.LockNotAvailable,
            psycopg2.errors.SerializationFailure,
        ):
            return False
        return bool(row) and row[0] == token

    def _process(self):
        self.ensure_one()
        run = self.sudo()
        token = run._claim()
        while True:
            state = run.state
            if state == "queued":
                go_on = run._run_step(run._step_queued, token)
            elif state == "downloading":
                go_on = run._run_step(run._step_download, token)
            elif state == "reading":
                go_on = run._phase_read(token)
            elif state == "applying":
                go_on = run._phase_apply(token)
            else:
                return
            if not go_on:
                return

    def _run_step(self, step, token):
        self.env.flush_all()
        if not self._is_mine(token):
            return False
        try:
            with self.env.cr.savepoint():
                step()
        except ImportFailure as failure:
            self.invalidate_recordset()
            self._fail(failure.message)
        return self._commit()

    def _fail(self, message):
        self._end("failed", message)

    def _end(self, state, message=None):
        """R39: final states drop the staging area and the file."""
        self.env.cr.execute(
            "DELETE FROM l10n_do_rnc_staging WHERE run_id = %s", [self.id]
        )
        attachment = self.attachment_id
        values = {"attachment_id": False}
        if message:
            values["message"] = message
        self._set_state(state, **values)
        attachment.sudo().unlink()
        if state == "failed":
            self._notify_problem(self.env._("The import failed: %s", message))

    def _hold(self, message):
        self._set_state("held", message=message)
        self._notify_problem(self.env._("The import is held: %s", message))

    def _notify_problem(self, text):
        """R43: tell who started the run, or the administrators."""
        if self.user_id:
            partners = self.user_id.partner_id
        else:
            group = self.env.ref("base.group_system")
            users = (
                group.all_user_ids
                if "all_user_ids" in group._fields
                else group.user_ids
            )
            partners = users.filtered(lambda u: u.active and not u.share).partner_id
        self.message_subscribe(partner_ids=partners.ids)
        self.message_post(
            body=text,
            partner_ids=partners.ids,
            subtype_xmlid="mail.mt_note",
        )

    # ------------------------------------------------------------------
    # Getting the file (R25-R28, R32, R48)
    # ------------------------------------------------------------------

    def _step_queued(self):
        if self.source == "upload":
            self._after_file(None)
        else:
            self._set_state("downloading")

    @api.model
    def _user_agent(self):
        version = get_manifest(MODULE).get("version", "")
        return f"{MODULE}/{version}"

    def _previous_download(self):
        return self.search(
            [
                ("id", "!=", self.id),
                ("url", "=", self.url),
                ("state", "in", ("done", "unchanged", "held", "applying", "reading")),
                "|",
                ("etag", "!=", False),
                ("last_modified", "!=", False),
            ],
            limit=1,
        )

    def _step_download(self):
        """R25, R26: conditional GET with a size limit, to a temporary file."""
        headers = {"User-Agent": self._user_agent()}
        previous = self._previous_download()
        if previous.etag:
            headers["If-None-Match"] = previous.etag
        if previous.last_modified:
            headers["If-Modified-Since"] = previous.last_modified
        limit_mb = self._int_param("max_download_mb", DEFAULT_DOWNLOAD_MB)
        session = requests.Session()
        adapter = _TimeoutAdapter()
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        url = self.url
        try:
            redirects = 0
            while True:
                response = session.get(
                    url, headers=headers, stream=True, allow_redirects=False
                )
                if response.is_redirect:
                    target = urljoin(url, response.headers.get("Location", ""))
                    response.close()
                    redirects += 1
                    if not _redirect_allowed(target):
                        raise ImportFailure(
                            self.env._(
                                "The server redirected to %(url)s, which is not an "
                                "HTTPS address of dgii.gov.do; the redirect was not "
                                "followed.",
                                url=target,
                            )
                        )
                    if redirects > MAX_REDIRECTS:
                        raise ImportFailure(self.env._("Too many redirects."))
                    url = target
                    continue
                break
            with contextlib.closing(response):
                etag = response.headers.get("ETag")
                last_modified = response.headers.get("Last-Modified")
                if response.status_code == 304:
                    self._unchanged(
                        etag=etag or previous.etag,
                        last_modified=last_modified or previous.last_modified,
                    )
                    return
                if response.status_code != 200:
                    raise ImportFailure(
                        self.env._(
                            "DGII's server answered HTTP %(status)s for %(url)s.",
                            status=response.status_code,
                            url=url,
                        )
                    )
                self.write({"etag": etag, "last_modified": last_modified})
                with tempfile.NamedTemporaryFile(prefix="l10n_do_rnc_") as tmp:
                    digest = hashlib.sha256()
                    size = 0
                    for chunk in response.iter_content(65536):
                        size += len(chunk)
                        if size > limit_mb * MB:
                            raise ImportFailure(
                                self.env._(
                                    "The download is larger than %(mb)s MB; it was "
                                    "stopped.",
                                    mb=limit_mb,
                                )
                            )
                        digest.update(chunk)
                        tmp.write(chunk)
                    tmp.flush()
                    sha = digest.hexdigest()
                    applied = self._param("applied_sha256")
                    if applied and applied == sha:
                        self.write({"sha256": sha, "file_size": size})
                        self._unchanged()
                        return
                    tmp.seek(0)
                    name = os.path.basename(urlsplit(url).path) or "list.zip"
                    attachment = self._attach(tmp.read(), name)
                    self._after_file(attachment)
        except requests.RequestException as error:
            raise ImportFailure(
                self.env._("The download failed: %(error)s", error=error)
            ) from error
        finally:
            session.close()

    def _unchanged(self, **values):
        """R26: nothing to read; only the last check time changes."""
        self._set_param(
            "last_checked", fields.Datetime.to_string(fields.Datetime.now())
        )
        self._end("unchanged", None)
        if values:
            self.write(values)

    def _attach(self, data, name):
        return (
            self.env["ir.attachment"]
            .sudo()
            .create(
                {
                    "name": name,
                    "raw": data,
                    "res_model": self._name,
                    "res_id": self.id,
                    "mimetype": "application/octet-stream",
                }
            )
        )

    @contextlib.contextmanager
    def _file_path(self):
        """The run's file on disk (the filestore, or a temporary copy)."""
        attachment = self.attachment_id.sudo()
        if not attachment:
            raise ImportFailure(
                self.env._("The file of this import is no longer available.")
            )
        if attachment.store_fname:
            yield attachment._full_path(attachment.store_fname)
            return
        with tempfile.NamedTemporaryFile(prefix="l10n_do_rnc_") as tmp:
            tmp.write(attachment.raw or b"")
            tmp.flush()
            yield tmp.name

    def _open_list(self, path):
        return ListFile(
            path, zip_required=self.source != "upload", limit=MAX_MEMBER_BYTES
        )

    def _list_file_message(self, error):
        messages = {
            "not_zip": self.env._("The file is not a ZIP file."),
            "bad_zip": self.env._("The ZIP file is damaged."),
            "zip_members": self.env._(
                "The ZIP must hold exactly one list file; it holds %(count)s files."
            ),
            "zip_member_type": self.env._(
                "The file in the ZIP, %(name)s, is not a .csv or .txt list."
            ),
            "too_large": self.env._("The list is larger than 1 GB once uncompressed."),
            "format": self.env._(
                "The file format was not recognised as DGII's taxpayer list."
            ),
            "csv_columns": self.env._(
                "The CSV list lacks the required columns: %(columns)s."
            ),
        }
        message = messages.get(error.code, error.code)
        return message % error.params if error.params else message

    def _after_file(self, attachment):
        """Checks the file and detects its format (R27, R28), sets the list
        date (R32), then reading starts."""
        if attachment:
            self.attachment_id = attachment
        attachment = self.attachment_id.sudo()
        values = {"file_name": attachment.name, "file_size": attachment.file_size}
        if not self.sha256:
            values["sha256"] = hashlib.sha256(attachment.raw or b"").hexdigest()
        try:
            with self._file_path() as path, self._open_list(path) as listfile:
                info = detect_format(listfile.stream)
                member_date = listfile.member_date
                if listfile.member_name:
                    values["file_name"] = f"{attachment.name}: {listfile.member_name}"
        except ListFileError as error:
            raise ImportFailure(self._list_file_message(error)) from error
        list_date = member_date
        if not list_date and self.last_modified:
            with contextlib.suppress(TypeError, ValueError, IndexError):
                list_date = parsedate_to_datetime(self.last_modified).date()
        if not list_date:
            list_date = self.started_at.date()
        extras = info.pop("extras", [])
        values.update(
            {
                "file_format": info["format"],
                "format_info": json.dumps(info),
                "bytes_read": info["offset"],
                "lines_read": info["line_no"],
                "list_date": list_date,
            }
        )
        if extras:
            values["log"] = (
                self.env._("Unknown columns, ignored: %s", ", ".join(extras)) + "\n"
            )
        self._set_state("reading", **values)

    # ------------------------------------------------------------------
    # Phase 1: reading (R29-R31, R33, R35)
    # ------------------------------------------------------------------

    def _read_batch_hook(self, batch):
        """Test hook (R86): called inside each batch's savepoint."""

    def _phase_read(self, token):
        batch_size = self._int_param("batch_size", DEFAULT_BATCH)
        info = json.loads(self.format_info)
        try:
            with self._file_path() as path, self._open_list(path) as listfile:
                listfile.stream.skip(self.bytes_read)
                reader = ListReader(
                    listfile.stream,
                    info,
                    offset=self.bytes_read,
                    line_no=self.lines_read,
                    record_no=self.count_read,
                )
                records = reader.records()
                batch_no = self.count_read // batch_size + 1
                while True:
                    self.env.flush_all()
                    if not self._is_mine(token):
                        return False
                    with self.env.cr.savepoint():
                        batch = list(itertools.islice(records, batch_size))
                        self._stage(batch)
                        self._read_batch_hook(batch_no)
                    eof = len(batch) < batch_size
                    if eof:
                        with self.env.cr.savepoint():
                            self._check_staged()
                    if not self._commit():
                        return False
                    if eof:
                        return True
                    batch_no += 1
        except ListFileError as error:
            self.invalidate_recordset()
            self._fail(self._list_file_message(error))
        except ImportFailure as failure:
            self.invalidate_recordset()
            self._fail(failure.message)
        return self._commit()

    def _stage(self, batch):
        rows = {}
        duplicates = invalid = 0
        malformed = []
        for record in batch:
            values = record.values
            if values is None:
                malformed.append(record)
                continue
            if values["invalid_date"]:
                invalid += 1
            number = values["number"]
            if number in rows:
                duplicates += 1  # R33: the later record wins
            rows[number] = (
                self.id,
                number,
                record.record_no,
                values.get("legal_name"),
                values.get("trade_name"),
                values.get("activity"),
                values.get("start_date"),
                values.get("status"),
                values.get("regime"),
            )
        cr = self.env.cr
        if rows:
            cr.execute(
                "SELECT count(*) FROM l10n_do_rnc_staging "
                "WHERE run_id = %s AND number = ANY(%s)",
                [self.id, list(rows)],
            )
            duplicates += cr.fetchone()[0]
            columns = ", ".join(STAGING_COLUMNS)
            updates = ", ".join(
                f"{c} = EXCLUDED.{c}"
                for c in STAGING_COLUMNS
                if c not in ("run_id", "number")
            )
            placeholders = ", ".join(["%s"] * len(rows))
            cr.execute(
                f"INSERT INTO l10n_do_rnc_staging ({columns}) VALUES {placeholders} "  # noqa: S608
                f"ON CONFLICT (run_id, number) DO UPDATE SET {updates}",
                list(rows.values()),
            )
        values = {
            "count_read": self.count_read + len(batch),
            "count_duplicates": self.count_duplicates + duplicates,
            "count_invalid_dates": self.count_invalid_dates + invalid,
            "count_malformed": self.count_malformed + len(malformed),
        }
        if batch:
            values["bytes_read"] = batch[-1].end_offset
            values["lines_read"] = batch[-1].end_line
        if malformed and self.log_count < LOG_LIMIT:
            reasons = {
                "field_count": self.env._("wrong number of fields"),
                "number": self.env._("the number is not 1 to 11 digits"),
            }
            lines = []
            for record in malformed[: LOG_LIMIT - self.log_count]:
                lines.append(
                    self.env._(
                        "Record %(record)s, line %(line)s: %(reason)s: %(text)s",
                        record=record.record_no,
                        line=record.line_no,
                        reason=reasons.get(record.reason, record.reason),
                        text=record.raw,
                    )
                )
            values["log"] = (self.log or "") + "\n".join(lines) + "\n"
            values["log_count"] = self.log_count + len(lines)
        self.write(values)

    # ------------------------------------------------------------------
    # Phase 2: checks (R36)
    # ------------------------------------------------------------------

    def _check_staged(self):
        cr = self.env.cr
        # Fresh statistics, or the planner takes the staging area for empty and
        # phase 3 joins it row by row.
        cr.execute("ANALYZE l10n_do_rnc_staging")
        cr.execute(
            "SELECT count(*) FROM l10n_do_rnc_staging WHERE run_id = %s", [self.id]
        )
        valid = cr.fetchone()[0]
        self.count_staged = valid
        if self.count_malformed * 100 > self.count_read:
            raise ImportFailure(
                self.env._(
                    "%(malformed)s of %(read)s records are malformed (more than 1%%); "
                    "nothing was applied.",
                    malformed=self.count_malformed,
                    read=self.count_read,
                )
            )
        if not valid:
            raise ImportFailure(
                self.env._("The list holds no valid record; nothing was applied.")
            )
        listed = (
            self.env["l10n_do_rnc.entry"].sudo().search_count([("listed", "=", True)])
        )
        if listed and valid * 10 < listed * 9:
            self._hold(
                self.env._(
                    "The file has %(valid)s valid records, fewer than 90%% of the "
                    "%(listed)s taxpayers now listed. It may be cut off. Apply it "
                    "anyway only if the list is really this short.",
                    valid=valid,
                    listed=listed,
                )
            )
            return
        self._set_state("applying", apply_position="")

    # ------------------------------------------------------------------
    # Phase 3: applying (R37, R38, R44)
    # ------------------------------------------------------------------

    def _phase_apply(self, token):
        chunk = self._int_param("apply_chunk_size", DEFAULT_APPLY_CHUNK)
        while True:
            self.env.flush_all()
            if not self._is_mine(token):
                return False
            with self.env.cr.savepoint():
                done = self._apply_chunk(chunk)
                if done:
                    self._apply_finish()
            if not self._commit():
                return False
            if done:
                return True

    def _new_value_sql(self, field):
        """R38: with the TXT list, a stored legal name or activity that starts
        with the file's (truncated) value is kept."""
        if self.file_format == FORMAT_TXT and field in ("legal_name", "activity"):
            return (
                f"(CASE WHEN e.{field} IS NOT NULL AND s.{field} IS NOT NULL "
                f"AND length(e.{field}) > length(s.{field}) "
                f"AND left(e.{field}, length(s.{field})) = s.{field} "
                f"THEN e.{field} ELSE s.{field} END)"
            )
        return f"s.{field}"

    def _format_fields(self):
        fields_ = ["legal_name", "activity", "start_date", "status", "regime"]
        if self.file_format == FORMAT_TXT:
            fields_.append("trade_name")
        return fields_

    def _apply_chunk(self, chunk):
        """Apply staged numbers after ``apply_position``, at most ``chunk``
        of them, in one transaction. Returns True after the last chunk."""
        cr = self.env.cr
        cr.execute("ANALYZE l10n_do_rnc_entry")
        position = self.apply_position or ""
        cr.execute(
            "SELECT number FROM l10n_do_rnc_staging WHERE run_id = %s AND number > %s "
            "ORDER BY number OFFSET %s LIMIT 1",
            [self.id, position, chunk - 1],
        )
        row = cr.fetchone()
        upper = row[0] if row else None
        params = {
            "run": self.id,
            "position": position,
            "upper": upper,
            "list_date": self.list_date,
            "uid": self.env.uid,
        }
        in_range = "s.run_id = %(run)s AND s.number > %(position)s"
        if upper is not None:
            in_range += " AND s.number <= %(upper)s"
        fields_ = self._format_fields()
        new = {f: self._new_value_sql(f) for f in fields_}
        differs = " OR ".join(f"e.{f} IS DISTINCT FROM {new[f]}" for f in fields_)
        now = "(now() AT TIME ZONE 'UTC')"

        # 1. counts for existing numbers
        cr.execute(
            f"""
            SELECT count(*) FILTER (WHERE {differs}),
                   count(*) FILTER (WHERE e.status IS DISTINCT FROM s.status),
                   count(*) FILTER (WHERE NOT e.listed),
                   count(*) FILTER (WHERE e.listed AND NOT ({differs}))
              FROM l10n_do_rnc_staging s
              JOIN l10n_do_rnc_entry e ON e.number = s.number
             WHERE {in_range}
            """,  # noqa: S608
            params,
        )
        changed, status_changes, listed_again, unchanged = cr.fetchone()
        # 2. update what differs, or comes back to the list
        sets = ", ".join(f"{f} = {new[f]}" for f in fields_)
        cr.execute(
            f"""
            UPDATE l10n_do_rnc_entry e
               SET {sets},
                   status_group = {status_group_sql("s.status")},
                   previous_status = CASE WHEN e.status IS DISTINCT FROM s.status
                                          THEN e.status ELSE e.previous_status END,
                   status_since = CASE WHEN e.status IS DISTINCT FROM s.status
                                       THEN %(list_date)s ELSE e.status_since END,
                   listed = true,
                   unlisted_on = NULL,
                   last_import_id = %(run)s,
                   write_uid = %(uid)s,
                   write_date = {now}
              FROM l10n_do_rnc_staging s
             WHERE s.number = e.number AND {in_range}
               AND (NOT e.listed OR {differs})
            """,  # noqa: S608
            params,
        )
        # 3. new numbers (after the counts and the update, which see only
        # the numbers that existed before this chunk)
        insert_fields = ", ".join(fields_)
        select_fields = ", ".join(f"s.{f}" for f in fields_)
        cr.execute(
            f"""
            INSERT INTO l10n_do_rnc_entry (
                number, {insert_fields}, status_group, listed, first_listed_on,
                last_import_id, create_uid, create_date, write_uid, write_date
            )
            SELECT s.number, {select_fields}, {status_group_sql("s.status")}, true,
                   %(list_date)s, %(run)s, %(uid)s, {now}, %(uid)s, {now}
              FROM l10n_do_rnc_staging s
             WHERE {in_range}
               AND NOT EXISTS (
                   SELECT 1 FROM l10n_do_rnc_entry e WHERE e.number = s.number
               )
            """,  # noqa: S608
            params,
        )
        created = cr.rowcount
        self.write(
            {
                "apply_position": upper if upper is not None else position,
                "count_created": self.count_created + created,
                "count_changed": self.count_changed + changed,
                "count_status_changes": self.count_status_changes + status_changes,
                "count_listed_again": self.count_listed_again + listed_again,
                "count_unchanged": self.count_unchanged + unchanged,
            }
        )
        return upper is None

    def _apply_finish(self):
        """R37, R44: numbers missing from the file leave the list; the
        registry takes the run's list date."""
        cr = self.env.cr
        cr.execute("ANALYZE l10n_do_rnc_entry")
        cr.execute(
            """
            UPDATE l10n_do_rnc_entry e
               SET listed = false,
                   unlisted_on = %(list_date)s,
                   last_import_id = %(run)s,
                   write_uid = %(uid)s,
                   write_date = (now() AT TIME ZONE 'UTC')
             WHERE e.listed
               AND NOT EXISTS (
                   SELECT 1 FROM l10n_do_rnc_staging s
                    WHERE s.run_id = %(run)s AND s.number = e.number
               )
            """,
            {"run": self.id, "list_date": self.list_date, "uid": self.env.uid},
        )
        self.count_unlisted = cr.rowcount
        self._set_param("list_date", fields.Date.to_string(self.list_date))
        self._set_param(
            "last_checked", fields.Datetime.to_string(fields.Datetime.now())
        )
        self._set_param("applied_run_id", str(self.id))
        self._set_param("applied_sha256", self.sha256 or "")
        self._end("done")
        self.env["l10n_do_rnc.entry"].invalidate_model()
        self.env["res.partner"].invalidate_model()

    def action_open_entries(self):
        return self.env["ir.actions.act_window"]._for_xml_id(f"{MODULE}.action_entry")

    def _message_html(self, text):
        return Markup("<p>%s</p>") % text

    def _format_list_date(self):
        return format_date(self.list_date)
