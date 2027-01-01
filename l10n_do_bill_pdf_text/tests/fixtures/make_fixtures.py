#!/usr/bin/env python3
"""The PDF fixtures of the acceptance tests (spec R72.2, Appendix B).

Each PDF is one A4 page written with reportlab in Helvetica 10 pt, one text line
per line of Appendix B, in the given order. Every name, RNC, fiscal number and
amount is fictional (AGENTS.md rule 24).

The tests call `make_all(directory)` at test time; run as a script to write the
files into a directory for a look:

    python3 make_fixtures.py /tmp/fixtures
"""

import io
import os
import sys

B01 = (
    "Suministros Ficticios SRL",
    "RNC: 1-99-00902-9",
    "FACTURA DE CRÉDITO FISCAL",
    "NCF: B0100000123",
    "Válido hasta: 31/12/2027",
    "Fecha: 15/01/2027",
    "Cliente: Compradora Ficticia SRL",
    "RNC Cliente: 199009012",
    "Resma de papel 10 x 250.00 2,500.00",
    "E Mantenimiento 1 x 1,000.00 1,000.00",
    "Subtotal gravado: RD$ 2,500.00",
    "Exento: RD$ 1,000.00",
    "ITBIS 18%: RD$ 450.00",
    "Total a pagar: RD$ 3,950.00",
)
B01_AMOUNTS = B01[10:]


def replace(lines, old, new):
    """The lines with the line `old` replaced by `new` (a line or a tuple)."""
    result = []
    for line in lines:
        if line == old:
            result.extend(new if isinstance(new, tuple) else (new,))
        else:
            result.append(line)
    return tuple(result)


def without(lines, *removed):
    return tuple(line for line in lines if line not in removed)


def with_amounts(lines, amounts):
    """The lines with B01's amount lines replaced by `amounts`."""
    kept = [line for line in lines if line not in B01_AMOUNTS]
    return tuple(kept) + tuple(amounts)


def _b02():
    lines = replace(B01, "FACTURA DE CRÉDITO FISCAL", "FACTURA DE CONSUMO")
    lines = replace(lines, "NCF: B0100000123", "NCF: B0200000456")
    lines = without(
        lines,
        "Válido hasta: 31/12/2027",
        "Cliente: Compradora Ficticia SRL",
        "RNC Cliente: 199009012",
    )
    return with_amounts(
        lines, ("Gravado: 1,000.00", "ITBIS: 180.00", "Total: 1,180.00")
    )


def _e31():
    lines = replace(
        B01, "FACTURA DE CRÉDITO FISCAL", "FACTURA DE CRÉDITO FISCAL ELECTRÓNICA"
    )
    lines = replace(lines, "NCF: B0100000123", "e-NCF: E310000000101")
    lines = replace(lines, "Fecha: 15/01/2027", "Fecha: 10/11/2026")
    return without(lines, "Válido hasta: 31/12/2027")


B02 = _b02()
E31 = _e31()

# Appendix B: fixture name -> (file name, lines)
TEXT_FIXTURES = {
    "B01": ("b01.pdf", B01),
    "B01-ITBIS": (
        "b01-itbis.pdf",
        replace(
            replace(B01, "ITBIS 18%: RD$ 450.00", "ITBIS 18%: RD$ 460.00"),
            "Total a pagar: RD$ 3,950.00",
            "Total a pagar: RD$ 3,960.00",
        ),
    ),
    "B01-TOTAL": (
        "b01-total.pdf",
        replace(B01, "Total a pagar: RD$ 3,950.00", "Total a pagar: RD$ 3,905.00"),
    ),
    "B01-DIGIT": (
        "b01-digit.pdf",
        replace(B01, "RNC: 1-99-00902-9", "RNC: 1-99-00902-0"),
    ),
    "B01-BUYER": (
        "b01-buyer.pdf",
        replace(B01, "RNC Cliente: 199009012", "RNC Cliente: 199009037"),
    ),
    "B01-EXPIRED": (
        "b01-expired.pdf",
        replace(B01, "Válido hasta: 31/12/2027", "Válido hasta: 31/12/2026"),
    ),
    "B01-124": ("b01-124.pdf", replace(B01, "NCF: B0100000123", "NCF: B0100000124")),
    "B01-LISTED": (
        "b01-listed.pdf",
        replace(
            replace(B01, "RNC: 1-99-00902-9", "RNC: 199009045"),
            "Suministros Ficticios SRL",
            "Proveedora Listada SRL",
        ),
    ),
    "B01-MIXED": (
        "b01-mixed.pdf",
        with_amounts(
            B01,
            (
                "Gravado 18%: 1,000.00",
                "ITBIS 18%: 180.00",
                "Gravado 16%: 500.00",
                "ITBIS 16%: 80.00",
                "Total a pagar: 1,760.00",
            ),
        ),
    ),
    "B01-16": (
        "b01-16.pdf",
        with_amounts(
            B01, ("Gravado: 1,000.00", "ITBIS: 160.00", "Total a pagar: 1,160.00")
        ),
    ),
    "OWN": (
        "own.pdf",
        without(
            replace(B01, "RNC: 1-99-00902-9", "RNC: 199009012"),
            "RNC Cliente: 199009012",
        ),
    ),
    "B02": ("b02.pdf", B02),
    "B02-OLD": (
        "b02-old.pdf",
        replace(
            B02, "NCF: B0200000456", ("NCF: B0200000456", "Válido hasta: 31/12/2026")
        ),
    ),
    "B04": (
        "b04.pdf",
        with_amounts(
            replace(
                replace(B01, "FACTURA DE CRÉDITO FISCAL", "NOTA DE CRÉDITO FISCAL"),
                "NCF: B0100000123",
                ("NCF: B0400000007", "NCF modificado: B0100000123"),
            ),
            ("Gravado 18%: 500.00", "ITBIS 18%: 90.00", "Total: 590.00"),
        ),
    ),
    "NO-RNC": ("no-rnc.pdf", ("Factura", "NCF: B0100000125", "Total: 100.00")),
    "E31": ("e31.pdf", E31),
    "E31-TEXT3960": (
        "e31-text3960.pdf",
        replace(E31, "Total a pagar: RD$ 3,950.00", "Total a pagar: RD$ 3,960.00"),
    ),
    "ODD": (
        "odd.pdf",
        (
            "Servicios Raros SRL",
            "RNC 1-99-00905-3",
            "Comprobante No. B0100000999",
            "Base: 500.00",
            "Imp. 18: 90.00",
            "Neto a cobrar: 590.00",
        ),
    ),
}
# LOCKED is B01 encrypted with this user password.
LOCKED_PASSWORD = "clave"  # noqa: S105  (a fixture, not a secret)


def text_pdf(lines, encrypt=None):
    """One A4 page, Helvetica 10 pt, one drawn string per line."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, encrypt=encrypt, invariant=1)
    pdf.setFont("Helvetica", 10)
    _width, height = A4
    y = height - 60
    for line in lines:
        pdf.drawString(50, y, line)
        y -= 16
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def large_pdf(size):
    """A well-formed one-page PDF of more than `size` bytes: its page content
    carries a long comment, left uncompressed."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, invariant=1, pageCompression=0)
    pdf.addLiteral("%" + "0" * size)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def scan_pdf():
    """SCAN: a page holding only a raster image of text (no text layer)."""
    from PIL import Image, ImageDraw
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    image = Image.new("L", (800, 400), 255)
    draw = ImageDraw.Draw(image)
    for index, line in enumerate(B01[:8]):
        draw.text((20, 20 + 40 * index), line, fill=0)
    image_buffer = io.BytesIO()
    image.save(image_buffer, format="PNG")
    image_buffer.seek(0)
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, invariant=1)
    _width, height = A4
    pdf.drawImage(ImageReader(image_buffer), 40, height - 440, 500, 250)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def locked_pdf():
    """LOCKED: B01 encrypted with a user password."""
    from reportlab.lib.pdfencrypt import StandardEncryption

    encryption = StandardEncryption(
        LOCKED_PASSWORD, ownerPassword=LOCKED_PASSWORD + "-dueno", strength=128
    )
    return text_pdf(B01, encrypt=encryption)


def make_all(directory):
    """Write every fixture into `directory`; returns {fixture: path}."""
    paths = {}
    for key, (name, lines) in TEXT_FIXTURES.items():
        paths[key] = _write(directory, name, text_pdf(lines))
    paths["SCAN"] = _write(directory, "scan.pdf", scan_pdf())
    paths["LOCKED"] = _write(directory, "locked.pdf", locked_pdf())
    return paths


def _write(directory, name, data):
    path = os.path.join(directory, name)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "."
    for fixture, path in sorted(make_all(target).items()):
        sys.stdout.write(f"{fixture}: {path}\n")
