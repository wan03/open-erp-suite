"""The test CA of specs/l10n_do_ecf_revocation.md (shared setup) and a fake HTTP
server for its CRLs (RV25).

Everything is generated at test time with the `cryptography` package (RV26), every
value is fictional, and every host is under the reserved `.test` top-level domain
(RFC 6761). Nothing here talks to a network.
"""

import datetime as dt
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID

from .fake_dgii import connection_refused, make_response

ROOT_DP = ("http://crl1.ca.test/root.crl", "http://crl2.ca.test/root.crl")
ISSUING_DP = ("http://crl1.ca.test/issuing.crl", "http://crl2.ca.test/issuing.crl")
USAGE_FLAGS = (
    "digital_signature",
    "content_commitment",
    "key_encipherment",
    "data_encipherment",
    "key_agreement",
    "key_cert_sign",
    "crl_sign",
)


def name(common_name, serial_number=None):
    attributes = [x509.NameAttribute(NameOID.COMMON_NAME, common_name)]
    if serial_number is not None:
        attributes.append(x509.NameAttribute(NameOID.SERIAL_NUMBER, serial_number))
    return x509.Name(attributes)


def certificate(
    subject,
    issuer=None,
    key=None,
    serial=None,
    ca=False,
    path_length=None,
    usage=None,
    not_before=dt.datetime(2026, 1, 1),
    not_after=dt.datetime(2036, 1, 1),
    distribution_points=(),
):
    """(key, certificate). `issuer` is (key, certificate), self-signed when None;
    `usage` the keyUsage flags (None: no extension); `distribution_points` a list
    of URL lists, one per distribution point."""
    key = key or rsa.generate_private_key(public_exponent=65537, key_size=2048)
    issuer_key, issuer_certificate = issuer or (key, None)
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer_certificate.subject if issuer_certificate else subject)
        .public_key(key.public_key())
        .serial_number(serial or x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(
            x509.BasicConstraints(ca=ca, path_length=path_length if ca else None),
            critical=True,
        )
    )
    if usage is not None:
        flags = {flag: flag in usage for flag in USAGE_FLAGS}
        builder = builder.add_extension(
            x509.KeyUsage(**flags, encipher_only=False, decipher_only=False),
            critical=True,
        )
    if distribution_points:
        builder = builder.add_extension(
            x509.CRLDistributionPoints(
                [
                    x509.DistributionPoint(
                        full_name=[x509.UniformResourceIdentifier(u) for u in urls],
                        relative_name=None,
                        reasons=None,
                        crl_issuer=None,
                    )
                    for urls in distribution_points
                ]
            ),
            critical=False,
        )
    return key, builder.sign(issuer_key, hashes.SHA256())


def crl(
    issuer,
    this_update,
    next_update,
    number=None,
    revoked=(),
    issuer_name=None,
    sign_key=None,
    delta=None,
    pem=False,
):
    """The bytes of a CRL issued by `issuer` (key, certificate).

    :param revoked: (serial, revocation date, ReasonFlags or None) tuples.
    :param issuer_name: another issuer name (default: the issuer's subject).
    :param sign_key: another signing key (default: the issuer's key).
    :param delta: the base CRL number for a Delta CRL Indicator.
    """
    key, issuer_certificate = issuer
    builder = (
        x509.CertificateRevocationListBuilder()
        .issuer_name(issuer_name or issuer_certificate.subject)
        .last_update(this_update)
        .next_update(next_update)
    )
    if number is not None:
        builder = builder.add_extension(x509.CRLNumber(number), critical=False)
    if delta is not None:
        builder = builder.add_extension(x509.DeltaCRLIndicator(delta), critical=True)
    for serial, revoked_at, reason in revoked:
        entry = (
            x509.RevokedCertificateBuilder()
            .serial_number(serial)
            .revocation_date(revoked_at)
        )
        if reason is not None:
            entry = entry.add_extension(x509.CRLReason(reason), critical=False)
        builder = builder.add_revoked_certificate(entry.build())
    signed = builder.sign(sign_key or key, hashes.SHA256())
    encoding = serialization.Encoding.PEM if pem else serialization.Encoding.DER
    return signed.public_bytes(encoding)


# ----------------------------------------------------------------------
# A CRL without nextUpdate (TV10 (f)). The library's builder always writes one,
# so the test removes it from the DER and signs the result again.
# ----------------------------------------------------------------------


def _tlv(data, offset):
    """(tag, start of the value, end of the element) of the DER element at
    `offset`."""
    tag, length = data[offset], data[offset + 1]
    start = offset + 2
    if length & 0x80:
        count = length & 0x7F
        length = int.from_bytes(data[start : start + count], "big")
        start += count
    return tag, start, start + length


def _children(data):
    _tag, start, end = _tlv(data, 0)
    children, offset = [], start
    while offset < end:
        tag, _start, stop = _tlv(data, offset)
        children.append((tag, data[offset:stop]))
        offset = stop
    return children


def _encode(tag, value):
    if len(value) < 0x80:
        return bytes([tag, len(value)]) + value
    size = len(value).to_bytes((len(value).bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + value


def crl_without_next_update(der, key):
    """`der` (a CRL signed with RSA and SHA-256 by `key`) with its nextUpdate
    removed and signed again."""
    outer = _children(der)
    tbs = _children(outer[0][1])
    # version, signature, issuer, thisUpdate, nextUpdate (UTCTime or GeneralizedTime)
    assert tbs[4][0] in (0x17, 0x18), "the CRL has no nextUpdate to remove"
    del tbs[4]
    new_tbs = _encode(0x30, b"".join(element for _tag, element in tbs))
    signature = key.sign(new_tbs, padding.PKCS1v15(), hashes.SHA256())
    return _encode(0x30, new_tbs + outer[1][1] + _encode(0x03, b"\x00" + signature))


# ----------------------------------------------------------------------
# The fake HTTP server (RV25)
# ----------------------------------------------------------------------


def is_test_host(url):
    return (urlsplit(url).hostname or "").endswith(".test")


class FakeCrlServer:
    """Serves bodies at URLs of `.test` hosts, as a CA's web server would."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.files = {}  # url -> (status, body, headers)
        self.refused = set()  # host names that refuse connections
        self.calls = []

    def serve(self, urls, body, status=200, headers=None):
        for url in [urls] if isinstance(urls, str) else urls:
            self.files[url] = (status, body, dict(headers or {}))

    def redirect(self, url, location, status=301):
        self.files[url] = (status, b"", {"Location": location})

    def refuse(self, *hosts):
        self.refused.update(hosts)

    def handle(self, request):
        self.calls.append(request.url)
        host = urlsplit(request.url).hostname
        if host in self.refused:
            raise connection_refused(request.url)
        status, body, headers = self.files.get(request.url, (404, b"Not found", {}))
        response = make_response(request, status, body, "application/pkix-crl")
        response.headers.update(headers)
        # The body is in memory: let iter_content() and close() work without a
        # socket, as for a fully read response.
        response._content_consumed = True
        return response
