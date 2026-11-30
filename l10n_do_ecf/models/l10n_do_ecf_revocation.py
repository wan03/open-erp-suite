"""Revocation checks for trusted signers of buyer responses
(specs/l10n_do_ecf_revocation.md, RV1-RV27).

A buyer's ACECF or ARECF trusted through a CA chain (R70a.1 (b)) counts only when
every certificate of its path below the root is checked against a current CRL of
its CRL signer and none is listed. A scheduled action downloads and caches the
CRLs (RV8-RV11); a check reads only that cache (RV15).
"""

import base64
import logging
from datetime import timedelta
from urllib.parse import urljoin

import psycopg2
import requests

from odoo import SUPERUSER_ID, Command, api, fields, models
from odoo.exceptions import AccessError, ValidationError

from ..tools import crl as crl_tools
from ..tools import pki, xmldsig
from .l10n_do_ecf_client import _Tls12Adapter

_logger = logging.getLogger(__name__)

ORIGINS = [
    ("root", "Root certificate"),
    ("response", "Buyer response"),
    ("manual", "Added manually"),
]
SOURCE_STATES = [
    ("current", "Current"),
    ("stale", "Out of date"),
    ("missing", "Not downloaded"),
]
RESULTS = [
    ("clear", "Not revoked"),
    ("revoked", "Revoked"),
    ("stale", "List out of date"),
    ("missing", "List not downloaded"),
    ("no_source", "No revocation list"),
]
ERROR_LABELS = dict(crl_tools.ERROR_KINDS)

# RV9: transport limits (R102's timeout; the size limit is our design).
TIMEOUT = 30
MAX_REDIRECTS = 3
MAX_BYTES = 10 * 1024 * 1024
REDIRECT_STATUSES = (301, 302, 303, 307, 308)
# RV23: a generic product string, with no company data.
USER_AGENT = "open-erp-suite e-CF revocation check"
# RV8: due rules.
REFRESH_AFTER = timedelta(hours=24)
REFRESH_BEFORE_EXPIRY = timedelta(hours=2)
# RV17: how old a held response may be for the automatic re-check.
RECHECK_DAYS = 30


class FetchError(Exception):
    """One URL that gave no CRL (RV11): `kind` is one of crl.ERROR_KINDS."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind
        self.message = message


def _url_list(text):
    return [line.strip() for line in (text or "").splitlines() if line.strip()]


def _split_urls(text):
    """RV6: (usable http(s) URLs, other URLs) of a typed list, order kept."""
    usable, ignored = [], []
    for url in _url_list(text):
        if url.lower().startswith(("http://", "https://")):
            usable.append(url)
        else:
            ignored.append(url)
    return usable, ignored


class L10nDoEcfRevocationSource(models.Model):
    """RV5: where the CRL of one CRL signer under one trusted root is published,
    and the last CRL downloaded from there."""

    _name = "l10n_do_ecf.revocation.source"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _description = "Revocation list of a trusted e-CF certification authority"
    _order = "root_id, id"
    _rec_name = "signer_subject"

    root_id = fields.Many2one(
        "l10n_do_ecf.trusted.root",
        string="Trusted root",
        required=True,
        index=True,
        ondelete="cascade",
    )
    company_id = fields.Many2one(
        related="root_id.company_id", store=True, index=True, readonly=True
    )
    active = fields.Boolean(default=True)
    origin = fields.Selection(ORIGINS, required=True, default="manual", readonly=True)
    # The CRL signer (RV5): kept only to verify this source's CRLs (QV8).
    signer_subject = fields.Char(string="CRL signer", readonly=True)
    signer_public_key = fields.Binary(
        string="CRL signer public key", attachment=False, readonly=True
    )
    signer_key_hash = fields.Char(
        string="CRL signer key SHA-256", readonly=True, index=True
    )
    signer_may_sign_crl = fields.Boolean(string="May sign CRLs", readonly=True)
    signer_certificate = fields.Binary(
        string="CRL signer certificate",
        compute="_compute_signer_certificate",
        readonly=False,
        help="Upload the certificate (PEM or DER) of the CA that signs this list. "
        "Only its subject and public key are kept.",
    )
    urls = fields.Text(
        string="URLs", required=True, help="One http:// or https:// URL per line."
    )
    first_url = fields.Char(compute="_compute_first_url", store=True)
    ignored_urls = fields.Text(string="Ignored URLs", readonly=True)
    refresh_requested = fields.Boolean(readonly=True)
    first_seen_at = fields.Datetime(readonly=True)
    first_seen_response_id = fields.Many2one(
        "l10n_do_ecf.response", readonly=True, ondelete="set null"
    )
    # The cached CRL (RV11).
    crl_attachment_id = fields.Many2one(
        "ir.attachment", string="Cached list", readonly=True, ondelete="set null"
    )
    crl_sha256 = fields.Char(string="SHA-256", readonly=True)
    crl_size = fields.Integer(string="Size (bytes)", readonly=True)
    crl_url = fields.Char(string="Downloaded from", readonly=True)
    downloaded_at = fields.Datetime(string="Last success", readonly=True)
    this_update = fields.Datetime(readonly=True)
    next_update = fields.Datetime(readonly=True)
    crl_number = fields.Char(string="CRL number", readonly=True)
    entry_count = fields.Integer(string="Entries", readonly=True)
    entry_ids = fields.One2many(
        "l10n_do_ecf.revocation.entry", "source_id", readonly=True
    )
    # Attempts (RV11).
    last_attempt_at = fields.Datetime(readonly=True)
    last_attempt_failed = fields.Boolean(readonly=True)
    last_error_kind = fields.Selection(crl_tools.ERROR_KINDS, readonly=True)
    last_error = fields.Text(readonly=True)
    consecutive_failures = fields.Integer(readonly=True)
    state = fields.Selection(SOURCE_STATES, compute="_compute_state")

    # Data: one source per (root, CRL signer key, first URL), archived ones too.
    _unique_source = models.Constraint(
        "UNIQUE(root_id, signer_key_hash, first_url)",
        "This trusted root already has a revocation list for this CA at this URL.",
    )

    def _compute_signer_certificate(self):
        # Upload only (RV19): the certificate itself is never stored.
        self.signer_certificate = False

    @api.depends("urls")
    def _compute_first_url(self):
        for source in self:
            urls = _url_list(source.urls)
            source.first_url = urls[0] if urls else False

    def _compute_state(self):
        """RV12: computed at the time of display."""
        now = fields.Datetime.now()
        for source in self:
            if source._is_current(now):
                source.state = "current"
            elif source.next_update and source.next_update <= now:
                source.state = "stale"
            else:
                source.state = "missing"

    @api.depends("signer_subject", "first_url")
    def _compute_display_name(self):
        for source in self:
            source.display_name = (
                f"{source.signer_subject or ''} ({source.first_url or ''})"
            )

    # ------------------------------------------------------------------
    # Creating and editing (RV5, RV19)
    # ------------------------------------------------------------------

    def _url_values(self, text):
        usable, ignored = _split_urls(text)
        if not usable:
            raise ValidationError(
                self.env._(
                    "A revocation list needs at least one http:// or https:// URL."
                )
            )
        return {"urls": "\n".join(usable), "ignored_urls": "\n".join(ignored) or False}

    @api.model
    def _signer_values(self, certificate):
        """RV5: what a source keeps of its CRL signer's certificate."""
        key = pki.public_key_der(certificate)
        return {
            "signer_subject": pki.subject_text(certificate.subject),
            "signer_public_key": base64.b64encode(key),
            "signer_key_hash": pki.key_hash(public_key=key),
            "signer_may_sign_crl": pki.may_sign_crl(certificate),
        }

    @api.model
    def _uploaded_signer_values(self, root, content):
        """RV19: check an uploaded CRL signer certificate against `root`."""
        try:
            certificate = pki.load_certificate(base64.b64decode(content or b""))
        except (pki.CertificateLoadError, ValueError, TypeError) as error:
            raise ValidationError(
                self.env._("The file is not one X.509 certificate (%s).", error)
            ) from error
        subject = pki.subject_text(certificate.subject)
        if not pki.has_ca_flag(certificate):
            raise ValidationError(
                self.env._(
                    "%s cannot sign this root's revocation lists: it is not a CA "
                    "(its basicConstraints do not set cA).",
                    subject,
                )
            )
        root_certificate = root._load(root.with_context(bin_size=False).content)
        fingerprint = xmldsig.certificate_fingerprint
        is_root = fingerprint(certificate) == fingerprint(root_certificate)
        if not is_root and not pki.signed_by(certificate, root_certificate):
            raise ValidationError(
                self.env._(
                    "%(subject)s is not signed by this root (%(root)s) and is not "
                    "the root itself. Add sources only for the root or for CAs it "
                    "signs directly.",
                    subject=subject,
                    root=root.subject,
                )
            )
        if not pki.may_sign_crl(certificate):
            raise ValidationError(
                self.env._(
                    "%s may not sign CRLs: its keyUsage does not include cRLSign.",
                    subject,
                )
            )
        return self._signer_values(certificate)

    @api.model_create_multi
    def create(self, vals_list):
        roots = self.env["l10n_do_ecf.trusted.root"]
        for vals in vals_list:
            content = vals.pop("signer_certificate", None)
            if content:
                root = roots.browse(vals.get("root_id")).sudo()
                vals.update(self._uploaded_signer_values(root, content))
                vals.setdefault("origin", "manual")
            if vals.get("urls"):
                vals.update(self._url_values(vals["urls"]))
        sources = super().create(vals_list)
        for source in sources:
            if not source.signer_key_hash:
                raise ValidationError(
                    self.env._("Upload the certificate of the CA that signs the list.")
                )
        return sources

    def write(self, vals):
        if vals.get("signer_certificate"):
            content = vals.pop("signer_certificate")
            for source in self:
                source_vals = self._uploaded_signer_values(
                    source.root_id.sudo(), content
                )
                super(L10nDoEcfRevocationSource, source).write(source_vals)
        else:
            vals.pop("signer_certificate", None)
        if vals.get("urls"):
            vals.update(self._url_values(vals["urls"]))
        return super().write(vals)

    # ------------------------------------------------------------------
    # Cache state (RV12, Terms)
    # ------------------------------------------------------------------

    def _urls(self):
        self.ensure_one()
        return _url_list(self.urls)

    def _has_cache(self):
        self.ensure_one()
        return bool(self.next_update)

    def _is_current(self, at, received_after=None):
        """Terms: the cached CRL is current at `at`; with `received_after`, its
        nextUpdate must also be after that time (RV17)."""
        self.ensure_one()
        if received_after and not (
            self.next_update and self.next_update > received_after
        ):
            return False
        return crl_tools.is_current(self.this_update, self.next_update, at)

    def _is_due(self, now):
        """RV8: whether the scheduled action downloads this source now."""
        self.ensure_one()
        return bool(
            not self.downloaded_at
            or self.downloaded_at <= now - REFRESH_AFTER
            or not self.next_update
            or self.next_update < now + REFRESH_BEFORE_EXPIRY
            or self.refresh_requested
        )

    def _request_refresh(self):
        """RV13: ask the scheduled action to download these sources soon, without
        downloading anything now (RV15). The action is woken only for new
        requests: a request still pending already woke it."""
        pending = self.filtered(lambda s: not s.refresh_requested)
        if pending:
            pending.sudo().write({"refresh_requested": True})
            self._wake_cron()

    @api.model
    def _wake_cron(self):
        cron = self.env.ref(
            "l10n_do_ecf.ir_cron_refresh_revocation", raise_if_not_found=False
        )
        if cron:
            cron.sudo()._trigger()

    # ------------------------------------------------------------------
    # Downloading (RV8-RV11, RV21-RV23)
    # ------------------------------------------------------------------

    @api.model
    def _cron_refresh(self):
        """RV8: download every active source that is due, each in a savepoint of
        its own, then re-check the responses held for them (RV17)."""
        now = fields.Datetime.now()
        sources = (
            self.sudo()
            .search([("active", "=", True), ("root_id.active", "=", True)], order="id")
            .filtered(lambda s: s._is_due(now))
        )
        self._refresh(sources, commit=bool(self.env.context.get("ir_cron_progress_id")))

    @api.model
    def _refresh(self, sources, commit=False):
        refreshed = self.browse()
        for source in sources:
            try:
                with self.env.cr.savepoint():
                    if source._download():
                        refreshed |= source
            except Exception:  # pylint: disable=broad-except
                # One broken source never stops the others (RV8).
                _logger.exception(
                    "e-CF revocation list %s: download crashed", source.id
                )
            if commit:
                self.env["ir.cron"]._commit_progress(1)
        if refreshed:
            self.env["l10n_do_ecf.response"].sudo()._recheck_revocation(
                refreshed, commit=commit
            )
        return refreshed

    def action_download_now(self):
        """RV19: a system administrator downloads the list at once."""
        if not self.env.is_system():
            raise AccessError(
                self.env._("Only system administrators download revocation lists.")
            )
        self.check_access("write")
        refreshed = self._refresh(self.sudo())
        failed = self - refreshed
        if failed:
            message = self.env._(
                "The list could not be downloaded: %s",
                "; ".join(failed.mapped(lambda s: s.last_error or "")),
            )
        else:
            message = self.env._("The list was downloaded.")
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": self.env._("Revocation list"),
                "message": message,
                "type": "warning" if failed else "success",
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def _download(self):
        """RV9-RV11: try each URL in order until one gives a CRL that RV10
        accepts. Returns True on success."""
        self.ensure_one()
        now = fields.Datetime.now()
        cached = None
        if self._has_cache():
            cached = (
                self.this_update,
                int(self.crl_number) if self.crl_number else None,
            )
        errors = []
        for url in self._urls():
            try:
                data, answered = self._fetch(url)
                values = crl_tools.validate(
                    data,
                    self.signer_subject,
                    base64.b64decode(self.signer_public_key or b""),
                    self.signer_may_sign_crl,
                    cached,
                    now,
                )
            except (FetchError, crl_tools.CrlError) as error:
                errors.append((url, error.kind, error.message))
                continue
            self._store(data, values, answered, now)
            return True
        self._record_failure(errors, now)
        return False

    @api.model
    def _fetch(self, url):
        """RV9, RV23: a plain GET of `url` with no credentials or cookies,
        following up to 3 redirects to http(s) URLs, reading at most 10 MB.
        Returns (body, the URL that answered); raises FetchError."""
        session = requests.Session()
        session.mount("https://", _Tls12Adapter())
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/pkix-crl, application/x-pkcs7-crl, */*",
        }
        current = url
        try:
            for redirects in range(MAX_REDIRECTS + 1):
                try:
                    response = session.get(
                        current,
                        headers=headers,
                        timeout=TIMEOUT,
                        allow_redirects=False,
                        stream=True,
                    )
                except requests.exceptions.Timeout as error:
                    raise FetchError(
                        "timeout", f"no answer within {TIMEOUT} s"
                    ) from error
                except requests.exceptions.RequestException as error:
                    raise FetchError("connection", type(error).__name__) from error
                try:
                    location = response.headers.get("Location")
                    if response.status_code in REDIRECT_STATUSES and location:
                        location = urljoin(current, location)
                        if not location.lower().startswith(("http://", "https://")):
                            raise FetchError(
                                "redirect", f"redirect to {location} is not http(s)"
                            )
                        if redirects == MAX_REDIRECTS:
                            raise FetchError(
                                "redirect", f"more than {MAX_REDIRECTS} redirects"
                            )
                        current = location
                        continue
                    if response.status_code != 200:
                        raise FetchError("http", f"HTTP {response.status_code}")
                    return self._read_body(response), current
                finally:
                    response.close()
        finally:
            session.close()
        raise FetchError("redirect", f"more than {MAX_REDIRECTS} redirects")

    @api.model
    def _read_body(self, response):
        """RV9: at most MAX_BYTES of the body."""
        try:
            declared = int(response.headers.get("Content-Length") or 0)
        except ValueError:
            declared = 0
        if declared > MAX_BYTES:
            raise FetchError("too_large", f"{declared} bytes")
        body = bytearray()
        try:
            for chunk in response.iter_content(65536):
                body += chunk
                if len(body) > MAX_BYTES:
                    raise FetchError("too_large", f"more than {MAX_BYTES} bytes")
        except requests.exceptions.Timeout as error:
            raise FetchError("timeout", f"no answer within {TIMEOUT} s") from error
        except requests.exceptions.RequestException as error:
            raise FetchError("connection", type(error).__name__) from error
        return bytes(body)

    def _store(self, data, values, url, now):
        """RV11: replace the cached CRL, its entries and the attempt state."""
        self.ensure_one()
        source = self.sudo()
        Attachment = self.env["ir.attachment"].sudo()
        attachment_vals = {
            "name": f"crl-{source.id}.crl",
            "raw": data,
            "mimetype": "application/pkix-crl",
            "res_model": source._name,
            "res_id": source.id,
            "public": False,
            "company_id": source.company_id.id,
        }
        if source.crl_attachment_id:
            source.crl_attachment_id.write(attachment_vals)
            attachment = source.crl_attachment_id
        else:
            attachment = Attachment.create(attachment_vals)
        source.entry_ids.unlink()
        self.env["l10n_do_ecf.revocation.entry"].sudo().create(
            [
                {
                    "source_id": source.id,
                    "serial": serial,
                    "revocation_date": revoked_at,
                    "reason": reason,
                }
                for serial, revoked_at, reason in values["entries"]
            ]
        )
        source.write(
            {
                "crl_attachment_id": attachment.id,
                "crl_sha256": values["sha256"],
                "crl_size": values["size"],
                "crl_url": url,
                "downloaded_at": now,
                "this_update": values["this_update"],
                "next_update": values["next_update"],
                "crl_number": str(values["number"])
                if values["number"] is not None
                else False,
                "entry_count": len(values["entries"]),
                "refresh_requested": False,
                "last_attempt_at": now,
                "last_attempt_failed": False,
                "last_error_kind": False,
                "last_error": False,
                "consecutive_failures": 0,
            }
        )
        # RV21: the next successful download closes the alert.
        summary = source._alert_summary()
        source.activity_ids.filtered(lambda a: a.summary == summary).action_feedback(
            feedback=self.env._("The list was downloaded again.")
        )

    def _record_failure(self, errors, now):
        """RV11, RV21: keep the cached CRL; record what each URL answered."""
        self.ensure_one()
        source = self.sudo()
        text = "\n".join(
            f"{url}: {ERROR_LABELS.get(kind, kind)} ({message})"
            for url, kind, message in errors
        ) or self.env._("no URL to try")
        source.write(
            {
                "last_attempt_at": now,
                "last_attempt_failed": True,
                "last_error_kind": errors[-1][1] if errors else False,
                "last_error": text,
                "consecutive_failures": source.consecutive_failures + 1,
            }
        )
        _logger.warning(
            "e-CF revocation list of %s (trusted root %s) could not be downloaded: %s",
            source.signer_subject,
            source.root_id.name,
            text.replace("\n", "; "),
        )
        source._alert()

    def _alert(self):
        """RV21: one open activity while the list is stale or missing and its last
        download failed."""
        self.ensure_one()
        if self.state == "current" or not self.last_attempt_failed:
            return
        summary = self._alert_summary()
        if self.activity_ids.filtered(lambda a: a.summary == summary):
            return
        user = self._alert_user()
        if not user:
            return
        self.activity_schedule(
            "mail.mail_activity_data_todo",
            summary=summary,
            note=self.env._(
                "The revocation list of %(signer)s, under the trusted root "
                "%(root)s, could not be downloaded. Until it is, buyer responses "
                "signed under this CA wait for review. URLs:\n%(urls)s\n"
                "Last error:\n%(error)s",
                signer=self.signer_subject,
                root=self.root_id.name,
                urls=self.urls,
                error=self.last_error,
            ),
            user_id=user.id,
        )

    def _alert_summary(self):
        return self.env._("Revocation list cannot be downloaded")

    def _alert_user(self):
        """RV21: the system administrator who added the root, if still active,
        still an administrator and allowed in the root's company; else the active
        system administrator with the lowest id allowed in that company (any
        company for a shared root), never the superuser."""
        self.ensure_one()
        root = self.root_id.sudo()
        system = self.env.ref("base.group_system")
        company = root.company_id

        def eligible(user):
            return (
                user.active
                and user.id != SUPERUSER_ID
                and not user.share
                and system in user.all_group_ids
                and (not company or company in user.company_ids)
            )

        creator = root.create_uid.sudo()
        if creator and eligible(creator):
            return creator
        domain = [
            ("active", "=", True),
            ("share", "=", False),
            ("id", "!=", SUPERUSER_ID),
            ("all_group_ids", "in", system.ids),
        ]
        if company:
            domain.append(("company_ids", "in", company.ids))
        return self.env["res.users"].sudo().search(domain, order="id", limit=1)

    # ------------------------------------------------------------------
    # Checking a path (RV2, RV7, RV13, RV14)
    # ------------------------------------------------------------------

    @api.model
    def _check_path(self, company, path, at, received_after=None):
        """RV13: the result of each certificate of `path` (leaf → intermediates →
        root) but the root, for an e-CF of `company`, at time `at`. Reads only the
        cache (RV15); may create sources and request refreshes.

        :return: (list of result dicts in path order, sources created)
        """
        Roots = self.env["l10n_do_ecf.trusted.root"].sudo()
        anchors = Roots.search(
            [
                ("active", "=", True),
                ("company_id", "in", [False, company.id]),
                ("fingerprint", "=", xmldsig.certificate_fingerprint(path[-1])),
            ]
        )
        results, created = [], self.browse()
        for index, certificate in enumerate(path[:-1]):
            result, new = self._check_certificate(
                company, anchors, certificate, path[index + 1], at, received_after
            )
            result["sequence"] = index
            result["is_leaf"] = index == 0
            results.append(result)
            created |= new
        return results, created

    @api.model
    def _check_certificate(
        self, company, anchors, certificate, issuer, at, received_after
    ):
        Sources = self.sudo().with_context(active_test=False)
        points = [
            (urls, ignored)
            for urls, ignored in pki.distribution_points(certificate)
            if urls
        ]
        usable = {url for urls, _ignored in points for url in urls}
        signer_hash = pki.key_hash(issuer)
        signer_subject = pki.subject_text(issuer.subject)
        candidates = Sources.search(
            [("root_id", "in", anchors.ids), ("signer_key_hash", "=", signer_hash)],
            order="id",
        ).filtered(lambda s: s.signer_subject == signer_subject)
        # RV5.2, RV22: record each distribution point no source of the anchors
        # has (the path has verified under R70a.3). An archived source that
        # shares a URL counts, so it is not created again (RV19).
        created = Sources.browse()
        for urls, ignored in points:
            if candidates.filtered(lambda s, u=urls: set(u) & set(s._urls())):
                continue
            new = self._create_from_response(
                company, anchors, issuer, urls + ignored, at
            )
            created |= new
            candidates |= new

        def covers(source):
            if not source.active:
                return False
            if usable:
                return bool(usable & set(source._urls()))
            return source.origin == "manual"

        covering = candidates.filtered(covers)
        result = {
            "certificate_subject": pki.subject_text(certificate.subject),
            "certificate_serial": pki.serial_hex(certificate),
            "issuer_subject": signer_subject,
            "source_urls": "\n".join(
                dict.fromkeys(
                    [u for s in covering for u in s._urls()]
                    or [u for urls, _ignored in points for u in urls]
                )
            )
            or False,
            "source_ids": covering.ids,
        }
        if not covering:
            result["result"] = "no_source"
            return result, created
        current = covering.filtered(lambda s: s._is_current(at, received_after))
        if current:
            entry = (
                self.env["l10n_do_ecf.revocation.entry"]
                .sudo()
                .search(
                    [
                        ("source_id", "in", current.ids),
                        ("serial", "=", result["certificate_serial"]),
                    ],
                    order="revocation_date, id",
                    limit=1,
                )
            )
            if entry:
                result.update(
                    {
                        "result": "revoked",
                        "revocation_date": entry.revocation_date,
                        "revocation_reason": entry.reason,
                        "source_ids": entry.source_id.ids,
                    }
                )
            else:
                result["result"] = "clear"
                result["source_ids"] = current.ids
            return result, created
        cached = covering.filtered(lambda s: s._has_cache())
        if cached:
            result.update(
                {
                    "result": "stale",
                    "next_update": max(cached.mapped("next_update")),
                }
            )
            cached._request_refresh()
        else:
            errors = covering.filtered("last_error").mapped("last_error")
            result.update(
                {"result": "missing", "last_error": "\n".join(errors) or False}
            )
            covering._request_refresh()
        return result, created

    @api.model
    def _create_from_response(self, company, anchors, issuer, urls, at):
        """RV5.2: a source learnt from a verified path, on the company's root
        record when the anchor is on both a company and a shared record."""
        anchor = anchors.filtered(lambda r: r.company_id == company)[:1] or anchors[:1]
        if not anchor:
            return self.browse()
        values = {
            "root_id": anchor.id,
            "origin": "response",
            "urls": "\n".join(urls),
            "first_seen_at": at,
            **self._signer_values(issuer),
        }
        try:
            with self.env.cr.savepoint():
                source = self.sudo().create(values)
        except psycopg2.IntegrityError:
            # Another response created it at the same moment.
            return self.browse()
        source._request_refresh()
        return source


class L10nDoEcfRevocationEntry(models.Model):
    """RV11: one revoked serial number of a source's cached CRL."""

    _name = "l10n_do_ecf.revocation.entry"
    _description = "Revoked certificate of a cached e-CF revocation list"
    _order = "source_id, id"

    source_id = fields.Many2one(
        "l10n_do_ecf.revocation.source", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="source_id.company_id", store=True)
    serial = fields.Char(
        string="Serial number", required=True, index=True, help="Lower-case hex."
    )
    revocation_date = fields.Datetime()
    reason = fields.Selection(crl_tools.REASONS)


class L10nDoEcfRevocationResult(models.Model):
    """RV14: why one certificate of a held response's path is not clear."""

    _name = "l10n_do_ecf.revocation.result"
    _description = "Revocation result of a buyer response under review"
    _order = "response_id, sequence, id"

    response_id = fields.Many2one(
        "l10n_do_ecf.response", required=True, index=True, ondelete="cascade"
    )
    company_id = fields.Many2one(related="response_id.company_id", store=True)
    sequence = fields.Integer()
    is_leaf = fields.Boolean(string="Signer's certificate")
    certificate_subject = fields.Char()
    certificate_serial = fields.Char(string="Serial (hex)")
    issuer_subject = fields.Char(string="Issuer")
    result = fields.Selection(RESULTS, required=True)
    source_urls = fields.Text(string="List URLs")
    revocation_date = fields.Datetime()
    revocation_reason = fields.Selection(crl_tools.REASONS)
    next_update = fields.Datetime(string="List valid until")
    last_error = fields.Text(string="Last download error")
    # Invoicing users read the copied texts above, not the sources (RV20).
    source_ids = fields.Many2many(
        "l10n_do_ecf.revocation.source",
        "l10n_do_ecf_revocation_result_source_rel",
        "result_id",
        "source_id",
        string="Sources",
        groups="account.group_account_manager",
    )

    @api.model
    def _vals(self, result):
        """Values of a result line from a `_check_path` result dict."""
        vals = {
            key: result.get(key) or False
            for key in (
                "sequence",
                "is_leaf",
                "certificate_subject",
                "certificate_serial",
                "issuer_subject",
                "result",
                "source_urls",
                "revocation_date",
                "revocation_reason",
                "next_update",
                "last_error",
            )
        }
        vals["sequence"] = result.get("sequence", 0)
        vals["source_ids"] = [Command.set(result.get("source_ids") or [])]
        return vals
