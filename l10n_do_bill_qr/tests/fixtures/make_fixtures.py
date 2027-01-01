# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""QR fixtures of specs/l10n_do_bill_pdf_text.md, Appendix B (R72.2).

Generated at test time into a temporary directory; nothing binary is committed.
Usage: python make_fixtures.py <directory>

- text PDFs: reportlab, Helvetica 10 pt, A4, one line per text line;
- raster QR codes: `qrcode`, error correction M, a 300 x 300 pixel image placed at
  the bottom left, 25 x 25 mm;
- vector QR codes: reportlab's own QR widget (no image object in the PDF);
- the photo: Pillow.

The hostile files at the end (very large, truncated, malformed, a decompression bomb)
are our own additions for the finder's tests. All data are fictional.
"""

import io
import struct
import sys
import zlib
from pathlib import Path

import qrcode
from PIL import Image
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr as reportlab_qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

E31_QR_URL = (
    "https://ecf.dgii.gov.do/ecf/ConsultaTimbre?RncEmisor=199009029"
    "&RncComprador=199009012&ENCF=E310000000101&FechaEmision=10-11-2026"
    "&MontoTotal=3950.00&FechaFirma=10-11-2026%2009:15:00&CodigoSeguridad=Xy7%2BpQ"
)
E31_TESTENV_URL = E31_QR_URL.replace("/ecf/", "/testecf/")
QR_EVIL_URL = (
    "https://ecf.dgii.gov.do.evil.example/ecf/ConsultaTimbre?RncEmisor=199009029"
    "&ENCF=E310000000101&MontoTotal=1.00&CodigoSeguridad=AAAAAA"
)
PHOTO_E32_URL = (
    "https://fc.dgii.gov.do/ecf/ConsultaTimbreFC?RncEmisor=199009029"
    "&ENCF=E320000000201&MontoTotal=1180.00&CodigoSeguridad=Ab3dE9"
)

B01_HEAD = ["Suministros Ficticios SRL", "RNC: 1-99-00902-9"]
E31_LINES = B01_HEAD + [
    "FACTURA DE CRÉDITO FISCAL ELECTRÓNICA",
    "e-NCF: E310000000101",
    "Fecha: 10/11/2026",
    "Cliente: Compradora Ficticia SRL",
    "RNC Cliente: 199009012",
    "Resma de papel 10 x 250.00 2,500.00",
    "E Mantenimiento 1 x 1,000.00 1,000.00",
    "Subtotal gravado: RD$ 2,500.00",
    "Exento: RD$ 1,000.00",
    "ITBIS 18%: RD$ 450.00",
    "Total a pagar: RD$ 3,950.00",
]
E31_3960_LINES = E31_LINES[:-1] + ["Total a pagar: RD$ 3,960.00"]


def qr_image(text, pixels=300):
    """A raster QR code (error correction M) as a grayscale Pillow image."""
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4)
    code.add_data(text)
    code.make(fit=True)
    image = code.make_image(fill_color="black", back_color="white")
    image = getattr(image, "get_image", lambda: image)()
    return image.convert("L").resize((pixels, pixels), Image.NEAREST)


def _write_lines(pdf, lines):
    pdf.setFont("Helvetica", 10)
    y = A4[1] - 20 * mm
    for line in lines:
        pdf.drawString(20 * mm, y, line)
        y -= 14


def text_pdf(pages, pagesize=A4):
    """A PDF with one page per item of `pages`: (lines, raster QR text or None,
    vector QR text or None, QR pixels)."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=pagesize, invariant=1)
    for lines, raster, vector, pixels in pages:
        _write_lines(pdf, lines)
        if raster:
            pdf.drawImage(
                ImageReader(qr_image(raster, pixels)),
                20 * mm,
                20 * mm,
                25 * mm,
                25 * mm,
            )
        if vector:
            widget = reportlab_qr.QrCodeWidget(vector, barLevel="M")
            x0, y0, x1, y1 = widget.getBounds()
            size = 25 * mm
            drawing = Drawing(
                size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0]
            )
            drawing.add(widget)
            renderPDF.draw(drawing, pdf, 20 * mm, 20 * mm)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def form_pdf(lines, text):
    """A PDF whose raster QR code sits inside a form XObject (R31.1: images are
    also taken from forms)."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, invariant=1)
    _write_lines(pdf, lines)
    pdf.beginForm("qrblock")
    pdf.drawImage(ImageReader(qr_image(text)), 0, 0, 25 * mm, 25 * mm)
    pdf.endForm()
    pdf.saveState()
    pdf.translate(20 * mm, 20 * mm)
    pdf.doForm("qrblock")
    pdf.restoreState()
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def photo_e32():
    """PHOTO-E32: 1,200 x 1,600 PNG, light grey, a QR of about 400 x 400 pixels
    rotated by 7 degrees."""
    background = Image.new("L", (1200, 1600), 225)
    code = qr_image(PHOTO_E32_URL, 400).rotate(7, expand=True, fillcolor=225)
    background.paste(code, (380, 560))
    buffer = io.BytesIO()
    background.save(buffer, "PNG")
    return buffer.getvalue()


def _png_chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))


def huge_png(width=10000, height=5000):
    """A PNG whose header declares width x height pixels (50 megapixels by default)
    and whose pixel data is cut short: only the header may be read."""
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    pixels = zlib.compress(b"\x00" * 4096)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", pixels)
        + _png_chunk(b"IEND", b"")
    )


def huge_jpeg(width=8000, height=7000):
    """A small JPEG whose frame header is rewritten to declare width x height."""
    buffer = io.BytesIO()
    Image.new("L", (16, 16), 200).save(buffer, "JPEG")
    data = bytearray(buffer.getvalue())
    start = data.index(b"\xff\xc0")
    # SOF0: marker, length (2), precision (1), height (2), width (2)
    data[start + 5 : start + 9] = struct.pack(">HH", height, width)
    return bytes(data)


def raw_image_pdf(width, height, data):
    """A one-page PDF whose only resource is a grayscale image XObject declaring
    width x height pixels, with `data` as its (Flate-compressed) stream."""
    from pypdf import PdfWriter
    from pypdf.generic import (
        DictionaryObject,
        NameObject,
        NumberObject,
        StreamObject,
    )

    writer = PdfWriter()
    page = writer.add_blank_page(595, 842)
    image = StreamObject()
    image.set_data(data)
    image.update(
        {
            NameObject("/Type"): NameObject("/XObject"),
            NameObject("/Subtype"): NameObject("/Image"),
            NameObject("/Width"): NumberObject(width),
            NameObject("/Height"): NumberObject(height),
            NameObject("/ColorSpace"): NameObject("/DeviceGray"),
            NameObject("/BitsPerComponent"): NumberObject(8),
        }
    )
    image = image.flate_encode()
    reference = writer._add_object(image)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/XObject"): DictionaryObject({NameObject("/Im0"): reference})}
    )
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def encrypted(data, user_password):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    writer.encrypt(user_password=user_password, owner_password="propietario")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def build():
    """Every fixture, as a dict file name -> bytes."""
    e31_qr = text_pdf([(E31_LINES, E31_QR_URL, None, 300)])
    photo = photo_e32()
    files = {
        # Appendix B
        "e31-qr.pdf": e31_qr,
        "e31-vector.pdf": text_pdf([(E31_LINES, None, E31_QR_URL, 300)]),
        "e31-qr-3960.pdf": text_pdf([(E31_3960_LINES, E31_QR_URL, None, 300)]),
        "e31-testenv.pdf": text_pdf([(E31_LINES, E31_TESTENV_URL, None, 300)]),
        "qr-evil.pdf": text_pdf([(E31_LINES, QR_EVIL_URL, None, 300)]),
        "photo-e32.png": photo,
        # Ours: the finder's rules
        "e31-text.pdf": text_pdf([(E31_LINES, None, None, 300)]),
        "qr-in-form.pdf": form_pdf(E31_LINES, E31_QR_URL),
        "small-qr.pdf": text_pdf([(E31_LINES, PHOTO_E32_URL, None, 90)]),
        "two-pages.pdf": text_pdf(
            [(E31_LINES, QR_EVIL_URL, None, 300), (E31_LINES, E31_QR_URL, None, 300)]
        ),
        "vector-three-pages.pdf": text_pdf(
            [
                (E31_LINES, None, None, 300),
                (E31_LINES, None, QR_EVIL_URL, 300),
                (E31_LINES, None, E31_QR_URL, 300),
            ]
        ),
        "huge-page.pdf": text_pdf(
            [(E31_LINES, None, E31_QR_URL, 300)], pagesize=(14400, 14400)
        ),
        "locked.pdf": encrypted(e31_qr, "clave"),
        "owner-only.pdf": encrypted(e31_qr, ""),
        # Ours: hostile files
        "huge.png": huge_png(),
        "huge.jpg": huge_jpeg(),
        "truncated.png": photo[: len(photo) // 2],
        "malformed.png": b"\x89PNG\r\n\x1a\n" + b"not an image at all" * 20,
        "truncated.pdf": e31_qr[: len(e31_qr) // 2],
        "malformed.pdf": b"%PDF-1.4\n" + b"garbage " * 200,
        "huge-image.pdf": raw_image_pdf(20000, 20000, b"\x00" * 1024),
        # 200 x 200 declared, but the stream inflates to 80 MB.
        "bomb-image.pdf": raw_image_pdf(200, 200, b"\x00" * (80 * 1024 * 1024)),
    }
    return files


def make_all(directory):
    """Write every fixture into `directory`; return a dict file name -> Path."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, data in build().items():
        path = directory / name
        path.write_bytes(data)
        paths[name] = path
    return paths


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    for path in make_all(sys.argv[1]).values():
        sys.stdout.write(f"{path}\n")
