# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The QR finder (specs/l10n_do_bill_pdf_text.md R31, R14's JSON, R15's image limit,
R6.4's image signatures; acceptance tests 19, 20 and 23, unit part)."""

import importlib.util
import io
import json
import sys
from unittest import mock

from PIL import Image, ImageFile, features

from odoo.tests import tagged
from odoo.tools import mute_logger

from ..tools import qr
from .common import FixtureCase
from .fixtures.make_fixtures import (
    E31_QR_URL,
    PHOTO_E32_URL,
    QR_EVIL_URL,
    qr_image,
)

HAS_PDFIUM = importlib.util.find_spec("pypdfium2") is not None
NO_RENDERER = {"pypdfium2": None}  # importing it raises ImportError


class FakePage:
    def __init__(self, document, index):
        self.document = document
        self.index = index

    def get_size(self):
        return self.document.size

    def render(self, scale):
        self.document.calls.append((self.index, scale))
        return self

    def to_pil(self):
        text = self.document.texts.get(self.index)
        if text:
            return qr_image(text, 600).convert("RGB")
        return Image.new("RGB", (600, 600), "white")

    def close(self):
        return None


class FakeDocument:
    def __init__(self, renderer, data):
        from pypdf import PdfReader

        self.pages = len(PdfReader(io.BytesIO(data)).pages)
        self.calls = renderer.calls
        self.texts = renderer.texts
        self.size = renderer.size
        renderer.documents.append(self)

    def __len__(self):
        return self.pages

    def __getitem__(self, index):
        return FakePage(self, index)

    def close(self):
        return None


class FakeRenderer:
    """Stands in for pypdfium2: records which page indexes are rendered at what
    scale, and draws the QR code of `texts[index]` on the rendered page."""

    def __init__(self, texts=None, size=(595, 842)):
        self.calls = []
        self.documents = []
        self.texts = texts or {}
        self.size = size

    def PdfDocument(self, data):
        return FakeDocument(self, data)


@tagged("post_install", "-at_install")
class TestQrFinder(FixtureCase):
    def assertCodes(self, result, expected, info=()):
        json.dumps(result)  # R14: the child returns JSON
        self.assertEqual(
            [(code["page"], code["text"]) for code in result["codes"]], expected
        )
        self.assertEqual(result["info"], list(info))

    # R31.1: images in PDFs ------------------------------------------------------
    def test_19_raster_qr_in_pdf(self):
        """R31.1, test 19: E31-QR's image gives its URL, page 1, without rendering."""
        with mock.patch.object(qr, "_renderer", side_effect=AssertionError):
            result = qr.find_in_pdf(self.fixture("e31-qr.pdf"))
        self.assertCodes(result, [(1, E31_QR_URL)])
        self.assertEqual(result["pages"], 1)
        self.assertEqual(qr.parse_dgii_qr(result["codes"][0]["text"]).total, 3950)

    def test_r31_1_page_order_and_max_pages(self):
        """R31.1: images are searched in page order, on pages 1…max_pages only."""
        data = self.fixture("two-pages.pdf")
        with mock.patch.object(qr, "_renderer", side_effect=AssertionError):
            result = qr.find_in_pdf(data)
        self.assertCodes(result, [(1, QR_EVIL_URL), (2, E31_QR_URL)])
        self.assertEqual(result["pages"], 2)
        with mock.patch.dict(sys.modules, NO_RENDERER):
            result = qr.find_in_pdf(data, max_pages=1)
        # Page 1's QR code is not DGII's, so the drawn codes would be searched.
        self.assertCodes(result, [(1, QR_EVIL_URL)], ["qr_drawn_not_searched"])

    def test_r31_1_image_inside_a_form(self):
        """R31.1: an image drawn through a form XObject is found too."""
        from pypdf import PdfReader

        data = self.fixture("qr-in-form.pdf")
        resources = PdfReader(io.BytesIO(data)).pages[0]["/Resources"]["/XObject"]
        kinds = {
            str(xobject.get_object()["/Subtype"]) for xobject in resources.values()
        }
        self.assertEqual(kinds, {"/Form"})
        with mock.patch.object(qr, "_renderer", side_effect=AssertionError):
            result = qr.find_in_pdf(data)
        self.assertCodes(result, [(1, E31_QR_URL)])

    def test_r31_1_small_images_ignored(self):
        """R31.1: an image under 100 x 100 pixels is not decoded, even though it
        holds a readable QR code."""
        from pypdf import PdfReader

        data = self.fixture("small-qr.pdf")
        image = PdfReader(io.BytesIO(data)).pages[0].images[0].image
        self.assertEqual(image.size, (90, 90))
        self.assertEqual(qr.decode_qr_texts(image), [PHOTO_E32_URL])
        with mock.patch.dict(sys.modules, NO_RENDERER):
            result = qr.find_in_pdf(data)
        self.assertCodes(result, [], ["qr_drawn_not_searched"])

    def test_r31_1_no_image(self):
        """R31: a text-only PDF has no QR code."""
        with mock.patch.dict(sys.modules, NO_RENDERER):
            result = qr.find_in_pdf(self.fixture("e31-text.pdf"))
        self.assertCodes(result, [], ["qr_drawn_not_searched"])

    # R31.3: rendering -----------------------------------------------------------
    def test_20_vector_without_renderer(self):
        """R31.3, test 20: with pypdfium2's import made to fail, the drawn QR code is
        not searched and the result says so."""
        with mock.patch.dict(sys.modules, NO_RENDERER):
            self.assertIsNone(qr._renderer())
            result = qr.find_in_pdf(self.fixture("e31-vector.pdf"))
        self.assertCodes(result, [], ["qr_drawn_not_searched"])

    def test_20_vector_with_pdfium(self):
        """R31.3, test 20: with pypdfium2 importable, E31-VECTOR gives the same URL
        as E31-QR. Runs only where pypdfium2 is installed (Q2: it is optional and
        not in the distribution)."""
        if not HAS_PDFIUM:
            self.skipTest("pypdfium2 is not installed (optional, Q2)")
        result = qr.find_in_pdf(self.fixture("e31-vector.pdf"))
        self.assertCodes(result, [(1, E31_QR_URL)])
        # A very large page is rendered within the pixel limit, without error.
        result = qr.find_in_pdf(self.fixture("huge-page.pdf"), max_megapixels=4)
        json.dumps(result)

    def test_r31_3_renders_first_and_last_page(self):
        """R31.3: page 1 and the last page are rendered at 200 dpi, and only when
        the images gave no recognised QR code."""
        renderer = FakeRenderer(texts={2: E31_QR_URL})
        with mock.patch.dict(sys.modules, {"pypdfium2": renderer}):
            result = qr.find_in_pdf(self.fixture("vector-three-pages.pdf"))
        self.assertCodes(result, [(3, E31_QR_URL)])
        self.assertEqual(renderer.calls, [(0, 200 / 72), (2, 200 / 72)])
        # Pages 1…max_pages only: the last page read is page 2.
        renderer = FakeRenderer(texts={1: E31_QR_URL})
        with mock.patch.dict(sys.modules, {"pypdfium2": renderer}):
            result = qr.find_in_pdf(self.fixture("vector-three-pages.pdf"), max_pages=2)
        self.assertCodes(result, [(2, E31_QR_URL)])
        self.assertEqual([index for index, _scale in renderer.calls], [0, 1])
        # One page: rendered once.
        renderer = FakeRenderer(texts={0: E31_QR_URL})
        with mock.patch.dict(sys.modules, {"pypdfium2": renderer}):
            result = qr.find_in_pdf(self.fixture("e31-vector.pdf"))
        self.assertCodes(result, [(1, E31_QR_URL)])
        self.assertEqual(renderer.calls, [(0, 200 / 72)])
        # A recognised QR code in an image: nothing is rendered.
        renderer = FakeRenderer(texts={0: QR_EVIL_URL})
        with mock.patch.dict(sys.modules, {"pypdfium2": renderer}):
            result = qr.find_in_pdf(self.fixture("e31-qr.pdf"))
        self.assertCodes(result, [(1, E31_QR_URL)])
        self.assertEqual(renderer.calls, [])
        # Only codes that are not DGII's in the images: rendering still runs.
        renderer = FakeRenderer()
        with mock.patch.dict(sys.modules, {"pypdfium2": renderer}):
            result = qr.find_in_pdf(self.fixture("qr-evil.pdf"))
        self.assertCodes(result, [(1, QR_EVIL_URL)])
        self.assertEqual(renderer.calls, [(0, 200 / 72)])

    def test_r31_3_render_within_pixel_limit(self):
        """R31.3, R15 (our design): a very large page is rendered at a lower scale
        so that the bitmap stays within max_image_megapixels."""
        renderer = FakeRenderer(size=(14400, 14400))
        with mock.patch.dict(sys.modules, {"pypdfium2": renderer}):
            qr.find_in_pdf(self.fixture("huge-page.pdf"), max_megapixels=40)
        ((_index, scale),) = renderer.calls
        self.assertLess(scale, 200 / 72)
        self.assertLessEqual((14400 * scale) ** 2, 40_000_000)

    def test_r31_3_renderer_failure(self):
        """R31.3: a renderer that cannot open the file does not stop the search."""
        renderer = mock.Mock(PdfDocument=mock.Mock(side_effect=RuntimeError("bad")))
        with mock.patch.dict(sys.modules, {"pypdfium2": renderer}):
            result = qr.find_in_pdf(self.fixture("e31-text.pdf"))
        self.assertCodes(result, [])

    # R15: encrypted PDFs --------------------------------------------------------
    def test_r15_encrypted(self):
        """R15: a PDF is tried with the empty password only."""
        with mock.patch.object(qr, "_renderer", side_effect=AssertionError):
            result = qr.find_in_pdf(self.fixture("locked.pdf"))
        self.assertCodes(result, [], ["encrypted"])
        result = qr.find_in_pdf(self.fixture("owner-only.pdf"))
        self.assertCodes(result, [(1, E31_QR_URL)])

    # R31.2: photos --------------------------------------------------------------
    def test_23_photo(self):
        """R31.2, test 23: PHOTO-E32, a QR rotated by 7 degrees on grey."""
        result = qr.find_in_image(self.fixture("photo-e32.png"))
        self.assertCodes(result, [(None, PHOTO_E32_URL)])
        # WebP only where Pillow was built with it (the distribution's wheel is;
        # the CI image's Pillow 9.0.1 is not).
        for kind in ["JPEG"] + (["WEBP"] if features.check("webp") else []):
            buffer = io.BytesIO()
            Image.open(self.fixtures["photo-e32.png"]).save(buffer, kind, quality=90)
            result = qr.find_in_image(buffer.getvalue())
            self.assertCodes(result, [(None, PHOTO_E32_URL)])

    def test_r31_2_second_pass(self):
        """R31.2: when the whole image gives nothing, it is decoded again in
        grayscale with auto-contrast."""
        low = Image.new("RGB", (400, 400), (120, 130, 140))
        low.paste((110, 110, 110), (100, 100, 300, 300))
        buffer = io.BytesIO()
        low.save(buffer, "PNG")
        seen = []

        def decode(image):
            seen.append(image.copy())
            return [] if len(seen) == 1 else ["second pass"]

        with mock.patch.object(qr, "decode_qr_texts", side_effect=decode):
            result = qr.find_in_image(buffer.getvalue())
        self.assertCodes(result, [(None, "second pass")])
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[1].mode, "L")
        self.assertEqual(seen[1].getextrema(), (0, 255))
        # Found at the first pass: no second pass.
        with mock.patch.object(
            qr, "decode_qr_texts", wraps=qr.decode_qr_texts
        ) as decoder:
            result = qr.find_in_image(self.fixture("photo-e32.png"))
        self.assertEqual(len(result["codes"]), 1)
        self.assertEqual(decoder.call_count, 1)

    def test_r31_only_qr_codes(self):
        """R31: only QR Code symbols are decoded."""
        from reportlab.graphics.barcode import createBarcodeImageInMemory

        png = createBarcodeImageInMemory(
            "Code128", value="E310000000101", width=600, height=200, format="png"
        )
        self.assertEqual(qr.find_in_image(png)["codes"], [])

    # R6.4 and R15: untrusted images ---------------------------------------------
    def test_r6_4_image_kind(self):
        """R6.4: JPEG, PNG and WebP by their first bytes, whatever the name."""
        self.assertEqual(qr.image_kind(self.fixture("photo-e32.png")), "png")
        self.assertEqual(qr.image_kind(b"\xff\xd8\xff\xe0rest"), "jpeg")
        self.assertEqual(qr.image_kind(b"RIFF\x00\x00\x00\x00WEBPVP8 "), "webp")
        for data in (
            b"RIFF\x00\x00\x00\x00WAVEfmt ",
            b"GIF89a",
            b"%!PS-Adobe-3.0 EPSF-3.0",
            b"%PDF-1.4",
            b"BM",
            b"",
            b"\x89PNG\r\n",
        ):
            self.assertIsNone(qr.image_kind(data), data)

    def test_r15_image_too_large(self):
        """R15, test 23: an image over max_image_megapixels fails with too_large
        before its pixels are decoded."""
        loads = []
        original = ImageFile.ImageFile.load

        def load(image):
            loads.append(image.size)
            return original(image)

        with mock.patch.object(ImageFile.ImageFile, "load", load):
            for name in ("huge.png", "huge.jpg"):
                with self.assertRaises(qr.TooLarge) as caught:
                    qr.find_in_image(self.fixture(name), max_megapixels=40)
                self.assertEqual(caught.exception.code, "too_large")
        self.assertEqual(loads, [])
        # The limit itself is allowed; one pixel more is not.
        buffer = io.BytesIO()
        Image.new("L", (1000, 1000), 255).save(buffer, "PNG")
        self.assertCodes(qr.find_in_image(buffer.getvalue(), max_megapixels=1), [])
        buffer = io.BytesIO()
        Image.new("L", (1001, 1000), 255).save(buffer, "PNG")
        with self.assertRaises(qr.TooLarge):
            qr.find_in_image(buffer.getvalue(), max_megapixels=1)

    def test_r14_untrusted_images(self):
        """R14, R6.4: truncated, malformed and other files fail with
        unreadable_file; Pillow never opens a format other than JPEG, PNG, WebP."""
        for name in ("truncated.png", "malformed.png"):
            with self.assertRaises(qr.Unreadable) as caught:
                qr.find_in_image(self.fixture(name))
            self.assertEqual(caught.exception.code, "unreadable_file")
        buffer = io.BytesIO()
        Image.new("L", (200, 200), 255).save(buffer, "GIF")
        truncated_jpeg = io.BytesIO()
        Image.open(self.fixtures["photo-e32.png"]).save(truncated_jpeg, "JPEG")
        with mock.patch.object(Image, "open", side_effect=AssertionError):
            for data in (
                buffer.getvalue(),
                b"%!PS-Adobe-3.0 EPSF-3.0\n%%BoundingBox: 0 0 10 10\n",
                self.fixture("e31-qr.pdf"),
                b"",
            ):
                with self.assertRaises(qr.Unreadable):
                    qr.find_in_image(data)
        with self.assertRaises(qr.Unreadable):
            qr.find_in_image(truncated_jpeg.getvalue()[:3000])
        # A PNG signature with JPEG content (or the reverse) is refused.
        with self.assertRaises(qr.Unreadable):
            qr.find_in_image(b"\x89PNG\r\n\x1a\n" + truncated_jpeg.getvalue())

    def test_r15_pillow_settings_restored(self):
        """The finder's pixel limit and truncation rule do not leak into the rest
        of the server."""
        before = (Image.MAX_IMAGE_PIXELS, ImageFile.LOAD_TRUNCATED_IMAGES)
        for name in ("huge.png", "truncated.png", "photo-e32.png"):
            try:
                qr.find_in_image(self.fixture(name))
            except qr.QrReadError as error:
                self.assertIn(error.code, ("too_large", "unreadable_file"))
            self.assertEqual(
                (Image.MAX_IMAGE_PIXELS, ImageFile.LOAD_TRUNCATED_IMAGES), before
            )

    # R14, R15: untrusted PDFs ---------------------------------------------------
    @mute_logger("pypdf")
    def test_r14_untrusted_pdfs(self):
        """R14: malformed and truncated PDFs fail with unreadable_file or give what
        can be read; an image declared larger than the limit, or whose stream
        inflates beyond pypdf's limit, is skipped without stopping the search."""
        for data in (self.fixture("malformed.pdf"), self.fixture("photo-e32.png")):
            with self.assertRaises(qr.Unreadable):
                qr.find_in_pdf(data)
        with mock.patch.dict(sys.modules, NO_RENDERER):
            try:
                result = qr.find_in_pdf(self.fixture("truncated.pdf"))
            except qr.Unreadable:
                result = None
        if result is not None:
            json.dumps(result)
        with (
            mock.patch.dict(sys.modules, NO_RENDERER),
            mock.patch.object(qr, "_pdf_image", wraps=qr._pdf_image) as decoded,
        ):
            result = qr.find_in_pdf(self.fixture("huge-image.pdf"))
            self.assertCodes(result, [], ["qr_drawn_not_searched"])
            self.assertEqual(decoded.call_count, 0)
            result = qr.find_in_pdf(self.fixture("bomb-image.pdf"))
            self.assertCodes(result, [], ["qr_drawn_not_searched"])
            self.assertEqual(decoded.call_count, 1)
