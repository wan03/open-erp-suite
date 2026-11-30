"""Checks of a received e-CF: parsing (R27), specification (R11) and signature
(R12, R13). Parsing and XML-DSig verification are the issuer module's
(`l10n_do_ecf.tools.xmltools.parse` and `xmldsig.verify`); this module adds what
reception needs on top of them.
"""

import base64
import copy
import re
from datetime import datetime, timedelta

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from lxml import etree

from odoo.addons.l10n_do_ecf.const import ENCF_RE, XSD_FILES
from odoo.addons.l10n_do_ecf.tools import xmldsig, xmltools

from ..const import RECEIVED_TYPES

DS_NS = xmldsig.DS_NS
RNC_RE = re.compile(r"^(\d{9}|\d{11})$")
ENCF_SHAPE_RE = re.compile(r"^[A-Za-z0-9]{13}$")
SIGNING_TIME_FORMAT = "%d-%m-%Y %H:%M:%S"
# Dominican time has no daylight saving (UTC-4), as in the issuer module (R27).
DO_UTC_OFFSET = timedelta(hours=4)
MIN_RSA_BITS = 2048
# R12 check 4 (our design): KeyInfo certificates read at most.
MAX_KEYINFO_CERTIFICATES = 10


class CheckError(Exception):
    """A failed check; `args[0]` is the internal reason (logged, never sent)."""


def parse_inbound(data):
    """R27: parse bytes from the network; refuse a DOCTYPE; drop comments.

    `xmltools.parse` resolves no entity, loads no DTD, uses no network and keeps
    `huge_tree` off. A DOCTYPE is refused before lxml even sees the document, so
    that an entity bomb costs nothing.
    """
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise CheckError("a DOCTYPE is not accepted")
    try:
        root = xmltools.parse(data)
    except (etree.XMLSyntaxError, ValueError) as error:
        raise CheckError(f"not well-formed XML: {error}") from error
    etree.strip_tags(root, etree.Comment)
    return root


def text(root, path):
    return (root.findtext(path) or "").strip()


def signature_elements(root):
    return list(root.iter(f"{{{DS_NS}}}Signature"))


def keyinfo_certificates(root):
    """R12 check 4: the certificates of the signature's KeyInfo, in document
    order (one or several X509Data elements). At most ten are read, and every
    one must parse as an X.509 certificate.

    :raises CheckError:
    """
    signature = root.find(f"{{{DS_NS}}}Signature")
    nodes = (
        signature.findall(
            f"{{{DS_NS}}}KeyInfo/{{{DS_NS}}}X509Data/{{{DS_NS}}}X509Certificate"
        )
        if signature is not None
        else []
    )
    if not nodes:
        raise CheckError("KeyInfo carries no X509Certificate")
    if len(nodes) > MAX_KEYINFO_CERTIFICATES:
        raise CheckError(
            f"KeyInfo carries {len(nodes)} certificates; at most "
            f"{MAX_KEYINFO_CERTIFICATES} are read"
        )
    certificates = []
    for node in nodes:
        try:
            der = base64.b64decode("".join((node.text or "").split()), validate=True)
            certificates.append(x509.load_der_x509_certificate(der))
        except (ValueError, TypeError) as error:
            raise CheckError("a KeyInfo certificate cannot be read") from error
    return certificates


def _verifies(certificate, signature_value, signed_info_c14n):
    try:
        certificate.public_key().verify(
            signature_value, signed_info_c14n, padding.PKCS1v15(), hashes.SHA256()
        )
    except (InvalidSignature, ValueError, TypeError, AttributeError):
        return False
    return True


def _valid_at(certificate, moment):
    valid_from, valid_to = certificate_validity(certificate)
    return valid_from <= moment <= valid_to


def _signing_time(root):
    try:
        return parse_signing_time(text(root, "FechaHoraFirma"))
    except ValueError:
        return None


def find_signer(root):
    """R12 check 4: the certificate of KeyInfo whose public key verifies
    SignatureValue over the canonical SignedInfo, trying them in document order.
    When several verify (a renewed certificate on the same key), the first that
    is valid at FechaHoraFirma (check 5); when none of them is, the first.

    :raises CheckError: when no certificate verifies.
    """
    certificates = keyinfo_certificates(root)
    signature = root.find(f"{{{DS_NS}}}Signature")
    signed_info = signature.find(f"{{{DS_NS}}}SignedInfo")
    if signed_info is None:
        raise CheckError("SignedInfo is missing")
    try:
        signature_value = base64.b64decode(
            "".join((signature.findtext(f"{{{DS_NS}}}SignatureValue") or "").split())
        )
    except (ValueError, TypeError) as error:
        raise CheckError("SignatureValue cannot be read") from error
    signed_info_c14n = xmldsig.c14n_subtree(signed_info)
    verifying = [
        certificate
        for certificate in certificates
        if _verifies(certificate, signature_value, signed_info_c14n)
    ]
    if not verifying:
        raise CheckError("no KeyInfo certificate verifies the SignatureValue")
    signed_at = _signing_time(root)
    if signed_at is not None:
        for certificate in verifying:
            if _valid_at(certificate, signed_at):
                return certificate
    return verifying[0]


def check_algorithms(root):
    """R12 check 1: the canonicalisation and signature methods DGII prescribes."""
    signature = root.find(f"{{{DS_NS}}}Signature")
    signed_info = (
        signature.find(f"{{{DS_NS}}}SignedInfo") if signature is not None else None
    )
    if signed_info is None:
        raise CheckError("SignedInfo is missing")
    for tag, expected in (
        ("CanonicalizationMethod", xmldsig.C14N_ALGORITHM),
        ("SignatureMethod", xmldsig.SIGNATURE_ALGORITHM),
    ):
        node = signed_info.find(f"{{{DS_NS}}}{tag}")
        if node is None or node.get("Algorithm") != expected:
            raise CheckError(f"unexpected or missing {tag}")


def authentication_signer(root):
    """R8 step 6: the document's signer, found with R12 checks 1 and 4 (and the
    retry of R13), or None when no signer can be found."""
    try:
        check_algorithms(root)
    except CheckError:
        return None
    for candidate in (root, strip_indentation(root)):
        try:
            return find_signer(candidate)
        except CheckError:
            continue
    return None


def certificate_validity(certificate):
    """(not before, not after) as naive UTC, whatever the cryptography version."""
    if hasattr(certificate, "not_valid_before_utc"):
        return (
            certificate.not_valid_before_utc.replace(tzinfo=None),
            certificate.not_valid_after_utc.replace(tzinfo=None),
        )
    return certificate.not_valid_before, certificate.not_valid_after


def parse_signing_time(value):
    """FechaHoraFirma (dd-MM-yyyy HH:mm:ss, Dominican time) as naive UTC."""
    return datetime.strptime(value, SIGNING_TIME_FORMAT) + DO_UTC_OFFSET


def check_signature_structure(root):
    """R11.4: exactly one ds:Signature, the last child of the root (code 2)."""
    signatures = signature_elements(root)
    if len(signatures) != 1 or root[-1] is not signatures[0]:
        raise CheckError("exactly one Signature must be the last child of the root")


def check_specification(root):
    """R10, R11.1-3 (code 1). Returns the type code."""
    type_code = text(root, "Encabezado/IdDoc/TipoeCF")
    if type_code not in RECEIVED_TYPES or type_code not in XSD_FILES:
        raise CheckError(f"type {type_code!r} is not accepted for reception")
    errors = xmltools.validate(root, type_code)
    if errors:
        raise CheckError("XSD: " + "; ".join(errors[:5]))
    encf = text(root, "Encabezado/IdDoc/eNCF")
    if not ENCF_RE.match(encf) or encf[1:3] != type_code:
        raise CheckError(f"e-NCF {encf} does not match TipoeCF {type_code}")
    try:
        parse_signing_time(text(root, "FechaHoraFirma"))
    except ValueError as error:
        raise CheckError("FechaHoraFirma is missing or malformed") from error
    return type_code


def strip_indentation(root):
    """R13: a copy without whitespace-only text nodes between elements. Text
    inside a value (an element without element children) is never touched."""
    stripped = copy.deepcopy(root)
    for element in stripped.iter():
        if not isinstance(element.tag, str) or not len(element):
            continue
        if element.text is not None and not element.text.strip():
            element.text = None
        for child in element:
            if child.tail is not None and not child.tail.strip():
                child.tail = None
    return stripped


def verify_signature(root):
    """R12, R13 (code 2 on any failure).

    :returns: (signer certificate, indentation_removed)
    :raises CheckError:
    """
    keyinfo_certificates(root)  # at most ten, all readable (check 4)
    indentation_removed = False
    verified = root
    try:
        xmldsig.verify(root, allow_c14n_transform=True)
    except xmldsig.SignatureError as error:
        # R13: the algorithm checks do not depend on whitespace, so a document
        # that verifies once its indentation is removed failed on the digest or
        # the signature value only.
        verified = strip_indentation(root)
        try:
            xmldsig.verify(verified, allow_c14n_transform=True)
        except xmldsig.SignatureError:
            raise CheckError(f"signature: {error}") from error
        indentation_removed = True
    # Checks 1-3 passed and some certificate verifies; choose the signer among
    # the certificates of KeyInfo (the others may be its chain).
    certificate = find_signer(verified)
    public_key = certificate.public_key()
    if not isinstance(public_key, rsa.RSAPublicKey):
        raise CheckError("the signing key is not an RSA key")
    if public_key.key_size < MIN_RSA_BITS:
        raise CheckError(f"the RSA key has only {public_key.key_size} bits")
    signed_at = parse_signing_time(text(root, "FechaHoraFirma"))
    if not _valid_at(certificate, signed_at):
        valid_from, valid_to = certificate_validity(certificate)
        raise CheckError(
            "FechaHoraFirma is outside the certificate's validity "
            f"({valid_from} - {valid_to})"
        )
    return certificate, indentation_removed
