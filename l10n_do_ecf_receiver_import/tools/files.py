"""Reading untrusted files: recognising them (R8, R9), parsing XML (R40) and
opening ZIP archives in memory (R41, R42).

Nothing here touches the database. Every function takes bytes and returns plain
values, so that the limits can be tested without Odoo.
"""

import hashlib
import io
import re
import zipfile

from odoo.addons.l10n_do_ecf_receiver.tools import xmlcheck

from ..const import (
    DGII_OTHER_ROOTS,
    MAX_NAME,
    MAX_XML_BYTES,
    MAX_ZIP_BYTES,
    MAX_ZIP_MEMBERS,
    MAX_ZIP_TOTAL,
    PDF_SIGNATURE,
    ZIP_SIGNATURES,
)

CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
SUPPORTED_METHODS = (
    zipfile.ZIP_STORED,
    zipfile.ZIP_DEFLATED,
    zipfile.ZIP_BZIP2,
    zipfile.ZIP_LZMA,
)
ENCRYPTED_FLAG = 0x1
READ_CHUNK = 64 * 1024


def clean_name(name):
    """R42.6: a label, never a path: control characters removed, at most 255
    characters."""
    return CONTROL_CHARACTERS.sub("", name or "")[:MAX_NAME]


def is_zip(data):
    """R8: by its first four bytes, whatever its name or declared type."""
    return bool(data) and data[:4] in ZIP_SIGNATURES


def is_pdf(name, data):
    return (name or "").lower().endswith(".pdf") or (data or b"")[:4] == PDF_SIGNATURE


def looks_like_xml(name, mimetype, data):
    """A file worth parsing as XML: its name, its declared type, or its first
    non-blank byte."""
    if (name or "").lower().endswith(".xml") or "xml" in (mimetype or ""):
        return True
    head = (data or b"")[:64].lstrip(b"\xef\xbb\xbf \t\r\n")
    return head.startswith(b"<")


def parse_xml(data):
    """R40: the receiver's parsing rules (receiver R27): no entity resolution, no
    DTD, no network, no huge tree, comments removed; a DOCTYPE or an entity
    declaration is refused before lxml reads the document.

    :returns: (root, None), (None, "unsafe_xml") or (None, "not_xml")
    """
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        return None, "unsafe_xml"
    try:
        return xmlcheck.parse_inbound(data), None
    except xmlcheck.CheckError as error:
        if "DOCTYPE" in str(error):
            return None, "unsafe_xml"
        return None, "not_xml"


def classify_xml(data):
    """R9, R17 steps 1-2: what an XML file is.

    :returns: dict with kind (ecf, dgii_other, other_xml), and either a refusal
        reason (too_large, unsafe_xml, dgii_other_document) or the parsed root.
    """
    if len(data) > MAX_XML_BYTES:
        return {"kind": "other_xml", "reason": "too_large"}
    root, problem = parse_xml(data)
    if problem == "unsafe_xml":
        return {"kind": "other_xml", "reason": "unsafe_xml"}
    if root is None:
        return {"kind": "other_xml", "reason": None}
    if root.tag == "ECF":
        return {"kind": "ecf", "reason": None, "root": root}
    if root.tag in DGII_OTHER_ROOTS:
        return {
            "kind": "dgii_other",
            "reason": "dgii_other_document",
            "params": {"root": root.tag},
        }
    return {"kind": "other_xml", "reason": None}


def _read_limited(handle, limit):
    """Read at most `limit` bytes, in chunks; whatever the archive declares."""
    buffer = io.BytesIO()
    size = 0
    while size < limit:
        chunk = handle.read(min(READ_CHUNK, limit - size))
        if not chunk:
            break
        buffer.write(chunk)
        size += len(chunk)
    return buffer.getvalue()


def read_zip(data, admit=None):
    """R42: open an archive in memory with `zipfile`.

    :param admit: callable(member name) returning None when the member may be
        read, or the reason it is not read (R41 batch_limit, R43 daily_limit).

    :returns: (reason, members). When the archive is refused as a whole, reason
        is too_large, zip_invalid or zip_too_many and members is empty. Each
        member is a dict: name, size (declared), raw (None when not read),
        bytes_read, and reason (None, too_large, zip_encrypted, zip_nested,
        zip_invalid, zip_too_large) or kind "skip" for names that are neither
        XML nor PDF (R8: state ignored).
    """
    if len(data) > MAX_ZIP_BYTES:
        return "too_large", []
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        infos = [info for info in archive.infolist() if not info.is_dir()]
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, OSError):
        return "zip_invalid", []
    except Exception:  # pylint: disable=broad-except
        # Any other error of a hostile archive is a damaged archive.
        return "zip_invalid", []
    if len(infos) > MAX_ZIP_MEMBERS:
        return "zip_too_many", []
    members = []
    total = 0
    exhausted = False
    for info in infos:
        name = clean_name(info.filename.rsplit("/", 1)[-1] or info.filename)
        member = {
            "name": name,
            "size": info.file_size,
            "raw": None,
            "bytes_read": 0,
            "reason": None,
        }
        members.append(member)
        lower = name.lower()
        wanted = lower.endswith(".xml") or lower.endswith(".pdf")
        refusal = admit(name) if admit else None
        if refusal:
            member["reason"] = refusal
            continue
        member["counted"] = True
        if info.flag_bits & ENCRYPTED_FLAG:
            member["reason"] = "zip_encrypted"
            continue
        if info.compress_type not in SUPPORTED_METHODS:
            member["reason"] = "zip_invalid"
            continue
        remaining = MAX_ZIP_TOTAL - total
        # R42.3/R42.4: what reading this member may cost is its declared size
        # capped at the per-member counter; a lying declaration is still cut
        # by the counter below.
        cost = min(info.file_size, MAX_XML_BYTES + 1)
        if exhausted or remaining <= 0 or (wanted and cost > remaining):
            exhausted = exhausted or remaining <= 0
            member["reason"] = "zip_too_large"
            continue
        limit = min(MAX_XML_BYTES + 1, remaining + 1) if wanted else 4
        try:
            with archive.open(info) as handle:
                raw = _read_limited(handle, limit)
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, OSError):
            member["reason"] = "zip_invalid"
            continue
        except Exception:  # pylint: disable=broad-except
            member["reason"] = "zip_invalid"
            continue
        member["bytes_read"] = len(raw)
        total += len(raw)
        if is_zip(raw[:4]):
            member["reason"] = "zip_nested"
            continue
        if not wanted:
            member["kind"] = "skip"
            continue
        if len(raw) > remaining:
            member["reason"] = "zip_too_large"
            exhausted = True
            continue
        if len(raw) > MAX_XML_BYTES:
            member["reason"] = "too_large"
            continue
        member["raw"] = raw
    return None, members


def root_values(root):
    """R17 step 3 and R47: what a line shows of a readable e-CF."""
    return {
        "supplier_rnc": xmlcheck.text(root, "Encabezado/Emisor/RNCEmisor"),
        "encf": xmlcheck.text(root, "Encabezado/IdDoc/eNCF"),
        "ecf_type": xmlcheck.text(root, "Encabezado/IdDoc/TipoeCF"),
        "buyer_rnc": xmlcheck.text(root, "Encabezado/Comprador/RNCComprador"),
    }


def sha256(data):
    return hashlib.sha256(data or b"").hexdigest()
