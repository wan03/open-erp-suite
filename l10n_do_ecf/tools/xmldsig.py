"""Enveloped XML-DSig as DGII requires it (spec R39-R44, R65, R69, R70).

Algorithms: inclusive C14N 1.0 without comments, RSA-SHA256, SHA-256 digest, one
Reference with URI="" and the enveloped-signature transform, and the signing
certificate in KeyInfo/X509Data/X509Certificate. The approach (lxml C14N plus the
`certificate` module's `_sign`) follows the pattern of Odoo Community's
l10n_es_edi_facturae; the code is our own.
"""

import base64
import copy
import hashlib

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from lxml import etree

from . import xmltools

DS_NS = "http://www.w3.org/2000/09/xmldsig#"
C14N_ALGORITHM = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
SIGNATURE_ALGORITHM = "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256"
DIGEST_ALGORITHM = "http://www.w3.org/2001/04/xmlenc#sha256"
ENVELOPED_TRANSFORM = "http://www.w3.org/2000/09/xmldsig#enveloped-signature"


class SignatureError(Exception):
    """Raised when a signature is missing, malformed or does not verify."""


def _ds(tag):
    return f"{{{DS_NS}}}{tag}"


def c14n(element):
    return etree.tostring(element, method="c14n", exclusive=False, with_comments=False)


def _document_digest(root):
    """Digest of the whole document without its Signature (enveloped transform)."""
    document = copy.deepcopy(root)
    for signature in document.findall(_ds("Signature")):
        document.remove(signature)
    return base64.b64encode(hashlib.sha256(c14n(document)).digest()).decode()


def _sub(parent, tag, text=None, **attributes):
    element = etree.SubElement(parent, _ds(tag), attributes)
    if text is not None:
        element.text = text
    return element


def sign(root, sign_function, certificate_der_b64, before_digest=None):
    """Sign `root` in place and return the signed bytes.

    :param root: lxml element of the document (no namespace on the root).
    :param sign_function: callable(bytes) -> base64 signature bytes (RSA-SHA256).
    :param certificate_der_b64: the signing certificate, base64 DER, one line.
    :param before_digest: optional callable(root) run right before the digest is
        computed, e.g. to set FechaHoraFirma (R41).
    :returns: (signed bytes, SignatureValue text)
    """
    xmltools.strip_insignificant(root)
    for old in root.findall(_ds("Signature")):
        root.remove(old)
    if before_digest:
        before_digest(root)
    digest = _document_digest(root)

    signature = etree.SubElement(root, _ds("Signature"), nsmap={None: DS_NS})
    signed_info = _sub(signature, "SignedInfo")
    _sub(signed_info, "CanonicalizationMethod", Algorithm=C14N_ALGORITHM)
    _sub(signed_info, "SignatureMethod", Algorithm=SIGNATURE_ALGORITHM)
    reference = _sub(signed_info, "Reference", URI="")
    transforms = _sub(reference, "Transforms")
    _sub(transforms, "Transform", Algorithm=ENVELOPED_TRANSFORM)
    _sub(reference, "DigestMethod", Algorithm=DIGEST_ALGORITHM)
    _sub(reference, "DigestValue", digest)

    signature_value = sign_function(c14n(signed_info))
    if isinstance(signature_value, bytes):
        signature_value = signature_value.decode()
    signature_value = "".join(signature_value.split())
    _sub(signature, "SignatureValue", signature_value)
    key_info = _sub(signature, "KeyInfo")
    x509_data = _sub(key_info, "X509Data")
    if isinstance(certificate_der_b64, bytes):
        certificate_der_b64 = certificate_der_b64.decode()
    _sub(x509_data, "X509Certificate", "".join(certificate_der_b64.split()))
    return xmltools.serialize(root), signature_value


def _expect_algorithm(parent, tag, expected):
    node = parent.find(_ds(tag))
    if node is None or node.get("Algorithm") != expected:
        raise SignatureError(f"Unexpected or missing {tag}")


def verify(data):
    """Verify an enveloped signature; return (root, x509 certificate).

    Checks the algorithms of R39, the digest of the document and the signature
    value against the certificate carried in KeyInfo. Raises SignatureError.
    """
    try:
        root = data if isinstance(data, etree._Element) else xmltools.parse(data)
    except etree.XMLSyntaxError as error:
        raise SignatureError(f"The XML cannot be parsed: {error}") from error
    signatures = root.findall(_ds("Signature"))
    if len(signatures) != 1 or root[-1] is not signatures[0]:
        raise SignatureError("Exactly one Signature must be the last child of the root")
    signature = signatures[0]
    signed_info = signature.find(_ds("SignedInfo"))
    if signed_info is None:
        raise SignatureError("SignedInfo is missing")
    _expect_algorithm(signed_info, "CanonicalizationMethod", C14N_ALGORITHM)
    _expect_algorithm(signed_info, "SignatureMethod", SIGNATURE_ALGORITHM)
    references = signed_info.findall(_ds("Reference"))
    if len(references) != 1 or references[0].get("URI") != "":
        raise SignatureError('Exactly one Reference with URI="" is expected')
    reference = references[0]
    transforms = reference.findall(f"{_ds('Transforms')}/{_ds('Transform')}")
    if [t.get("Algorithm") for t in transforms] != [ENVELOPED_TRANSFORM]:
        raise SignatureError("Only the enveloped-signature transform is accepted")
    _expect_algorithm(reference, "DigestMethod", DIGEST_ALGORITHM)
    digest_value = (reference.findtext(_ds("DigestValue")) or "").strip()
    if digest_value != _document_digest(root):
        raise SignatureError("The digest does not match the document")

    certificate_text = signature.findtext(
        f"{_ds('KeyInfo')}/{_ds('X509Data')}/{_ds('X509Certificate')}"
    )
    if not certificate_text:
        raise SignatureError("The signing certificate is missing")
    try:
        certificate = x509.load_der_x509_certificate(
            base64.b64decode("".join(certificate_text.split()))
        )
        signature_value = base64.b64decode(
            "".join((signature.findtext(_ds("SignatureValue")) or "").split())
        )
        certificate.public_key().verify(
            signature_value, c14n(signed_info), padding.PKCS1v15(), hashes.SHA256()
        )
    except (InvalidSignature, ValueError, TypeError) as error:
        raise SignatureError("The signature value does not verify") from error
    return root, certificate


def security_code(signature_value):
    """R42: the first six characters of SignatureValue, unchanged."""
    return (signature_value or "")[:6]
