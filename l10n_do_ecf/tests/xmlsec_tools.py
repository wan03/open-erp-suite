"""XML-DSig through libxmlsec1 (the `xmlsec` package), for the tests only.

R43 asks for an independent verifier. libxmlsec1 is the reference implementation of
XML-DSig, and it shares no code with the module's signer. The verifying key is always
loaded from a test certificate the test holds, never from the document's KeyInfo,
so a document signed with any other key fails (issue #11).

`sign` signs the way a third party would (fake buyers, fake seeds): with xmlsec's own
template, which keeps xmlsec's line breaks, so that the module's verifier (R65, R69,
R70) is tested against a document it did not produce.
"""

import xmlsec
from cryptography.hazmat.primitives import serialization
from lxml import etree

XML_DECLARATION = b'<?xml version="1.0" encoding="utf-8"?>'


def _pem(certificate):
    return certificate.public_bytes(serialization.Encoding.PEM)


def verify(data, certificate):
    """Return True when the enveloped signature of `data` verifies with the public
    key of `certificate` (a cryptography x509 certificate)."""
    try:
        root = etree.fromstring(data)
    except etree.XMLSyntaxError:
        return False
    signature = xmlsec.tree.find_node(root, xmlsec.constants.NodeSignature)
    if signature is None:
        return False
    context = xmlsec.SignatureContext()
    context.key = xmlsec.Key.from_memory(_pem(certificate), xmlsec.KeyFormat.CERT_PEM)
    try:
        context.verify(signature)
    except xmlsec.Error:
        return False
    return True


def verify_any(data, certificates):
    """True when `data` verifies with one of `certificates`."""
    return any(verify(data, certificate) for certificate in certificates)


def sign(root, key, certificate, prefix=None):
    """Sign `root` with xmlsec's template (R39 algorithms) and return the bytes.

    :param prefix: namespace prefix of the Signature (None: default namespace).
    """
    signature = xmlsec.template.create(
        root, xmlsec.Transform.C14N, xmlsec.Transform.RSA_SHA256, ns=prefix
    )
    root.append(signature)
    reference = xmlsec.template.add_reference(
        signature, xmlsec.Transform.SHA256, uri=""
    )
    xmlsec.template.add_transform(reference, xmlsec.Transform.ENVELOPED)
    xmlsec.template.add_x509_data(xmlsec.template.ensure_key_info(signature))
    signing_key = xmlsec.Key.from_memory(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
        xmlsec.KeyFormat.PEM,
    )
    signing_key.load_cert_from_memory(_pem(certificate), xmlsec.KeyFormat.CERT_PEM)
    context = xmlsec.SignatureContext()
    context.key = signing_key
    context.sign(signature)
    return XML_DECLARATION + etree.tostring(
        root, encoding="utf-8", xml_declaration=False
    )
