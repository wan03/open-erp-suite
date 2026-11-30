"""Enveloped XML-DSig as DGII requires it (spec R39-R44, R65, R69, R70).

Algorithms: inclusive C14N 1.0 without comments, RSA-SHA256, SHA-256 digest, one
Reference with URI="" and the enveloped-signature transform, and the signing
certificate in KeyInfo/X509Data/X509Certificate. The approach (lxml C14N plus the
`certificate` module's `_sign`) follows the pattern of Odoo Community's
l10n_es_edi_facturae; the code is our own.

`SignedInfo` is canonicalised as a standalone copy that carries every namespace in
scope (`c14n_subtree`). lxml's own C14N of an element inside a larger document writes
stray `xmlns=""` on some descendants, which standard verifiers (libxmlsec1) do not do,
so a signature computed over it does not verify anywhere else (issue #11).
"""

import base64
import copy
import hashlib

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.x509.oid import NameOID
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


XML_NS = "http://www.w3.org/XML/1998/namespace"


def c14n(element):
    """Inclusive C14N 1.0 without comments of a whole document (its root element)."""
    return etree.tostring(element, method="c14n", exclusive=False, with_comments=False)


def c14n_subtree(element):
    """Inclusive C14N 1.0 without comments of the subtree rooted at `element`.

    As C14N 1.0 requires for a document subset, the apex element carries every
    namespace in scope and the `xml:*` attributes it inherits from its ancestors.
    The subtree is copied into a document of its own, so that lxml canonicalises a
    whole document, which it does correctly.
    """
    attributes = {}
    for ancestor in reversed(list(element.iterancestors())):
        for key, value in ancestor.attrib.items():
            if etree.QName(key).namespace == XML_NS:
                attributes[key] = value
    attributes.update(element.attrib)
    apex = etree.Element(element.tag, attrib=attributes, nsmap=dict(element.nsmap))
    apex.text = element.text
    for child in element:
        apex.append(copy.deepcopy(child))
    return c14n(apex)


def _document_digest(root):
    """Digest of the whole document without its Signature (enveloped transform)."""
    document = copy.deepcopy(root)
    for signature in document.findall(_ds("Signature")):
        # The enveloped transform removes the element only, not the text after it.
        tail = signature.tail
        previous = signature.getprevious()
        document.remove(signature)
        if tail:
            if previous is not None:
                previous.tail = (previous.tail or "") + tail
            else:
                document.text = (document.text or "") + tail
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

    signature_value = sign_function(c14n_subtree(signed_info))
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


def verify(data, allow_c14n_transform=False):
    """Verify an enveloped signature; return (root, x509 certificate).

    Checks the algorithms of R39, the digest of the document and the signature
    value against the certificates carried in KeyInfo; the one whose key verifies
    is returned (R70a: the others may be its CA certificates). Raises
    SignatureError.

    :param allow_c14n_transform: also accept an explicit inclusive C14N transform
        after the enveloped-signature transform (received e-CF, receiver spec R12).
        Its output is the same octets as the default canonicalisation, so the
        digest is computed the same way.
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
    allowed = [[ENVELOPED_TRANSFORM]]
    if allow_c14n_transform:
        allowed.append([ENVELOPED_TRANSFORM, C14N_ALGORITHM])
    if [t.get("Algorithm") for t in transforms] not in allowed:
        raise SignatureError("Only the enveloped-signature transform is accepted")
    _expect_algorithm(reference, "DigestMethod", DIGEST_ALGORITHM)
    digest_value = (reference.findtext(_ds("DigestValue")) or "").strip()
    if digest_value != _document_digest(root):
        raise SignatureError("The digest does not match the document")

    certificates = _key_info_certificates(signature)
    try:
        signature_value = base64.b64decode(
            "".join((signature.findtext(_ds("SignatureValue")) or "").split())
        )
    except (ValueError, TypeError) as error:
        raise SignatureError("The signature value does not verify") from error
    signed_info_c14n = c14n_subtree(signed_info)
    # R70a: KeyInfo may also carry the signer's CA certificates; the signer is the
    # certificate whose key verifies the signature.
    for certificate in certificates:
        try:
            certificate.public_key().verify(
                signature_value,
                signed_info_c14n,
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
        except (InvalidSignature, ValueError, TypeError, AttributeError):
            continue
        return root, certificate
    raise SignatureError("The signature value does not verify")


def _key_info_certificates(signature):
    """Every certificate of KeyInfo/X509Data, in document order."""
    texts = signature.findall(
        f"{_ds('KeyInfo')}/{_ds('X509Data')}/{_ds('X509Certificate')}"
    )
    if not texts or not all((node.text or "").strip() for node in texts):
        raise SignatureError("The signing certificate is missing")
    try:
        return [
            x509.load_der_x509_certificate(base64.b64decode("".join(node.text.split())))
            for node in texts
        ]
    except (ValueError, TypeError) as error:
        raise SignatureError("A KeyInfo certificate cannot be read") from error


def chain_certificates(root, signer):
    """R70a: the certificates of the signature's KeyInfo other than `signer` (the
    untrusted intermediates offered to build the signer's certification path)."""
    signature = root.find(_ds("Signature"))
    if signature is None:
        return []
    try:
        certificates = _key_info_certificates(signature)
    except SignatureError:
        return []
    return [c for c in certificates if c != signer]


def certificate_fingerprint(certificate):
    """R70a: upper-case hexadecimal SHA-256 of the certificate (DER)."""
    return certificate.fingerprint(hashes.SHA256()).hex().upper()


def certificate_serial(certificate):
    """R4, R70a: the subject serialNumber attribute, or an empty string."""
    attributes = certificate.subject.get_attributes_for_oid(NameOID.SERIAL_NUMBER)
    return attributes[0].value.strip() if attributes else ""


def certificate_subject(certificate):
    return certificate.subject.rfc4514_string()


def security_code(signature_value):
    """R42: the first six characters of SignatureValue, unchanged."""
    return (signature_value or "")[:6]
