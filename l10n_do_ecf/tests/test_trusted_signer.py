"""Acceptance test 30 of specs/l10n_do_ecf.md: who may sign an ACECF or ARECF
(R70a.1-R70a.6, R70a.9).

Every certificate is generated at test time and every value is fictional
(standards/testing.md §6). The ACECF cases post to the controller with the clock
frozen, as the spec asks; the ARECF cases deliver an e-CF to the fake buyer with the
clock frozen.
"""

import base64
import datetime as dt
import json

from cryptography.hazmat.primitives import serialization
from cryptography.x509 import ObjectIdentifier
from cryptography.x509.oid import ExtendedKeyUsageOID
from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged

from ..tools import xmldsig
from .certificates import make_x509
from .signer_common import BUYER_RNC, SignerCommon

# Roots uploaded without a frozen clock must not expire while the tests are used.
FAR = dt.datetime(2049, 12, 31)
# R70a.5: extended key purposes, written out as the spec gives them.
DOCUMENT_SIGNING = ObjectIdentifier("1.3.6.1.4.1.311.10.3.12")
ANY_EXTENDED_KEY_USAGE = ObjectIdentifier("2.5.29.37.0")


@tagged("post_install_l10n", "post_install", "-at_install")
class TestTrustedSigner(SignerCommon):
    """R70a, acceptance 30 (setup in SignerCommon)."""

    # ------------------------------------------------------------------
    # 30.1, 30.2: roots per company (R70a.2)
    # ------------------------------------------------------------------

    def test_r70a2_per_company_root(self):
        """R70a.2, acceptance 30.1: a root of company A trusts company A's
        responses only; for company B's e-CF the same signer goes to review."""
        self.trust_ca(self.ra[1], company=self.company_a)
        self.assertOutcome("approved", self.l1)
        self.assertOutcome("review", self.l1, document=self.document(self.company_b))

    def test_r70a2_shared_root(self):
        """R70a.2, acceptance 30.2: a root without a company applies to every
        company."""
        self.trust_ca(self.ra[1])
        self.assertOutcome("approved", self.l1)
        self.assertOutcome("approved", self.l1, document=self.document(self.company_b))

    def test_r70a2_no_root(self):
        """R70a.2, acceptance 30.2: with no root at all, review."""
        self.assertFalse(self.env["l10n_do_ecf.trusted.root"].search_count([], limit=1))
        self.assertOutcome("review", self.l1)

    def test_r70a2_access(self):
        """R70a.2, R100, acceptance 30.3: an accounting manager reads the shared
        roots and those of the companies they are allowed in, and changes none;
        a system administrator creates roots."""
        shared = self.trust_ca(self.ra[1], name="Compartida")
        root_a = self.trust_ca(
            make_x509("Raiz Ficticia de A", ca=True, not_after=FAR)[1],
            name="De A",
            company=self.company_a,
        )
        root_b = self.trust_ca(
            make_x509("Raiz Ficticia de B", ca=True, not_after=FAR)[1],
            name="De B",
            company=self.company_b,
        )
        manager = new_test_user(
            self.env,
            login="ecf_manager_a",
            groups="account.group_account_manager",
            company_id=self.company_a.id,
            company_ids=[Command.set(self.company_a.ids)],
        )
        self.assertFalse(manager.has_group("base.group_system"))
        Roots = self.env["l10n_do_ecf.trusted.root"].with_user(manager)
        visible = Roots.search([])
        self.assertIn(shared, visible)
        self.assertIn(root_a, visible)
        self.assertNotIn(root_b, visible)
        with self.assertRaises(AccessError):
            root_b.with_user(manager).read(["name"])
        other = make_x509("Raiz Nueva", ca=True, not_after=FAR)[1]
        with self.assertRaises(AccessError):
            Roots.create(
                {
                    "name": "Nueva",
                    "content": base64.b64encode(
                        other.public_bytes(serialization.Encoding.PEM)
                    ),
                }
            )
        with self.assertRaises(AccessError):
            shared.with_user(manager).write({"name": "Cambiada"})
        with self.assertRaises(AccessError):
            root_a.with_user(manager).unlink()
        admin = new_test_user(
            self.env,
            login="ecf_admin",
            groups="base.group_system",
            company_id=self.company_a.id,
            company_ids=[Command.set(self.company_a.ids)],
        )
        created = (
            self.env["l10n_do_ecf.trusted.root"]
            .with_user(admin)
            .create(
                {
                    "name": "Nueva",
                    "content": base64.b64encode(
                        other.public_bytes(serialization.Encoding.PEM)
                    ),
                }
            )
        )
        self.assertEqual(created.fingerprint, xmldsig.certificate_fingerprint(other))
        self.assertFalse(created.company_id)

    def test_r70a8_menu_and_settings_visible_to_managers(self):
        """R70a.8: the menu item is visible to system administrators and
        accounting managers."""
        menu = self.env.ref("l10n_do_ecf.menu_l10n_do_ecf_trusted_root")
        self.assertEqual(
            set(menu.group_ids),
            {
                self.env.ref("base.group_system"),
                self.env.ref("account.group_account_manager"),
            },
        )

    # ------------------------------------------------------------------
    # 30.4, 30.5: signing and receipt times (R70a.4)
    # ------------------------------------------------------------------

    def test_r70a4_expired_leaf_backdated(self):
        """R70a.4, acceptance 30.4 (issue #30 defect 1): a leaf valid at the
        stated signing time but expired at receipt is not trusted."""
        self.trust_ca(self.ra[1])
        l2 = self.leaf(
            "Comprador Ficticio L2",
            not_before=dt.datetime(2025, 1, 1),
            not_after=dt.datetime(2026, 10, 31, 23, 59, 59),
        )
        self.assertOutcome("review", l2, signed_at="30-10-2026 12:00:00")
        # Control: received a minute after it was signed, both inside validity.
        self.assertOutcome(
            "approved", l2, signed_at="30-10-2026 12:00:00", clock="2026-10-30 16:01:00"
        )

    def test_r70a4_backdated_refusal_does_not_apply(self):
        """R70a.4 (issue #30 defect 1): an expired leaf's backdated refusal
        (Estado 2) does not flip the invoice to refused."""
        self.trust_ca(self.ra[1])
        expired = self.leaf(
            "Comprador Ficticio Vencido",
            not_before=dt.datetime(2024, 1, 1),
            not_after=dt.datetime(2025, 12, 31, 23, 59, 59),
        )
        review = self.assertOutcome(
            "review", expired, estado="2", signed_at="15-12-2025 10:00:00"
        )
        self.assertEqual(review.estado, "2")
        self.assertFalse(self.document().move_id.l10n_do_ecf_approval_state)

    def test_r70a4_future_signing_time(self):
        """R70a.4, acceptance 30.5 (issue #30 defect 2): a signing time up to 5
        minutes after receipt is accepted, later ones are not; the time is read
        in GMT-4."""
        self.trust_ca(self.ra[1])
        self.assertOutcome("approved", self.l1, signed_at="15-11-2026 10:05:00")
        self.assertOutcome("review", self.l1, signed_at="15-11-2026 10:05:01")
        # 3 hours ahead in GMT-4 (it would be in the past if read as UTC).
        self.assertOutcome("review", self.l1, signed_at="15-11-2026 13:00:00")
        # Defect 2 as reported: a response dated 2027.
        self.assertOutcome("review", self.l1, signed_at="15-06-2027 10:00:00")

    def test_r70a4_arecf_future_signing_time(self):
        """R70a.4, acceptance 30.5 (issue #30 defect 2, ARECF): a receipt signed
        an hour after it arrived is received_unverified; one signed two minutes
        before is received."""
        self.trust_ca(self.ra[1])
        document = self._deliver(self.l1, "15-11-2026 11:00:00")
        self.assertEqual(document.delivery_state, "received_unverified")
        self.assertEqual(document.response_ids.kind, "arecf")
        self.assertEqual(document.response_ids.state, "pending_review")
        document = self._deliver(self.l1, "15-11-2026 09:58:00")
        self.assertEqual(document.delivery_state, "received")
        self.assertFalse(document.response_ids)

    def test_r70a4_arecf_expired_leaf_backdated(self):
        """R70a.4 (issue #30 defect 1, ARECF): an ARECF backdated into an expired
        leaf's validity does not set the delivery to received."""
        self.trust_ca(self.ra[1])
        l2 = self.leaf(
            "Comprador Ficticio L2",
            not_before=dt.datetime(2025, 1, 1),
            not_after=dt.datetime(2026, 10, 31, 23, 59, 59),
        )
        document = self._deliver(l2, "30-10-2026 12:00:00")
        self.assertEqual(document.delivery_state, "received_unverified")

    # ------------------------------------------------------------------
    # 30.6: pinned certificates (R70a.1 (a), R70a.4)
    # ------------------------------------------------------------------

    def test_r70a4_pinned_certificate_times(self):
        """R70a.1 (a), R70a.4, acceptance 30.6 (issue #30 defect 3): a pinned
        certificate must be valid at the signing and at the receipt time."""
        p1 = make_x509(
            "Comprador Ficticio P1",
            serial_number=BUYER_RNC,
            not_before=dt.datetime(2025, 1, 1),
            not_after=dt.datetime(2026, 10, 31, 23, 59, 59),
        )
        self.pin(p1[1])
        self.assertOutcome("review", p1, signed_at="30-10-2026 12:00:00")
        p2 = make_x509(
            "Comprador Ficticio P2",
            serial_number=BUYER_RNC,
            not_before=dt.datetime(2025, 1, 1),
            not_after=dt.datetime(2027, 12, 31, 23, 59, 59),
        )
        pin = self.pin(p2[1])
        self.assertOutcome("approved", p2)
        pin.unlink()
        self.assertOutcome("review", p2)

    def test_r70a4_pinned_certificate_expired_2024(self):
        """R70a.4 (issue #30 defect 3 as reported): a pinned certificate that
        expired in 2024, signing a response dated inside its validity."""
        expired = make_x509(
            "Firmante Fijado Vencido",
            serial_number="00100000009",
            not_before=dt.datetime(2023, 1, 1),
            not_after=dt.datetime(2024, 12, 31, 23, 59, 59),
        )
        self.pin(expired[1])
        self.assertOutcome("review", expired, signed_at="15-06-2024 10:00:00")

    # ------------------------------------------------------------------
    # 30.7: key usage (R70a.5)
    # ------------------------------------------------------------------

    def test_r70a5_key_usage(self):
        """R70a.5, acceptance 30.7 (issue #30 defect 5): a leaf's keyUsage, when
        present, must assert digitalSignature or nonRepudiation; also for pins."""
        self.trust_ca(self.ra[1])
        l3 = self.leaf("L3", key_usage=("key_encipherment",))
        self.assertOutcome("review", l3)
        l4 = self.leaf("L4", key_usage=("content_commitment",))
        self.assertOutcome("approved", l4)
        l5 = self.leaf("L5", key_usage=("digital_signature",))
        self.assertOutcome("approved", l5)
        self.assertOutcome("approved", self.leaf("L6", key_usage=None))
        # Issue #30 defect 5 as reported: keyCertSign only.
        only_cert_sign = self.leaf("L-CA", key_usage=("key_cert_sign",))
        self.assertOutcome("review", only_cert_sign)
        self.pin(l3[1])
        self.assertOutcome("review", l3)

    def test_r70a5_extended_key_usage(self):
        """R70a.5, acceptance 30.7 (L12-L15; issue #30 item 5): a leaf's
        extendedKeyUsage, when present, must include emailProtection, document
        signing (1.3.6.1.4.1.311.10.3.12) or anyExtendedKeyUsage; a leaf whose
        EKU lists only other purposes is not trusted."""
        self.trust_ca(self.ra[1])
        for name, purposes, expected in (
            ("L12", [ExtendedKeyUsageOID.SERVER_AUTH], "review"),
            ("L13", [ExtendedKeyUsageOID.EMAIL_PROTECTION], "approved"),
            ("L14", [DOCUMENT_SIGNING], "approved"),
            ("L15", [ANY_EXTENDED_KEY_USAGE], "approved"),
            # Only other purposes, more than one of them: still not trusted.
            (
                "L12b",
                [
                    ExtendedKeyUsageOID.SERVER_AUTH,
                    ExtendedKeyUsageOID.CLIENT_AUTH,
                    ExtendedKeyUsageOID.CODE_SIGNING,
                ],
                "review",
            ),
            # An accepted purpose among others is enough.
            (
                "L13b",
                [
                    ExtendedKeyUsageOID.SERVER_AUTH,
                    ExtendedKeyUsageOID.EMAIL_PROTECTION,
                ],
                "approved",
            ),
        ):
            with self.subTest(leaf=name):
                leaf = self.leaf(name, extended_key_usage=purposes)
                self.assertOutcome(expected, leaf)
        # No extendedKeyUsage extension at all (L1) passes.
        self.assertOutcome("approved", self.l1)

    def test_r70a5_extended_key_usage_pinned(self):
        """R70a.5, acceptance 30.7: the extendedKeyUsage rule applies to pinned
        leaves too. No roots: only the pin can trust these self-signed leaves."""
        server_only = make_x509(
            "Firmante Fijado L12",
            serial_number=BUYER_RNC,
            extended_key_usage=[ExtendedKeyUsageOID.SERVER_AUTH],
        )
        self.pin(server_only[1])
        self.assertOutcome("review", server_only)
        # Control: the same kind of pinned leaf with an accepted purpose.
        for name, purposes in (
            ("Firmante Fijado L13", [ExtendedKeyUsageOID.EMAIL_PROTECTION]),
            ("Firmante Fijado L14", [DOCUMENT_SIGNING]),
            ("Firmante Fijado L15", [ANY_EXTENDED_KEY_USAGE]),
        ):
            with self.subTest(leaf=name):
                leaf = make_x509(
                    name, serial_number=BUYER_RNC, extended_key_usage=purposes
                )
                self.pin(leaf[1])
                self.assertOutcome("approved", leaf)

    # ------------------------------------------------------------------
    # 30.8: intermediates (R70a.3)
    # ------------------------------------------------------------------

    def test_r70a3_intermediates(self):
        """R70a.3, acceptance 30.8: intermediates come only from KeyInfo, must be
        CAs and must be valid at both times."""
        self.trust_ca(self.ra[1])
        ia = make_x509(
            "Intermedia Ficticia A",
            issuer=self.ra,
            not_before=dt.datetime(2024, 1, 1),
            not_after=dt.datetime(2030, 12, 31, 23, 59, 59),
            ca=True,
            key_usage=("key_cert_sign",),
        )
        l7 = self.leaf("L7", issuer=ia)
        self.assertOutcome("approved", l7, chain=[ia[1]])
        self.assertOutcome("review", l7)
        ia_short = make_x509(
            "Intermedia Ficticia A",
            issuer=self.ra,
            not_before=dt.datetime(2024, 1, 1),
            not_after=dt.datetime(2026, 10, 31, 23, 59, 59),
            ca=True,
            key_usage=("key_cert_sign",),
        )
        l7_short = self.leaf("L7", issuer=ia_short)
        self.assertOutcome("review", l7_short, chain=[ia_short[1]])
        ib = make_x509(
            "Intermedia Ficticia B",
            issuer=self.ra,
            not_before=dt.datetime(2024, 1, 1),
            not_after=dt.datetime(2030, 12, 31, 23, 59, 59),
            ca=False,
            key_usage=("key_cert_sign",),
        )
        l8 = self.leaf("L8", issuer=ib)
        self.assertOutcome("review", l8, chain=[ib[1]])

    def test_r70a3_root_validity_applies(self):
        """R70a.3, R70a.4: the root's own validity period applies: a root that
        has expired by the receipt time anchors nothing."""
        old_root = make_x509(
            "Raiz Ficticia Vieja",
            not_before=dt.datetime(2016, 1, 1),
            not_after=dt.datetime(2026, 11, 1),
            ca=True,
            key_usage=("key_cert_sign",),
        )
        with freeze_time("2026-10-15 12:00:00"):
            self.trust_ca(old_root[1])
        leaf = self.leaf(
            "Comprador Ficticio",
            issuer=old_root,
            not_before=dt.datetime(2026, 1, 1),
            not_after=dt.datetime(2026, 12, 31),
        )
        self.assertOutcome("review", leaf)

    # ------------------------------------------------------------------
    # 30.9: uploading roots (R70a.6)
    # ------------------------------------------------------------------

    def test_r70a6_uploading_roots(self):
        """R70a.6, acceptance 30.9 (issue #30 defect 6)."""
        Roots = self.env["l10n_do_ecf.trusted.root"]
        old = make_x509(
            "Raiz Ficticia Vencida",
            not_before=dt.datetime(2015, 1, 1),
            not_after=dt.datetime(2025, 12, 31, 23, 59, 59),
            ca=True,
            key_usage=("key_cert_sign",),
        )
        ia = make_x509(
            "Intermedia Ficticia A",
            issuer=self.ra,
            ca=True,
            key_usage=("key_cert_sign",),
        )
        p2 = make_x509(
            "Comprador Ficticio P2",
            serial_number=BUYER_RNC,
            not_before=dt.datetime(2025, 1, 1),
            not_after=dt.datetime(2027, 12, 31, 23, 59, 59),
        )
        with freeze_time("2026-11-15 12:00:00"):
            with self.assertRaises(ValidationError) as caught, self.cr.savepoint():
                self.upload(old[1])
            message = str(caught.exception)
            self.assertIn("Raiz Ficticia Vencida", message)
            self.assertIn("12/31/2025", message)
            self.assertIn("expired", message)
            self.assertFalse(Roots.search_count([], limit=1), "nothing is stored")
            with self.assertRaises(ValidationError) as caught, self.cr.savepoint():
                self.upload(ia[1])
            self.assertIn("Intermedia Ficticia A", str(caught.exception))
            self.assertIn("self-issued", str(caught.exception))
            with self.assertRaises(ValidationError) as caught, self.cr.savepoint():
                self.upload(p2[1])
            self.assertIn("Comprador Ficticio P2", str(caught.exception))
            self.assertIn("not a certification authority", str(caught.exception))
            self.assertFalse(Roots.search_count([], limit=1), "nothing is stored")
            shared = self.upload(self.ra[1])
            with self.assertRaises(ValidationError) as caught, self.cr.savepoint():
                self.upload(self.ra[1])
            self.assertIn("Raiz Ficticia A", str(caught.exception))
            of_a = self.upload(self.ra[1], company=self.company_a)
            self.env.flush_all()
            self.assertEqual(Roots.search([]), shared | of_a)
            self.assertEqual(of_a.company_id, self.company_a)
            self.assertEqual(shared.fingerprint, of_a.fingerprint)
            self.assertEqual(shared.date_end, dt.datetime(2035, 12, 31, 23, 59, 59))
            with self.assertRaises(ValidationError), self.cr.savepoint():
                self.upload(self.ra[1], company=self.company_a)

    def test_r70a6_not_yet_valid_root_may_be_added(self):
        """R70a.6: a root that is not yet valid may be added; it takes effect at
        its start date."""
        future = make_x509(
            "Raiz Ficticia Futura",
            not_before=dt.datetime(2027, 1, 1),
            not_after=dt.datetime(2040, 1, 1),
            ca=True,
            key_usage=("key_cert_sign",),
        )
        with freeze_time("2026-11-15 12:00:00"):
            root = self.upload(future[1])
        self.assertEqual(root.date_start, dt.datetime(2027, 1, 1))
        leaf = self.leaf("Comprador Ficticio", issuer=future)
        self.assertOutcome("review", leaf)

    # ------------------------------------------------------------------
    # 30.10: the buyer's RNC in the certificate (R70a.9)
    # ------------------------------------------------------------------

    def test_r70a9_organization_identifier(self):
        """R70a.9, acceptance 30.10: organizationIdentifier VATDO-, VAT- or bare
        RNC names the buyer when the digits are RNCComprador."""
        self.trust_ca(self.ra[1])
        for value, expected in (
            ("VATDO-199009002", "approved"),
            ("VAT-199009002", "approved"),
            ("199009002", "approved"),
            ("VATDO-199009009", "review"),
        ):
            with self.subTest(organizationIdentifier=value):
                l9 = self.leaf(
                    "Comprador Ficticio L9",
                    serial_number=None,
                    organization_identifier=value,
                )
                self.assertOutcome(expected, l9)

    def test_r70a9_organization_identifier_hyphens(self):
        """R70a.9 (spec revised 2026-11-30): single hyphens between the digits
        of the RNC are ignored; anything else around them still does not name
        the buyer."""
        self.trust_ca(self.ra[1])
        for value, expected in (
            ("VATDO-1-99-00900-2", "approved"),
            ("VAT-199-00900-2", "approved"),
            ("199-00900-2", "approved"),
            ("VATDO-1-99-00900-9", "review"),
            # Not single hyphens between digits.
            ("VATDO-199--009002", "review"),
            ("VATDO-199009002-", "review"),
            ("VATDO--199009002", "review"),
        ):
            with self.subTest(organizationIdentifier=value):
                l9 = self.leaf(
                    "Comprador Ficticio L9",
                    serial_number=None,
                    organization_identifier=value,
                )
                self.assertOutcome(expected, l9)

    def test_r70a9_personal_serial_number_needs_a_pin(self):
        """R70a.9, acceptance 30.10: a person's IDC serialNumber never names the
        buyer; accepting the review and pinning the certificate trusts the next
        response from it."""
        self.trust_ca(self.ra[1])
        l10 = self.leaf("Persona Ficticia L10", serial_number="IDCDO-99920000004")
        review = self.assertOutcome("review", l10)
        self.assertFalse(review.signer_trusted)
        review.action_accept_and_trust()
        self.assertEqual(review.state, "accepted")
        self.assertTrue(review.signer_trusted)
        self.assertEqual(
            self.partner_a.l10n_do_ecf_trusted_certificate_ids.fingerprint,
            xmldsig.certificate_fingerprint(l10[1]),
        )
        self.assertOutcome("approved", l10)
        self.assertEqual(len(self.document().response_ids), 1)

    def test_r70a9_serial_number_with_letters(self):
        """R70a.9, acceptance 30.10: a serialNumber with letters never names the
        buyer, even when its digits are the buyer's RNC."""
        self.trust_ca(self.ra[1])
        l11 = self.leaf("Comprador Ficticio L11", serial_number="RNC199009002")
        self.assertOutcome("review", l11)
        self.assertOutcome("approved", self.l1)

    def test_r70a4_review_keeps_receipt_time(self):
        """R70a.4: the review records the receipt time, not the signing time."""
        review = self.assertOutcome("review", self.l1)
        self.assertEqual(review.received_at, dt.datetime(2026, 11, 15, 14, 0))
        self.assertEqual(json.loads(review.values_json)["Estado"], "1")
