"""Whether a buyer response's signing certificate is trusted (spec R70a).

A valid XML signature only proves that some key signed, and a self-signed certificate
can name anyone. So a buyer's ACECF or ARECF counts only when its signing certificate
(the leaf) is trusted for the buyer (R70a.1):

(a) the leaf's SHA-256 fingerprint is pinned on the buyer (checked by the caller), or
(b) the leaf names the buyer's RNC (R70a.9, `names_buyer`) and chains to a trusted
    root that applies to the e-CF's company (R70a.2, R70a.3, `chain_error`).

Both ways also need the time rules (R70a.4): every certificate used must be valid at
the response's stated signing time and at the time the module received it, and the
signing time may not be more than 5 minutes after receipt; and the key-usage and
extended-key-usage rules (R70a.5) on the leaf.

The certification path is built by OpenSSL (`X509_verify_cert`, through pyOpenSSL)
from the leaf, the other certificates of the signature's KeyInfo (untrusted
intermediates) and the trusted roots; OpenSSL checks the signature of every link.
The module then checks the path it returns against the spec's own rules (CA flags,
validity at both times), so that these do not depend on OpenSSL's defaults.
`cryptography`'s own `x509.verification` cannot be used: the version Odoo 19.0 pins
(3.4.8, or 42 on Python 3.12) has no client verifier.
"""

import datetime
import hashlib
import re

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed448, ed25519, padding, rsa
from OpenSSL import crypto

# R70a.4: a signing time up to 5 minutes after receipt is still accepted.
FUTURE_TOLERANCE = datetime.timedelta(minutes=5)
# R70a.5: extended key purposes that allow a leaf to sign a buyer response.
SIGNING_PURPOSES = frozenset(
    {
        x509.ObjectIdentifier("1.3.6.1.5.5.7.3.4"),  # emailProtection
        x509.ObjectIdentifier("1.3.6.1.4.1.311.10.3.12"),  # document signing
        x509.ObjectIdentifier("2.5.29.37.0"),  # anyExtendedKeyUsage
    }
)
# R70a.9: subject organizationIdentifier (X.520, OID 2.5.4.97).
ORGANIZATION_IDENTIFIER = x509.ObjectIdentifier("2.5.4.97")
# R70a.9: `VATDO-<RNC>`, `VAT-<RNC>` or a bare RNC; the RNC part is digits (hyphens
# between them are ignored, as in printed RNCs), never letters.
_ORGANIZATION_RNC = re.compile(r"(?:VATDO-|VAT-)?(?P<rnc>[0-9](?:-?[0-9])*)")
# R70a.9: a bare RNC as serialNumber: 9 or 11 digits, nothing else.
_SERIAL_RNC = re.compile(r"[0-9]{9}|[0-9]{11}")


class CertificateLoadError(ValueError):
    """Raised when bytes are not exactly one X.509 certificate."""


def load_certificate(data):
    """Return the one X.509 certificate in `data` (PEM or DER)."""
    data = data or b""
    if b"-----BEGIN" in data:
        if data.count(b"-----BEGIN") != 1:
            raise CertificateLoadError("The file must hold exactly one certificate.")
        loader = x509.load_pem_x509_certificate
    else:
        loader = x509.load_der_x509_certificate
    try:
        return loader(data)
    except (ValueError, TypeError) as error:
        raise CertificateLoadError("The file is not an X.509 certificate.") from error


def validity(certificate):
    """(notBefore, notAfter) of `certificate`, as naive UTC datetimes."""
    if hasattr(certificate, "not_valid_before_utc"):  # cryptography >= 42
        return (
            certificate.not_valid_before_utc.replace(tzinfo=None),
            certificate.not_valid_after_utc.replace(tzinfo=None),
        )
    return certificate.not_valid_before, certificate.not_valid_after


def _subject(certificate):
    return certificate.subject.rfc4514_string()


def _basic_constraints(certificate):
    try:
        return certificate.extensions.get_extension_for_class(
            x509.BasicConstraints
        ).value
    except x509.ExtensionNotFound:
        return None


def _key_usage(certificate):
    try:
        return certificate.extensions.get_extension_for_class(x509.KeyUsage).value
    except x509.ExtensionNotFound:
        return None


def _extended_key_usage(certificate):
    try:
        return certificate.extensions.get_extension_for_class(
            x509.ExtendedKeyUsage
        ).value
    except x509.ExtensionNotFound:
        return None


def has_ca_flag(certificate):
    """basicConstraints with cA true (revocation RV19)."""
    constraints = _basic_constraints(certificate)
    return constraints is not None and bool(constraints.ca)


def is_self_issued(certificate):
    return certificate.subject == certificate.issuer


def is_ca(certificate):
    """R70a.3: basicConstraints cA true and, with a keyUsage extension,
    keyCertSign set."""
    constraints = _basic_constraints(certificate)
    if constraints is None or not constraints.ca:
        return False
    usage = _key_usage(certificate)
    return usage is None or usage.key_cert_sign


def is_ca_root(certificate):
    """R70a.3: an anchor is a self-issued CA certificate."""
    return is_self_issued(certificate) and is_ca(certificate)


def names_buyer(certificate, rnc):
    """R70a.9: True when the certificate's subject names `rnc` as its holder:
    organizationIdentifier `VATDO-<RNC>`, `VAT-<RNC>` or a bare RNC whose digits
    are `rnc`, or serialNumber a bare RNC (9 or 11 digits) equal to `rnc`. A
    person's `IDC…`/`PAS…` serialNumber, or any value with letters, never names a
    buyer."""
    if not rnc:
        return False
    subject = certificate.subject
    for attribute in subject.get_attributes_for_oid(ORGANIZATION_IDENTIFIER):
        match = _ORGANIZATION_RNC.fullmatch(str(attribute.value).strip())
        if match and match["rnc"].replace("-", "") == rnc:
            return True
    for attribute in subject.get_attributes_for_oid(x509.NameOID.SERIAL_NUMBER):
        value = str(attribute.value).strip()
        if _SERIAL_RNC.fullmatch(value) and value == rnc:
            return True
    return False


def key_usage_error(leaf):
    """R70a.5: with a keyUsage extension, the leaf must assert digitalSignature or
    nonRepudiation (contentCommitment); with an extendedKeyUsage extension, it must
    include emailProtection, document signing or anyExtendedKeyUsage. A leaf
    without either extension passes that part of the check."""
    usage = _key_usage(leaf)
    if not (usage is None or usage.digital_signature or usage.content_commitment):
        return "the leaf's keyUsage has neither digitalSignature nor nonRepudiation"
    purposes = _extended_key_usage(leaf)
    if purposes is not None and not SIGNING_PURPOSES.intersection(purposes):
        return (
            "the leaf's extendedKeyUsage has none of emailProtection, document "
            "signing and anyExtendedKeyUsage"
        )
    return None


def time_error(signed_at, received_at):
    """R70a.4: why the signing time cannot be trusted, or None."""
    if not isinstance(signed_at, datetime.datetime):
        return "no readable signing time"
    if not isinstance(received_at, datetime.datetime):
        return "no receipt time"
    if signed_at - received_at > FUTURE_TOLERANCE:
        return (
            f"signed at {signed_at} UTC, more than 5 minutes after its receipt "
            f"at {received_at} UTC"
        )
    return None


def validity_error(certificates, moments):
    """R70a.4: why one of `certificates` is not valid at one of `moments`."""
    for certificate in certificates:
        not_before, not_after = validity(certificate)
        for moment in moments:
            if not not_before <= moment <= not_after:
                return (
                    f"{_subject(certificate)} is valid from {not_before} to "
                    f"{not_after} UTC, not at {moment} UTC"
                )
    return None


def pin_error(leaf, signed_at, received_at):
    """R70a.1 (a): why a pinned leaf is still not trusted, or None."""
    return (
        time_error(signed_at, received_at)
        or key_usage_error(leaf)
        or validity_error([leaf], (signed_at, received_at))
    )


def _openssl(certificate):
    return crypto.X509.from_cryptography(certificate)


def _openssl_path(leaf, intermediates, anchors, at):
    """(path from the leaf to an anchor, None) as OpenSSL builds it at `at`, or
    (None, the reason it cannot)."""
    try:
        store = crypto.X509Store()
        for anchor in anchors:
            store.add_cert(_openssl(anchor))
        # pyOpenSSL reads the time with calendar.timegm(): naive UTC.
        store.set_time(at)
        context = crypto.X509StoreContext(
            store, _openssl(leaf), [_openssl(c) for c in intermediates]
        )
        path = context.get_verified_chain()
    except crypto.X509StoreContextError as error:
        return None, str(error)
    except (crypto.Error, ValueError, TypeError) as error:
        # A certificate OpenSSL cannot use proves nothing either.
        return None, f"{type(error).__name__}: {error}"
    return [certificate.to_cryptography() for certificate in path], None


def _path_error(path, anchors, moments):
    """R70a.3, R70a.4: why a path OpenSSL built does not meet the spec's rules."""
    fingerprints = {anchor.fingerprint(hashes.SHA256()) for anchor in anchors}
    if path[-1].fingerprint(hashes.SHA256()) not in fingerprints:
        return "the path does not end at a trusted root"
    for certificate in path[1:]:
        if not is_ca(certificate):
            return f"{_subject(certificate)} is not a certification authority"
    return validity_error(path, moments)


def chain_error(leaf, intermediates, roots, signed_at, received_at):
    """R70a.1 (b): why `leaf` does not chain to one of `roots`, or None; see
    `chain_path`."""
    return chain_path(leaf, intermediates, roots, signed_at, received_at)[1]


def chain_path(leaf, intermediates, roots, signed_at, received_at):
    """R70a.1 (b), R70a.3: (path, None) when `leaf` chains to one of `roots`,
    valid at both the signing and the receipt time, else (None, why it does not).
    The path runs from the leaf through the KeyInfo intermediates to the root
    (revocation RV2 checks every certificate of it but the root). The caller
    checks whether the leaf names the buyer (R70a.9).

    :param leaf: the signer's certificate (cryptography x509).
    :param intermediates: the other certificates of the signature's KeyInfo;
        untrusted, used only to build the path (R70a.3).
    :param roots: the trusted roots that apply to the e-CF's company.
    :param signed_at: the response's signing time, naive UTC (or None).
    :param received_at: when the module received the response, naive UTC.
    """
    error = time_error(signed_at, received_at) or key_usage_error(leaf)
    if error:
        return None, error
    anchors, seen = [], set()
    for root in roots:
        key = root.fingerprint(hashes.SHA256())
        # R70a.3: a stored root that is not a self-issued CA anchors nothing.
        if key not in seen and is_ca_root(root):
            seen.add(key)
            anchors.append(root)
    if not anchors:
        return None, "no trusted certification authority applies to the company"
    moments = (signed_at, received_at)
    errors = []
    # OpenSSL builds a path valid at one moment; the module then requires it to be
    # valid at the other as well. Trying from both moments finds a path valid at
    # both when the roots or KeyInfo offer more than one.
    for at in (received_at, signed_at):
        path, error = _openssl_path(leaf, list(intermediates), anchors, at)
        error = error or _path_error(path, anchors, moments)
        if not error:
            return path, None
        if error not in errors:
            errors.append(error)
    return None, "; ".join(errors)


# ----------------------------------------------------------------------
# Revocation (specs/l10n_do_ecf_revocation.md)
# ----------------------------------------------------------------------

_USABLE_SCHEMES = ("http://", "https://")


def public_key_der(certificate):
    """RV5: the certificate's SubjectPublicKeyInfo, DER."""
    return certificate.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def key_hash(certificate=None, public_key=None):
    """RV5: lower-case hexadecimal SHA-256 of a SubjectPublicKeyInfo (DER), of
    `certificate` or given as `public_key` bytes."""
    data = public_key if public_key is not None else public_key_der(certificate)
    return hashlib.sha256(data).hexdigest()


def subject_text(name):
    """The RFC 4514 text of an x509 Name (subjects and CRL issuers)."""
    return name.rfc4514_string()


def serial_hex(certificate_or_serial):
    """RV14, Data: a serial number as lower-case hex without leading zeros."""
    serial = getattr(certificate_or_serial, "serial_number", certificate_or_serial)
    return format(serial, "x")


def may_sign_crl(certificate):
    """RV5: False when a keyUsage extension is present without cRLSign."""
    usage = _key_usage(certificate)
    return usage is None or usage.crl_sign


def distribution_points(certificate):
    """RV5, RV6: the CRL distribution points of `certificate` as a list of
    (usable URLs, ignored URLs), one per distribution point, URLs in the order
    the certificate lists them. Only http(s) `fullName` URIs are usable; a point
    with cRLIssuer or reasons set is ignored whole (indirect or partitioned CRLs
    are not supported)."""
    try:
        extension = certificate.extensions.get_extension_for_class(
            x509.CRLDistributionPoints
        ).value
    except x509.ExtensionNotFound:
        return []
    except ValueError:  # a malformed extension: no usable point
        return []
    points = []
    for point in extension:
        uris = [
            name.value
            for name in (point.full_name or [])
            if isinstance(name, x509.UniformResourceIdentifier)
        ]
        if point.crl_issuer or point.reasons:
            points.append(([], uris))
            continue
        usable = [uri for uri in uris if uri.lower().startswith(_USABLE_SCHEMES)]
        ignored = [uri for uri in uris if uri not in usable]
        points.append((usable, ignored))
    return points


def signed_by(certificate, issuer):
    """RV19: True when `certificate`'s signature verifies with `issuer`'s key."""
    if certificate.issuer != issuer.subject:
        return False
    return signature_valid(
        issuer.public_key(),
        certificate.signature,
        certificate.tbs_certificate_bytes,
        certificate.signature_hash_algorithm,
    )


def signature_valid(public_key, signature, data, hash_algorithm):
    """Verify an X.509 signature (RSA PKCS#1 v1.5, ECDSA, Ed25519 or Ed448)."""
    try:
        if isinstance(public_key, rsa.RSAPublicKey):
            public_key.verify(signature, data, padding.PKCS1v15(), hash_algorithm)
        elif isinstance(public_key, ec.EllipticCurvePublicKey):
            public_key.verify(signature, data, ec.ECDSA(hash_algorithm))
        elif isinstance(public_key, ed25519.Ed25519PublicKey | ed448.Ed448PublicKey):
            public_key.verify(signature, data)
        else:
            return False
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True
