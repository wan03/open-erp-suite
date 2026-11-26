"""An XML-DSig verifier written for the tests, independent of the module's code
(spec R43: xmlsec1 is not available in the CI image, so lxml C14N and
cryptography are used directly)."""

import base64
import copy
import hashlib

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from lxml import etree

DS = "{http://www.w3.org/2000/09/xmldsig#}"


def verify_enveloped(data):
    """Return True when the enveloped RSA-SHA256 signature of `data` verifies."""
    root = etree.fromstring(data)
    signature = root.find(f"{DS}Signature")
    signed_info = signature.find(f"{DS}SignedInfo")
    unsigned = copy.deepcopy(root)
    unsigned.remove(unsigned.find(f"{DS}Signature"))
    digest = base64.b64encode(
        hashlib.sha256(etree.tostring(unsigned, method="c14n")).digest()
    ).decode()
    if digest != signed_info.findtext(f"{DS}Reference/{DS}DigestValue"):
        return False
    cert = x509.load_der_x509_certificate(
        base64.b64decode(
            signature.findtext(f"{DS}KeyInfo/{DS}X509Data/{DS}X509Certificate")
        )
    )
    try:
        cert.public_key().verify(
            base64.b64decode(signature.findtext(f"{DS}SignatureValue")),
            etree.tostring(signed_info, method="c14n"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
    except Exception:  # pylint: disable=broad-except
        return False
    return True


def sign_with_key(root, key, certificate):
    """Sign a document as a third party would (fake buyers in the tests)."""
    ns = "http://www.w3.org/2000/09/xmldsig#"
    digest = base64.b64encode(
        hashlib.sha256(etree.tostring(root, method="c14n")).digest()
    )
    signature = etree.SubElement(root, f"{{{ns}}}Signature", nsmap={None: ns})
    signed_info = etree.SubElement(signature, f"{{{ns}}}SignedInfo")
    etree.SubElement(
        signed_info,
        f"{{{ns}}}CanonicalizationMethod",
        Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315",
    )
    etree.SubElement(
        signed_info,
        f"{{{ns}}}SignatureMethod",
        Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256",
    )
    reference = etree.SubElement(signed_info, f"{{{ns}}}Reference", URI="")
    transforms = etree.SubElement(reference, f"{{{ns}}}Transforms")
    etree.SubElement(
        transforms,
        f"{{{ns}}}Transform",
        Algorithm="http://www.w3.org/2000/09/xmldsig#enveloped-signature",
    )
    etree.SubElement(
        reference,
        f"{{{ns}}}DigestMethod",
        Algorithm="http://www.w3.org/2001/04/xmlenc#sha256",
    )
    etree.SubElement(reference, f"{{{ns}}}DigestValue").text = digest.decode()
    value = key.sign(
        etree.tostring(signed_info, method="c14n"), padding.PKCS1v15(), hashes.SHA256()
    )
    etree.SubElement(signature, f"{{{ns}}}SignatureValue").text = base64.b64encode(
        value
    ).decode()
    key_info = etree.SubElement(signature, f"{{{ns}}}KeyInfo")
    x509_data = etree.SubElement(key_info, f"{{{ns}}}X509Data")
    from cryptography.hazmat.primitives.serialization import Encoding

    etree.SubElement(x509_data, f"{{{ns}}}X509Certificate").text = base64.b64encode(
        certificate.public_bytes(Encoding.DER)
    ).decode()
    return b'<?xml version="1.0" encoding="utf-8"?>' + etree.tostring(root)
