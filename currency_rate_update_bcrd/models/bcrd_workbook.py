# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Read the daily sheet of a BCRD workbook (specs/currency_rate_update_bcrd.md,
section D, R19-R23).

Pure functions, without Odoo: errors are raised as :class:`WorkbookError` with a
code and parameters, and the provider turns them into translated messages.
"""

import io
import unicodedata
from datetime import date

import openpyxl

MONTHS = {
    "ENE": 1,
    "FEB": 2,
    "MAR": 3,
    "ABR": 4,
    "MAY": 5,
    "JUN": 6,
    "JUL": 7,
    "AGO": 8,
    "SEP": 9,
    "OCT": 10,
    "NOV": 11,
    "DIC": 12,
}
HEADER_KEYS = ("ANO", "MES", "DIA")
HEADER_SEARCH_ROWS = 10


class WorkbookError(Exception):
    """A layout problem that fails the run (R19, R21, R23).

    ``code`` is one of ``unreadable``, ``sheet``, ``header``, ``column``,
    ``duplicate``; ``params`` hold the values the message needs.
    """

    def __init__(self, code, **params):
        super().__init__(code, params)
        self.code = code
        self.params = params


class DailySheet:
    """What a daily sheet holds for the columns a run needs.

    - ``dates``: every data row's date (the file's market days, R10);
    - ``values``: {key: {date: number}} for each requested column;
    - ``skipped_rows``: sheet row numbers of malformed rows (R22.2);
    - ``skipped_cells``: sheet row numbers of malformed cells, one entry per
      cell, in the requested columns only (R22.3, R35).
    """

    def __init__(self, keys):
        self.dates = set()
        self.values = {key: {} for key in keys}
        self.skipped_rows = []
        self.skipped_cells = []

    @property
    def newest(self):
        return max(self.dates) if self.dates else None


def normalize(value):
    """R20: text without accents, upper-case, without leading ``*``, trimmed,
    with inner runs of spaces collapsed."""
    if value is None:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.upper().strip().lstrip("*")
    return " ".join(text.split())


def _whole_number(value):
    """An int, or a float without a fraction; never a bool or text."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _is_empty(value):
    return value is None or (isinstance(value, str) and not value.strip())


def _rate(value):
    """R22.3: (number, malformed) for a rate cell."""
    if _is_empty(value):
        return None, False
    if isinstance(value, int | float) and not isinstance(value, bool) and value > 0:
        return value, False
    return None, True


def read_daily_sheet(content, sheet_name, columns):
    """Read ``sheet_name`` of the workbook ``content`` (bytes).

    ``columns`` maps a normalised header (``COMPRA``, ``EURO``…) to the key
    under which its values are returned. Every listed column must exist (R21).
    """
    try:
        workbook = openpyxl.load_workbook(
            io.BytesIO(content), read_only=True, data_only=True
        )
    except Exception as error:
        raise WorkbookError(
            "unreadable", error=str(error) or type(error).__name__
        ) from error
    try:
        return _read(workbook, sheet_name, columns)
    finally:
        workbook.close()


def _read(workbook, sheet_name, columns):
    sheet = _find_sheet(workbook, sheet_name)
    rows = sheet.iter_rows(values_only=True)
    header_row, header = _find_header(rows, sheet_name)
    positions = {}
    for index, label in enumerate(header):
        if label and label not in positions:
            positions[label] = index
    missing = [label for label in columns if label not in positions]
    if missing:
        raise WorkbookError("column", columns=", ".join(missing), sheet=sheet_name)
    result = DailySheet(columns.values())
    used = [(positions[label], key) for label, key in columns.items()]
    keys = tuple(positions[key] for key in HEADER_KEYS)
    for row_number, row in enumerate(rows, start=header_row + 1):
        _read_row(result, row_number, row, keys, used, sheet_name)
    return result


def _find_sheet(workbook, sheet_name):
    """R19: the daily sheet, by name, ignoring case, accents and spaces."""
    wanted = normalize(sheet_name)
    for name in workbook.sheetnames:
        if normalize(name) == wanted:
            return workbook[name]
    raise WorkbookError("sheet", sheet=sheet_name)


def _find_header(rows, sheet_name):
    """R21: the first row among the first 10 that starts with Año, Mes, Día.
    Returns its number and its normalised labels."""
    for number, row in enumerate(rows, start=1):
        labels = [normalize(c) for c in row]
        if tuple((labels + [""] * 3)[:3]) == HEADER_KEYS:
            return number, labels
        if number >= HEADER_SEARCH_ROWS:
            break
    raise WorkbookError("header", sheet=sheet_name)


def _read_row(result, row_number, row, keys, used, sheet_name):
    """R22, R23: one row after the header."""

    def cell(index):
        return row[index] if index < len(row) else None

    year_at, month_at, day_at = keys
    year = _whole_number(cell(year_at))
    if year is None:
        return  # R22.1: not a data row (empty row, footnote)
    month = MONTHS.get(normalize(cell(month_at))[:3])
    day = _whole_number(cell(day_at))
    try:
        when = date(year, month, day) if month and day is not None else None
    except ValueError:
        when = None
    if when is None:
        result.skipped_rows.append(row_number)  # R22.2
        return
    if when in result.dates:
        raise WorkbookError("duplicate", date=when.isoformat(), sheet=sheet_name)
    result.dates.add(when)
    for index, key in used:
        value, malformed = _rate(cell(index))
        if malformed:
            result.skipped_cells.append(row_number)
        elif value is not None:
            result.values[key][when] = value
