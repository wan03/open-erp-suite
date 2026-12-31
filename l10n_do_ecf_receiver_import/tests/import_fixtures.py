"""Fixtures of the import tests, made at test time (spec R55).

e-CF documents are the receiver's fixtures (`l10n_do_ecf_receiver.tests.fixtures`),
signed at test time with self-signed test certificates and validated against the
shipped XSD of their type. This script adds what the import needs: a minimal
one-page PDF written here, a PDF carrying an embedded file (Community's own PDF
writer), ZIP archives built with `zipfile` (including hostile ones), and e-mails
built as MIME messages. Every name, RNC and amount is fictional.
"""

import copy
import io
import struct
import zipfile
from email.message import EmailMessage

from odoo.tools.pdf import OdooPdfFileReader, OdooPdfFileWriter

from odoo.addons.l10n_do_ecf_receiver.tests import fixtures

F31_NAME = f"{fixtures.SUPPLIER_RNC}{fixtures.F31_ENCF}.xml"
P31_NAME = f"{fixtures.SUPPLIER_RNC}{fixtures.F31_ENCF}.pdf"
SUPPLIER_EMAIL = "ventas@suministros.example"
ALIAS = "facturas"
ALIAS_DOMAIN = "receptora.example"
OTHER_XML = b"<Factura><Total>10</Total></Factura>"
MIB = 1024 * 1024


def minimal_pdf(text=b"Factura ficticia"):
    """A one-page PDF, written byte by byte (no library)."""
    stream = b"BT /F1 12 Tf 72 720 Td (" + text + b") Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref)
    )
    return out.getvalue()


def pdf_with_embedded(name, data):
    """R11: a PDF with an e-CF XML embedded in it."""
    reader = OdooPdfFileReader(io.BytesIO(minimal_pdf()), strict=False)
    writer = OdooPdfFileWriter()
    writer.appendPagesFromReader(reader)
    writer.add_attachment(name, data, subtype="text/xml")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def make_zip(members, method=zipfile.ZIP_DEFLATED):
    """A ZIP of (name, bytes) members, in memory."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", method) as archive:
        for name, data in members:
            archive.writestr(name, data)
    return out.getvalue()


def zip_of_spaces(name="a.xml", size=200 * MIB):
    """R42.3: a member that expands to `size` bytes of spaces; streamed so that
    the test never holds them."""
    out = io.BytesIO()
    chunk = b" " * MIB
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        with archive.open(name, "w", force_zip64=True) as member:
            for _i in range(size // MIB):
                member.write(chunk)
    return out.getvalue()


def zip_of_sizes(count, size, name="m%02d.xml"):
    """R42.4: `count` members of `size` bytes each (stored, then compressed)."""
    out = io.BytesIO()
    chunk = b" " * MIB
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for index in range(count):
            with archive.open(name % index, "w") as member:
                left = size
                while left:
                    part = chunk[: min(MIB, left)]
                    member.write(part)
                    left -= len(part)
    return out.getvalue()


def set_encryption_flag(data):
    """R42.5: the encryption flag set directly in the member headers (local
    header and central directory), as the spec's test 12(f) asks."""
    data = bytearray(data)
    for signature, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
        position = data.find(signature)
        while position != -1:
            (flags,) = struct.unpack_from("<H", data, position + offset)
            struct.pack_into("<H", data, position + offset, flags | 0x1)
            position = data.find(signature, position + 4)
    return bytes(data)


def with_values(values, **changes):
    """A copy of a fixture's values with Encabezado parts replaced."""
    values = copy.deepcopy(values)
    for path, value in changes.items():
        node = values
        parts = path.split("__")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        if value is None:
            node.pop(parts[-1], None)
        else:
            node[parts[-1]] = value
    return values


def f31(encf=fixtures.F31_ENCF):
    values = fixtures.f31()
    values["Encabezado"]["IdDoc"]["eNCF"] = encf
    return values


def f32():
    """Acceptance test 16: fixture F32."""
    values = fixtures.f31()
    values["Encabezado"]["IdDoc"].update({"TipoeCF": "32", "eNCF": "E320000000201"})
    values["Encabezado"]["Emisor"]["FechaEmision"] = "12-11-2026"
    values["Encabezado"]["Totales"] = {
        "MontoGravadoTotal": "1000.00",
        "MontoGravadoI1": "1000.00",
        "ITBIS1": "18",
        "TotalITBIS": "180.00",
        "TotalITBIS1": "180.00",
        "MontoTotal": "1180.00",
    }
    values["DetallesItems"] = {
        "Item": [
            fixtures.item(1, "1", "Resma de papel", "1", "1", "1000.00", "1000.00")
        ]
    }
    return values


def usd(code="USD", encf="E310000000301"):
    """Acceptance test 17: the receiver's USD document (receiver test 16)."""
    values = fixtures.f31()
    values["Encabezado"]["IdDoc"]["eNCF"] = encf
    values["Encabezado"]["Totales"] = {
        "MontoGravadoTotal": "6050.00",
        "MontoGravadoI1": "6050.00",
        "ITBIS1": "18",
        "TotalITBIS": "1089.00",
        "TotalITBIS1": "1089.00",
        "MontoTotal": "7139.00",
    }
    values["Encabezado"]["OtraMoneda"] = {
        "TipoMoneda": code,
        "TipoCambio": "60.5000",
        "MontoGravadoTotalOtraMoneda": "100.00",
        "MontoGravado1OtraMoneda": "100.00",
        "TotalITBISOtraMoneda": "18.00",
        "TotalITBIS1OtraMoneda": "18.00",
        "MontoTotalOtraMoneda": "118.00",
    }
    item = fixtures.item(1, "1", "Resma de papel", "1", "1", "6050.00", "6050.00")
    item["OtraMonedaDetalle"] = {
        "PrecioOtraMoneda": "100.00",
        "MontoItemOtraMoneda": "100.00",
    }
    values["DetallesItems"] = {"Item": [item]}
    return values


def email(attachments, sender=SUPPLIER_EMAIL, subject="Factura noviembre"):
    """R55: an e-mail to the purchase journal's alias, as MIME bytes."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = f"{ALIAS}@{ALIAS_DOMAIN}"
    message["Subject"] = subject
    message["Message-Id"] = (
        f"<{abs(hash((subject, sender, len(attachments))))}@ficticio>"
    )
    message.set_content("Adjunto la factura.")
    for name, data in attachments:
        if name.lower().endswith(".pdf"):
            maintype, subtype = "application", "pdf"
        elif name.lower().endswith(".xml"):
            maintype, subtype = "application", "xml"
        else:
            maintype, subtype = "application", "octet-stream"
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    return message.as_bytes()
