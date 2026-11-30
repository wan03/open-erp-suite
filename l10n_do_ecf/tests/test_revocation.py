"""Acceptance tests TV1-TV22 of specs/l10n_do_ecf_revocation.md: CRL revocation
checks for the signers of ACECF and ARECF responses (RV1-RV27).

Shared setup (spec, Acceptance tests): a test CA built at test time ("Test Root CA"
→ "Test Issuing CA" → signers L, M, …), its CRLs, and a fake HTTP server for the
`.test` hosts that serve them (RV25). Nothing reaches a network. The clock, which
gives the receipt time, is frozen at 2026-12-01 12:00 UTC unless a test says
otherwise.
"""

import base64
import datetime as dt
import hashlib
import importlib.util
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from freezegun import freeze_time

from odoo import SUPERUSER_ID, Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged
from odoo.tools import file_path, mute_logger

from ..tools import pki, xmldsig
from . import revocation_ca as ca
from .revocation_ca import ISSUING_DP, ROOT_DP, FakeCrlServer
from .signer_common import BUYER_RNC, SignerCommon

CRLS = FakeCrlServer()
SOURCE = "l10n_do_ecf.revocation.source"
ENTRY = "l10n_do_ecf.revocation.entry"
ROOT = "l10n_do_ecf.trusted.root"
LOGGER = "odoo.addons.l10n_do_ecf.models.l10n_do_ecf_revocation"
CRON = "l10n_do_ecf.ir_cron_refresh_revocation"
NOW = "2026-12-01 12:00:00"
# One minute before NOW, in GMT-4 (spec, Acceptance tests).
SIGNED_NOW = "01-12-2026 07:59:00"
SIGNING = ("digital_signature", "content_commitment")
CA_USAGE = ("key_cert_sign", "crl_sign")
STALE_CLOCK = "2026-12-02 04:00:00"


def at(text):
    return dt.datetime.fromisoformat(text)


def signed_before(clock):
    """A signing time one minute before the receipt time `clock` (UTC), written
    in GMT-4 as the responses state it."""
    moment = at(clock) - dt.timedelta(minutes=1, hours=4)
    return moment.strftime("%d-%m-%Y %H:%M:%S")


@tagged("post_install_l10n", "post_install", "-at_install")
class TestRevocation(SignerCommon):
    """RV1-RV27 (specs/l10n_do_ecf_revocation.md)."""

    # The real check, against the fake CA's lists (see EcfCommon).
    revocation_lists = None

    @classmethod
    def _request_handler(cls, s, r, **kw):
        # RV25: the CAs' hosts are served by the fake; nothing leaves the process.
        if ca.is_test_host(r.url):
            return CRLS.handle(r)
        return super()._request_handler(s, r, **kw)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        CRLS.reset()
        # Shared setup: Root, Issuing CA, signers L and M, and their CRLs.
        cls.root = ca.certificate(
            ca.name("Test Root CA"),
            ca=True,
            usage=CA_USAGE,
            not_before=at("2026-01-01"),
            not_after=at("2036-01-01"),
            distribution_points=[ROOT_DP],
        )
        cls.issuing = ca.certificate(
            ca.name("Test Issuing CA"),
            issuer=cls.root,
            ca=True,
            path_length=0,
            usage=CA_USAGE,
            not_before=at("2026-01-01"),
            not_after=at("2031-01-01"),
            distribution_points=[ROOT_DP],
        )
        cls.signer_l = cls.signer(0x1001, "Firmante Ficticio L")
        cls.signer_m = cls.signer(0x1002, "Firmante Ficticio M")
        cls.root_crl = ca.crl(cls.root, at("2026-12-01"), at("2027-06-01"), number=1)
        cls.issuing_crl = cls.make_issuing_crl()
        cls.admin_t = new_test_user(
            cls.env,
            login="admin_t",
            groups="base.group_system",
            company_id=cls.company_a.id,
            company_ids=[Command.set((cls.company_a | cls.company_b).ids)],
        )
        cls.mgr_a = new_test_user(
            cls.env,
            login="mgr_a",
            groups="account.group_account_manager",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )
        cls.inv_a = new_test_user(
            cls.env,
            login="inv_a",
            groups="account.group_account_invoice",
            company_id=cls.company_a.id,
            company_ids=[Command.set(cls.company_a.ids)],
        )

    @classmethod
    def signer(cls, serial, common_name, distribution_points=(ISSUING_DP,), **kwargs):
        """A signer like L: issued by the Issuing CA, subject serialNumber
        131000002, keyUsage digitalSignature + nonRepudiation, valid 2026-06-01 to
        2027-12-31."""
        kwargs.setdefault("issuer", cls.issuing)
        return ca.certificate(
            ca.name(common_name, BUYER_RNC),
            serial=serial,
            usage=SIGNING,
            not_before=at("2026-06-01"),
            not_after=at("2027-12-31"),
            distribution_points=distribution_points,
            **kwargs,
        )

    @classmethod
    def make_issuing_crl(
        cls,
        this_update=None,
        next_update=None,
        number=10,
        reason=x509.ReasonFlags.key_compromise,
        **kwargs,
    ):
        """The Issuing CRL: one entry, serial 0x1002 revoked 2026-11-03 10:00."""
        if this_update is None:
            this_update = at("2026-12-01 03:00")
        if next_update is None:
            next_update = at("2026-12-02 03:00")
        return ca.crl(
            cls.issuing,
            this_update,
            next_update,
            number=number,
            revoked=[(0x1002, at("2026-11-03 10:00"), reason)],
            **kwargs,
        )

    def setUp(self):
        super().setUp()
        CRLS.reset()

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def add_root(self, user=None, company=None, name="Test Root CA"):
        """A system administrator (default admin_t) adds Root to the trusted list."""
        root = (
            self.env[ROOT]
            .with_user(user or self.admin_t)
            .create(
                {
                    "name": name,
                    "content": base64.b64encode(
                        self.root[1].public_bytes(serialization.Encoding.PEM)
                    ),
                    "company_id": company.id if company else False,
                }
            )
        )
        return root.with_env(self.env)

    def add_manual(self, root, certificate=None, urls=ISSUING_DP, user=None, der=False):
        """RV19 "Add source": upload the CRL signer's certificate and type URLs."""
        certificate = certificate or self.issuing[1]
        encoding = serialization.Encoding.DER if der else serialization.Encoding.PEM
        source = (
            self.env[SOURCE]
            .with_user(user or self.admin_t)
            .create(
                {
                    "root_id": root.id,
                    "signer_certificate": base64.b64encode(
                        certificate.public_bytes(encoding)
                    ),
                    "urls": "\n".join(urls),
                }
            )
        )
        return source.with_env(self.env)

    def serve_defaults(self):
        CRLS.serve(ROOT_DP, self.root_crl)
        CRLS.serve(ISSUING_DP, self.issuing_crl)

    def run_cron(self, clock=NOW, failing=False):
        """RV8: run the scheduled action at `clock`. When a download is expected
        to fail, its warning (RV21) is expected too."""
        self.env.flush_all()
        with freeze_time(clock):
            if failing:
                with self.assertLogs(LOGGER, "WARNING") as logs:
                    self.env[SOURCE].sudo()._cron_refresh()
                self.assertNoCrash(logs)
            else:
                self.env[SOURCE].sudo()._cron_refresh()
        self.env.invalidate_all()

    def download_now(self, source, clock=NOW, user=None, failing=False):
        """RV19 "Download now", by a system administrator (default admin_t)."""
        self.env.flush_all()
        with freeze_time(clock):
            action = source.with_user(user or self.admin_t)
            if failing:
                with self.assertLogs(LOGGER, "WARNING") as logs:
                    result = action.action_download_now()
                self.assertNoCrash(logs)
            else:
                result = action.action_download_now()
        self.env.invalidate_all()
        return result

    def assertNoCrash(self, logs):
        """An expected download failure is a warning, never a crash."""
        self.assertFalse(
            [line for line in logs.output if not line.startswith("WARNING")],
            "\n".join(logs.output),
        )

    def cache_tv1(self):
        """The cache of TV1: Root added by admin_t (no company), the manual source
        of the Issuing CA, and a run of the action that downloads both."""
        with freeze_time(NOW):
            root = self.add_root()
            manual = self.add_manual(root)
        self.serve_defaults()
        self.run_cron()
        return root, self.root_source(root), manual

    def setup_unreachable(self, clock=NOW):
        """TV5: both hosts refuse connections; Root and the manual source are added
        and the action runs once."""
        CRLS.refuse("crl1.ca.test", "crl2.ca.test")
        with freeze_time(clock):
            root = self.add_root()
            manual = self.add_manual(root)
        self.run_cron(clock, failing=True)
        return root, self.root_source(root), manual

    def recover(self, clock="2026-12-01 13:00:00"):
        CRLS.refused.clear()
        self.serve_defaults()
        self.run_cron(clock)

    def root_source(self, root):
        return root.revocation_source_ids.filtered(lambda s: s.origin == "root")

    def all_sources(self):
        return self.env[SOURCE].with_context(active_test=False).search([])

    def outcome(self, expected, signer, chain=None, clock=NOW, signed_at=None, **kw):
        """Post an ACECF signed by `signer` with `chain` (default: the Issuing CA)
        in KeyInfo, received at `clock` and signed one minute before."""
        if signed_at is None:
            signed_at = signed_before(clock)
        chain = [self.issuing[1]] if chain is None else chain
        return self.assertOutcome(
            expected, signer, chain=chain, clock=clock, signed_at=signed_at, **kw
        )

    def assertState(self, source, state, clock=NOW):
        """RV12: the source's state at `clock`."""
        with freeze_time(clock):
            source.invalidate_recordset(["state"])
            self.assertEqual(source.state, state, source.urls)

    def assertLines(self, review, expected):
        """RV14: the review's revocation result lines, in path order."""
        self.assertRecordValues(
            review.revocation_result_ids.sorted(lambda r: (r.sequence, r.id)),
            expected,
        )

    def review_activity(self, review):
        return review.move_id.activity_ids.filtered(
            lambda a: a.summary == "Buyer response to review"
        )

    def auto_notes(self, move):
        return move.message_ids.filtered(
            lambda m: "accepted automatically after the revocation check at"
            in str(m.body)
        )

    def issuing_serial(self):
        return format(self.issuing[1].serial_number, "x")

    # ------------------------------------------------------------------
    # TV1: first download
    # ------------------------------------------------------------------

    def test_tv1_first_download(self):
        """TV1 (RV5, RV8, RV9, RV11, RV12, RV19): adding Root creates its source at
        once; a manual source of the Issuing CA keeps that CA's subject and key
        hash; one run of the action downloads and caches both lists."""
        with freeze_time(NOW):
            root = self.add_root()
            source = root.revocation_source_ids
            self.assertRecordValues(
                source,
                [
                    {
                        "origin": "root",
                        "urls": "\n".join(ROOT_DP),
                        "refresh_requested": True,
                        "signer_key_hash": pki.key_hash(self.root[1]),
                    }
                ],
            )
            self.assertIn("CN=Test Root CA", source.signer_subject)
            self.assertState(source, "missing")
            manual = self.add_manual(root)
            self.assertEqual(manual.origin, "manual")
            self.assertIn("CN=Test Issuing CA", manual.signer_subject)
            spki = (
                self.issuing[1]
                .public_key()
                .public_bytes(
                    serialization.Encoding.DER,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            )
            self.assertEqual(manual.signer_key_hash, hashlib.sha256(spki).hexdigest())
        self.serve_defaults()
        self.run_cron()
        for record, url, body, this_update, next_update, count in (
            (source, ROOT_DP[0], self.root_crl, "2026-12-01", "2027-06-01", 0),
            (
                manual,
                ISSUING_DP[0],
                self.issuing_crl,
                "2026-12-01 03:00",
                "2026-12-02 03:00",
                1,
            ),
        ):
            self.assertState(record, "current")
            self.assertRecordValues(
                record,
                [
                    {
                        "crl_url": url,
                        "this_update": at(this_update),
                        "next_update": at(next_update),
                        "entry_count": count,
                        "crl_sha256": hashlib.sha256(body).hexdigest(),
                        "crl_size": len(body),
                        "downloaded_at": at(NOW),
                        "refresh_requested": False,
                        "consecutive_failures": 0,
                        "last_attempt_failed": False,
                    }
                ],
            )
            self.assertEqual(base64.b64decode(record.crl_attachment_id.datas), body)
            self.assertFalse(record.crl_attachment_id.public)
        self.assertEqual(source.crl_number, "1")
        self.assertEqual(manual.crl_number, "10")
        self.assertRecordValues(
            manual.entry_ids,
            [
                {
                    "serial": "1002",
                    "revocation_date": at("2026-11-03 10:00"),
                    "reason": "keyCompromise",
                }
            ],
        )

    # ------------------------------------------------------------------
    # TV2-TV4: not revoked, revoked, stale
    # ------------------------------------------------------------------

    def test_tv2_not_revoked(self):
        """TV2 (RV1, RV7, RV13, RV14): L is on no current list: approved, with no
        review, no activity and no new source."""
        self.cache_tv1()
        count = len(self.all_sources())
        self.outcome("approved", self.signer_l)
        document = self.document()
        self.assertFalse(document.response_ids)
        self.assertFalse(self.review_activity(document))
        self.assertEqual(len(self.all_sources()), count)

    def test_tv3_revoked_signer(self):
        """TV3 (RV1, RV4, RV14, RV16): M is on the current Issuing CRL: review,
        with one result line naming the revocation; certificateHold counts too."""
        _root, _root_source, manual = self.cache_tv1()
        review = self.outcome("review", self.signer_m)
        self.assertLines(
            review,
            [
                {
                    "certificate_serial": "1002",
                    "result": "revoked",
                    "revocation_date": at("2026-11-03 10:00"),
                    "revocation_reason": "keyCompromise",
                }
            ],
        )
        line = review.revocation_result_ids
        self.assertIn("131000002", line.certificate_subject)
        self.assertIn("CN=Test Issuing CA", line.issuer_subject)
        self.assertIn(ISSUING_DP[0], line.source_urls)
        note = str(self.review_activity(review).note)
        self.assertIn("certificate was revoked on 03-11-2026", note)
        # The same with reason certificateHold (code 6).
        CRLS.serve(
            ISSUING_DP,
            self.make_issuing_crl(
                this_update=at("2026-12-01 04:00"),
                next_update=at("2026-12-02 04:00"),
                number=11,
                reason=x509.ReasonFlags.certificate_hold,
            ),
        )
        self.download_now(manual)
        self.assertEqual(manual.crl_number, "11")
        review = self.outcome("review", self.signer_m)
        self.assertLines(
            review,
            [
                {
                    "certificate_serial": "1002",
                    "result": "revoked",
                    "revocation_reason": "certificateHold",
                }
            ],
        )

    def test_tv4_stale_crl(self):
        """TV4 (RV12, RV13, RV14): after the Issuing CRL's nextUpdate the list is
        stale: review, and a refresh is requested for its source."""
        _root, root_source, manual = self.cache_tv1()
        review = self.outcome("review", self.signer_l, clock=STALE_CLOCK)
        self.assertLines(
            review,
            [
                {
                    "certificate_serial": "1001",
                    "result": "stale",
                    "next_update": at("2026-12-02 03:00"),
                }
            ],
        )
        self.assertState(manual, "stale", STALE_CLOCK)
        self.assertTrue(manual.refresh_requested)
        self.assertFalse(root_source.refresh_requested)
        self.assertIn("out of date", str(self.review_activity(review).note))

    # ------------------------------------------------------------------
    # TV5, TV6: unreachable lists, then recovery
    # ------------------------------------------------------------------

    def test_tv5_crl_unreachable(self):
        """TV5 (RV9, RV11, RV13, RV21): both hosts refuse connections: the sources
        stay missing, count their failures and raise one alert each; a response
        is held with result missing for L and for the Issuing CA certificate."""
        _root, root_source, manual = self.setup_unreachable()
        for source in root_source | manual:
            self.assertState(source, "missing")
            self.assertRecordValues(
                source,
                [
                    {
                        "consecutive_failures": 1,
                        "last_attempt_failed": True,
                        "last_error_kind": "connection",
                        "last_attempt_at": at(NOW),
                    }
                ],
            )
            self.assertEqual(len(source.activity_ids), 1)
            self.assertEqual(source.activity_ids.user_id, self.admin_t)
            for url in source.urls.split():
                self.assertIn(f"{url}: connection error", source.last_error)
                self.assertIn(url, str(source.activity_ids.note))
        self.run_cron(failing=True)
        for source in root_source | manual:
            self.assertEqual(source.consecutive_failures, 2)
            self.assertEqual(len(source.activity_ids), 1)
        review = self.outcome("review", self.signer_l)
        self.assertLines(
            review,
            [
                {"certificate_serial": "1001", "result": "missing"},
                {"certificate_serial": self.issuing_serial(), "result": "missing"},
            ],
        )
        for line in review.revocation_result_ids:
            self.assertIn("connection error", line.last_error)
        self.assertIn("could be downloaded", str(self.review_activity(review).note))

    def test_tv6_recheck_after_recovery(self):
        """TV6 (RV17, RV21): when the lists can be downloaded again, the alerts are
        closed and the held response is applied automatically, with a note."""
        _root, root_source, manual = self.setup_unreachable()
        review = self.outcome("review", self.signer_l)
        self.recover()
        for source in root_source | manual:
            self.assertState(source, "current", "2026-12-01 13:00:00")
            self.assertFalse(source.activity_ids)
        self.assertRecordValues(
            review,
            [
                {
                    "state": "accepted",
                    "auto_accepted": True,
                    "auto_accepted_at": at("2026-12-01 13:00"),
                }
            ],
        )
        self.assertIn(
            "accepted automatically after the revocation check",
            review.revocation_note.lower(),
        )
        self.assertFalse(self.review_activity(review))
        move = review.move_id
        self.assertEqual(move.l10n_do_ecf_approval_state, "approved")
        note = self.auto_notes(move)
        self.assertEqual(len(note), 1)
        body = str(note.body)
        for text in ("ACECF", "Firmante Ficticio L", "Test Root CA", "Test Issuing CA"):
            self.assertIn(text, body)

    def test_tv6_recheck_finds_revoked(self):
        """TV6 (RV17), with M: after recovery the review stays pending, its result
        becomes revoked, and no note is posted."""
        self.setup_unreachable()
        review = self.outcome("review", self.signer_m)
        self.recover()
        self.assertEqual(review.state, "pending_review")
        self.assertFalse(review.auto_accepted)
        results = dict(
            review.revocation_result_ids.mapped(
                lambda r: (r.certificate_serial, r.result)
            )
        )
        self.assertEqual(results["1002"], "revoked")
        self.assertFalse(self.auto_notes(review.move_id))
        self.assertFalse(review.move_id.l10n_do_ecf_approval_state)

    # ------------------------------------------------------------------
    # TV7: revoked intermediate
    # ------------------------------------------------------------------

    def test_tv7_revoked_intermediate(self):
        """TV7 (RV2, RV13): a Root CRL that lists the Issuing CA certificate holds
        L's response; L itself is clear and has no line."""
        _root, root_source, _manual = self.cache_tv1()
        CRLS.serve(
            ROOT_DP,
            ca.crl(
                self.root,
                at("2026-12-01 06:00"),
                at("2027-06-01"),
                number=2,
                revoked=[(self.issuing[1].serial_number, at("2026-11-20"), None)],
            ),
        )
        self.download_now(root_source)
        self.assertEqual(root_source.crl_number, "2")
        review = self.outcome("review", self.signer_l)
        self.assertLines(
            review,
            [
                {
                    "certificate_serial": self.issuing_serial(),
                    "result": "revoked",
                    "revocation_date": at("2026-11-20"),
                    "revocation_reason": False,
                }
            ],
        )
        line = review.revocation_result_ids
        self.assertIn("CN=Test Issuing CA", line.certificate_subject)
        self.assertIn("CN=Test Root CA", line.issuer_subject)

    # ------------------------------------------------------------------
    # TV8-TV10: downloading
    # ------------------------------------------------------------------

    def test_tv8_due_rules(self):
        """TV8 (RV8): which sources a run at 2026-12-01 12:00 downloads."""
        with freeze_time(NOW):
            root = self.add_root()
        cases = {
            # case: (last success, nextUpdate, refresh requested, due)
            "a": ("2026-11-30 11:00", "2026-12-04 00:00", False, True),
            "b": ("2026-12-01 10:00", "2026-12-01 20:00", False, False),
            "c": ("2026-12-01 10:00", "2026-12-01 13:30", False, True),
            "d": ("2026-12-01 10:00", "2026-12-01 11:00", False, True),
            "e": ("2026-12-01 11:30", "2026-12-04 00:00", True, True),
        }
        urls = {}
        for case, (downloaded, next_update, requested, _due) in cases.items():
            urls[case] = f"http://crl1.ca.test/tv8-{case}.crl"
            with freeze_time(NOW):
                source = self.add_manual(root, urls=[urls[case]])
            source.sudo().write(
                {
                    "downloaded_at": at(downloaded),
                    "this_update": at("2026-12-01 09:00")
                    if case == "d"
                    else at(downloaded),
                    "next_update": at(next_update),
                    "crl_number": "10",
                    "refresh_requested": requested,
                }
            )
        expired = self.make_issuing_crl(
            this_update=at("2026-12-01 09:00"), next_update=at("2026-12-01 11:00")
        )
        CRLS.serve(urls["d"], expired)
        with mute_logger(LOGGER):
            self.run_cron(NOW)
        for case, (_downloaded, _next, _requested, due) in cases.items():
            with self.subTest(case=case):
                if due:
                    self.assertIn(urls[case], CRLS.calls)
                else:
                    self.assertNotIn(urls[case], CRLS.calls)
        source_d = self.all_sources().filtered(lambda s: s.urls == urls["d"])
        self.assertEqual(source_d.downloaded_at, at(NOW))
        self.assertState(source_d, "stale")
        # (d) The same expired list is downloaded again on the next run.
        CRLS.calls.clear()
        with mute_logger(LOGGER):
            self.run_cron("2026-12-01 13:00:00")
        self.assertIn(urls["d"], CRLS.calls)
        self.assertNotIn(urls["b"], CRLS.calls)

    def _issuing_source(self):
        with freeze_time(NOW):
            root = self.add_root()
            manual = self.add_manual(root)
        CRLS.serve(ROOT_DP, self.root_crl)
        return manual

    def test_tv9_mirror_failover(self):
        """TV9 (a) (RV9): the first URL answers 404 and the second serves the CRL:
        a success from the second URL."""
        manual = self._issuing_source()
        CRLS.serve(ISSUING_DP[1], self.issuing_crl)
        self.download_now(manual)
        self.assertState(manual, "current")
        self.assertRecordValues(
            manual,
            [
                {
                    "crl_url": ISSUING_DP[1],
                    "consecutive_failures": 0,
                    "last_attempt_failed": False,
                }
            ],
        )

    def test_tv9_redirects(self):
        """TV9 (b), (c) (RV9): a redirect to another host is followed, up to 3
        redirects; a fourth, or one to ftp://, fails."""
        manual = self._issuing_source()
        mirror = "http://mirror.other.test/issuing.crl"
        CRLS.redirect(ISSUING_DP[0], mirror)
        CRLS.serve(mirror, self.issuing_crl)
        self.download_now(manual)
        self.assertState(manual, "current")
        self.assertIn(mirror, CRLS.calls)
        self.assertFalse(manual.last_attempt_failed)
        # Exactly 3 redirects still succeed.
        hops = [f"http://hop{i}.other.test/issuing.crl" for i in range(1, 5)]
        CRLS.redirect(ISSUING_DP[0], hops[0])
        CRLS.redirect(hops[0], hops[1])
        CRLS.redirect(hops[1], hops[2])
        CRLS.serve(hops[2], self.issuing_crl)
        self.download_now(manual)
        self.assertFalse(manual.last_attempt_failed)
        # (c) A fourth redirect fails, and so does a redirect to ftp://.
        CRLS.redirect(hops[2], hops[3])
        CRLS.serve(hops[3], self.issuing_crl)
        CRLS.redirect(ISSUING_DP[1], "ftp://ftp.ca.test/issuing.crl")
        self.download_now(manual, failing=True)
        self.assertTrue(manual.last_attempt_failed)
        self.assertEqual(manual.last_error_kind, "redirect")
        self.assertNotIn(hops[3], CRLS.calls)
        for url in ISSUING_DP:
            self.assertIn(f"{url}: redirect", manual.last_error)
        self.assertNotIn("ftp://ftp.ca.test/issuing.crl", CRLS.calls)

    def test_tv10_rejected_downloads_keep_cache(self):
        """TV10 (RV10): each invalid download fails with its kind and leaves the
        cached CRL (number 10) in place; a PEM CRL number 11 is accepted."""
        _root, _root_source, manual = self.cache_tv1()
        other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        later = {"this_update": at("2026-12-01 04:00"), "number": 11}
        without_next = ca.crl_without_next_update(
            self.make_issuing_crl(**later), self.issuing[0]
        )
        cases = [
            ("parse", b"this is not a revocation list"),
            ("signature", self.make_issuing_crl(sign_key=other_key, **later)),
            ("issuer", self.make_issuing_crl(issuer_name=ca.name("Other CA"), **later)),
            ("rollback", self.make_issuing_crl(number=9)),
            ("unsupported", self.make_issuing_crl(delta=10, **later)),
            ("dates", without_next),
            (
                "dates",
                self.make_issuing_crl(this_update=at("2026-12-01 12:10"), number=11),
            ),
            ("too_large", b"\x30" * (12 * 1024 * 1024)),
        ]
        for kind, body in cases:
            with self.subTest(kind=kind):
                CRLS.serve(ISSUING_DP, body)
                self.download_now(manual, failing=True)
                self.assertRecordValues(
                    manual,
                    [
                        {
                            "last_error_kind": kind,
                            "last_attempt_failed": True,
                            "crl_number": "10",
                            "entry_count": 1,
                            "crl_sha256": hashlib.sha256(self.issuing_crl).hexdigest(),
                        }
                    ],
                )
                self.assertState(manual, "current")
        CRLS.serve(ISSUING_DP, self.make_issuing_crl(pem=True, **later))
        self.download_now(manual)
        self.assertRecordValues(
            manual,
            [{"crl_number": "11", "last_attempt_failed": False, "entry_count": 1}],
        )

    # ------------------------------------------------------------------
    # TV11, TV12: distribution points learnt, and none at all
    # ------------------------------------------------------------------

    def test_tv11_distribution_point_from_response(self):
        """TV11 (RV5, RV13, RV17, RV22): a response's verified path teaches a new
        source; once its list is downloaded the first held response is applied
        and the second stays pending; an untrusted signer teaches nothing."""
        with freeze_time(NOW):
            root = self.add_root()
        CRLS.serve(ROOT_DP, self.root_crl)
        self.run_cron()
        crl3 = "http://crl3.ca.test/issuing-b.crl"
        signer_n = self.signer(
            0x1003, "Firmante Ficticio N", distribution_points=[[crl3]]
        )
        cron = self.env.ref(CRON)
        Triggers = self.env["ir.cron.trigger"].sudo()
        triggers = Triggers.search([("cron_id", "=", cron.id)])
        review = self.outcome("review", signer_n)
        self.assertLines(review, [{"certificate_serial": "1003", "result": "missing"}])
        learnt = self.all_sources().filtered(lambda s: s.origin == "response")
        self.assertRecordValues(
            learnt,
            [
                {
                    "root_id": root.id,
                    "urls": crl3,
                    "signer_key_hash": pki.key_hash(self.issuing[1]),
                    "first_seen_at": at(NOW),
                    "first_seen_response_id": review.id,
                    "refresh_requested": True,
                }
            ],
        )
        self.assertIn("CN=Test Issuing CA", learnt.signer_subject)
        self.assertTrue(Triggers.search([("cron_id", "=", cron.id)]) - triggers)
        second = self.outcome("review", signer_n)
        self.assertEqual(
            self.all_sources().filtered(lambda s: s.origin == "response"), learnt
        )
        CRLS.serve(crl3, self.issuing_crl)
        self.run_cron("2026-12-01 12:30:00")
        self.assertRecordValues(review, [{"state": "accepted", "auto_accepted": True}])
        self.assertEqual(review.move_id.l10n_do_ecf_approval_state, "approved")
        self.assertEqual(second.state, "pending_review")
        # An untrusted (self-signed, not pinned) signer creates no source.
        crl4 = "http://crl4.ca.test/x.crl"
        untrusted = ca.certificate(
            ca.name("Firmante Autofirmado", BUYER_RNC),
            usage=SIGNING,
            not_before=at("2026-06-01"),
            not_after=at("2027-12-31"),
            distribution_points=[[crl4]],
        )
        self.outcome("review", untrusted, chain=[])
        self.assertFalse(self.all_sources().filtered(lambda s: crl4 in s.urls))

    def test_tv12_no_distribution_point(self):
        """TV12 (RV5, RV7, RV13, RV17): a signer without distribution points gets
        no_source; a manual source then covers it, but the held review is not
        applied automatically."""
        with freeze_time(NOW):
            root = self.add_root()
        CRLS.serve(ROOT_DP, self.root_crl)
        self.run_cron()
        signer_p = self.signer(0x1004, "Firmante Ficticio P", distribution_points=())
        count = len(self.all_sources())
        review = self.outcome("review", signer_p)
        self.assertLines(
            review, [{"certificate_serial": "1004", "result": "no_source"}]
        )
        self.assertEqual(len(self.all_sources()), count)
        self.assertIn(
            "publishes no revocation list", str(self.review_activity(review).note)
        )
        with freeze_time(NOW):
            manual = self.add_manual(root, urls=[ISSUING_DP[0]])
        CRLS.serve(ISSUING_DP[0], self.issuing_crl)
        self.download_now(manual)
        self.assertState(manual, "current")
        self.assertEqual(review.state, "pending_review")
        self.outcome("approved", signer_p)

    # ------------------------------------------------------------------
    # TV13: pinned certificates (RV3)
    # ------------------------------------------------------------------

    def test_tv13_pinned_revoked(self):
        """TV13 (RV3): a pinned certificate that a current CRL lists → review."""
        self.pin(self.signer_m[1])
        self.cache_tv1()
        review = self.outcome("review", self.signer_m)
        self.assertLines(review, [{"certificate_serial": "1002", "result": "revoked"}])

    def test_tv13_pinned_stale(self):
        """TV13 (RV3): a stale list does not hold a pinned certificate, but its
        refresh is requested."""
        self.pin(self.signer_l[1])
        _root, _root_source, manual = self.cache_tv1()
        self.outcome("approved", self.signer_l, clock=STALE_CLOCK)
        self.assertTrue(manual.refresh_requested)

    def test_tv13_pinned_missing(self):
        """TV13 (RV3): with nothing cached, a pinned certificate is approved."""
        self.pin(self.signer_l[1])
        with freeze_time(NOW):
            root = self.add_root()
            manual = self.add_manual(root)
        self.assertState(manual, "missing")
        self.outcome("approved", self.signer_l)

    def test_tv13_pinned_self_signed(self):
        """TV13 (RV3): a pinned self-signed certificate has no path: approved, with
        no revocation lookup and no source."""
        crl5 = "http://crl5.ca.test/self.crl"
        self_signed = ca.certificate(
            ca.name("Comprador Ficticio Autofirmado", BUYER_RNC),
            usage=("digital_signature",),
            not_before=at("2026-06-01"),
            not_after=at("2027-12-31"),
            distribution_points=[[crl5]],
        )
        self.cache_tv1()
        self.pin(self_signed[1])
        CRLS.calls.clear()
        self.outcome("approved", self_signed, chain=[])
        self.assertFalse(CRLS.calls)
        self.assertFalse(self.all_sources().filtered(lambda s: crl5 in s.urls))

    def test_tv13_pinned_without_path(self):
        """TV13 (RV3): pinned M sent without its intermediate has no path, so no
        revocation check: approved."""
        self.cache_tv1()
        self.pin(self.signer_m[1])
        self.outcome("approved", self.signer_m, chain=[])

    # ------------------------------------------------------------------
    # TV14, TV15: ARECF, and nothing downloaded in the request
    # ------------------------------------------------------------------

    def test_tv14_arecf(self):
        """TV14 (RV1): an ARECF signed by revoked M leaves the delivery
        received_unverified with a revoked result; signed by L, received."""
        self.cache_tv1()
        document = self._deliver(
            self.signer_m,
            SIGNED_NOW,
            chain=[self.issuing[1]],
            clock=NOW,
            date="2026-12-01",
        )
        self.assertEqual(document.delivery_state, "received_unverified")
        review = document.response_ids
        self.assertEqual(review.kind, "arecf")
        self.assertEqual(review.snapshot_state, "received_unverified")
        self.assertLines(review, [{"certificate_serial": "1002", "result": "revoked"}])
        document = self._deliver(
            self.signer_l,
            SIGNED_NOW,
            chain=[self.issuing[1]],
            clock=NOW,
            date="2026-12-01",
        )
        self.assertEqual(document.delivery_state, "received")
        self.assertFalse(document.response_ids)

    def test_tv15_no_download_in_request(self):
        """TV15 (RV15): a check never downloads; with a stale list the response is
        held without the transport being called."""
        self.cache_tv1()
        CRLS.calls.clear()
        Source = type(self.env[SOURCE])
        with patch.object(
            Source, "_fetch", side_effect=AssertionError("RV15: no download here")
        ):
            review = self.outcome("review", self.signer_l, clock=STALE_CLOCK)
        self.assertFalse(CRLS.calls)
        self.assertLines(review, [{"certificate_serial": "1001", "result": "stale"}])

    # ------------------------------------------------------------------
    # TV16: access
    # ------------------------------------------------------------------

    def test_tv16_access(self):
        """TV16 (RV19, RV20): accounting managers read sources, entries and cached
        lists and change nothing; invoicing users read only the result lines;
        system administrators manage sources."""
        root, root_source, manual = self.cache_tv1()
        review = self.outcome("review", self.signer_m)
        # (a) mgr_a
        Sources = self.env[SOURCE].with_user(self.mgr_a)
        self.assertEqual(
            Sources.search([("root_id", "=", root.id)]), root_source | manual
        )
        entries = (
            self.env[ENTRY]
            .with_user(self.mgr_a)
            .search([("source_id", "=", manual.id)])
        )
        self.assertEqual(entries.mapped("serial"), ["1002"])
        attachment = manual.crl_attachment_id.with_user(self.mgr_a)
        self.assertEqual(base64.b64decode(attachment.datas), self.issuing_crl)
        as_manager = manual.with_user(self.mgr_a)
        attempts = {
            "create": lambda: Sources.create(
                {
                    "root_id": root.id,
                    "signer_certificate": base64.b64encode(
                        self.issuing[1].public_bytes(serialization.Encoding.PEM)
                    ),
                    "urls": "http://crl7.ca.test/issuing.crl",
                }
            ),
            "edit URLs": lambda: as_manager.write(
                {"urls": "http://crl8.ca.test/issuing.crl"}
            ),
            "archive": as_manager.action_archive,
            "delete": as_manager.unlink,
            "download now": as_manager.action_download_now,
        }
        for label, attempt in attempts.items():
            with self.subTest(label), self.assertRaises(AccessError):
                attempt()
        # (b) inv_a
        with self.assertRaises(AccessError):
            manual.with_user(self.inv_a).read(["urls"])
        with self.assertRaises(AccessError):
            manual.crl_attachment_id.with_user(self.inv_a).read(["datas"])
        lines = review.with_user(self.inv_a).revocation_result_ids
        self.assertEqual(
            lines.read(["result", "certificate_serial"])[0]["result"], "revoked"
        )
        # (c) admin_t
        with freeze_time(NOW):
            extra = self.add_manual(root, urls=["http://crl6.ca.test/issuing.crl"])
        CRLS.serve("http://crl6.ca.test/issuing.crl", self.issuing_crl)
        self.download_now(extra)
        self.assertState(extra, "current")

    # ------------------------------------------------------------------
    # TV17: limits of the automatic re-check
    # ------------------------------------------------------------------

    def _held_on(self, clock, signed_at):
        """TV17: a response signed by L held at `clock` with both lists missing."""
        self.setup_unreachable(clock)
        return self.outcome("review", self.signer_l, clock=clock, signed_at=signed_at)

    def test_tv17_thirty_days(self):
        """TV17 (a) (RV17): a review received exactly 30 days before the re-check
        is applied."""
        review = self._held_on("2026-11-01 12:00:00", "01-11-2026 07:59:00")
        self.recover(NOW)
        self.assertRecordValues(review, [{"state": "accepted", "auto_accepted": True}])
        self.assertEqual(review.move_id.l10n_do_ecf_approval_state, "approved")

    def test_tv17_older_than_thirty_days(self):
        """TV17 (a) (RV17): more than 30 days after its receipt, a review is not
        re-evaluated."""
        review = self._held_on("2026-11-01 12:00:00", "01-11-2026 07:59:00")
        lines = review.revocation_result_ids.read(["certificate_serial", "result"])
        CRLS.refused.clear()
        CRLS.serve(ROOT_DP, self.root_crl)
        CRLS.serve(
            ISSUING_DP,
            ca.crl(
                self.issuing,
                at("2026-12-02 03:00"),
                at("2026-12-03 03:00"),
                number=11,
            ),
        )
        self.run_cron("2026-12-02 12:01:00")
        self.assertRecordValues(
            review, [{"state": "pending_review", "auto_accepted": False}]
        )
        self.assertEqual(
            review.revocation_result_ids.read(["certificate_serial", "result"]), lines
        )
        self.assertFalse(review.move_id.l10n_do_ecf_approval_state)

    def test_tv17_state_changed(self):
        """TV17 (b) (RV17): when the e-CF's state changed since the hold, a passing
        re-check leaves the review pending, shows clear and says so."""
        self.setup_unreachable()
        review = self.outcome("review", self.signer_l)
        stranger = ca.certificate(
            ca.name("Comprador Ficticio Otro", BUYER_RNC),
            usage=SIGNING,
            not_before=at("2026-06-01"),
            not_after=at("2027-12-31"),
        )
        refusal = self.outcome(
            "review", stranger, chain=[], estado="2", clock="2026-12-01 12:05:00"
        )
        self.assertFalse(refusal.revocation_result_ids)
        refusal.action_accept()
        move = review.move_id
        self.assertEqual(move.l10n_do_ecf_approval_state, "refused")
        self.recover()
        self.assertEqual(review.state, "pending_review")
        self.assertFalse(review.auto_accepted)
        self.assertEqual(set(review.revocation_result_ids.mapped("result")), {"clear"})
        self.assertIn("revocation check now passes", review.revocation_note)
        self.assertEqual(move.l10n_do_ecf_approval_state, "refused")

    def test_tv17_oldest_first(self):
        """TV17 (c) (RV17): of two held responses for one e-CF, the older is
        applied and the second then stays pending."""
        self.setup_unreachable()
        first = self.outcome("review", self.signer_l)
        second = self.outcome(
            "review",
            self.signer_l,
            estado="2",
            clock="2026-12-01 12:10:00",
            signed_at="01-12-2026 08:09:00",
        )
        self.recover()
        self.assertRecordValues(
            first | second,
            [
                {"state": "accepted", "auto_accepted": True},
                {"state": "pending_review", "auto_accepted": False},
            ],
        )
        self.assertEqual(first.move_id.l10n_do_ecf_approval_state, "approved")

    def test_tv17_no_source_not_eligible(self):
        """TV17 (d) (RV17, QV9): a review with a missing reason for L and a
        no_source reason for the Issuing CA certificate is not applied."""
        issuing_bare = ca.certificate(
            ca.name("Test Issuing CA"),
            issuer=self.root,
            key=self.issuing[0],
            ca=True,
            path_length=0,
            usage=CA_USAGE,
            not_before=at("2026-01-01"),
            not_after=at("2031-01-01"),
        )
        self.setup_unreachable()
        review = self.outcome("review", self.signer_l, chain=[issuing_bare[1]])
        self.assertLines(
            review,
            [
                {"certificate_serial": "1001", "result": "missing"},
                {
                    "certificate_serial": format(issuing_bare[1].serial_number, "x"),
                    "result": "no_source",
                },
            ],
        )
        self.recover()
        self.assertEqual(review.state, "pending_review")
        self.assertFalse(review.auto_accepted)

    # ------------------------------------------------------------------
    # TV18: per company
    # ------------------------------------------------------------------

    def _tv18_setup(self):
        """TV18: admin_b, a system administrator allowed only in B; admin_t is the
        only other active system administrator allowed in B."""
        self.document()
        self.document(self.company_b)
        self.admin_b = new_test_user(
            self.env,
            login="admin_b",
            groups="base.group_system",
            company_id=self.company_b.id,
            company_ids=[Command.set(self.company_b.ids)],
        )
        system = self.env.ref("base.group_system")
        domain = [
            ("all_group_ids", "in", system.ids),
            ("company_ids", "in", self.company_b.ids),
            ("id", "not in", (self.admin_t | self.admin_b).ids + [SUPERUSER_ID]),
        ]
        Users = self.env["res.users"].sudo()
        Users.search(domain).write({"group_ids": [Command.unlink(system.id)]})
        self.assertFalse(Users.search(domain))

    def _tv18_roots(self):
        with freeze_time(NOW):
            root_a = self.add_root(user=self.admin_t, company=self.company_a)
            root_b = self.add_root(user=self.admin_b, company=self.company_b)
            self.add_manual(root_a, user=self.admin_t)
        return root_a, root_b

    def test_tv18_sources_per_company(self):
        """TV18 (a) (RV7, RV13, RV24): company A's sources never serve company B; B's
        root learns its own source."""
        self._tv18_setup()
        root_a, root_b = self._tv18_roots()
        self.assertEqual(self.root_source(root_a).company_id, self.company_a)
        self.assertEqual(self.root_source(root_b).company_id, self.company_b)
        self.serve_defaults()
        self.run_cron()
        sources_a = root_a.revocation_source_ids
        self.assertEqual(len(sources_a), 2)
        self.outcome("approved", self.signer_l)
        review = self.outcome(
            "review", self.signer_l, document=self.document(self.company_b)
        )
        self.assertLines(review, [{"certificate_serial": "1001", "result": "missing"}])
        learnt = root_b.revocation_source_ids.filtered(lambda s: s.origin == "response")
        self.assertRecordValues(
            learnt, [{"urls": "\n".join(ISSUING_DP), "company_id": self.company_b.id}]
        )
        self.assertEqual(root_a.revocation_source_ids, sources_a)

    def test_tv18_visibility(self):
        """TV18 (b) (RV20, RV24): mgr_a sees Root_A's sources and none of Root_B's."""
        self._tv18_setup()
        root_a, root_b = self._tv18_roots()
        visible = self.env[SOURCE].with_user(self.mgr_a).search([])
        self.assertEqual(visible, root_a.revocation_source_ids)
        self.assertFalse(visible & root_b.revocation_source_ids)

    def test_tv18_alerts(self):
        """TV18 (c) (RV21, RV24): alerts go to the administrator who added the
        root, else to the lowest-id active administrator of the root's company."""
        self._tv18_setup()
        CRLS.refuse("crl1.ca.test", "crl2.ca.test")
        root_a, root_b = self._tv18_roots()
        self.run_cron(failing=True)
        for source in root_a.revocation_source_ids:
            self.assertEqual(source.activity_ids.user_id, self.admin_t)
        for source in root_b.revocation_source_ids:
            self.assertEqual(source.activity_ids.user_id, self.admin_b)
        self.admin_b.sudo().active = False
        self.env["mail.activity"].sudo().search(
            [("res_model", "=", SOURCE)]
        ).action_feedback(feedback="Seen")
        self.run_cron(failing=True)
        self.assertTrue(root_b.revocation_source_ids.activity_ids)
        for source in root_b.revocation_source_ids:
            self.assertEqual(source.activity_ids.user_id, self.admin_t)

    def test_tv18_shared_root(self):
        """TV18 (d) (RV24): one root without a company serves both companies."""
        self._tv18_setup()
        root_a, root_b = self._tv18_roots()
        (root_a | root_b).with_user(self.admin_t).unlink()
        with freeze_time(NOW):
            root = self.add_root()
            self.add_manual(root)
        self.serve_defaults()
        self.run_cron()
        count = len(self.all_sources())
        self.assertEqual(count, 2)
        self.outcome("approved", self.signer_l)
        self.outcome("approved", self.signer_l, document=self.document(self.company_b))
        self.assertEqual(len(self.all_sources()), count)

    # ------------------------------------------------------------------
    # TV19-TV22
    # ------------------------------------------------------------------

    def test_tv19_no_stored_intermediates(self):
        """TV19 (RV2, RV5, R70a.3): no record stores the Issuing CA certificate; a
        source keeps only its subject, public key and key hash; L without its
        intermediate has no path and gets no revocation check."""
        root, _root_source, manual = self.cache_tv1()
        self.outcome("approved", self.signer_l)
        roots = self.env[ROOT].with_context(active_test=False).search([])
        self.assertEqual(roots, root)
        self.assertNotIn(
            xmldsig.certificate_fingerprint(self.issuing[1]),
            roots.mapped("fingerprint"),
        )
        der = self.issuing[1].public_bytes(serialization.Encoding.DER)
        pem = self.issuing[1].public_bytes(serialization.Encoding.PEM)
        for source in self.all_sources():
            for name, field in source._fields.items():
                if field.type != "binary" or not source[name]:
                    continue
                value = base64.b64decode(source[name])
                self.assertNotIn(der, value, name)
                self.assertNotIn(pem, value, name)
        self.assertEqual(
            base64.b64decode(manual.signer_public_key),
            pki.public_key_der(self.issuing[1]),
        )
        count = len(self.all_sources())
        review = self.outcome("review", self.signer_l, chain=[])
        self.assertFalse(review.revocation_result_ids)
        self.assertEqual(len(self.all_sources()), count)

    def test_tv20_times(self):
        """TV20 (a) (RV4): a signing time before the revocation date does not make
        a revocation harmless."""
        self.cache_tv1()
        review = self.outcome("review", self.signer_m, signed_at="01-11-2026 08:00:00")
        self.assertLines(review, [{"certificate_serial": "1002", "result": "revoked"}])

    def test_tv20_next_update_boundary(self):
        """TV20 (b) (RV4): one second before nextUpdate the list is current; at
        nextUpdate it is stale."""
        self.cache_tv1()
        self.outcome(
            "approved",
            self.signer_l,
            clock="2026-12-02 02:59:59",
            signed_at="01-12-2026 22:58:59",
        )
        review = self.outcome(
            "review",
            self.signer_l,
            clock="2026-12-02 03:00:00",
            signed_at="01-12-2026 22:59:00",
        )
        self.assertLines(review, [{"certificate_serial": "1001", "result": "stale"}])

    def test_tv21_adding_manual_source(self):
        """TV21 (RV19): the CRL signer of a manual source must be a CA that is this
        root or signed by it, allowed to sign CRLs; refused uploads store
        nothing."""
        with freeze_time(NOW):
            root = self.add_root()
        other_root = ca.certificate(ca.name("Other Root"), ca=True, usage=CA_USAGE)
        other_issuing = ca.certificate(
            ca.name("Other Issuing CA"), issuer=other_root, ca=True, usage=CA_USAGE
        )
        cert_sign_only = ca.certificate(
            ca.name("Test Limited CA"),
            issuer=self.root,
            ca=True,
            usage=("key_cert_sign",),
        )
        url = ["http://crl9.ca.test/manual.crl"]
        for certificate, subject, reason in (
            (self.signer_l[1], "Firmante Ficticio L", "not a CA"),
            (other_issuing[1], "Other Issuing CA", "not signed by this root"),
            (cert_sign_only[1], "Test Limited CA", "may not sign CRLs"),
        ):
            with self.subTest(subject=subject):
                with self.assertRaises(ValidationError) as caught, self.cr.savepoint():
                    self.add_manual(root, certificate, urls=url)
                self.assertIn(subject, str(caught.exception))
                self.assertIn(reason, str(caught.exception))
        self.assertFalse(
            self.all_sources().filtered(lambda s: s.origin == "manual"),
            "nothing is stored for refused uploads",
        )
        own = self.add_manual(root, self.root[1], urls=url)
        self.assertEqual(own.signer_key_hash, pki.key_hash(self.root[1]))
        issuing = self.add_manual(root, self.issuing[1], der=True)
        self.assertEqual(issuing.signer_key_hash, pki.key_hash(self.issuing[1]))

    def test_tv22_upgrade(self):
        """TV22 (RV27): the upgrade creates the sources of roots added before the
        feature and requests their download; older reviews are not re-checked."""
        old_review = self.outcome("review", self.signer_l)
        with freeze_time(NOW):
            root = self.add_root()
        root.revocation_source_ids.unlink()
        self.assertFalse(root.revocation_source_ids)
        path = file_path("l10n_do_ecf/migrations/19.0.1.2.0/post-migration.py")
        spec = importlib.util.spec_from_file_location("l10n_do_ecf_post_1_2_0", path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        migration.migrate(self.env.cr, "19.0.1.1.0")
        self.env.invalidate_all()
        self.assertRecordValues(
            root.revocation_source_ids,
            [{"origin": "root", "urls": "\n".join(ROOT_DP), "refresh_requested": True}],
        )
        self.serve_defaults()
        self.run_cron()
        self.assertEqual(old_review.state, "pending_review")
        self.assertFalse(old_review.revocation_result_ids)

    # ------------------------------------------------------------------
    # The journey in a browser (standards/testing.md)
    # ------------------------------------------------------------------

    def test_tour_download_now(self):
        """TV1, RV12, RV19 in a browser: a system administrator sees the issuing
        CA's list as not downloaded, runs "Download now", and reads the revoked
        entry. The browser's clock cannot be frozen, so this list is valid around
        the real time."""
        root = self.add_root()
        self.add_manual(root)
        now = dt.datetime.utcnow().replace(microsecond=0)
        CRLS.serve(
            ISSUING_DP,
            self.make_issuing_crl(
                this_update=now - dt.timedelta(hours=1),
                next_update=now + dt.timedelta(days=1),
            ),
        )
        self.start_tour(
            "/odoo/action-l10n_do_ecf.action_l10n_do_ecf_revocation_source",
            "l10n_do_ecf_revocation_tour",
            login=self.admin_t.login,
        )
        manual = self.all_sources().filtered(lambda s: s.origin == "manual")
        self.assertEqual(manual.crl_number, "10")
        self.assertFalse(manual.refresh_requested)

    # ------------------------------------------------------------------
    # Requirements without an acceptance test of their own
    # ------------------------------------------------------------------

    def test_rv6_ignored_urls(self):
        """RV6: only http(s) URIs are used; others are listed as ignored, and a
        distribution point with cRLIssuer is ignored whole."""
        with freeze_time(NOW):
            self.add_root()
        CRLS.serve(ROOT_DP, self.root_crl)
        self.run_cron()
        ldap = "ldap://ldap.ca.test/cn=Test%20Issuing%20CA?certificateRevocationList"
        crl = "http://crl1.ca.test/issuing-ldap.crl"
        signer = self.signer(
            0x1005, "Firmante Ficticio Q", distribution_points=[[ldap, crl]]
        )
        self.outcome("review", signer)
        learnt = self.all_sources().filtered(lambda s: s.origin == "response")
        self.assertRecordValues(learnt, [{"urls": crl, "ignored_urls": ldap}])
        dp = x509.DistributionPoint(
            full_name=[x509.UniformResourceIdentifier("http://crl1.ca.test/ind.crl")],
            relative_name=None,
            reasons=None,
            crl_issuer=[x509.DirectoryName(ca.name("Other CA"))],
        )
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        with_issuer = (
            x509.CertificateBuilder()
            .subject_name(ca.name("Indirecto"))
            .issuer_name(self.issuing[1].subject)
            .public_key(key.public_key())
            .serial_number(0x1006)
            .not_valid_before(at("2026-06-01"))
            .not_valid_after(at("2027-12-31"))
            .add_extension(x509.CRLDistributionPoints([dp]), critical=False)
            .sign(self.issuing[0], hashes.SHA256())
        )
        self.assertEqual(
            pki.distribution_points(with_issuer),
            [([], ["http://crl1.ca.test/ind.crl"])],
        )

    def test_rv19_archived_source(self):
        """RV13, RV19: a certificate that only an archived source covers gets
        no_source, and the source is not created again."""
        _root, _root_source, manual = self.cache_tv1()
        manual.action_archive()
        count = len(self.all_sources())
        review = self.outcome("review", self.signer_l)
        self.assertLines(
            review, [{"certificate_serial": "1001", "result": "no_source"}]
        )
        self.assertEqual(len(self.all_sources()), count)
        CRLS.calls.clear()
        self.run_cron("2026-12-02 12:00:00")
        self.assertFalse([url for url in CRLS.calls if url in ISSUING_DP])

    def test_rv19_deleting_root(self):
        """RV19: deleting a root deletes its sources and their cached lists."""
        root, root_source, manual = self.cache_tv1()
        attachments = (root_source | manual).crl_attachment_id
        self.assertEqual(len(attachments), 2)
        root.with_user(self.admin_t).unlink()
        self.assertFalse(self.all_sources())
        self.assertFalse(attachments.exists())
        self.assertFalse(self.env[ENTRY].sudo().search([]))

    def test_rv23_request_carries_nothing(self):
        """RV9, RV23: a plain GET with a generic User-Agent, no credentials and no
        cookies."""
        seen = []
        handle = CRLS.handle

        def record(request):
            seen.append(request)
            return handle(request)

        with patch.object(CRLS, "handle", side_effect=record):
            self.cache_tv1()
        self.assertTrue(seen)
        for request in seen:
            self.assertEqual(request.method, "GET")
            self.assertFalse(request.body)
            self.assertNotIn("Authorization", request.headers)
            self.assertNotIn("Cookie", request.headers)
            agent = request.headers["User-Agent"]
            for private in ("Prueba Ficticia", "131000001", "131000002", "Comprador"):
                self.assertNotIn(private, agent)
