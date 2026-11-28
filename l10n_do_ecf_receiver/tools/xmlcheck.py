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
from cryptography.hazmat.primitives.asymmetric import rsa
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
    """The base64 texts of the X509Certificate elements of the signature."""
    return [
        "".join((node.text or "").split())
        for node in root.iter(f"{{{DS_NS}}}X509Certificate")
    ]


def keyinfo_certificate(root):
    """The single certificate carried in KeyInfo, or None."""
    texts = keyinfo_certificates(root)
    if len(texts) != 1:
        return None
    try:
        return x509.load_der_x509_certificate(base64.b64decode(texts[0]))
    except ValueError:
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

    :returns: (certificate, indentation_removed)
    :raises CheckError:
    """
    if len(keyinfo_certificates(root)) != 1:
        raise CheckError("KeyInfo must carry exactly one X509Certificate")
    indentation_removed = False
    try:
        _root, certificate = xmldsig.verify(root, allow_c14n_transform=True)
    except xmldsig.SignatureError as error:
        # R13: the algorithm checks do not depend on whitespace, so a document
        # that verifies once its indentation is removed failed on the digest or
        # the signature value only.
        try:
            _root, certificate = xmldsig.verify(
                strip_indentation(root), allow_c14n_transform=True
            )
        except xmldsig.SignatureError:
            raise CheckError(f"signature: {error}") from error
        indentation_removed = True
    public_key = certificate.public_key()
    if not isinstance(public_key, rsa.RSAPublicKey):
        raise CheckError("the signing key is not an RSA key")
    if public_key.key_size < MIN_RSA_BITS:
        raise CheckError(f"the RSA key has only {public_key.key_size} bits")
    signed_at = parse_signing_time(text(root, "FechaHoraFirma"))
    valid_from, valid_to = certificate_validity(certificate)
    if not valid_from <= signed_at <= valid_to:
        raise CheckError(
            "FechaHoraFirma is outside the certificate's validity "
            f"({valid_from} - {valid_to})"
        )
    return certificate, indentation_removed
