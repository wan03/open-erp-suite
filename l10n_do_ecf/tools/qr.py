"""QR code of the printed representation (spec R83)."""

import base64
import io

import qrcode
from qrcode.constants import ERROR_CORRECT_M

QR_MIN_VERSION = 8


def qr_png(text):
    """PNG bytes of a QR code of at least version 8 holding `text`.

    Version 8 cannot hold DGII's longer verification URLs, so the version grows
    when the data needs it (see the PR notes). The quiet zone is added by the
    report layout (3 mm of white padding), so the image has no border.
    """
    # TODO: version 8 cannot hold the full URL of R84 (question 2 on issue #6).
    code = qrcode.QRCode(
        version=QR_MIN_VERSION, error_correction=ERROR_CORRECT_M, box_size=6, border=0
    )
    code.add_data(text)
    code.make(fit=True)
    image = code.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    image.save(buffer)
    return buffer.getvalue()


def qr_data_uri(text):
    return "data:image/png;base64," + base64.b64encode(qr_png(text)).decode()
