# Copyright 2027 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The reading child process with the QR search (spec R14, R31, R35).

Run as a script, never imported by Odoo:

    python -I qr_child.py <pdf_text tools dir> <kind> <cpu seconds> <memory MiB>
        <max pages> <max chars> <max megapixels>

It is the reading module's child (`child.py`, same limits and the same guard)
plus the QR finder of `qr.py`. It writes one JSON object on standard output:
the text answer of `child.py` with a `qr` key holding the finder's result, or
{"error": "too_complex" | "unreadable_file" | "too_large"}. The texts of the QR
codes are only decoded here; recognising them is done by the caller.
"""

import json
import os
import sys

# Lazily imported modules of Pillow and zxing-cpp that the finder uses, imported
# before the guard is installed.
QR_PRELOAD = (
    "PIL.Image",
    "PIL.ImageFile",
    "PIL.ImageOps",
    "PIL.JpegImagePlugin",
    "PIL.PngImagePlugin",
    "PIL.WebPImagePlugin",
    "PIL.TiffImagePlugin",
    "PIL.JpegPresets",
    "PIL._binary",
    "PIL._deprecate",
    "PIL._util",
    "zxingcpp",
    "pypdf._xobj_image_helpers",
    "pypdf.filters",
    "encodings.idna",
)


def main(argv):
    tools, kind = argv[1], argv[2]
    cpu_seconds, memory_mib, max_pages, max_chars, max_megapixels = (
        int(a) for a in argv[3:8]
    )
    sys.path.insert(0, tools)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import child

    child.set_limits(cpu_seconds, memory_mib)
    for name in child.PRELOAD + QR_PRELOAD:
        try:
            __import__(name)
        except ImportError:
            continue
    import normalise  # noqa: F401  (sibling module, imported before the guard)
    import qr

    # R31.3: the renderer, when installed, is loaded before the guard too.
    qr._renderer()
    data = sys.stdin.buffer.read()
    child.install_guard()
    try:
        if kind == "image":
            result = {"pages": [], "page_count": 0, "encrypted": False}
            result["qr"] = qr.find_in_image(data, max_megapixels)
        else:
            result = child.read_pdf(data, max_pages, max_chars)
            result["qr"] = qr.find_in_pdf(data, max_pages, max_megapixels)
    except qr.TooLarge:
        result = {"error": "too_large"}
    except (MemoryError, RecursionError):
        result = {"error": "too_complex"}
    except Exception:  # pylint: disable=broad-except
        # Any error of a damaged or hostile file only means it is unreadable.
        result = {"error": "unreadable_file"}
    sys.stdout.write(json.dumps(result))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
