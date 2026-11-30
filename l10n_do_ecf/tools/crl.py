"""Certificate revocation lists (specs/l10n_do_ecf_revocation.md RV9-RV11).

Parsing and signature checks use the `cryptography` package (RV26), whose CRL
support covers what RV10 needs in every version Odoo 19.0 runs with (3.4.8, 42).
"""

import datetime
import hashlib

from cryptography import x509
from cryptography.hazmat.primitives.serialization import load_der_public_key

from . import pki

# RV10.6, Terms ("Current"): a thisUpdate up to 5 minutes ahead is accepted.
CLOCK_SKEW = datetime.timedelta(minutes=5)
PEM_MARKER = b"-----BEGIN X509 CRL-----"

# RV10: the error kinds, in the order the checks run.
ERROR_KINDS = [
    ("connection", "connection error"),
    ("timeout", "timeout"),
    ("http", "HTTP error"),
    ("redirect", "redirect refused"),
    ("too_large", "too large"),
    ("parse", "parse"),
    ("issuer", "issuer"),
    ("signature", "signature"),
    ("unsupported", "unsupported"),
    ("dates", "dates"),
    ("rollback", "rollback"),
]

# RFC 5280 §5.3.1 CRLReason, by the names `cryptography` gives them.
REASONS = [
    ("unspecified", "unspecified (0)"),
    ("keyCompromise", "keyCompromise (1)"),
    ("cACompromise", "cACompromise (2)"),
    ("affiliationChanged", "affiliationChanged (3)"),
    ("superseded", "superseded (4)"),
    ("cessationOfOperation", "cessationOfOperation (5)"),
    ("certificateHold", "certificateHold (6)"),
    ("removeFromCRL", "removeFromCRL (8)"),
    ("privilegeWithdrawn", "privilegeWithdrawn (9)"),
    ("aACompromise", "aACompromise (10)"),
]


class CrlError(Exception):
    """A downloaded CRL that RV10 rejects; `kind` is one of ERROR_KINDS."""

    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind
        self.message = message


def _naive_utc(value):
    if value is not None and value.tzinfo is not None:
        value = value.astimezone(datetime.timezone.utc).replace(tzinfo=None)
    return value


def this_update(crl):
    if hasattr(crl, "last_update_utc"):  # cryptography >= 42
        return _naive_utc(crl.last_update_utc)
    return crl.last_update


def next_update(crl):
    """The CRL's nextUpdate, or None. cryptography 3.4.8 raises InternalError
    instead of returning None when the field is absent."""
    try:
        if hasattr(crl, "next_update_utc"):  # cryptography >= 42
            return _naive_utc(crl.next_update_utc)
        return crl.next_update
    except Exception:  # pylint: disable=broad-except
        return None


def _revocation_date(entry):
    if hasattr(entry, "revocation_date_utc"):  # cryptography >= 42
        return _naive_utc(entry.revocation_date_utc)
    return entry.revocation_date


def _der_header(data, offset):
    """(tag, offset of the value) of the DER element at `offset`."""
    tag = data[offset]
    length = data[offset + 1]
    offset += 2
    if length & 0x80:
        offset += length & 0x7F
    return tag, offset


def _is_v2(crl):
    """RV10.1: the TBSCertList starts with `version` INTEGER 1 (v2)."""
    tbs = crl.tbs_certlist_bytes
    _tag, offset = _der_header(tbs, 0)
    tag, value = _der_header(tbs, offset)
    return tag == 0x02 and tbs[offset + 1] == 1 and tbs[value] == 1


def load(data):
    """RV9, RV10.1: the CRL in `data` (DER, or PEM), with every entry and
    extension read once so that a malformed part fails here [`parse`]."""
    data = data or b""
    try:
        if data.lstrip().startswith(PEM_MARKER):
            crl = x509.load_pem_x509_crl(data.strip())
        else:
            crl = x509.load_der_x509_crl(data)
        if not _is_v2(crl):
            raise CrlError("parse", "not an X.509 v2 CRL")
        list(crl.extensions)
        entries(crl)
    except CrlError:
        raise
    except Exception as error:  # pylint: disable=broad-except
        # Whatever the parser raises, the bytes are not a usable CRL.
        raise CrlError("parse", f"not a CRL ({type(error).__name__})") from error
    return crl


def crl_number(crl):
    try:
        return crl.extensions.get_extension_for_class(x509.CRLNumber).value.crl_number
    except x509.ExtensionNotFound:
        return None


def entries(crl):
    """RV11: [(serial hex, revocation date, reason name or False)]."""
    result = []
    for entry in crl:
        try:
            reason = entry.extensions.get_extension_for_class(x509.CRLReason)
            reason = reason.value.reason.value
        except x509.ExtensionNotFound:
            reason = False
        result.append(
            (pki.serial_hex(entry.serial_number), _revocation_date(entry), reason)
        )
    return result


def _unsupported(crl):
    """RV10.5: why the CRL uses a feature this module does not support."""
    for extension in crl.extensions:
        if isinstance(extension.value, x509.DeltaCRLIndicator):
            return "it is a delta CRL"
        if isinstance(extension.value, x509.IssuingDistributionPoint):
            value = extension.value
            if value.indirect_crl:
                return "it is an indirect CRL"
            if value.only_some_reasons:
                return "it covers only some reasons"
            if value.only_contains_attribute_certs:
                return "it covers attribute certificates only"
            continue
        if extension.critical:
            oid = extension.oid.dotted_string
            return f"it has an unsupported critical extension {oid}"
    return None


def validate(data, signer_subject, signer_public_key, may_sign, cached, now):
    """RV10: check a downloaded CRL against its source, in the spec's order.

    :param signer_subject: RFC 4514 subject of the source's CRL signer.
    :param signer_public_key: its SubjectPublicKeyInfo, DER.
    :param may_sign: whether the signer's certificate allowed CRL signing.
    :param cached: None, or (thisUpdate, CRL number or None) of the cached CRL.
    :param now: the time of the download, naive UTC.
    :return: a dict of the values RV11 stores.
    :raise CrlError: with the kind of the first check that fails.
    """
    crl = load(data)
    if pki.subject_text(crl.issuer) != signer_subject:
        raise CrlError(
            "issuer",
            f"issued by {pki.subject_text(crl.issuer)}, not by {signer_subject}",
        )
    try:
        key = load_der_public_key(signer_public_key)
        valid = crl.is_signature_valid(key)
    except Exception:  # pylint: disable=broad-except
        # An algorithm or key the library cannot verify proves nothing (QV5).
        valid = False
    if not valid:
        raise CrlError("signature", "the signature does not verify")
    if not may_sign:
        raise CrlError("signature", "the signer's keyUsage does not allow cRLSign")
    reason = _unsupported(crl)
    if reason:
        raise CrlError("unsupported", reason)
    issued, expires = this_update(crl), next_update(crl)
    if expires is None:
        raise CrlError("dates", "it has no nextUpdate")
    if issued > now + CLOCK_SKEW:
        raise CrlError("dates", f"its thisUpdate {issued} UTC is in the future")
    number = crl_number(crl)
    if cached:
        cached_issued, cached_number = cached
        if None not in (number, cached_number) and number < cached_number:
            raise CrlError(
                "rollback",
                f"CRL number {number} is lower than the cached {cached_number}",
            )
        if cached_issued and issued < cached_issued:
            raise CrlError(
                "rollback",
                f"thisUpdate {issued} is older than the cached {cached_issued}",
            )
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "this_update": issued,
        "next_update": expires,
        "number": number,
        "entries": entries(crl),
    }


def is_current(issued, expires, at):
    """Terms: a CRL is current at `at` when thisUpdate <= at + 5 minutes and
    at < nextUpdate."""
    return bool(issued and expires) and issued <= at + CLOCK_SKEW and at < expires
