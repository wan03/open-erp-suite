"""Sections D and E of specs/l10n_do_rnc_registry.md: open DGII's taxpayer list
(a ZIP or a bare file), detect its format and read its records as a stream.

Pure Python (standard library only, R2); the import model drives it."""

import csv
import datetime
import re
import unicodedata
import zipfile
from collections import namedtuple

FORMAT_CSV = "csv"
FORMAT_TXT = "txt"
TXT_FIELDS = 11
MAX_MEMBER_BYTES = 1024**3  # R27: 1 GB
SKIP_CHUNK = 1024 * 1024

CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
SPACES = re.compile(r" {2,}")
DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
NON_DIGITS = re.compile(r"[^0-9]")

# R30: CSV header names, compared without accents and case.
CSV_COLUMNS = {
    "RNC": "number",
    "RAZON SOCIAL": "legal_name",
    "ACTIVIDAD ECONOMICA": "activity",
    "FECHA DE INICIO OPERACIONES": "start_date",
    "ESTADO": "status",
    "REGIMEN DE PAGO": "regime",
}
CSV_REQUIRED = ("number", "legal_name", "status")
# R21: TXT field positions (0-based); 4-7 are ignored.
TXT_COLUMNS = {
    0: "number",
    1: "legal_name",
    2: "trade_name",
    3: "activity",
    8: "start_date",
    9: "status",
    10: "regime",
}

Record = namedtuple(
    "Record", "record_no line_no values reason raw end_offset end_line"
)


class ListFileError(Exception):
    """A file that cannot be read as DGII's list. ``code`` names the problem
    (the import model turns it into a translated message); ``params`` fill it."""

    def __init__(self, code, **params):
        super().__init__(code)
        self.code = code
        self.params = params


def decode(raw):
    """R29: Windows-1252; the bytes it leaves undefined become U+FFFD."""
    return raw.decode("cp1252", errors="replace")


def clean(text):
    """R29: control characters become spaces, runs of spaces one space,
    trimmed; case kept."""
    text = CONTROL_CHARS.sub(" ", text or "")
    return SPACES.sub(" ", text).strip()


def plain(text):
    """Text without accents, upper case, for comparisons (R28, R30)."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).upper()


def parse_date(text):
    """R29: (date or None, invalid). Empty is not invalid."""
    if not text:
        return None, False
    match = DATE_RE.match(text)
    if not match:
        return None, True
    day, month, year = (int(g) for g in match.groups())
    if not 1900 <= year <= 2100:
        return None, True
    try:
        return datetime.date(year, month, day), False
    except ValueError:
        return None, True


class LimitedStream:
    """A binary stream read line by line that refuses to give more than
    ``limit`` bytes (R27: protection against ZIP bombs)."""

    def __init__(self, stream, limit=MAX_MEMBER_BYTES):
        self.stream = stream
        self.limit = limit
        self.position = 0

    def _count(self, size):
        self.position += size
        if self.position > self.limit:
            raise ListFileError("too_large")

    def readline(self):
        line = self.stream.readline()
        self._count(len(line))
        return line

    def skip(self, size):
        """Move forward ``size`` bytes (ZIP members cannot seek cheaply)."""
        while size > 0:
            chunk = self.stream.read(min(size, SKIP_CHUNK))
            if not chunk:
                break
            self._count(len(chunk))
            size -= len(chunk)


class ListFile:
    """Context manager giving the one list member of a ZIP, or a bare file.

    ``path`` is a file on disk. ``zip_required``: downloads must be ZIPs (R27);
    uploads may be a bare .csv or .txt (R48)."""

    def __init__(self, path, zip_required=True, limit=MAX_MEMBER_BYTES):
        self.path = path
        self.zip_required = zip_required
        self.limit = limit
        self.member_name = None
        self.member_date = None
        self.is_zip = False
        self._zip = None
        self._raw = None
        self._member = None

    def __enter__(self):
        if zipfile.is_zipfile(self.path):
            self.is_zip = True
            try:
                self._zip = zipfile.ZipFile(self.path)
                members = [i for i in self._zip.infolist() if not i.is_dir()]
            except (zipfile.BadZipFile, OSError) as error:
                self.close()
                raise ListFileError("bad_zip", error=str(error)) from error
            if len(members) != 1:
                self.close()
                raise ListFileError("zip_members", count=len(members))
            member = members[0]
            self.member_name = member.filename
            if not member.filename.lower().endswith((".csv", ".txt")):
                self.close()
                raise ListFileError("zip_member_type", name=member.filename)
            if member.file_size > self.limit:
                self.close()
                raise ListFileError("too_large")
            if member.date_time[0] > 1980:
                self.member_date = datetime.date(*member.date_time[:3])
            try:
                self._member = self._zip.open(member)
            except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as error:
                self.close()
                raise ListFileError("bad_zip", error=str(error)) from error
            self.stream = LimitedStream(self._member, self.limit)
        else:
            if self.zip_required:
                raise ListFileError("not_zip")
            self._raw = open(self.path, "rb")  # noqa: SIM115
            self.stream = LimitedStream(self._raw, self.limit)
        return self

    def close(self):
        for handle in (self._member, self._zip, self._raw):
            if handle is not None:
                handle.close()
        self._member = self._zip = self._raw = None

    def __exit__(self, *exc):
        self.close()
        return False


def _line_text(raw):
    if raw.endswith(b"\n"):
        raw = raw[:-1]
    if raw.endswith(b"\r"):
        raw = raw[:-1]
    return decode(raw)


def detect_format(stream):
    """R28: read the start of ``stream`` (a fresh LimitedStream) and return a
    dict: format, and for a CSV list the column positions, the unknown
    columns and where the records start."""
    first = stream.readline()
    if not first:
        raise ListFileError("format")
    text = _line_text(first)
    if plain(text).replace('"', "").lstrip("﻿").startswith("RNC,"):
        names = next(csv.reader([text]))
        columns, extras = {}, []
        for index, name in enumerate(names):
            key = CSV_COLUMNS.get(clean(plain(name)).lstrip("﻿"))
            if key and key not in columns:
                columns[key] = index
            else:
                extras.append(clean(name))
        missing = [k for k in CSV_REQUIRED if k not in columns]
        if missing:
            labels = {v: k for k, v in CSV_COLUMNS.items()}
            raise ListFileError(
                "csv_columns", columns=", ".join(labels[m] for m in missing)
            )
        return {
            "format": FORMAT_CSV,
            "columns": columns,
            "width": len(names),
            "extras": extras,
            "offset": len(first),
            "line_no": 1,
        }
    # TXT: the first record (joining broken lines, R31) has 11 fields.
    pending = text
    for _attempt in range(5):
        count = pending.count("|") + 1
        if count == TXT_FIELDS:
            return {"format": FORMAT_TXT, "offset": 0, "line_no": 0}
        if count > TXT_FIELDS:
            break
        line = stream.readline()
        if not line:
            break
        pending = f"{pending} {_line_text(line)}"
    raise ListFileError("format")


class ListReader:
    """Read records from ``stream`` positioned at ``offset`` (bytes) after
    ``line_no`` physical lines and ``record_no`` records (R35: resumption)."""

    def __init__(self, stream, info, offset=0, line_no=0, record_no=0):
        self.stream = stream
        self.info = info
        self.offset = offset
        self.line_no = line_no
        self.record_no = record_no

    def _lines(self):
        while True:
            raw = self.stream.readline()
            if not raw:
                return
            self.offset += len(raw)
            self.line_no += 1
            yield self.line_no, _line_text(raw)

    def records(self):
        if self.info["format"] == FORMAT_CSV:
            return self._csv_records()
        return self._txt_records()

    def _record(self, line_no, values, reason, raw):
        self.record_no += 1
        return Record(
            self.record_no,
            line_no,
            values,
            reason,
            raw[:200],
            self.offset,
            self.line_no,
        )

    def _csv_records(self):
        columns = self.info["columns"]
        width = self.info["width"]
        for line_no, text in self._lines():
            if not text.strip():
                continue
            fields = next(csv.reader([text]), [])
            if len(fields) != width:
                yield self._record(line_no, None, "field_count", text)
                continue
            raw = {key: fields[index] for key, index in columns.items()}
            values, reason = make_values(raw)
            yield self._record(line_no, values, reason, text)

    def _txt_records(self):
        pending = None
        start = 0
        for line_no, text in self._lines():
            if pending is None:
                if not text.strip():
                    continue
                joined, start = text, line_no
            else:
                joined = f"{pending} {text}"
            count = joined.count("|") + 1
            if count < TXT_FIELDS:
                pending = joined
                continue
            pending = None
            if count > TXT_FIELDS:
                yield self._record(start, None, "field_count", joined)
                continue
            fields = joined.split("|")
            raw = {key: fields[index] for index, key in TXT_COLUMNS.items()}
            values, reason = make_values(raw)
            yield self._record(start, values, reason, joined)
        if pending is not None:
            yield self._record(start, None, "field_count", pending)


def make_values(raw):
    """R29: clean a record's fields. Returns (values, malformed reason)."""
    values = {key: clean(value) for key, value in raw.items()}
    number = NON_DIGITS.sub("", values.get("number", ""))
    if not 1 <= len(number) <= 11:
        return None, "number"
    values["number"] = number
    values["status"] = values.get("status", "").upper()
    values["start_date"], values["invalid_date"] = parse_date(
        values.get("start_date", "")
    )
    for key in ("legal_name", "trade_name", "activity", "status", "regime"):
        if key in values and not values[key]:
            values[key] = None
    return values, None
