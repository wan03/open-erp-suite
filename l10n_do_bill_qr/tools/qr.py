# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Find e-CF QR codes in PDF files and photos, and recognise DGII's own
verification URL (specs/l10n_do_bill_pdf_text.md R31, R32; step I5).

Pure functions. This file imports no part of Odoo, so that the reading's child
process (R14) can run the finder; the finder opens no file and no socket. A QR
text is only parsed here: it is never fetched or opened.

- `find_in_pdf` and `find_in_image` return a JSON-compatible dict
  `{"codes": [{"page": <int, or None for a photo>, "text": <str>}, ...],
  "info": [<info codes>], "pages": <page count>}` and raise `TooLarge` or
  `Unreadable` for files that cannot be searched;
- `recognise` and `parse_dgii_qr` tell whether a decoded text is a DGII QR code
  and give its values;
- `shown_text` is how a text that is not recognised is listed (R32, R68).
"""

import importlib
import io
import math
import re
import unicodedata
import warnings
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from urllib.parse import unquote, urlsplit

import zxingcpp

# R6.4: register the three formats a photo may have. Odoo loads only a subset of
# Pillow's plugins (odoo.tools.image), which leaves WebP out.
from PIL import (  # noqa: F401
    Image,
    ImageFile,
    ImageOps,
    JpegImagePlugin,
    PngImagePlugin,
    WebPImagePlugin,
)
from pypdf import PdfReader
from pypdf.generic import StreamObject

# R31.1: images smaller than this on either side are not decoded.
MIN_IMAGE_SIDE = 100
# R31.3: pages are rendered at 200 dpi (PDF units are 1/72 inch).
RENDER_SCALE = 200 / 72
# R32: a text that is not recognised is listed cut to this length.
SHOWN_LENGTH = 300
# Our design: limits on what one page may make the finder walk, and on the length
# of a text worth parsing (DGII's URLs are about 250 characters).
MAX_FORM_DEPTH = 8
MAX_IMAGES_PER_PAGE = 64
MAX_TEXT_LENGTH = 2048

# R6.4: image signatures, and the only Pillow formats ever opened.
IMAGE_FORMATS = {"jpeg": "JPEG", "png": "PNG", "webp": "WEBP"}

# R32 and issuer R84, R89.
HOSTS = ("ecf.dgii.gov.do", "fc.dgii.gov.do")
ENVIRONMENTS = ("ecf", "certecf", "testecf")
TEST_ENVIRONMENTS = ("certecf", "testecf")
FULL = "full"
SHORT = "short"
FORMS = {"consultatimbre": FULL, "consultatimbrefc": SHORT}
PARAMETER_NAMES = (
    "RncEmisor",
    "RncComprador",
    "ENCF",
    "FechaEmision",
    "MontoTotal",
    "FechaFirma",
    "CodigoSeguridad",
)
# form -> (required, optional)
PARAMETERS = {
    FULL: (
        frozenset(
            {
                "RncEmisor",
                "ENCF",
                "FechaEmision",
                "MontoTotal",
                "FechaFirma",
                "CodigoSeguridad",
            }
        ),
        frozenset({"RncComprador"}),
    ),
    SHORT: (
        frozenset({"RncEmisor", "ENCF", "MontoTotal", "CodigoSeguridad"}),
        frozenset(),
    ),
}
_CANONICAL = {name.lower(): name for name in PARAMETER_NAMES}

# Every pattern is ASCII only and anchored by fullmatch.
_URL_CHARACTERS = re.compile(r"[\x21-\x7e]+")
_PATH = re.compile(r"/([^/]+)/([^/]+)")
_RNC = re.compile(r"[0-9]{9}|[0-9]{11}")
# The e-NCF part of the 606 pattern (606 Appendix B.3).
_ENCF = re.compile(r"E(?:3[1-4]|4[1345]|47)[0-9]{10}")
_DATE = re.compile(r"([0-9]{2})-([0-9]{2})-([0-9]{4})")
_DATETIME = re.compile(
    r"([0-9]{2})-([0-9]{2})-([0-9]{4}) ([0-9]{2}):([0-9]{2}):([0-9]{2})"
)
# Our reading of "a decimal with at most 2 decimals": no sign, no thousands
# separator, at most 16 digits before the point.
_AMOUNT = re.compile(r"[0-9]{1,16}(?:\.[0-9]{1,2})?")
# Issuer R42: the first 6 characters of a base64 text.
_SECURITY_CODE = re.compile(r"[A-Za-z0-9+/=]{6}")


class QrReadError(Exception):
    """A file the finder cannot search; `code` is the reading's reason (R14)."""

    code = "unreadable_file"


class TooLarge(QrReadError):
    code = "too_large"


class Unreadable(QrReadError):
    code = "unreadable_file"


@dataclass(frozen=True)
class DgiiQr:
    """The values of a recognised DGII QR code (R32, R33)."""

    form: str
    environment: str
    host: str
    supplier_rnc: str
    fiscal_number: str
    total: Decimal
    security_code: str
    buyer_rnc: str | None = None
    invoice_date: date | None = None
    signature_time: datetime | None = None

    @property
    def is_test_environment(self):
        """R33.3: a code of DGII's test environments is never a fiscal one."""
        return self.environment in TEST_ENVIRONMENTS


# R32: the parser ----------------------------------------------------------------


def _date(text):
    match = _DATE.fullmatch(text)
    if not match:
        return None
    day, month, year = (int(group) for group in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _datetime(text):
    match = _DATETIME.fullmatch(text)
    if not match:
        return None
    day, month, year, hour, minute, second = (int(g) for g in match.groups())
    try:
        return datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None


def _parameters(query):
    """The query's parameters by canonical name, or None when a part is empty,
    has no "=", is unknown, is repeated or does not decode as UTF-8."""
    parameters = {}
    for part in query.split("&"):
        name, separator, value = part.partition("=")
        if not separator:
            return None
        try:
            # R32: names and values are percent-decoded once; "+" stays "+".
            name = unquote(name, errors="strict")
            value = unquote(value, errors="strict")
        except UnicodeDecodeError:
            return None
        canonical = _CANONICAL.get(name.lower())
        if canonical is None or canonical in parameters:
            return None
        parameters[canonical] = value
    return parameters


def recognise(text):
    """Return `(DgiiQr, None)` when `text` is a DGII QR code (R32), else
    `(None, reason)`, where reason names the first rule the text breaks: `empty`,
    `length`, `characters`, `scheme`, `host`, `path`, `fragment`, `parameters`, or
    the name of the parameter whose value is not valid."""
    if not isinstance(text, str) or not text:
        return None, "empty"
    if len(text) > MAX_TEXT_LENGTH:
        return None, "length"
    # A URL is printable ASCII; anything else (spaces, control characters, other
    # scripts) is refused before urlsplit, which would drop tabs and newlines.
    if not _URL_CHARACTERS.fullmatch(text):
        return None, "characters"
    try:
        parts = urlsplit(text)
    except ValueError:
        return None, "scheme"
    if parts.scheme != "https":
        return None, "scheme"
    # Exactly the host, lower case: no user, no port, no trailing dot.
    if parts.netloc not in HOSTS:
        return None, "host"
    path = _PATH.fullmatch(parts.path)
    if not path:
        return None, "path"
    environment, form = path.group(1).lower(), FORMS.get(path.group(2).lower())
    if environment not in ENVIRONMENTS or form is None:
        return None, "path"
    if parts.fragment or "#" in text:
        return None, "fragment"
    parameters = _parameters(parts.query)
    required, optional = PARAMETERS[form]
    if parameters is None or not (required <= parameters.keys() <= required | optional):
        return None, "parameters"

    def value(name, pattern):
        found = parameters.get(name)
        return found if found is not None and pattern.fullmatch(found) else None

    checked = {
        "RncEmisor": value("RncEmisor", _RNC),
        "ENCF": value("ENCF", _ENCF),
        "MontoTotal": value("MontoTotal", _AMOUNT),
        "CodigoSeguridad": value("CodigoSeguridad", _SECURITY_CODE),
    }
    if "RncComprador" in parameters:
        checked["RncComprador"] = value("RncComprador", _RNC)
    if form == FULL:
        checked["FechaEmision"] = _date(parameters["FechaEmision"])
        checked["FechaFirma"] = _datetime(parameters["FechaFirma"])
    for name in PARAMETER_NAMES:
        if name in checked and checked[name] is None:
            return None, name
    return (
        DgiiQr(
            form=form,
            environment=environment,
            host=parts.netloc,
            supplier_rnc=checked["RncEmisor"],
            fiscal_number=checked["ENCF"],
            total=Decimal(checked["MontoTotal"]),
            security_code=checked["CodigoSeguridad"],
            buyer_rnc=checked.get("RncComprador"),
            invoice_date=checked.get("FechaEmision"),
            signature_time=checked.get("FechaFirma"),
        ),
        None,
    )


def parse_dgii_qr(text):
    """The values of `text` when it is a DGII QR code (R32), else None."""
    return recognise(text)[0]


def _escape(character):
    if character in "\n\r\t":
        return {"\n": "\\n", "\r": "\\r", "\t": "\\t"}[character]
    number = ord(character)
    if number < 0x100:
        return f"\\x{number:02x}"
    if number < 0x10000:
        return f"\\u{number:04x}"
    return f"\\U{number:08x}"


def shown_text(text, limit=SHOWN_LENGTH):
    """R32, R68: a text that is not recognised, as it is listed on the reading:
    control and format characters escaped (so that nothing invisible or
    reordering is shown), then cut to `limit` characters without splitting an
    escape. The result is plain text; views still escape it as HTML."""
    pieces, length = [], 0
    for character in text or "":
        if unicodedata.category(character).startswith("C"):
            piece = _escape(character)
        else:
            piece = character
        if length + len(piece) > limit:
            break
        pieces.append(piece)
        length += len(piece)
    return "".join(pieces)


# R31: the finder ----------------------------------------------------------------


def image_kind(data):
    """R6.4: `jpeg`, `png` or `webp` from the file's first bytes, else None."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _pixels(max_megapixels):
    return int(max_megapixels * 1_000_000)


@contextmanager
def _pixel_limit(max_pixels):
    """Within the block, Pillow refuses to open an image of more than
    `max_pixels` pixels (R15: its size check runs on the header, before any
    pixel is decoded) and refuses truncated images. The previous settings come
    back afterwards. These are process-wide settings: the reading runs the finder
    in its own child process (R14)."""
    saved = Image.MAX_IMAGE_PIXELS, ImageFile.LOAD_TRUNCATED_IMAGES
    Image.MAX_IMAGE_PIXELS = max_pixels
    ImageFile.LOAD_TRUNCATED_IMAGES = False
    try:
        with warnings.catch_warnings():
            # Pillow warns between the limit and twice the limit: refuse there too.
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            yield
    finally:
        Image.MAX_IMAGE_PIXELS, ImageFile.LOAD_TRUNCATED_IMAGES = saved


def decode_qr_texts(image):
    """R31: the texts of the QR Code symbols in a Pillow image (no other barcode
    format), in the decoder's order."""
    gray = image if image.mode == "L" else image.convert("L")
    width, height = gray.size
    if not width or not height:
        return []
    view = memoryview(gray.tobytes()).cast("B", (height, width))
    barcodes = zxingcpp.read_barcodes(
        view,
        formats=zxingcpp.BarcodeFormat.QRCode,
        text_mode=zxingcpp.TextMode.Plain,
    )
    return [barcode.text for barcode in barcodes]


def find_in_image(data, max_megapixels=40):
    """R31.2: the QR codes of a JPEG, PNG or WebP file: the whole image, then,
    when nothing is found, the image in grayscale with auto-contrast.

    Raises `TooLarge` for an image over `max_megapixels` (R15), before its pixels
    are decoded, and `Unreadable` for any other file or a broken image."""
    kind = image_kind(data)
    if kind is None:
        raise Unreadable("not a JPEG, PNG or WebP file")
    max_pixels = _pixels(max_megapixels)
    with _pixel_limit(max_pixels):
        try:
            image = Image.open(io.BytesIO(data), formats=[IMAGE_FORMATS[kind]])
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
            raise TooLarge(str(e)) from e
        except Exception as e:
            raise Unreadable(str(e)) from e
        width, height = image.size
        if width * height > max_pixels:
            raise TooLarge(f"{width} x {height} pixels")
        try:
            image.load()
            texts = decode_qr_texts(image)
            if not texts:
                texts = decode_qr_texts(ImageOps.autocontrast(image.convert("L")))
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
            raise TooLarge(str(e)) from e
        except Exception as e:
            raise Unreadable(str(e)) from e
    return {
        "codes": [{"page": None, "text": text} for text in texts],
        "info": [],
        "pages": 0,
    }


def _resolved(value):
    return value.get_object() if hasattr(value, "get_object") else value


def _side(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _image_keys(page, max_pixels):
    """R31.1: the image XObjects of a page (also inside form XObjects), as pypdf
    image keys, that are at least 100 x 100 pixels and at most `max_pixels`, by
    the size their dictionary declares. Nothing is decoded here."""
    keys = []

    def walk(owner, path, depth, seen):
        resources = _resolved(owner.get("/Resources"))
        if not hasattr(resources, "get"):
            return
        xobjects = _resolved(resources.get("/XObject"))
        if not hasattr(xobjects, "items"):
            return
        for name, reference in list(xobjects.items()):
            if len(keys) >= MAX_IMAGES_PER_PAGE:
                return
            xobject = _resolved(reference)
            if not isinstance(xobject, StreamObject):
                continue
            subtype = xobject.get("/Subtype")
            if subtype == "/Image":
                width = _side(_resolved(xobject.get("/Width")))
                height = _side(_resolved(xobject.get("/Height")))
                if (
                    min(width, height) >= MIN_IMAGE_SIDE
                    and width * height <= max_pixels
                ):
                    keys.append([*path, str(name)])
            elif subtype == "/Form" and depth < MAX_FORM_DEPTH:
                marker = getattr(reference, "idnum", None) or id(xobject)
                if marker not in seen:
                    walk(xobject, [*path, str(name)], depth + 1, seen | {marker})

    walk(page, [], 0, frozenset())
    return keys


def _pdf_image(page, key):
    """Decode one image XObject of a page with pypdf and Pillow."""
    image = page.images[key].image
    if image is None:
        raise ValueError("no image")
    return image


def _renderer():
    """R31.3, Q2: pypdfium2 when it can be imported, else None."""
    try:
        return importlib.import_module("pypdfium2")
    except ImportError:
        return None


def _render_scale(width, height, max_pixels):
    """200 dpi, or less when the page would exceed `max_pixels` (our design)."""
    scale = RENDER_SCALE
    if width * height * scale * scale > max_pixels:
        scale = math.floor(math.sqrt(max_pixels / (width * height)) * 1000) / 1000
    return scale


def _rendered_codes(renderer, data, numbers, max_pixels):
    """R31.3: render the pages `numbers` (1-based) and decode them."""
    codes = []
    try:
        document = renderer.PdfDocument(data)
    except Exception:
        return codes
    try:
        for number in numbers:
            try:
                page = document[number - 1]
                try:
                    width, height = page.get_size()
                    if width <= 0 or height <= 0:
                        continue
                    scale = _render_scale(width, height, max_pixels)
                    image = page.render(scale=scale).to_pil()
                    texts = decode_qr_texts(image)
                finally:
                    page.close()
            except Exception:
                continue
            codes.extend({"page": number, "text": text} for text in texts)
    finally:
        document.close()
    return codes


def find_in_pdf(data, max_pages=20, max_megapixels=40):
    """R31.1, R31.3: the QR codes of a PDF file, in page order.

    1. every image XObject of pages 1…`max_pages` of at least 100 x 100 pixels,
       taken with pypdf and decoded with Pillow; an image larger than
       `max_megapixels`, or one that cannot be decoded, is skipped;
    2. when step 1 found no recognised code (R32): with pypdfium2, page 1 and the
       last page read are rendered at 200 dpi and decoded; without it, the
       result gets info `qr_drawn_not_searched`.

    A PDF that does not open with the empty password gives info `encrypted`
    (R15). Raises `Unreadable` when pypdf cannot read the file at all."""
    max_pixels = _pixels(max_megapixels)
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            try:
                opened = reader.decrypt("")
            except Exception:
                opened = 0
            if not opened:
                return {"codes": [], "info": ["encrypted"], "pages": 0}
        count = len(reader.pages)
    except Exception as e:
        raise Unreadable(str(e)) from e
    read = max(0, min(count, max_pages))
    codes = []
    with _pixel_limit(max_pixels):
        for number in range(1, read + 1):
            try:
                page = reader.pages[number - 1]
                keys = _image_keys(page, max_pixels)
            except Exception:
                continue
            for key in keys:
                try:
                    texts = decode_qr_texts(_pdf_image(page, key))
                except Exception:
                    continue
                codes.extend({"page": number, "text": text} for text in texts)
        info = []
        if read and not any(parse_dgii_qr(code["text"]) for code in codes):
            renderer = _renderer()
            if renderer is None:
                info.append("qr_drawn_not_searched")
            else:
                numbers = sorted({1, read})
                codes.extend(_rendered_codes(renderer, data, numbers, max_pixels))
    return {"codes": codes, "info": info, "pages": count}
