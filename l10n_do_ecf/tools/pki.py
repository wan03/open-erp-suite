"""Certification paths of buyer-response signers (spec R70a).

A subject serialNumber proves nothing by itself: anyone can make a self-signed
certificate that carries any value. So the serialNumber of a buyer response's signer
counts only when the certificate chains, valid at the signing time, to one of the
certification-authority roots the database trusts.

The path is built and checked by OpenSSL (`X509_verify_cert`, through pyOpenSSL), from
the signer's certificate, the other certificates of the signature's KeyInfo (untrusted
intermediates) and the configured roots. OpenSSL checks every signature of the path,
the validity period of every certificate at the given time, that every issuer is a CA,
and path-length limits. `cryptography`'s own `x509.verification` cannot be used: the
version Odoo 19.0 pins (3.4.8, or 42 on Python 3.12) has no client verifier.
"""

import datetime

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from OpenSSL import crypto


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


def is_ca_root(certificate):
    """True when `certificate` is self-issued and marked as a CA (basicConstraints)."""
    if certificate.subject != certificate.issuer:
        return False
    try:
        constraints = certificate.extensions.get_extension_for_class(
            x509.BasicConstraints
        ).value
    except x509.ExtensionNotFound:
        return False
    return constraints.ca


def _openssl(certificate):
    return crypto.X509.from_cryptography(certificate)


def chain_error(certificate, intermediates, roots, at):
    """Why `certificate` does not chain to one of `roots` at `at`, or None if it does.

    :param certificate: the signer's certificate (cryptography x509).
    :param intermediates: other certificates offered by the signer; untrusted.
    :param roots: trusted root certificates.
    :param at: naive UTC datetime at which every certificate must be valid.
    """
    if not roots:
        return "no trusted certification authority is configured"
    if not isinstance(at, datetime.datetime):
        return "no signing time"
    try:
        store = crypto.X509Store()
        seen = set()
        for root in roots:
            key = root.fingerprint(hashes.SHA256())
            if key not in seen:
                seen.add(key)
                store.add_cert(_openssl(root))
        # pyOpenSSL reads the time with calendar.timegm(): naive UTC, as Odoo
        # stores it.
        store.set_time(at)
        context = crypto.X509StoreContext(
            store, _openssl(certificate), [_openssl(c) for c in intermediates]
        )
        context.verify_certificate()
    except crypto.X509StoreContextError as error:
        return str(error)
    except (crypto.Error, ValueError, TypeError) as error:
        # A certificate OpenSSL cannot use proves nothing either.
        return f"{type(error).__name__}: {error}"
    return None
