"""Fictional incoming e-CF for the tests (spec R63, Acceptance tests).

Every value is fictional: the RNCs pass the Dominican check-digit rule and were made
up for the spec. Documents are built here from Python values, ordered by the issuer
module's XSD walker, and signed at test time by libxmlsec1 (the `xmlsec` package,
independent of the module's own code) with self-signed certificates made by the
issuer module's test script. Each fixture is validated against the shipped XSD of its
type before it is used, unless a test asks for a deliberately invalid one.
"""

import base64
import copy

import xmlsec
from cryptography.hazmat.primitives import serialization
from lxml import etree

from odoo.addons.l10n_do_ecf.tools import xmltools

COMPANY_RNC = "199009012"
SUPPLIER_RNC = "199009029"
OTHER_COMPANY_RNC = "199009037"
UNKNOWN_RNC = "199009045"
F31_ENCF = "E310000000101"
XML_DECLARATION = b'<?xml version="1.0" encoding="utf-8"?>'
DS_NS = "http://www.w3.org/2000/09/xmldsig#"


def item(number, indicator, name, kind, quantity, price, amount, **extra):
    values = {
        "NumeroLinea": str(number),
        "IndicadorFacturacion": indicator,
        "NombreItem": name,
        "IndicadorBienoServicio": kind,
        "CantidadItem": quantity,
        "PrecioUnitarioItem": price,
        "MontoItem": amount,
    }
    values.update(extra)
    return values


def f31():
    """The spec's base fixture F31 (Acceptance tests, common data)."""
    return {
        "Encabezado": {
            "Version": "1.0",
            "IdDoc": {
                "TipoeCF": "31",
                "eNCF": F31_ENCF,
                "FechaVencimientoSecuencia": "31-12-2027",
                "IndicadorMontoGravado": "0",
                "TipoIngresos": "01",
                "TipoPago": "1",
            },
            "Emisor": {
                "RNCEmisor": SUPPLIER_RNC,
                "RazonSocialEmisor": "Suministros Ficticios SRL",
                "DireccionEmisor": "Calle Ficticia 2, Santo Domingo",
                "CorreoEmisor": "ventas@suministros-ficticios.example",
                "FechaEmision": "10-11-2026",
            },
            "Comprador": {
                "RNCComprador": COMPANY_RNC,
                "RazonSocialComprador": "Receptora Ficticia SRL",
            },
            "Totales": {
                "MontoGravadoTotal": "2500.00",
                "MontoGravadoI1": "2500.00",
                "MontoExento": "1000.00",
                "ITBIS1": "18",
                "TotalITBIS": "450.00",
                "TotalITBIS1": "450.00",
                "MontoTotal": "3950.00",
            },
        },
        "DetallesItems": {
            "Item": [
                item(1, "1", "Resma de papel", "1", "10", "250.00", "2500.00"),
                item(2, "4", "Mantenimiento", "2", "1", "1000.00", "1000.00"),
            ]
        },
        "FechaHoraFirma": "10-11-2026 10:00:00",
    }


def note(type_code, encf, reference_encf, code, total="3950.00"):
    """A credit (34) or debit (33) note on F31's supplier (R44)."""
    values = f31()
    values["Encabezado"]["IdDoc"].update({"TipoeCF": type_code, "eNCF": encf})
    if type_code == "34":
        del values["Encabezado"]["IdDoc"]["FechaVencimientoSecuencia"]
        values["Encabezado"]["IdDoc"]["IndicadorNotaCredito"] = "0"
    values["Encabezado"]["Totales"]["MontoTotal"] = total
    values["InformacionReferencia"] = {
        "NCFModificado": reference_encf,
        "FechaNCFModificado": "10-11-2026",
        "CodigoModificacion": code,
    }
    return values


def build(values):
    """The unsigned document, in the order of its type's XSD."""
    type_code = values["Encabezado"]["IdDoc"]["TipoeCF"]
    key = type_code if type_code in ("31", "32", "33", "34", "44", "45", "46") else "31"
    return xmltools.build_document(key, copy.deepcopy(values))


def _strip_whitespace(element):
    for node in element.iter():
        if len(node) and node.text is not None and not node.text.strip():
            node.text = None
        if node.tail is not None and not node.tail.strip():
            node.tail = None


def _private_pem(key):
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def sign_root(
    root,
    key,
    certificate,
    method=None,
    compact=True,
    c14n_transform=False,
):
    """Sign `root` with libxmlsec1 the way a supplier would (R39 algorithms
    unless `method` says otherwise) and return the bytes.

    :param compact: no whitespace in the Signature (a compact signer).
    :param c14n_transform: add the C14N transform after the enveloped one.
    """
    signature = xmlsec.template.create(
        root, xmlsec.Transform.C14N, method or xmlsec.Transform.RSA_SHA256
    )
    root.append(signature)
    reference = xmlsec.template.add_reference(
        signature, xmlsec.Transform.SHA256, uri=""
    )
    xmlsec.template.add_transform(reference, xmlsec.Transform.ENVELOPED)
    if c14n_transform:
        xmlsec.template.add_transform(reference, xmlsec.Transform.C14N)
    xmlsec.template.add_x509_data(xmlsec.template.ensure_key_info(signature))
    if compact:
        _strip_whitespace(signature)
    signing_key = xmlsec.Key.from_memory(_private_pem(key), xmlsec.KeyFormat.PEM)
    signing_key.load_cert_from_memory(
        certificate.public_bytes(serialization.Encoding.PEM),
        xmlsec.KeyFormat.CERT_PEM,
    )
    context = xmlsec.SignatureContext()
    context.key = signing_key
    context.sign(signature)
    return XML_DECLARATION + etree.tostring(root, encoding="utf-8")


def sign(values, key, certificate, check_xsd=True, **options):
    """Build and sign a fixture; by default it must validate against the shipped
    XSD of its type (R63)."""
    data = sign_root(build(values), key, certificate, **options)
    if check_xsd:
        root = etree.fromstring(data)
        errors = xmltools.validate(root, values["Encabezado"]["IdDoc"]["TipoeCF"])
        assert not errors, f"R63: the fixture does not validate: {errors}"
    return data


def reindent(data, crlf=True):
    """R13: what many issuers do after signing: indent the XML."""
    root = etree.fromstring(data)
    etree.indent(root, space="  ")
    text = XML_DECLARATION + b"\n" + etree.tostring(root, encoding="utf-8")
    if crlf:
        text = text.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return text


def der_b64(certificate):
    """The base64 text of a certificate, as KeyInfo carries it."""
    return base64.b64encode(certificate.public_bytes(serialization.Encoding.DER))


def with_keyinfo(data, before=(), after=(), drop_signer=False):
    """R12 check 4: the signed `data` with other X509Certificate values in its
    KeyInfo (base64 texts or certificates), before or after the signer's.
    KeyInfo is outside the signed Reference, so any sender can change it after
    signing, as suppliers that add their chain do.

    :param drop_signer: leave the signer's own certificate out.
    """
    root = etree.fromstring(data)
    signer = root.find(f".//{{{DS_NS}}}X509Certificate")
    for value in before:
        node = etree.Element(signer.tag)
        node.text = value if isinstance(value, str) else der_b64(value).decode()
        signer.addprevious(node)
    anchor = signer
    for value in after:
        node = etree.Element(signer.tag)
        node.text = value if isinstance(value, str) else der_b64(value).decode()
        anchor.addnext(node)
        anchor = node
    if drop_signer:
        signer.getparent().remove(signer)
    return XML_DECLARATION + etree.tostring(root, encoding="utf-8")
